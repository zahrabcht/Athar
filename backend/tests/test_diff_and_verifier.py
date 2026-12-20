"""Tests for version graph matching and deterministic diff + 6-step evidence verification."""

import asyncio

from app.schemas import CaptureRecord, DeterministicChangeCandidate, GroqChangeClassificationSchema
from app.services.diff_engine import detect_deterministic_changes, deterministic_classify_fallback
from app.services.evidence_verifier import verify_and_build_changes
from app.services.extractor import extract_article_snapshot
from app.services.matching import build_version_graph


def _make_snap(ts: str, title: str, body: str) -> object:
    cap = CaptureRecord(
        capture_id=f"cap_{ts}",
        original_url="https://news.example.sa/story",
        archive_url=f"https://web.archive.org/web/{ts}/https://news.example.sa/story",
        capture_timestamp=ts,
        capture_iso="2024-04-18T09:30:00+00:00",
    )
    html = f"<html><head><title>{title}</title></head><body><article><p>{body}</p></article></body></html>"
    return extract_article_snapshot(html, cap)


def test_version_graph_rejects_unrelated_page() -> None:
    s1 = _make_snap(
        "20240418093000",
        "Non-oil exports climb 15% in Q1",
        "Preliminary estimates show total non-oil exports including re-exports rose 15% in Q1 2024 according to GASTAT.",
    )
    s2 = _make_snap(
        "20240502110000",
        "404 Page Not Found — Cinema Listings",
        "Oops! Browse weekend football highlights, movie showtimes, and restaurant menus across Riyadh.",
    )
    graph = build_version_graph([s1, s2])
    assert len(graph.nodes) == 1
    assert s2.snapshot_id in graph.rejected_unrelated_ids


def test_deterministic_diff_and_evidence_verification_passes_and_drops_fabricated() -> None:
    s1 = _make_snap(
        "20240418093000",
        "Exports report Q1",
        "Total non-oil exports rose 15% in Q1 2024. Official tables were released Thursday.",
    )
    s2 = _make_snap(
        "20240502110000",
        "Exports report Q1",
        "Total non-oil exports rose 11.4% in Q1 2024. Official tables were released Thursday.",
    )

    cands = detect_deterministic_changes(s1, s2)
    assert len(cands) == 1
    cand = cands[0]
    assert cand.deterministic_kind == "numeric"

    cls_map = {cand.candidate_id: deterministic_classify_fallback(cand)}

    # Inject a fabricated quote candidate to verify Step 1/2/3 drops it
    fabricated = DeterministicChangeCandidate(
        candidate_id="cand_fake_001",
        snapshot_a_id=s1.snapshot_id,
        snapshot_b_id=s2.snapshot_id,
        deterministic_kind="quote",
        before_text="This fabricated quote never existed in snapshot A.",
        after_text="This fabricated quote never existed in snapshot B.",
        before_start=0,
        before_end=50,
        after_start=0,
        after_end=50,
    )
    cls_map[fabricated.candidate_id] = GroqChangeClassificationSchema(
        change_type="quote_altered",
        significance="high",
        neutral_explanation_en="Fake explanation.",
        neutral_explanation_ar="شرح مزيف.",
        editorial_caution="none",
    )

    verified, possible, failures, _ = asyncio.run(
        verify_and_build_changes(
            [cand, fabricated],
            cls_map,
            {s1.snapshot_id: s1, s2.snapshot_id: s2},
            run_llm_audit=False,
        )
    )

    assert len(verified) == 1
    assert verified[0].verification_status == "VERIFIED CHANGE"
    assert verified[0].evidence_quality.computed_score == 1.0
    assert s1.body_text[verified[0].before_offset_start : verified[0].before_offset_end] == verified[0].before_text
    assert s2.body_text[verified[0].after_offset_start : verified[0].after_offset_end] == verified[0].after_text

    assert len(failures) == 1
    assert failures[0].candidate_id == "cand_fake_001"


def test_groq_inference_error_preserves_failed_telemetry() -> None:
    from app.schemas import GroqCallTelemetry
    from app.services.groq_client import GroqInferenceError

    tel = GroqCallTelemetry(
        stage="diff_classification_batch",
        model="openai/gpt-oss-20b",
        structured_mode="json_schema_strict",
        latency_ms=123.4,
        prompt_tokens=0,
        completion_tokens=0,
        total_tokens=0,
        retries=2,
        success=False,
        error_message="HTTP 429: rate limit",
    )
    err = GroqInferenceError("failed batch", telemetry=tel)
    assert err.telemetry is tel
    assert err.telemetry.success is False
    assert "429" in err.telemetry.error_message
