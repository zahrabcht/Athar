"""Comprehensive tests for 'official statistics page' source type, table/headline numeric diffing,
cases/official_sources.json strict allowlist (zero hardcoded examples), and strict
'revision' vs 'correction' vs 'changed' classification.
"""

from __future__ import annotations

import asyncio
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import Settings, get_settings  # noqa: E402
from app.main import app  # noqa: E402
from app.schemas import CaptureRecord, WatchCreateRequest  # noqa: E402
from app.services.extractor import extract_article_snapshot  # noqa: E402
from app.services.official_sources import (  # noqa: E402
    OfficialSourceNotListedError,
    load_official_sources,
    require_official_source_listed,
)
from app.services.official_stats import (  # noqa: E402
    classify_revision_label,
    diff_official_stat_figures,
)
from app.services.watch_service import WatchService  # noqa: E402
from app.storage import InvestigationStorage  # noqa: E402


def _make_settings(tmp_path: Path, official_path: Path) -> Settings:
    base = get_settings()
    return Settings(
        groq_api_key="",
        groq_primary_model=base.groq_primary_model,
        groq_secondary_model=base.groq_secondary_model,
        groq_classifier_model=base.groq_classifier_model,
        groq_fallback_model=base.groq_fallback_model,
        groq_max_retries=2,
        tavily_api_key="",
        brave_search_api_key="",
        athar_env="test",
        db_path=tmp_path / "official_test.db",
        cors_origins=base.cors_origins,
        rate_limit_per_min=120,
        enable_semantic_embeddings=False,
        watch_default_interval_minutes=30,
        watch_max_per_user=25,
        watch_domain_min_interval_seconds=0,
        watch_domain_max_per_hour=500,
        watch_scheduler_enabled=False,
        watch_scheduler_poll_seconds=30,
        allow_local_watch_targets=True,
        public_base_url="http://127.0.0.1:3000",
        official_sources_path=official_path,
    )


def test_repo_official_sources_has_no_hardcoded_examples() -> None:
    repo_cases = BACKEND_DIR.parent / "cases" / "official_sources.json"
    assert repo_cases.exists(), "cases/official_sources.json must exist in repository"
    catalog = load_official_sources(path=repo_cases)
    assert catalog.count == 0
    assert catalog.sources == []


