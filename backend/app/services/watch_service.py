"""Background scheduler and change-monitoring pipeline for ATHAR AI 'Watch this story'."""

from __future__ import annotations

import asyncio
import copy
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from app.config import Settings, get_settings
from app.schemas import (
    CaptureRecord,
    DeterministicChangeCandidate,
    ExtractedSnapshot,
    GroqCallTelemetry,
    GroqChangeClassificationSchema,
    InvestigationDiagnostics,
    InvestigationResult,
    NormalizedInput,
    OfficialSourceEntry,
    SourceType,
    VerifiedChange,
    WatchCheckReport,
    WatchCreateRequest,
    WatchNotificationRecord,
    WatchRecord,
    WatchUpdateRequest,
)
from app.security import FetchError, SSRFError, conditional_fetch_bytes, redact_secrets, validate_watch_url
from app.services.arabic_nlp import detect_language
from app.services.cosmetic_filter import (
    compute_raw_hash,
    compute_text_hash,
    is_typo_or_cosmetic_only,
    looks_like_deleted_or_error_page,
    strip_cosmetic_noise_html,
)
from app.services.diff_engine import (
    classify_candidates_batch_with_groq,
    detect_deterministic_changes,
    deterministic_classify_fallback,
    has_correction_notice,
)
from app.services.evidence_verifier import verify_and_build_changes
from app.services.extractor import extract_article_snapshot
from app.services.groq_client import GroqService
from app.services.matching import build_version_graph, compute_snapshot_similarity
from app.services.memo_generator import build_deterministic_memo_fallback, generate_editor_memo_with_groq
from app.services.notifier import NotificationDispatcher
from app.services.official_sources import find_official_source_by_url, require_official_source_listed
from app.services.official_stats import attach_verified_ids_to_highlights, diff_official_stat_figures
from app.services.politeness import (
    ATHAR_WATCH_USER_AGENT,
    DomainRateCoordinator,
    RobotsCache,
    compute_next_check_at,
    extract_domain,
    parse_cache_headers,
)
from app.storage import InvestigationStorage

_TRACKING_PARAMS = {"utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content", "fbclid", "gclid"}
_PRIORITY_ORDER = {
    "numeric": 0,
    "quote": 1,
    "attribution": 2,
    "headline": 3,
    "entity": 4,
    "deletion": 5,
    "addition": 6,
    "sentence_replace": 7,
}


class WatchLimitExceededError(ValueError):
    """Raised when a user reaches max active watched stories (default 25)."""


def canonicalize_watch_url(url: str) -> str:
    """Normalize host casing, drop fragments and analytics query params while preserving article identity."""
    parsed = urlparse((url or "").strip())
    scheme = parsed.scheme.lower() or "https"
    netloc = (parsed.netloc or "").lower()
    path = parsed.path or "/"
    if len(path) > 1:
        path = path.rstrip("/")
    kept_params = [(k, v) for k, v in parse_qsl(parsed.query, keep_blank_values=True) if k.lower() not in _TRACKING_PARAMS]
    query = urlencode(kept_params)
    return urlunparse((scheme, netloc, path, "", query, ""))


