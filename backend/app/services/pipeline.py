"""End-to-end investigation orchestrator tying Stages 1-6 together with real Groq + Archive data."""

from __future__ import annotations

import asyncio
import time
import uuid
from datetime import datetime, timezone

from app.config import Settings, get_settings
from app.schemas import (
    CaptureRecord,
    DeterministicChangeCandidate,
    ExtractedSnapshot,
    GroqCallTelemetry,
    GroqChangeClassificationSchema,
    GroqInputUnderstandingSchema,
    InvestigateRequest,
    InvestigationDiagnostics,
    InvestigationResult,
    NormalizedInput,
    OfficialSourceEntry,
    SourceType,
    StatisticalChangeHighlight,
)
from app.security import FetchError, SSRFError, redact_secrets, validate_public_url
from app.services.arabic_nlp import detect_language
from app.services.archive_discovery import ArchiveDiscoveryService
from app.services.diff_engine import (
    classify_candidate_with_groq,
    classify_candidates_batch_with_groq,
    detect_deterministic_changes,
    deterministic_classify_fallback,
    has_correction_notice,
)
from app.services.evidence_verifier import verify_and_build_changes
from app.services.extractor import extract_article_snapshot
from app.services.groq_client import GroqInferenceError, GroqNotConfiguredError, GroqService
from app.services.matching import build_version_graph
from app.services.memo_generator import generate_editor_memo_with_groq
from app.services.official_sources import (
    OfficialSourceNotListedError,
    find_official_source_by_url,
    require_official_source_listed,
)
from app.services.official_stats import (
    attach_verified_ids_to_highlights,
    diff_official_stat_figures,
)


def _is_url_input(text: str) -> bool:
    s = (text or "").strip()
    return s.lower().startswith(("http://", "https://"))


async def _understand_input_with_groq(
    req: InvestigateRequest,
    groq_service: GroqService,
    settings: Settings,
) -> tuple[NormalizedInput, GroqCallTelemetry]:
    is_url = _is_url_input(req.input_text)
    input_type = "url" if is_url else "claim"

    system_prompt = (
        "You are Stage 1 Input Understanding for ATHAR AI, a bilingual Arabic/English investigative journalism platform.\n"
        "Normalize the user input WITHOUT inventing or adding ANY facts, numbers, dates, or entities not explicitly present.\n"
        "If the input is a URL, derive clean Arabic and English search query ideas strictly from keywords visible in the URL slug/domain, "
        "and note any ambiguities.\n"
        "If the input is a claim, extract its atomic claim, named entities, dates, numbers, bilingual search queries, and ambiguities."
    )
    bounded_input = req.input_text
    if len(bounded_input) > 3500:
        bounded_input = f"{bounded_input[:3500]}\n[Truncated for normalization; original length: {len(req.input_text)} chars]"

    user_prompt = (
        f"Input Type: {input_type}\n"
        f"Detected Script: {detect_language(req.input_text)}\n"
        f"Raw Input:\n{bounded_input}"
    )

    parsed, telemetry = await groq_service.complete_structured(
        stage="input_understanding",
        model_id=settings.groq_primary_model,
        schema_cls=GroqInputUnderstandingSchema,
        schema_name="athar_input_understanding",
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        temperature=0.0,
        max_completion_tokens=700,
        allow_fallback=False,
    )

    return (
        NormalizedInput(
            input_type=input_type,
            input_language=parsed.input_language,
            atomic_claim=parsed.atomic_claim,
            named_entities=parsed.named_entities,
            dates=parsed.dates,
            numbers=parsed.numbers,
            arabic_search_queries=parsed.arabic_search_queries,
            english_search_queries=parsed.english_search_queries,
            ambiguities=parsed.ambiguities,
        ),
        telemetry,
    )


