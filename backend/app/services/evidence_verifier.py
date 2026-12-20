"""Stage 5b: Rigorous 6-step Evidence Verification Engine."""

from __future__ import annotations

from urllib.parse import urlparse

from pydantic import BaseModel

from app.config import Settings, get_settings
from app.schemas import (
    DeterministicChangeCandidate,
    EvidenceQualityBreakdown,
    ExtractedSnapshot,
    GroqCallTelemetry,
    GroqChangeClassificationSchema,
    GroqSecondaryAuditSchema,
    VerificationFailureLog,
    VerificationStatus,
    VerifiedChange,
)
from app.services.arabic_nlp import normalize_arabic_for_matching
from app.services.diff_engine import extract_numbers
from app.services.groq_client import GroqService


def _get_field_text(snapshot: ExtractedSnapshot, field: str) -> str:
    return snapshot.title if field == "title" else snapshot.body_text


def _is_valid_http_url(url: str) -> bool:
    parsed = urlparse((url or "").strip())
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def verify_candidate_deterministically(
    cand: DeterministicChangeCandidate,
    snap_a: ExtractedSnapshot,
    snap_b: ExtractedSnapshot,
    classification: GroqChangeClassificationSchema,
) -> tuple[bool, bool, bool, bool, bool, list[str]]:
    """Execute deterministic Steps 1-5 of evidence verification.

    Returns (exact_a, exact_b, offsets_valid, provenance_valid, det_consistent, failure_reasons).
    """
    reasons: list[str] = []

    target_a = _get_field_text(snap_a, cand.before_field)
    target_b = _get_field_text(snap_b, cand.after_field)

    # Step 1 & Step 3A: Exact substring & offset validation in Snapshot A
    if cand.before_text == "":
        exact_a = cand.deterministic_kind == "addition"
        offsets_a_ok = cand.before_start == 0 and cand.before_end == 0
        if not exact_a:
            reasons.append("Empty before_text on non-addition change.")
    else:
        offsets_a_ok = (
            0 <= cand.before_start < cand.before_end <= len(target_a)
            and (cand.before_end - cand.before_start) == len(cand.before_text)
        )
        exact_a = offsets_a_ok and (target_a[cand.before_start : cand.before_end] == cand.before_text)
        if not exact_a:
            reasons.append("Step 1/3 failed: before_text does not match exact slice in Snapshot A.")

    # Step 2 & Step 3B: Exact substring & offset validation in Snapshot B
    if cand.after_text == "":
        exact_b = cand.deterministic_kind == "deletion"
        offsets_b_ok = cand.after_start == 0 and cand.after_end == 0
        if not exact_b:
            reasons.append("Empty after_text on non-deletion change.")
    else:
        offsets_b_ok = (
            0 <= cand.after_start < cand.after_end <= len(target_b)
            and (cand.after_end - cand.after_start) == len(cand.after_text)
        )
        exact_b = offsets_b_ok and (target_b[cand.after_start : cand.after_end] == cand.after_text)
        if not exact_b:
            reasons.append("Step 2/3 failed: after_text does not match exact slice in Snapshot B.")

    offsets_valid = offsets_a_ok and offsets_b_ok

    # Step 4: Source provenance validation
    provenance_valid = (
        _is_valid_http_url(snap_a.archive_url)
        and _is_valid_http_url(snap_b.archive_url)
        and bool(snap_a.capture_timestamp)
        and bool(snap_b.capture_timestamp)
        and snap_a.capture_timestamp <= snap_b.capture_timestamp
    )
    if not provenance_valid:
        reasons.append("Step 4 failed: invalid archive provenance URLs or chronological timestamps.")

    # Step 5: Deterministic diff consistency validation
    norm_a = normalize_arabic_for_matching(cand.before_text)
    norm_b = normalize_arabic_for_matching(cand.after_text)
    text_actually_differs = (
        (cand.before_text != cand.after_text)
        if classification.change_type == "typo_or_cosmetic"
        else (norm_a != norm_b)
    )
    det_consistent = text_actually_differs

    if classification.change_type == "numeric_change":
        if extract_numbers(cand.before_text) == extract_numbers(cand.after_text):
            det_consistent = False
            reasons.append("Step 5 failed: classified as numeric_change without differing numeric values.")
    elif classification.change_type == "deleted_passage" and cand.after_text != "":
        det_consistent = False
        reasons.append("Step 5 failed: deleted_passage cannot have non-empty after_text.")
    elif classification.change_type == "added_passage" and cand.before_text != "":
        det_consistent = False
        reasons.append("Step 5 failed: added_passage cannot have non-empty before_text.")

    if not text_actually_differs:
        reasons.append("Step 5 failed: before_text and after_text are identical.")

    return exact_a, exact_b, offsets_valid, provenance_valid, det_consistent, reasons


