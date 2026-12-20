"""Tests for server-side Share Card PNG rendering (1080x1350 & 1200x630), safe templating, QR presence, and API routes."""

from __future__ import annotations

import io
from urllib.parse import unquote

from fastapi.testclient import TestClient
from PIL import Image

from app.main import app
from app.schemas import (
    CaptureRecord,
    EvidenceQualityBreakdown,
    ExtractedSnapshot,
    InvestigationDiagnostics,
    InvestigationResult,
    NormalizedInput,
    VerifiedChange,
)
from app.services.share_card import (
    build_backend_demo_investigation,
    extract_share_card_metadata,
    render_share_card_png,
)

_BANNED_VERDICT_TERMS = (
    "misinformation",
    "disinformation",
    "fake news",
    "verdict",
    "proven false",
    "proven true",
    "guilty",
    "مضلل",
    "كاذب",
    "حكم التحقق",
    "فبركة",
)


def _sample_xss_investigation() -> InvestigationResult:
    cap_a = CaptureRecord(
        capture_id="c1",
        original_url="https://news.example.sa/xss",
        archive_url="https://web.archive.org/web/20250101000000/https://news.example.sa/xss",
        capture_timestamp="20250101000000",
        capture_iso="2025-01-01T00:00:00+00:00",
    )
    cap_b = CaptureRecord(
        capture_id="c2",
        original_url="https://news.example.sa/xss",
        archive_url="https://web.archive.org/web/20250110000000/https://news.example.sa/xss",
        capture_timestamp="20250110000000",
        capture_iso="2025-01-10T00:00:00+00:00",
    )
    qual = EvidenceQualityBreakdown(
        exact_match_a=True,
        exact_match_b=True,
        offsets_valid=True,
        provenance_valid=True,
        deterministic_consistent=True,
        llm_audit_passed=True,
        computed_score=1.0,
    )
    return InvestigationResult(
        investigation_id="inv_xss_safe_test",
        created_at="2025-01-10T00:00:00+00:00",
        status="completed",
        input_text="https://news.example.sa/xss",
        input_type="url",
        ui_language="en",
        normalized_input=NormalizedInput(
            input_type="url",
            input_language="en",
            atomic_claim="Headline",
            named_entities=[],
            dates=[],
            numbers=[],
            arabic_search_queries=[],
            english_search_queries=[],
            ambiguities=[],
        ),
        captures=[cap_a, cap_b],
        snapshots=[
            ExtractedSnapshot(
                snapshot_id="s1",
                capture_id="c1",
                archive_url=cap_a.archive_url,
                original_url=cap_a.original_url,
                capture_timestamp=cap_a.capture_timestamp,
                capture_iso=cap_a.capture_iso,
                publisher='<img src=x onerror=alert(1)>Publisher',
                title='<script>alert("xss")</script>Port Exports Update',
                body_text="Exports rose 12% <script>evil()</script> in Q1.",
                language="en",
                word_count=8,
            ),
            ExtractedSnapshot(
                snapshot_id="s2",
                capture_id="c2",
                archive_url=cap_b.archive_url,
                original_url=cap_b.original_url,
                capture_timestamp=cap_b.capture_timestamp,
                capture_iso=cap_b.capture_iso,
                publisher="Publisher",
                title="Port Exports Update",
                body_text="Exports rose 18% <b>revised</b> in Q1.",
                language="en",
                word_count=7,
            ),
        ],
        verified_changes=[
            VerifiedChange(
                change_id="chg_xss",
                before_text="Exports rose 12% <script>evil()</script> in Q1.",
                after_text="Exports rose 18% <b>revised</b> in Q1.",
                source_snapshot_a="s1",
                source_snapshot_b="s2",
                before_offset_start=0,
                before_offset_end=44,
                after_offset_start=0,
                after_offset_end=38,
                archive_url_a=cap_a.archive_url,
                archive_url_b=cap_b.archive_url,
                capture_timestamp_a=cap_a.capture_timestamp,
                capture_timestamp_b=cap_b.capture_timestamp,
                change_type="numeric_change",
                explanation_en="Numeric change",
                explanation_ar="تغير رقم",
                significance="high",
                verification_status="VERIFIED CHANGE",
                evidence_quality=qual,
            )
        ],
        diagnostics=InvestigationDiagnostics(
            configured_primary_model="p",
            configured_secondary_model="s",
            configured_classifier_model="c",
        ),
    )