def _make_capture_ts(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y%m%d%H%M%S")


class WatchService:
    """Orchestrates story watching, polite polling, noise filtering, verification, and notifications."""

    def __init__(
        self,
        *,
        settings: Settings | None = None,
        storage: InvestigationStorage | None = None,
        robots_cache: RobotsCache | None = None,
        rate_coordinator: DomainRateCoordinator | None = None,
        notifier: NotificationDispatcher | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.storage = storage or InvestigationStorage(settings=self.settings)
        self.robots_cache = robots_cache or RobotsCache()
        self.rate_coordinator = rate_coordinator or DomainRateCoordinator(
            self.storage.db_path, settings=self.settings
        )
        self.notifier = notifier or NotificationDispatcher(settings=self.settings)
        self._check_locks: dict[tuple[int, str], asyncio.Lock] = {}

    def _lock_for(self, watch_id: str) -> asyncio.Lock:
        key = (id(asyncio.get_running_loop()), watch_id)
        if key not in self._check_locks:
            self._check_locks[key] = asyncio.Lock()
        return self._check_locks[key]

    async def create_watch(
        self,
        req: WatchCreateRequest,
        *,
        user_id: str = "default_user",
        run_initial_fetch: bool = True,
    ) -> WatchRecord:
        """Register a URL to watch (enforcing SSRF & per-user limit), capturing its baseline version."""
        effective_user = (req.user_id or user_id or "default_user").strip() or "default_user"
        clean_url = validate_watch_url(
            req.url,
            resolve_dns=True,
            allow_local_test_targets=self.settings.allow_local_watch_targets,
        )
        effective_source_type: SourceType = req.source_type
        official_entry: OfficialSourceEntry | None = None
        if req.source_type == "official_statistics_page":
            official_entry = require_official_source_listed(clean_url, settings=self.settings)
        else:
            official_entry = find_official_source_by_url(clean_url, settings=self.settings)
            if official_entry is not None:
                effective_source_type = "official_statistics_page"

        canon = canonicalize_watch_url(clean_url)
        domain = extract_domain(clean_url)

        existing = await self.storage.find_active_watch_by_url(effective_user, canon)
        if existing is not None:
            # Update alert preferences cleanly on re-subscribe instead of wasting a watch slot
            existing.interval_minutes = req.interval_minutes
            existing.ui_language = req.ui_language
            existing.notify_email = req.notify_email
            existing.email_address = req.email_address
            existing.notify_whatsapp = req.notify_whatsapp
            existing.whatsapp_number = req.whatsapp_number
            existing.include_cosmetic = req.include_cosmetic
            if req.investigation_id and not existing.investigation_id:
                existing.investigation_id = req.investigation_id
            if req.title and not existing.title:
                existing.title = req.title
            existing.updated_at = datetime.now(timezone.utc).isoformat()
            await self.storage.save_watch(existing)
            return existing

        active_count = await self.storage.count_active_watches_for_user(effective_user)
        if active_count >= self.settings.watch_max_per_user:
            raise WatchLimitExceededError(
                f"Maximum of {self.settings.watch_max_per_user} active watched stories reached for this user."
            )

        now = datetime.now(timezone.utc)
        now_iso = now.isoformat()
        watch_id = f"watch_{now.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
        unwatch_token = secrets.token_urlsafe(24)

        linked_inv_id = req.investigation_id
        initial_title = req.title

        # Ensure an InvestigationResult exists so Comparison deep-links in alerts always open cleanly
        if linked_inv_id:
            existing_inv = await self.storage.get_investigation(linked_inv_id)
            if existing_inv is None:
                linked_inv_id = None
            elif not initial_title and existing_inv.snapshots:
                initial_title = existing_inv.snapshots[-1].title

        if not linked_inv_id:
            linked_inv_id = f"inv_watch_{now.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
            seed_inv = InvestigationResult(
                investigation_id=linked_inv_id,
                created_at=now_iso,
                status="completed",
                input_text=clean_url,
                input_type="url",
                source_type=effective_source_type,
                official_source=official_entry,
                ui_language=req.ui_language,
                normalized_input=NormalizedInput(
                    input_type="url",
                    input_language=req.ui_language if req.ui_language in {"ar", "en"} else "en",
                    atomic_claim=clean_url,
                    named_entities=[],
                    dates=[],
                    numbers=[],
                    arabic_search_queries=[],
                    english_search_queries=[],
                    ambiguities=[],
                ),
                diagnostics=InvestigationDiagnostics(
                    configured_primary_model=self.settings.groq_primary_model,
                    configured_secondary_model=self.settings.groq_secondary_model,
                    configured_classifier_model=self.settings.groq_classifier_model,
                    discovery_notes=["Seeded automatically for 'Watch this story' continuous tracking."],
                ),
            )
            await self.storage.save_investigation(seed_inv)

        watch = WatchRecord(
            watch_id=watch_id,
            user_id=effective_user,
            url=clean_url,
            canonical_url=canon,
            domain=domain,
            title=initial_title or (official_entry.label if official_entry else "") or domain or clean_url,
            investigation_id=linked_inv_id,
            source_type=effective_source_type,
            ui_language=req.ui_language,
            status="watching",
            interval_minutes=req.interval_minutes,
            notify_email=req.notify_email,
            email_address=req.email_address,
            notify_whatsapp=req.notify_whatsapp,
            whatsapp_number=req.whatsapp_number,
            include_cosmetic=req.include_cosmetic,
            next_check_at=(now + timedelta(minutes=req.interval_minutes)).isoformat(),
            unwatch_token=unwatch_token,
            created_at=now_iso,
            updated_at=now_iso,
        )
        await self.storage.save_watch(watch)

        if run_initial_fetch:
            report = await self.check_watch(
                watch.watch_id,
                force=True,
                is_baseline_seed=True,
                use_live_groq=False,
            )
            return report.watch

        return watch

    async def update_watch(self, watch_id: str, req: WatchUpdateRequest) -> WatchRecord | None:
        watch = await self.storage.get_watch(watch_id)
        if watch is None:
            return None
        if req.interval_minutes is not None:
            watch.interval_minutes = req.interval_minutes
            watch.next_check_at = (
                datetime.now(timezone.utc) + timedelta(minutes=req.interval_minutes)
            ).isoformat()
        if req.notify_email is not None:
            watch.notify_email = req.notify_email
        if req.email_address is not None:
            watch.email_address = req.email_address.strip()
        if req.notify_whatsapp is not None:
            watch.notify_whatsapp = req.notify_whatsapp
        if req.whatsapp_number is not None:
            watch.whatsapp_number = req.whatsapp_number.strip()
        if req.include_cosmetic is not None:
            watch.include_cosmetic = req.include_cosmetic
        if req.paused is not None:
            if req.paused:
                watch.status = "paused"
            elif watch.status == "paused":
                watch.status = "watching"
        watch.updated_at = datetime.now(timezone.utc).isoformat()
        await self.storage.save_watch(watch)
        return watch

    async def unwatch(self, watch_id: str) -> WatchRecord | None:
        watch = await self.storage.get_watch(watch_id)
        if watch is None:
            return None
        watch.status = "unwatched"
        watch.updated_at = datetime.now(timezone.utc).isoformat()
        await self.storage.save_watch(watch)
        return watch

    async def unwatch_by_token(self, token: str) -> WatchRecord | None:
        watch = await self.storage.get_watch_by_unwatch_token(token)
        if watch is None:
            return None
        watch.status = "unwatched"
        watch.updated_at = datetime.now(timezone.utc).isoformat()
        await self.storage.save_watch(watch)
        return watch

    async def check_watch(
        self,
        watch_id: str,
        *,
        force: bool = False,
        is_baseline_seed: bool = False,
        now: datetime | None = None,
        use_live_groq: bool | None = None,
    ) -> WatchCheckReport:
        """Poll a watched URL politely, compare clean text hash, run pipeline on change, and notify."""
        async with self._lock_for(watch_id):
            watch = await self.storage.get_watch(watch_id)
            if watch is None:
                raise KeyError(f"Watch '{watch_id}' not found.")

            ref_now = now or datetime.now(timezone.utc)
            now_iso = ref_now.isoformat()
            notes: list[str] = []

            if watch.status == "unwatched":
                return WatchCheckReport(watch=watch, outcome="unchanged", notes=["Watch is already unwatched."])

            # 1. Obey robots.txt
            robots_res = await self.robots_cache.check_allowed(
                watch.url,
                user_agent=ATHAR_WATCH_USER_AGENT,
                allow_local_test_targets=self.settings.allow_local_watch_targets,
            )
            if not robots_res.allowed:
                if robots_res.temporary_error:
                    watch.consecutive_errors += 1
                    watch.status = "offline"
                    watch.last_error = robots_res.reason
                    watch.last_checked_at = now_iso
                    watch.next_check_at = compute_next_check_at(
                        ref_now,
                        interval_minutes=watch.interval_minutes,
                        consecutive_errors=watch.consecutive_errors,
                    )
                    watch.updated_at = now_iso
                    await self.storage.save_watch(watch)
                    return WatchCheckReport(watch=watch, outcome="offline", notes=[robots_res.reason])

                watch.status = "blocked_robots"
                watch.last_error = robots_res.reason
                watch.last_checked_at = now_iso
                watch.updated_at = now_iso
                await self.storage.save_watch(watch)
                return WatchCheckReport(watch=watch, outcome="blocked_robots", notes=[robots_res.reason])

            # 2. Check per-domain frequency cap & Crawl-delay (manual forced checks still respect hourly caps)
            allowed, wait_sec, cap_reason = await self.rate_coordinator.check_and_record(
                watch.url,
                now=ref_now,
                crawl_delay_seconds=robots_res.crawl_delay_seconds,
                bypass_min_interval=force,
            )
            if not allowed:
                watch.last_checked_at = watch.last_checked_at or now_iso
                watch.next_check_at = (ref_now + timedelta(seconds=wait_sec)).isoformat()
                watch.updated_at = now_iso
                notes.append(cap_reason)
                await self.storage.save_watch(watch)
                return WatchCheckReport(watch=watch, outcome="deferred_rate_limit", notes=notes)

            # 3. Polite conditional HTTP fetch (If-None-Match / If-Modified-Since)
            try:
                fetch_resp = await conditional_fetch_bytes(
                    watch.url,
                    if_none_match="" if is_baseline_seed else watch.last_etag,
                    if_modified_since="" if is_baseline_seed else watch.last_modified,
                    allow_local_test_targets=self.settings.allow_local_watch_targets,
                )
            except SSRFError as exc:
                watch.status = "error"
                watch.consecutive_errors += 1
                watch.last_error = str(exc)
                watch.last_checked_at = now_iso
                watch.next_check_at = compute_next_check_at(
                    ref_now,
                    interval_minutes=watch.interval_minutes,
                    consecutive_errors=watch.consecutive_errors,
                )
                watch.updated_at = now_iso
                await self.storage.save_watch(watch)
                return WatchCheckReport(watch=watch, outcome="error", notes=[str(exc)])
            except FetchError as exc:
                watch.consecutive_errors += 1
                watch.status = "offline"
                watch.last_error = redact_secrets(str(exc), [self.settings.groq_api_key])
                watch.last_checked_at = now_iso
                watch.next_check_at = compute_next_check_at(
                    ref_now,
                    interval_minutes=watch.interval_minutes,
                    crawl_delay_seconds=robots_res.crawl_delay_seconds,
                    consecutive_errors=watch.consecutive_errors,
                )
                watch.updated_at = now_iso
                await self.storage.save_watch(watch)
                return WatchCheckReport(watch=watch, outcome="offline", notes=[watch.last_error])

            directives = parse_cache_headers(fetch_resp.headers, now=ref_now)
            watch.last_http_status = fetch_resp.status_code
            watch.last_checked_at = now_iso
            watch.updated_at = now_iso
            if directives.etag:
                watch.last_etag = directives.etag
            if directives.last_modified:
                watch.last_modified = directives.last_modified
            if directives.cache_control:
                watch.cache_control = directives.cache_control

            # 4a. HTTP 304 Not Modified -> honor cache headers cleanly without storing duplicate version
            if fetch_resp.status_code == 304:
                watch.consecutive_errors = 0
                watch.last_error = ""
                watch.retry_after_until = None
                if watch.status in {"offline", "error"}:
                    watch.status = "changed" if watch.change_count > 0 else "watching"
                watch.next_check_at = compute_next_check_at(
                    ref_now,
                    interval_minutes=watch.interval_minutes,
                    directives=directives,
                    crawl_delay_seconds=robots_res.crawl_delay_seconds,
                    consecutive_errors=0,
                )
                await self.storage.save_watch(watch)
                return WatchCheckReport(
                    watch=watch,
                    outcome="not_modified",
                    notes=["Server returned HTTP 304 Not Modified; cache honored."],
                )

            # 4b. HTTP 404 / 410 -> Deleted
            if fetch_resp.status_code in {404, 410}:
                watch.status = "deleted"
                watch.consecutive_errors = 0
                watch.last_error = f"Target returned HTTP {fetch_resp.status_code} (deleted/gone)."
                watch.next_check_at = None
                await self.storage.save_watch(watch)
                return WatchCheckReport(
                    watch=watch,
                    outcome="deleted",
                    notes=[watch.last_error],
                )

            # 4c. HTTP 429 / 5xx -> Back off exponentially (+ Retry-After)
            if fetch_resp.status_code == 429 or fetch_resp.status_code >= 500:
                watch.consecutive_errors += 1
                watch.status = "error"
                watch.last_error = f"Remote host returned HTTP {fetch_resp.status_code}."
                if directives.retry_after_seconds:
                    watch.retry_after_until = (
                        ref_now + timedelta(seconds=directives.retry_after_seconds)
                    ).isoformat()
                watch.next_check_at = compute_next_check_at(
                    ref_now,
                    interval_minutes=watch.interval_minutes,
                    directives=directives,
                    crawl_delay_seconds=robots_res.crawl_delay_seconds,
                    consecutive_errors=watch.consecutive_errors,
                )
                await self.storage.save_watch(watch)
                return WatchCheckReport(watch=watch, outcome="error", notes=[watch.last_error])

            # 4d. Other 4xx errors
            if fetch_resp.status_code >= 400:
                watch.consecutive_errors += 1
                watch.status = "error"
                watch.last_error = f"Remote host returned HTTP {fetch_resp.status_code}."
                watch.next_check_at = compute_next_check_at(
                    ref_now,
                    interval_minutes=watch.interval_minutes,
                    directives=directives,
                    crawl_delay_seconds=robots_res.crawl_delay_seconds,
                    consecutive_errors=watch.consecutive_errors,
                )
                await self.storage.save_watch(watch)
                return WatchCheckReport(watch=watch, outcome="error", notes=[watch.last_error])

            # 5. Healthy 200 HTML -> Cosmetic Noise Filter + Extract + Compute Clean Hash
            watch.consecutive_errors = 0
            watch.last_error = ""
            watch.retry_after_until = None
            watch.next_check_at = compute_next_check_at(
                ref_now,
                interval_minutes=watch.interval_minutes,
                directives=directives,
                crawl_delay_seconds=robots_res.crawl_delay_seconds,
                consecutive_errors=0,
            )

            raw_hash = compute_raw_hash(fetch_resp.body)
            raw_html = fetch_resp.body.decode("utf-8", errors="replace")
            filtered = strip_cosmetic_noise_html(raw_html)
            if filtered.removed_categories:
                notes.append(f"Cosmetic filter stripped HTML chrome: {', '.join(filtered.removed_categories)}")

            # Build CaptureRecord with provenance
            inv_existing = (
                await self.storage.get_investigation(watch.investigation_id)
                if watch.investigation_id
                else None
            )
            cap_ts = _make_capture_ts(ref_now)
            if inv_existing and inv_existing.snapshots:
                last_ts = inv_existing.snapshots[-1].capture_timestamp
                if last_ts.isdigit() and cap_ts.isdigit() and int(cap_ts) <= int(last_ts):
                    cap_ts = str(int(last_ts) + 1).zfill(14)

            existing_versions = await self.storage.list_watch_versions(watch.watch_id, limit=5)
            existing_snap_ids = {str(v.get("snapshot_id", "")) for v in existing_versions}

            capture_id = f"cap_w_{cap_ts}_{uuid.uuid4().hex[:6]}"
            cap = CaptureRecord(
                capture_id=capture_id,
                original_url=watch.url,
                archive_url=fetch_resp.final_url or watch.url,
                capture_timestamp=cap_ts,
                capture_iso=now_iso,
                status_code=str(fetch_resp.status_code),
                mime_type=fetch_resp.headers.get("content-type", "text/html").split(";")[0].strip(),
                digest="",
                source_provider="watch_poll",
            )
            official_entry_poll = (
                find_official_source_by_url(watch.url, settings=self.settings)
                if watch.source_type == "official_statistics_page"
                else None
            )
            default_unit = official_entry_poll.default_unit if official_entry_poll else ""
            new_snap = extract_article_snapshot(
                filtered.cleaned_html,
                cap,
                source_type=watch.source_type,
                default_unit=default_unit,
            )
            # Guarantee unique monotonic snapshot_id even when checked multiple times within 1 second
            if new_snap.snapshot_id in existing_snap_ids:
                new_snap = new_snap.model_copy(
                    update={"snapshot_id": f"snap_{cap_ts}_{uuid.uuid4().hex[:6]}"}
                )

            # Guard against soft-404 pages returning HTTP 200
            is_deleted_stub, stub_reason = looks_like_deleted_or_error_page(
                fetch_resp.status_code, new_snap.title, new_snap.body_text
            )
            if is_deleted_stub:
                watch.status = "deleted"
                watch.last_error = stub_reason
                watch.next_check_at = None
                await self.storage.save_watch(watch)
                return WatchCheckReport(watch=watch, outcome="deleted", notes=[stub_reason])

            text_hash = compute_text_hash(new_snap.title, new_snap.body_text)
            cap = cap.model_copy(update={"digest": text_hash[:16]})

            if new_snap.title and (
                not watch.title or watch.title == watch.domain or watch.title == watch.url
            ):
                watch.title = new_snap.title[:300]

            # 6. Compare clean text hash with last stored version
            if not watch.last_text_hash:
                # Store initial baseline version cleanly without firing alerts
                await self._append_version_to_investigation(
                    watch, cap, new_snap, text_hash, raw_hash, fetch_resp.status_code, filtered.removed_categories
                )
                watch.last_text_hash = text_hash
                watch.last_raw_hash = raw_hash
                watch.version_count = max(1, watch.version_count + 1)
                watch.status = "watching"
                await self.storage.save_watch(watch)
                return WatchCheckReport(
                    watch=watch,
                    outcome="baseline_captured",
                    new_version_stored=True,
                    notes=notes + ["Captured initial baseline version for watched story."],
                )

            if text_hash == watch.last_text_hash:
                raw_changed = raw_hash != watch.last_raw_hash
                watch.last_raw_hash = raw_hash
                if raw_changed:
                    watch.cosmetic_noise_filtered_count += 1
                    notes.append("Raw HTML changed, but clean article text hash remained identical (cosmetic noise ignored).")
                if watch.status in {"offline", "error"}:
                    watch.status = "changed" if watch.change_count > 0 else "watching"
                await self.storage.save_watch(watch)
                return WatchCheckReport(
                    watch=watch,
                    outcome="cosmetic_filtered" if raw_changed else "unchanged",
                    notes=notes or ["No substantive wording changes detected."],
                )

            # 7. Clean text hash changed -> Store new version & run FULL diff + classification + verification pipeline
            inv = await self.storage.get_investigation(watch.investigation_id) if watch.investigation_id else None
            prev_snap = inv.snapshots[-1] if (inv and inv.snapshots) else None

            # Store version + update investigation snapshots first
            await self._append_version_to_investigation(
                watch, cap, new_snap, text_hash, raw_hash, fetch_resp.status_code, filtered.removed_categories
            )
            watch.last_text_hash = text_hash
            watch.last_raw_hash = raw_hash
            watch.version_count += 1

            inv = await self.storage.get_investigation(watch.investigation_id) if watch.investigation_id else None
            if prev_snap is None or inv is None:
                watch.status = "watching"
                await self.storage.save_watch(watch)
                return WatchCheckReport(
                    watch=watch,
                    outcome="baseline_captured",
                    new_version_stored=True,
                    notes=notes + ["Stored snapshot without prior comparable version."],
                )

            # Check similarity to ensure complete unrelated soft-error / hijacked domain isn't merged blindly
            sim_score, _, same_story = compute_snapshot_similarity(prev_snap, new_snap)
            if not same_story and new_snap.word_count < 12:
                watch.status = "deleted"
                watch.last_error = f"Replaced by tiny unrelated page ({new_snap.word_count} words; similarity={sim_score:.2f})."
                watch.next_check_at = None
                await self.storage.save_watch(watch)
                return WatchCheckReport(watch=watch, outcome="deleted", notes=[watch.last_error])

            # Run EXACT SAME deterministic diff + classification + verification pipeline
            should_use_groq = (
                self.settings.groq_configured if use_live_groq is None else (use_live_groq and self.settings.groq_configured)
            )
            groq_service = GroqService(self.settings) if should_use_groq else None

            stat_highlights_new = []
            candidates: list[DeterministicChangeCandidate] = []
            stat_seen_keys: set[tuple[str, str, str, str]] = set()
            if watch.source_type == "official_statistics_page":
                stat_highlights_new, stat_cands = diff_official_stat_figures(prev_snap, new_snap)
                for sc in stat_cands:
                    stat_seen_keys.add((sc.snapshot_a_id, sc.snapshot_b_id, sc.before_text, sc.after_text))
                    candidates.append(sc)

            for tc in detect_deterministic_changes(prev_snap, new_snap, max_candidates=16):
                key = (tc.snapshot_a_id, tc.snapshot_b_id, tc.before_text, tc.after_text)
                if key not in stat_seen_keys:
                    candidates.append(tc)

            candidates.sort(
                key=lambda c: (
                    0 if c.location_kind in {"table", "headline_figure"} else 1,
                    _PRIORITY_ORDER.get(c.deterministic_kind, 9),
                )
            )
            candidates = candidates[: (20 if watch.source_type == "official_statistics_page" else 10)]

            if not candidates:
                await self.storage.save_watch(watch)
                return WatchCheckReport(
                    watch=watch,
                    outcome="cosmetic_filtered",
                    new_version_stored=True,
                    notes=notes + ["Minor formatting change produced zero sentence-level diff candidates."],
                )

            classifications: dict[str, GroqChangeClassificationSchema] = {}
            new_tels: list[GroqCallTelemetry] = []
            notice_map = {c.candidate_id: has_correction_notice(new_snap.body_text) for c in candidates}

            if groq_service is not None:
                try:
                    classifications, cls_tel = await classify_candidates_batch_with_groq(
                        candidates,
                        notice_by_candidate=notice_map,
                        groq_service=groq_service,
                        settings=self.settings,
                    )
                    new_tels.append(cls_tel)
                except Exception as exc:
                    notes.append(f"Groq classification unavailable ({type(exc).__name__}); using deterministic classifier fallback.")
                    for c in candidates:
                        classifications[c.candidate_id] = deterministic_classify_fallback(
                            c, snap_b_has_notice=notice_map[c.candidate_id]
                        )
            else:
                for c in candidates:
                    classifications[c.candidate_id] = deterministic_classify_fallback(
                        c, snap_b_has_notice=notice_map[c.candidate_id]
                    )

            # Enforce strict typo_or_cosmetic safeguard so punctuation/typo edits stay classified accurately
            for cand in candidates:
                cls = classifications.get(cand.candidate_id)
                if cls is not None and is_typo_or_cosmetic_only(cand, cls) and cls.change_type != "typo_or_cosmetic":
                    classifications[cand.candidate_id] = cls.model_copy(
                        update={
                            "change_type": "typo_or_cosmetic",
                            "significance": "low",
                            "neutral_explanation_en": "Minor typographical or punctuation adjustment without substantive meaning change.",
                            "neutral_explanation_ar": "تعديل إملائي أو شكلي طفيف دون تغيير جوهري في المعنى.",
                        }
                    )

            snapshots_by_id = {prev_snap.snapshot_id: prev_snap, new_snap.snapshot_id: new_snap}
            verified_new, possible_new, failures_new, audit_tels = await verify_and_build_changes(
                candidates,
                classifications,
                snapshots_by_id,
                groq_service=groq_service,
                run_llm_audit=groq_service is not None,
                settings=self.settings,
            )
            new_tels.extend(audit_tels)

            # Persist new verified changes, version graph, and refreshed memo on the InvestigationResult
            updated_inv = copy.deepcopy(inv)
            updated_inv.verified_changes.extend(verified_new)
            updated_inv.possible_changes.extend(possible_new)
            if stat_highlights_new:
                linked_new_hl = attach_verified_ids_to_highlights(
                    stat_highlights_new, verified_new + possible_new
                )
                updated_inv.numeric_highlights.extend(linked_new_hl)
            updated_inv.version_graph = build_version_graph(updated_inv.snapshots)
            updated_inv.diagnostics.groq_calls.extend(new_tels)
            updated_inv.diagnostics.total_latency_ms = round(
                sum(t.latency_ms for t in updated_inv.diagnostics.groq_calls), 2
            )
            updated_inv.diagnostics.total_tokens = sum(
                t.total_tokens for t in updated_inv.diagnostics.groq_calls
            )
            updated_inv.diagnostics.total_candidates_detected += len(candidates)
            updated_inv.diagnostics.verified_change_count = len(updated_inv.verified_changes)
            updated_inv.diagnostics.possible_change_count = len(updated_inv.possible_changes)
            updated_inv.diagnostics.dropped_unverified_count += len(failures_new)
            updated_inv.diagnostics.dropped_failures.extend(failures_new)

            if groq_service is not None:
                try:
                    memo, memo_tel = await generate_editor_memo_with_groq(
                        updated_inv.snapshots,
                        updated_inv.verified_changes,
                        notes,
                        groq_service=groq_service,
                        settings=self.settings,
                    )
                    updated_inv.memo = memo
                    updated_inv.diagnostics.groq_calls.append(memo_tel)
                except Exception:
                    updated_inv.memo = build_deterministic_memo_fallback(
                        updated_inv.snapshots, updated_inv.verified_changes, notes
                    )
            else:
                updated_inv.memo = build_deterministic_memo_fallback(
                    updated_inv.snapshots, updated_inv.verified_changes, notes
                )

            await self.storage.save_investigation(updated_inv)

            # Separate substantive changes vs typo_or_cosmetic
            cosmetic_verified = [c for c in verified_new if c.change_type == "typo_or_cosmetic"]
            substantive_verified = [c for c in verified_new if c.change_type != "typo_or_cosmetic"]

            watch.cosmetic_change_count += len(cosmetic_verified)
            watch.change_count += len(substantive_verified)
            if new_snap.title:
                watch.title = new_snap.title[:300]

            alertable = verified_new if watch.include_cosmetic else substantive_verified
            notifications: list[WatchNotificationRecord] = []

            if alertable:
                notifications = await self.notifier.dispatch_change_alerts(watch, alertable)
                for notif in notifications:
                    await self.storage.save_watch_notification(notif)
                watch.status = "changed"
                watch.last_changed_at = now_iso
                outcome = "changed"
            elif cosmetic_verified:
                watch.status = "cosmetic_only"
                notes.append(
                    f"Suppressed {len(cosmetic_verified)} typo_or_cosmetic edit(s); user did not opt in to cosmetic alerts."
                )
                outcome = "typo_or_cosmetic_suppressed"
            else:
                watch.status = "watching"
                outcome = "unchanged"

            await self.storage.save_watch(watch)
            return WatchCheckReport(
                watch=watch,
                outcome=outcome,  # type: ignore[arg-type]
                new_version_stored=True,
                new_verified_changes=substantive_verified,
                cosmetic_changes=cosmetic_verified,
                notifications_dispatched=notifications,
                notes=notes,
            )

    async def _append_version_to_investigation(
        self,
        watch: WatchRecord,
        capture: CaptureRecord,
        snapshot: ExtractedSnapshot,
        text_hash: str,
        raw_hash: str,
        http_status: int,
        noise_categories: list[str],
    ) -> None:
        version_id = f"ver_{uuid.uuid4().hex[:10]}"
        await self.storage.save_watch_version(
            version_id=version_id,
            watch_id=watch.watch_id,
            snapshot_id=snapshot.snapshot_id,
            investigation_id=watch.investigation_id,
            text_hash=text_hash,
            raw_hash=raw_hash,
            http_status=http_status,
            captured_at=snapshot.capture_iso,
            archive_url=snapshot.archive_url,
            title=snapshot.title,
            noise_categories=noise_categories,
        )

        if not watch.investigation_id:
            return
        inv = await self.storage.get_investigation(watch.investigation_id)
        if inv is None:
            return
        inv.captures.append(capture)
        inv.snapshots.append(snapshot)
        inv.version_graph = build_version_graph(inv.snapshots)
        await self.storage.save_investigation(inv)

    async def run_due_checks(
        self,
        *,
        now: datetime | None = None,
        limit: int = 25,
        use_live_groq: bool | None = None,
    ) -> list[WatchCheckReport]:
        """Run all watches whose next_check_at <= now (honoring domain caps and politeness)."""
        ref_now = now or datetime.now(timezone.utc)
        due = await self.storage.list_due_watches(ref_now.isoformat(), limit=limit)
        reports: list[WatchCheckReport] = []
        for watch in due:
            try:
                report = await self.check_watch(
                    watch.watch_id,
                    force=False,
                    now=ref_now,
                    use_live_groq=use_live_groq,
                )
                reports.append(report)
            except Exception as exc:
                reports.append(
                    WatchCheckReport(
                        watch=watch,
                        outcome="error",
                        notes=[redact_secrets(f"Scheduler error: {type(exc).__name__}", [self.settings.groq_api_key])],
                    )
                )
        return reports


class WatchScheduler:
    """Background asyncio scheduler polling due watched stories periodically."""

    def __init__(self, watch_service: WatchService, settings: Settings | None = None) -> None:
        self.watch_service = watch_service
        self.settings = settings or get_settings()
        self._task: asyncio.Task[None] | None = None
        self._stop_event: asyncio.Event | None = None

    async def _loop(self) -> None:
        poll_sec = max(2, int(self.settings.watch_scheduler_poll_seconds))
        stop_event = self._stop_event
        if stop_event is None:
            return
        while not stop_event.is_set():
            try:
                await self.watch_service.run_due_checks(limit=25)
            except Exception:
                # Never crash background loop on isolated check failure
                pass
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=poll_sec)
            except asyncio.TimeoutError:
                continue

    def start(self) -> None:
        if not self.settings.watch_scheduler_enabled or self._task is not None:
            return
        self._stop_event = asyncio.Event()
        self._task = asyncio.create_task(self._loop(), name="athar-watch-scheduler")

    async def stop(self) -> None:
        if self._task is None:
            return
        if self._stop_event is not None:
            self._stop_event.set()
        self._task.cancel()
        try:
            await self._task
        except asyncio.CancelledError:
            pass
        self._task = None
        self._stop_event = None