class BatchAuditItem(BaseModel):
    candidate_id: str
    quotes_accurately_represent_context: bool
    explanation_matches_evidence: bool
    unsupported_claims_detected: bool
    audit_note: str


class BatchAuditSchema(BaseModel):
    verdicts: list[BatchAuditItem]


async def audit_batch_with_groq(
    items: list[tuple[DeterministicChangeCandidate, GroqChangeClassificationSchema]],
    groq_service: GroqService,
    settings: Settings | None = None,
) -> tuple[dict[str, GroqSecondaryAuditSchema], GroqCallTelemetry]:
    """Step 6: Single batched secondary LLM audit across passing candidates to stay well under RPM limits."""
    cfg = settings or get_settings()
    system_prompt = (
        "You are a strict newsroom evidence auditor.\n"
        "For each candidate_id below, verify whether the proposed explanation is 100% faithful to the exact "
        "BEFORE and AFTER quotes without introducing unsupported claims, intent accusations, or facts absent from the text."
    )
    blocks = []
    for cand, cls in items:
        blocks.append(
            f"---\n"
            f"candidate_id: {cand.candidate_id}\n"
            f"change_type: {cls.change_type}\n"
            f"BEFORE QUOTE: {cand.before_text[:300] or '[NONE]'}\n"
            f"AFTER QUOTE: {cand.after_text[:300] or '[NONE]'}\n"
            f"EXPLANATION EN: {cls.neutral_explanation_en}\n"
            f"EXPLANATION AR: {cls.neutral_explanation_ar}"
        )
    user_prompt = "\n".join(blocks)
    batch_res, tel = await groq_service.complete_structured(
        stage="evidence_audit_batch",
        model_id=cfg.groq_secondary_model,
        schema_cls=BatchAuditSchema,
        schema_name="athar_secondary_audit_batch",
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        temperature=0.0,
        max_completion_tokens=1200,
        allow_fallback=False,
    )
    verdict_map = {
        v.candidate_id: GroqSecondaryAuditSchema(
            quotes_accurately_represent_context=v.quotes_accurately_represent_context,
            explanation_matches_evidence=v.explanation_matches_evidence,
            unsupported_claims_detected=v.unsupported_claims_detected,
            audit_note=v.audit_note,
        )
        for v in batch_res.verdicts
    }
    return verdict_map, tel


async def audit_change_with_groq(
    cand: DeterministicChangeCandidate,
    classification: GroqChangeClassificationSchema,
    groq_service: GroqService,
    settings: Settings | None = None,
) -> tuple[GroqSecondaryAuditSchema, GroqCallTelemetry]:
    """Step 6: Secondary LLM audit checking quote grounding and explanation neutrality."""
    cfg = settings or get_settings()
    system_prompt = (
        "You are a strict newsroom evidence auditor.\n"
        "Verify whether the proposed explanation is 100% faithful to the exact BEFORE and AFTER quotes "
        "without introducing unsupported claims, intent accusations, or facts absent from the text."
    )
    user_prompt = (
        f"Change type: {classification.change_type}\n"
        f"BEFORE QUOTE:\n{cand.before_text or '[NONE]'}\n\n"
        f"AFTER QUOTE:\n{cand.after_text or '[NONE]'}\n\n"
        f"EXPLANATION EN: {classification.neutral_explanation_en}\n"
        f"EXPLANATION AR: {classification.neutral_explanation_ar}\n"
    )
    return await groq_service.complete_structured(
        stage="evidence_audit",
        model_id=cfg.groq_secondary_model,
        schema_cls=GroqSecondaryAuditSchema,
        schema_name="athar_secondary_audit",
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        temperature=0.0,
        max_completion_tokens=450,
        allow_fallback=False,
    )