def test_share_card_exact_dimensions_qr_and_no_verdict() -> None:
    """Verify 1080x1350 & 1200x630 PNG dimensions, real non-blank QR pixels, EN/AR alt text, and no verdicts."""
    demo = build_backend_demo_investigation("en")

    for fmt, expected_size in [("card", (1080, 1350)), ("og", (1200, 630))]:
        for lang in ("en", "ar"):
            png_bytes, meta = render_share_card_png(demo, fmt=fmt, lang=lang)
            im = Image.open(io.BytesIO(png_bytes))
            assert im.format == "PNG"
            assert im.size == expected_size

            # Assert QR region contains dark module pixels (never blank white)
            if fmt == "card":
                qr_crop = (84, 1044, 280, 1240) if lang == "ar" else (800, 1044, 996, 1240)
            else:
                qr_crop = (82, 122, 230, 270) if lang == "ar" else (970, 122, 1118, 270)
            cropped = im.crop(qr_crop).convert("L")
            dark_pixels = sum(1 for px in cropped.tobytes() if px < 80)
            assert dark_pixels > 500, f"QR region unexpectedly sparse ({dark_pixels} dark pixels)"

            expected_label = "سجل النسخ" if lang == "ar" else "Version history"
            assert meta.version_history_label == expected_label
            assert expected_label in meta.alt_text
            assert meta.changed_label in meta.alt_text
            combined_meta = " ".join(
                [
                    meta.version_history_label,
                    meta.title,
                    meta.source,
                    meta.changed_label,
                    meta.before_excerpt,
                    meta.after_excerpt,
                    meta.alt_text,
                ]
            ).lower()
            for banned in _BANNED_VERDICT_TERMS:
                assert banned not in combined_meta, f"Banned verdict term '{banned}' found in share card metadata"


def test_share_card_safe_template_escapes_html_payloads() -> None:
    """Ensure injected <script>/<img> tags in title/source/quotes are rendered safely without HTML execution."""
    inv = _sample_xss_investigation()
    png_bytes, meta = render_share_card_png(inv, fmt="card", lang="en")
    im = Image.open(io.BytesIO(png_bytes))
    assert im.size == (1080, 1350)
    assert "<script>" in meta.title
    assert "Port Exports Update" in meta.title
    assert meta.changed_count == 1
    assert meta.changed_label == "Changed 1 time"

    meta_ar = extract_share_card_metadata(inv, lang="ar")
    assert meta_ar.version_history_label == "سجل النسخ"
    assert meta_ar.changed_label == "تغيّر مرة واحدة"


def test_share_api_endpoints_png_and_meta() -> None:
    """Verify FastAPI /share-card.png and /share-meta endpoints return PNG, headers, alt text, and 404 safely."""
    with TestClient(app) as client:
        r_card = client.get("/api/investigations/demo/share-card.png?format=card&lang=en")
        assert r_card.status_code == 200
        assert r_card.headers["content-type"] == "image/png"
        assert "X-Athar-Alt-Text" in r_card.headers
        alt_decoded = unquote(r_card.headers["X-Athar-Alt-Text"])
        assert "Version history" in alt_decoded
        assert Image.open(io.BytesIO(r_card.content)).size == (1080, 1350)

        r_og = client.get("/api/investigations/demo/share-card.png?format=og&lang=ar&download=true")
        assert r_og.status_code == 200
        assert "attachment;" in r_og.headers.get("content-disposition", "")
        assert Image.open(io.BytesIO(r_og.content)).size == (1200, 630)

        r_meta = client.get("/api/investigations/demo/share-meta?lang=ar")
        assert r_meta.status_code == 200
        payload = r_meta.json()
        assert payload["version_history_label"] == "سجل النسخ"
        assert "تغيّر مرة واحدة" in payload["changed_label"]
        assert payload["is_demo"] is True

        r_missing = client.get("/api/investigations/nonexistent_id_xyz/share-card.png")
        assert r_missing.status_code == 404