def test_official_sources_allowlist_enforcement(tmp_path: Path) -> None:
    reg_file = tmp_path / "official_sources.json"
    reg_file.write_text(
        json.dumps(
            {
                "sources": [
                    {
                        "id": "listed_cpi",
                        "url": "http://127.0.0.1:19999/stats/cpi",
                        "label": "CPI Release",
                        "authority": "Test Authority",
                        "default_unit": "%",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    settings = _make_settings(tmp_path, reg_file)
    catalog = load_official_sources(settings=settings)
    assert catalog.count == 1
    assert catalog.sources[0].id == "listed_cpi"

    # Trailing slash variant matches cleanly
    matched = require_official_source_listed("http://127.0.0.1:19999/stats/cpi/", settings=settings)
    assert matched.url == "http://127.0.0.1:19999/stats/cpi"

    # Unlisted URL is strictly rejected
    with pytest.raises(OfficialSourceNotListedError):
        require_official_source_listed("https://example.com/unlisted-release", settings=settings)


def test_table_and_headline_numeric_diff_with_units_dates_and_strict_labels() -> None:
    html_v1 = """
    <html lang="en">
      <head>
        <title>Monthly Statistical Release — Test Authority</title>
        <meta property="article:published_time" content="2025-05-01T08:00:00Z" />
      </head>
      <body>
        <main>
          <div class="kpi-card">
            <span class="kpi-label">Annual CPI Rate</span>
            <strong class="kpi-value">1.8%</strong>
          </div>
          <table>
            <caption>Merchandise Trade Indicators (SAR billion)</caption>
            <thead>
              <tr><th>Indicator</th><th>Q1 2025 (SAR billion)</th><th>Q4 2024 (SAR billion)</th></tr>
            </thead>
            <tbody>
              <tr><th>Non-oil exports</th><td>52.4</td><td>50.0</td></tr>
              <tr><th>Formatted unchanged check</th><td>1,250</td><td>1,200</td></tr>
            </tbody>
          </table>
        </main>
      </body>
    </html>
    """

    # V2: Headline CPI changed WITHOUT saying revision/correction (only 'Updated:'),
    # while Table row 'Non-oil exports' has footnote (r) -> 'r = Revised from preliminary figure',
    # and 'Formatted unchanged check' merely re-formats 1,250 -> 1250 (must NOT fire false numeric change).
    html_v2 = """
    <html lang="en">
      <head>
        <title>Monthly Statistical Release — Test Authority</title>
        <meta property="article:published_time" content="2025-05-01T08:00:00Z" />
        <meta property="article:modified_time" content="2025-05-12T10:30:00Z" />
      </head>
      <body>
        <main>
          <p class="update-timestamp">Updated: May 12, 2025</p>
          <div class="kpi-card">
            <span class="kpi-label">Annual CPI Rate</span>
            <strong class="kpi-value">2.1%</strong>
          </div>
          <table>
            <caption>Merchandise Trade Indicators (SAR billion)</caption>
            <thead>
              <tr><th>Indicator</th><th>Q1 2025 (SAR billion)</th><th>Q4 2024 (SAR billion)</th></tr>
            </thead>
            <tbody>
              <tr><th>Non-oil exports</th><td>54.1 (r)</td><td>50.0</td></tr>
              <tr><th>Formatted unchanged check</th><td>1250</td><td>1,200</td></tr>
            </tbody>
            <tfoot>
              <tr><td colspan="3">Note: (r) = Revised from preliminary estimate.</td></tr>
            </tfoot>
          </table>
          <nav><footer><a href="/revisions-policy">Revisions Policy</a> <a href="/corrections-policy">Corrections Policy</a></footer></nav>
        </main>
      </body>
    </html>
    """

    cap1 = CaptureRecord(
        capture_id="c1",
        original_url="https://stats.example.test/release",
        archive_url="https://web.archive.org/web/20250501080000/https://stats.example.test/release",
        capture_timestamp="20250501080000",
        capture_iso="2025-05-01T08:00:00+00:00",
    )
    cap2 = CaptureRecord(
        capture_id="c2",
        original_url="https://stats.example.test/release",
        archive_url="https://web.archive.org/web/20250512103000/https://stats.example.test/release",
        capture_timestamp="20250512103000",
        capture_iso="2025-05-12T10:30:00+00:00",
    )

    snap1 = extract_article_snapshot(html_v1, cap1, source_type="official_statistics_page")
    snap2 = extract_article_snapshot(html_v2, cap2, source_type="official_statistics_page")

    highlights, cands = diff_official_stat_figures(snap1, snap2)
    assert len(highlights) == 2
    assert len(cands) == 2

    # Verify KPI headline change stays strictly 'changed' (generic 'Updated:' and footer nav 'Revisions/Corrections Policy' must NOT mark it)
    cpi_hl = next(h for h in highlights if h.location_kind == "headline_figure")
    assert cpi_hl.before_value == "1.8%"
    assert cpi_hl.after_value == "2.1%"
    assert cpi_hl.unit == "%"
    assert cpi_hl.revision_label == "changed"
    assert cpi_hl.revision_evidence == ""

    # Verify Table cell change picks up header unit + period + local tfoot '(r) = Revised'
    tbl_hl = next(h for h in highlights if h.location_kind == "table")
    assert tbl_hl.metric_label == "Non-oil exports"
    assert tbl_hl.before_value == "52.4"
    assert tbl_hl.after_value == "54.1 (r)"
    assert tbl_hl.unit == "SAR billion"
    assert tbl_hl.reference_period == "Q1 2025"
    assert tbl_hl.revision_label == "revision"
    assert "Revised" in tbl_hl.revision_evidence

    # Exact substring offsets hold 100%
    for cand in cands:
        assert snap1.body_text[cand.before_start : cand.before_end] == cand.before_text
        assert snap2.body_text[cand.after_start : cand.after_end] == cand.after_text


def test_arabic_correction_vs_silent_change_and_api_guardrail(tmp_path: Path) -> None:
    html_ar_1 = """
    <html lang="ar" dir="rtl">
      <head><title>نشرة سوق العمل</title></head>
      <body>
        <table>
          <caption>مؤشرات التوظيف (ألف نسمة)</caption>
          <thead><tr><th>المؤشر</th><th>الربع الأول 2025</th></tr></thead>
          <tbody><tr><th>إجمالي المشتغلين</th><td>١٤٢٠</td></tr></tbody>
        </table>
      </body>
    </html>
    """
    html_ar_corrected = """
    <html lang="ar" dir="rtl">
      <head><title>نشرة سوق العمل</title></head>
      <body>
        <div class="notice-banner">تصحيح: تم تصحيح رقم إجمالي المشتغلين الوارد في الجدول بعد اكتشاف خطأ جمع.</div>
        <table>
          <caption>مؤشرات التوظيف (ألف نسمة)</caption>
          <thead><tr><th>المؤشر</th><th>الربع الأول 2025</th></tr></thead>
          <tbody><tr><th>إجمالي المشتغلين</th><td>١٤٨٥</td></tr></tbody>
        </table>
      </body>
    </html>
    """

    cap1 = CaptureRecord(
        capture_id="a1",
        original_url="https://stats.example.test/ar",
        archive_url="https://web.archive.org/web/20250501000000/https://stats.example.test/ar",
        capture_timestamp="20250501000000",
        capture_iso="2025-05-01T00:00:00+00:00",
    )
    cap2 = CaptureRecord(
        capture_id="a2",
        original_url="https://stats.example.test/ar",
        archive_url="https://web.archive.org/web/20250510000000/https://stats.example.test/ar",
        capture_timestamp="20250510000000",
        capture_iso="2025-05-10T00:00:00+00:00",
    )
    s1 = extract_article_snapshot(html_ar_1, cap1, source_type="official_statistics_page")
    s2 = extract_article_snapshot(html_ar_corrected, cap2, source_type="official_statistics_page")

    hls, _ = diff_official_stat_figures(s1, s2)
    assert len(hls) == 1
    assert hls[0].before_numeric == 1420.0
    assert hls[0].after_numeric == 1485.0
    assert hls[0].unit == "ألف نسمة"
    assert hls[0].revision_label == "correction"
    assert "تصحيح" in hls[0].revision_evidence

    # API GET /api/official-sources and POST /api/investigate guardrail when URL not listed
    client = TestClient(app)
    res_src = client.get("/api/official-sources")
    assert res_src.status_code == 200
    assert res_src.json()["count"] == 0

    res_blocked = client.post(
        "/api/investigate",
        json={
            "input_text": "https://example.org/not-in-registry",
            "source_type": "official_statistics_page",
            "ui_language": "en",
        },
    )
    # Without GROQ_API_KEY in test env it either hits 503 GroqNotConfigured OR 400 OfficialSourceNotListedError
    assert res_blocked.status_code in {400, 503}


def test_end_to_end_official_stats_watch_pipeline_over_local_http(tmp_path: Path) -> None:
    state = {"v": 1}

    class _Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args) -> None:  # noqa: A002
            return

        def do_GET(self) -> None:  # noqa: N802
            if self.path.startswith("/robots.txt"):
                body = b"User-agent: *\nAllow: /\n"
                self.send_response(200)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return

            if state["v"] == 1:
                html = """
                <html>
                  <head>
                    <title>Industrial Output Bulletin</title>
                    <meta property="article:published_time" content="2025-06-01T07:00:00Z" />
                  </head>
                  <body>
                    <div class="stat-card"><span class="label">Manufacturing Index Growth</span><strong>3.1%</strong></div>
                    <table>
                      <caption>Mining Output Table</caption>
                      <thead><tr><th>Sector</th><th>Q2 2025 (Index points)</th></tr></thead>
                      <tbody><tr><th>Petrochemicals</th><td>112.0</td></tr></tbody>
                    </table>
                  </body>
                </html>
                """
            else:
                html = """
                <html>
                  <head>
                    <title>Industrial Output Bulletin</title>
                    <meta property="article:published_time" content="2025-06-01T07:00:00Z" />
                    <meta property="article:modified_time" content="2025-06-10T09:00:00Z" />
                  </head>
                  <body>
                    <div class="stat-card"><span class="label">Manufacturing Index Growth</span><strong>3.8%</strong></div>
                    <table>
                      <caption>Mining Output Table</caption>
                      <thead><tr><th>Sector</th><th>Q2 2025 (Index points)</th></tr></thead>
                      <tbody><tr><th>Petrochemicals</th><td>118.5</td></tr></tbody>
                      <tfoot><tr><td colspan="2">Correction: Petrochemicals index corrected for base-year alignment.</td></tr></tfoot>
                    </table>
                  </body>
                </html>
                """
            payload = html.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    base_url = f"http://127.0.0.1:{port}"
    target_url = f"{base_url}/official/output"

    reg_file = tmp_path / "official_sources.json"
    reg_file.write_text(
        json.dumps(
            {
                "sources": [
                    {
                        "id": "ind_out",
                        "url": target_url,
                        "label": "Industrial Output",
                        "authority": "Test Statistics Authority",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    settings = _make_settings(tmp_path, reg_file)
    storage = InvestigationStorage(settings=settings)
    svc = WatchService(settings=settings, storage=storage)

    async def _run() -> None:
        await storage.initialize()
        # Unlisted URL must fail even with allow_local_watch_targets=True
        with pytest.raises(OfficialSourceNotListedError):
            await svc.create_watch(
                WatchCreateRequest(
                    url=f"{base_url}/official/unlisted",
                    source_type="official_statistics_page",
                ),
                run_initial_fetch=False,
            )

        watch = await svc.create_watch(
            WatchCreateRequest(
                url=target_url,
                source_type="official_statistics_page",
                ui_language="en",
            ),
            run_initial_fetch=True,
        )
        assert watch.source_type == "official_statistics_page"
        assert watch.version_count == 1

        # Mutate page and trigger check_watch
        state["v"] = 2
        report = await svc.check_watch(watch.watch_id, force=True, use_live_groq=False)
        assert report.outcome == "changed"
        inv = await storage.get_investigation(watch.investigation_id or "")
        assert inv is not None
        assert inv.source_type == "official_statistics_page"
        assert len(inv.numeric_highlights) >= 2

        hl_table = next(h for h in inv.numeric_highlights if h.location_kind == "table")
        assert hl_table.before_value == "112.0"
        assert hl_table.after_value == "118.5"
        assert hl_table.unit == "index points"
        assert hl_table.revision_label == "correction"

        # Verify local footnote scope did not mislabel the separate silent KPI figure as 'revision'
        hl_kpi = next(h for h in inv.numeric_highlights if h.location_kind == "headline_figure")
        assert hl_kpi.before_value == "3.1%"
        assert hl_kpi.after_value == "3.8%"
        assert hl_kpi.unit == "%"
        assert hl_kpi.revision_label == "changed"

    try:
        asyncio.run(_run())
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
