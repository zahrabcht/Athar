"""Tests for Golden Set evaluation framework and FastAPI routes."""

import asyncio

from fastapi.testclient import TestClient

from app.main import app
from app.services.evaluation import load_golden_cases, run_golden_set_evaluation


def test_golden_set_has_at_least_30_cases_and_100pct_quote_accuracy() -> None:
    cases = load_golden_cases()
    assert 30 <= len(cases) <= 50

    report = asyncio.run(run_golden_set_evaluation(use_live_groq=False, limit=len(cases)))
    assert report.total_cases == len(cases)
    assert report.quote_accuracy == 1.0
    assert report.version_matching_precision == 1.0
    assert report.false_positive_rate <= 0.10
    assert report.change_detection_recall >= 0.85
    assert report.arabic_matching_performance >= 0.85
    assert report.memo_faithfulness == 1.0
    assert "ATHAR AI Golden Set Evaluation Report" in report.markdown_report


def test_api_health_diagnostics_and_eval_endpoints() -> None:
    with TestClient(app) as client:
        r_health = client.get("/api/health")
        assert r_health.status_code == 200
        assert r_health.json()["status"] == "ok"

        r_diag = client.get("/api/diagnostics")
        assert r_diag.status_code == 200
        assert "configured_models" in r_diag.json()

        r_eval = client.get("/eval?limit=12")
        assert r_eval.status_code == 200
        data = r_eval.json()
        assert data["total_cases"] == 12
        assert data["quote_accuracy"] == 1.0

        r_list = client.get("/api/investigations")
        assert r_list.status_code == 200
        assert isinstance(r_list.json(), list)