def compute_evidence_quality_score(
    *,
    exact_a: bool,
    exact_b: bool,
    offsets_valid: bool,
    provenance_valid: bool,
    det_consistent: bool,
    llm_audit_passed: bool,
) -> EvidenceQualityBreakdown:
    """Compute transparent deterministic evidence quality score from verification signals."""
    score = 0.0
    if exact_a:
        score += 0.25
    if exact_b:
        score += 0.25
    if offsets_valid:
        score += 0.15
    if provenance_valid:
        score += 0.15
    if det_consistent:
        score += 0.10
    if llm_audit_passed:
        score += 0.10

    return EvidenceQualityBreakdown(
        exact_match_a=exact_a,
        exact_match_b=exact_b,
        offsets_valid=offsets_valid,
        provenance_valid=provenance_valid,
        deterministic_consistent=det_consistent,
        llm_audit_passed=llm_audit_passed,
        computed_score=round(min(1.0, score), 2),
    )


async def verify_and_build_changes(
    candidates: list[DeterministicChangeCandidate],
    classifications: dict[str, GroqChangeClassificationSchema],
    snapshots_by_id: dict[str, ExtractedSnapshot],
    *,
    groq_service: GroqService | None = None,
    run_llm_audit: bool = True,
    settings: Settings | None = None,
) -> tuple[
    list[VerifiedChange],
    list[VerifiedChange],
    list[VerificationFailureLog],
    list[GroqCallTelemetry],
]:
    """Run all 6 verification checks on every candidate change.

    Returns (verified_changes, possible_changes, dropped_failures, audit_telemetries).
    """
    verified: list[VerifiedChange] = []
    possible: list[VerifiedChange] = []
    failures: list[VerificationFailureLog] = []
    audits: list[GroqCallTelemetry] = []

    # First pass: run Steps 1-5 deterministically on every candidate
    preliminary: list[tuple[int, DeterministicChangeCandidate, ExtractedSnapshot, ExtractedSnapshot, GroqChangeClassificationSchema, bool, bool, bool, bool, bool, list[str]]] = []

    for idx, cand in enumerate(candidates, start=1):
        snap_a = snapshots_by_id.get(cand.snapshot_a_id)
        snap_b = snapshots_by_id.get(cand.snapshot_b_id)
        classification = classifications.get(cand.candidate_id)

        if snap_a is None or snap_b is None or classification is None:
            failures.append(
                VerificationFailureLog(
                    candidate_id=cand.candidate_id,
                    reason="Missing snapshot or classification metadata.",
                    snapshot_a_id=cand.snapshot_a_id,
                    snapshot_b_id=cand.snapshot_b_id,
                )
            )
            continue

        exact_a, exact_b, offsets_ok, prov_ok, det_ok, reasons = verify_candidate_deterministically(
            cand, snap_a, snap_b, classification
        )

        # Hard drop if exact quote, offsets, or provenance fail
        if not (exact_a and exact_b and offsets_ok and prov_ok):
            failures.append(
                VerificationFailureLog(
                    candidate_id=cand.candidate_id,
                    reason="; ".join(reasons) or "NO EVIDENCE FOUND",
                    snapshot_a_id=snap_a.snapshot_id,
                    snapshot_b_id=snap_b.snapshot_id,
                )
            )
            continue

        if not det_ok:
            failures.append(
                VerificationFailureLog(
                    candidate_id=cand.candidate_id,
                    reason="; ".join(reasons) or "UNVERIFIED: deterministic consistency failed",
                    snapshot_a_id=snap_a.snapshot_id,
                    snapshot_b_id=snap_b.snapshot_id,
                )
            )
            continue

        preliminary.append(
            (idx, cand, snap_a, snap_b, classification, exact_a, exact_b, offsets_ok, prov_ok, det_ok, reasons)
        )

    # Step 6: Single batched Secondary LLM audit across all passing candidates
    audit_verdicts: dict[str, GroqSecondaryAuditSchema] = {}
    if run_llm_audit and groq_service is not None and preliminary:
        try:
            batch_input = [(item[1], item[4]) for item in preliminary]
            audit_verdicts, batch_tel = await audit_batch_with_groq(
                batch_input, groq_service, settings=settings
            )
            audits.append(batch_tel)
        except Exception as exc:
            # Record audit unavailability transparently without dropping deterministic matches
            audits.append(
                GroqCallTelemetry(
                    stage="evidence_audit_batch",
                    model=(settings or get_settings()).groq_secondary_model,
                    structured_mode="json_schema_strict",
                    latency_ms=0.0,
                    prompt_tokens=0,
                    completion_tokens=0,
                    total_tokens=0,
                    retries=0,
                    success=False,
                    error_message=type(exc).__name__,
                )
            )

    for idx, cand, snap_a, snap_b, classification, exact_a, exact_b, offsets_ok, prov_ok, det_ok, reasons in preliminary:
        audit_passed = True
        if run_llm_audit and groq_service is not None:
            verdict = audit_verdicts.get(cand.candidate_id)
            if verdict is None:
                audit_passed = False
                reasons.append("Secondary audit verdict missing.")
            else:
                audit_passed = (
                    verdict.quotes_accurately_represent_context
                    and verdict.explanation_matches_evidence
                    and not verdict.unsupported_claims_detected
                )
                if not audit_passed:
                    reasons.append(f"Secondary audit flagged: {verdict.audit_note}")

        quality = compute_evidence_quality_score(
            exact_a=exact_a,
            exact_b=exact_b,
            offsets_valid=offsets_ok,
            provenance_valid=prov_ok,
            det_consistent=det_ok,
            llm_audit_passed=audit_passed,
        )

        if audit_passed and classification.change_type != "uncertain":
            status: VerificationStatus = "VERIFIED CHANGE"
        else:
            status = "POSSIBLE CHANGE"

        signals: list[str] = [f"kind:{cand.deterministic_kind}"]
        if cand.numeric_details:
            signals.append(cand.numeric_details)
        if cand.attribution_details:
            signals.append(cand.attribution_details)
        if cand.entity_details:
            signals.append(cand.entity_details)

        record = VerifiedChange(
            change_id=f"chg_{idx:03d}_{cand.candidate_id[-7:]}",
            before_text=cand.before_text,
            after_text=cand.after_text,
            source_snapshot_a=snap_a.snapshot_id,
            source_snapshot_b=snap_b.snapshot_id,
            before_field=cand.before_field,
            after_field=cand.after_field,
            before_offset_start=cand.before_start,
            before_offset_end=cand.before_end,
            after_offset_start=cand.after_start,
            after_offset_end=cand.after_end,
            archive_url_a=snap_a.archive_url,
            archive_url_b=snap_b.archive_url,
            capture_timestamp_a=snap_a.capture_timestamp,
            capture_timestamp_b=snap_b.capture_timestamp,
            change_type=classification.change_type,
            explanation_en=classification.neutral_explanation_en,
            explanation_ar=classification.neutral_explanation_ar,
            significance=classification.significance,
            verification_status=status,
            evidence_quality=quality,
            word_diff_tokens=cand.word_diff_tokens,
            deterministic_signals=signals,
            location_kind=cand.location_kind,
            revision_label=cand.revision_label,
            revision_evidence=cand.revision_evidence,
            unit=cand.unit,
        )

        if status == "VERIFIED CHANGE":
            verified.append(record)
        else:
            possible.append(record)

    return verified, possible, failures, audits