async def run_investigation_pipeline(
    req: InvestigateRequest,
    *,
    settings: Settings | None = None,
) -> InvestigationResult:
    """Execute the complete ATHAR AI real-data pipeline."""
    cfg = settings or get_settings()
    if not cfg.groq_configured:
        raise GroqNotConfiguredError(
            "GROQ_API_KEY is not configured. Please add your Groq API key to .env on the backend."
        )

    inv_id = f"inv_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    created_at = datetime.now(timezone.utc).isoformat()
    groq_service = GroqService(cfg)
    archive_service = ArchiveDiscoveryService(cfg)

    telemetries: list[GroqCallTelemetry] = []
    discovery_notes: list[str] = []

    raw_input = req.input_text.strip()
    is_url = _is_url_input(raw_input)
    effective_source_type: SourceType = req.source_type
    official_entry: OfficialSourceEntry | None = None

    if is_url:
        # Enforce SSRF check upfront before any LLM or network work
        validate_public_url(raw_input, resolve_dns=True)
        if req.source_type == "official_statistics_page":
            official_entry = require_official_source_listed(raw_input, settings=cfg)
        else:
            matched_official = find_official_source_by_url(raw_input, settings=cfg)
            if matched_official is not None:
                effective_source_type = "official_statistics_page"
                official_entry = matched_official
    elif req.source_type == "official_statistics_page":
        listed_urls = [u.strip() for u in req.candidate_urls if u.strip()]
        if not listed_urls:
            raise OfficialSourceNotListedError(
                "Please select or supply a URL listed in cases/official_sources.json for 'official statistics page' mode."
            )
        official_entry = require_official_source_listed(listed_urls[0], settings=cfg)

    # Stage 1: Input Understanding (Groq Primary Model)
    normalized_input, stage1_tel = await _understand_input_with_groq(req, groq_service, cfg)
    telemetries.append(stage1_tel)

    # Stage 2: Real Archive Discovery
    captures: list[CaptureRecord] = []
    if is_url:
        found_caps, notes = await archive_service.discover_url_captures(
            raw_input, max_snapshots=req.max_snapshots
        )
        discovery_notes.extend(notes)
        captures.extend(found_caps)

        # If exactly 1 archived capture was returned, also offer live URL comparison (clearly labeled live_url)
        if len(captures) == 1:
            try:
                live_cap = await archive_service.fetch_live_capture_if_needed(raw_input)
                if live_cap is not None:
                    captures.append(live_cap)
                    discovery_notes.append(
                        "Only 1 archive snapshot was found; fetched current live URL (labeled 'live_url') to enable comparison."
                    )
            except Exception as exc:
                discovery_notes.append(f"Live URL comparison capture unavailable: {type(exc).__name__}")
    else:
        discovered_urls, c_notes = await archive_service.discover_urls_for_claim(
            normalized_input.english_search_queries,
            normalized_input.arabic_search_queries,
            req.candidate_urls,
        )
        discovery_notes.extend(c_notes)
        for u in discovered_urls[:3]:
            found_caps, u_notes = await archive_service.discover_url_captures(u, max_snapshots=4)
            discovery_notes.extend(u_notes)
            captures.extend(found_caps)

    # Honest empty state if no archive captures discovered
    if not captures:
        empty_en = (
            "No archived versions were discovered for this submission in the Internet Archive Wayback Machine or Memento. "
            "ATHAR AI never fabricates snapshots or historical versions."
            if is_url
            else (
                "No archived article versions were discovered for this claim. "
                + (
                    "Configure TAVILY_API_KEY or BRAVE_SEARCH_API_KEY for automated claim search, or submit a direct news article URL."
                    if not cfg.search_providers_configured
                    else "Try supplying a direct article URL or candidate URLs."
                )
            )
        )
        empty_ar = (
            "لم يتم العثور على نسخ مؤرشفة لهذا الرابط في أرشيف الإنترنت (Wayback Machine) أو Memento. "
            "لا يقوم نظام أثر باختلاق أي نسخ أو نتائج غير حقيقية."
            if is_url
            else (
                "لم يتم العثور على نسخ مقالات مؤرشفة لهذا الادعاء. "
                + (
                    "يمكنك إرفاق رابط المقال مباشرة أو تفعيل مزود بحث حقيقي (Tavily / Brave) في الإعدادات."
                    if not cfg.search_providers_configured
                    else "جرّب إدخال رابط المقال مباشرة للتحقق من نسخه المؤرشفة."
                )
            )
        )
        diag = InvestigationDiagnostics(
            configured_primary_model=cfg.groq_primary_model,
            configured_secondary_model=cfg.groq_secondary_model,
            configured_classifier_model=cfg.groq_classifier_model,
            groq_calls=telemetries,
            total_latency_ms=round(sum(t.latency_ms for t in telemetries), 2),
            total_tokens=sum(t.total_tokens for t in telemetries),
            discovery_notes=discovery_notes,
        )
        return InvestigationResult(
            investigation_id=inv_id,
            created_at=created_at,
            status="no_archives_found",
            input_text=raw_input,
            input_type=normalized_input.input_type,
            source_type=effective_source_type,
            official_source=official_entry,
            ui_language=req.ui_language,
            normalized_input=normalized_input,
            captures=[],
            snapshots=[],
            diagnostics=diag,
            empty_state_message_en=empty_en,
            empty_state_message_ar=empty_ar,
        )

    # Stage 3: Retrieve Capture HTML & Extract Structured Article Content
    semaphore = asyncio.Semaphore(3)

    default_unit = official_entry.default_unit if official_entry else ""

    async def _fetch_and_extract(cap: CaptureRecord) -> ExtractedSnapshot | None:
        async with semaphore:
            try:
                html, note = await archive_service.fetch_capture_html(cap)
                snap = extract_article_snapshot(
                    html,
                    cap,
                    source_type=effective_source_type,
                    default_unit=default_unit,
                )
                if snap.word_count < 8 and not snap.title and not snap.stat_figures:
                    discovery_notes.append(f"Capture {cap.capture_timestamp} yielded empty content.")
                    return None
                return snap
            except (FetchError, SSRFError) as exc:
                discovery_notes.append(
                    f"Capture {cap.capture_timestamp} skipped: {redact_secrets(str(exc), [cfg.groq_api_key])}"
                )
                return None

    extracted_raw = await asyncio.gather(*[_fetch_and_extract(c) for c in captures])
    snapshots = sorted(
        [s for s in extracted_raw if s is not None],
        key=lambda s: s.capture_timestamp,
    )

    if len(snapshots) < 2:
        diag = InvestigationDiagnostics(
            configured_primary_model=cfg.groq_primary_model,
            configured_secondary_model=cfg.groq_secondary_model,
            configured_classifier_model=cfg.groq_classifier_model,
            groq_calls=telemetries,
            total_latency_ms=round(sum(t.latency_ms for t in telemetries), 2),
            total_tokens=sum(t.total_tokens for t in telemetries),
            discovery_notes=discovery_notes,
        )
        return InvestigationResult(
            investigation_id=inv_id,
            created_at=created_at,
            status="no_archives_found",
            input_text=raw_input,
            input_type=normalized_input.input_type,
            source_type=effective_source_type,
            official_source=official_entry,
            ui_language=req.ui_language,
            normalized_input=normalized_input,
            captures=captures,
            snapshots=snapshots,
            diagnostics=diag,
            empty_state_message_en=(
                f"Retrieved {len(snapshots)} readable snapshot(s); at least 2 distinct readable captures are required for chronological comparison."
            ),
            empty_state_message_ar=(
                f"تم استخراج {len(snapshots)} نسخة قابلة للقراءة فقط؛ يتطلب التحليل المقارن نسختين مقروءتين على الأقل."
            ),
        )

    # Stage 4: Matching & Version Graph
    version_graph = build_version_graph(snapshots)
    accepted_ids = set(version_graph.nodes)
    snapshots_by_id = {s.snapshot_id: s for s in snapshots if s.snapshot_id in accepted_ids}
    ordered_valid = [snapshots_by_id[nid] for nid in version_graph.nodes if nid in snapshots_by_id]

    # Stage 5a: Deterministic Diff across chronological version-graph edges
    all_candidates: list[DeterministicChangeCandidate] = []
    raw_highlights: list[StatisticalChangeHighlight] = []
    stat_seen_keys: set[tuple[str, str, str, str]] = set()

    for i in range(len(ordered_valid) - 1):
        snap_a = ordered_valid[i]
        snap_b = ordered_valid[i + 1]
        if effective_source_type == "official_statistics_page":
            pair_hl, stat_cands = diff_official_stat_figures(snap_a, snap_b)
            raw_highlights.extend(pair_hl)
            for sc in stat_cands:
                stat_seen_keys.add((sc.snapshot_a_id, sc.snapshot_b_id, sc.before_text, sc.after_text))
                all_candidates.append(sc)

        cands = detect_deterministic_changes(snap_a, snap_b, max_candidates=12)
        for tc in cands:
            key = (tc.snapshot_a_id, tc.snapshot_b_id, tc.before_text, tc.after_text)
            if key not in stat_seen_keys:
                all_candidates.append(tc)

    # Prioritize high-signal deterministic diffs and cap LLM calls cleanly
    priority_order = {
        "numeric": 0,
        "quote": 1,
        "attribution": 2,
        "headline": 3,
        "entity": 4,
        "deletion": 5,
        "addition": 6,
        "sentence_replace": 7,
    }
    all_candidates.sort(
        key=lambda c: (
            0 if c.location_kind in {"table", "headline_figure"} else 1,
            priority_order.get(c.deterministic_kind, 9),
        )
    )
    cand_limit = 20 if effective_source_type == "official_statistics_page" else 10
    all_candidates = all_candidates[:cand_limit]

    # Stage 5b: Classify pre-detected deterministic diffs in a single batched Groq call
    classifications: dict[str, GroqChangeClassificationSchema] = {}
    if all_candidates:
        notice_map = {
            c.candidate_id: (
                c.revision_label == "correction"
                if effective_source_type == "official_statistics_page" and c.location_kind in {"table", "headline_figure"}
                else has_correction_notice(snapshots_by_id[c.snapshot_b_id].body_text)
            )
            for c in all_candidates
        }
        try:
            classifications, batch_tel = await classify_candidates_batch_with_groq(
                all_candidates,
                notice_by_candidate=notice_map,
                groq_service=groq_service,
                settings=cfg,
            )
            telemetries.append(batch_tel)
        except Exception as exc:
            if isinstance(exc, GroqInferenceError) and exc.telemetry is not None:
                telemetries.append(exc.telemetry)
            detail = redact_secrets(str(exc), [cfg.groq_api_key])[:180]
            discovery_notes.append(
                f"Groq batch classification warning ({type(exc).__name__}): {detail}"
            )
            is_rate_limit = "RateLimitError" in detail or "HTTP 429" in detail
            # Retry once in smaller 5-item batches for payload/validation failures (skip on 429 rate limits)
            if not is_rate_limit and len(all_candidates) > 5:
                for chunk_start in range(0, len(all_candidates), 5):
                    chunk = all_candidates[chunk_start : chunk_start + 5]
                    try:
                        sub_cls, sub_tel = await classify_candidates_batch_with_groq(
                            chunk,
                            notice_by_candidate=notice_map,
                            groq_service=groq_service,
                            settings=cfg,
                        )
                        classifications.update(sub_cls)
                        telemetries.append(sub_tel)
                    except Exception as sub_exc:
                        if isinstance(sub_exc, GroqInferenceError) and sub_exc.telemetry is not None:
                            telemetries.append(sub_exc.telemetry)
                        discovery_notes.append(
                            f"Groq chunk classification fallback used ({type(sub_exc).__name__})."
                        )

        # Ensure no pre-detected deterministic candidate is dropped solely due to an omitted batch ID
        for cand in all_candidates:
            if cand.candidate_id not in classifications:
                classifications[cand.candidate_id] = deterministic_classify_fallback(
                    cand,
                    snap_b_has_notice=notice_map[cand.candidate_id],
                )

    # Stage 5c: 6-step Evidence Verifier (including Groq secondary audit)
    verified_changes, possible_changes, failures, audit_tels = await verify_and_build_changes(
        all_candidates,
        classifications,
        snapshots_by_id,
        groq_service=groq_service,
        run_llm_audit=True,
        settings=cfg,
    )
    telemetries.extend(audit_tels)
    linked_highlights = attach_verified_ids_to_highlights(
        raw_highlights, verified_changes + possible_changes
    )

    # Stage 6: Editor Memo (strictly grounded in verified changes)
    memo, memo_tel = await generate_editor_memo_with_groq(
        ordered_valid,
        verified_changes,
        discovery_notes + version_graph.matching_notes,
        groq_service=groq_service,
        settings=cfg,
    )
    telemetries.append(memo_tel)

    diagnostics = InvestigationDiagnostics(
        configured_primary_model=cfg.groq_primary_model,
        configured_secondary_model=cfg.groq_secondary_model,
        configured_classifier_model=cfg.groq_classifier_model,
        groq_calls=telemetries,
        total_latency_ms=round(sum(t.latency_ms for t in telemetries), 2),
        total_tokens=sum(t.total_tokens for t in telemetries),
        total_candidates_detected=len(all_candidates),
        verified_change_count=len(verified_changes),
        possible_change_count=len(possible_changes),
        dropped_unverified_count=len(failures),
        dropped_failures=failures,
        discovery_notes=discovery_notes,
    )

    status = "completed" if (verified_changes or not failures) else "partial_evidence"

    return InvestigationResult(
        investigation_id=inv_id,
        created_at=created_at,
        status=status,
        input_text=raw_input,
        input_type=normalized_input.input_type,
        source_type=effective_source_type,
        official_source=official_entry,
        ui_language=req.ui_language,
        normalized_input=normalized_input,
        captures=captures,
        snapshots=ordered_valid,
        version_graph=version_graph,
        verified_changes=verified_changes,
        possible_changes=possible_changes,
        numeric_highlights=linked_highlights,
        memo=memo,
        diagnostics=diagnostics,
    )
