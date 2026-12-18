"""Adversarial edge-case regression tests for schemas, Stage 1 bounds, and SSRF probing."""

from __future__ import annotations

import asyncio

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.config import get_settings
from app.main import app
from app.schemas import GroqCallTelemetry, GroqInputUnderstandingSchema, InvestigateRequest
from app.services.pipeline import _understand_input_with_groq


def test_accepts_5000_char_mixed_arabic_claim() -> None:
    base = (
        "أَثَرُ التَّحَوُّلِ الِاقْتِصَادِيِّ "
        "https://vision2030.gov.sa/ar/report?q=2030 "
        "بنسبة 34.5% أو ٣٤٫٥٪ لتصل إلى $18.4B في GASTAT. "
    )
    claim_5k = (base * 60)[:5000]
    req = InvestigateRequest(input_text=claim_5k, ui_language="ar")
    assert len(req.input_text) == 5000


def test_rejects_invisible_zero_width_and_bidi_only_input() -> None:
    with pytest.raises(ValidationError):
        InvestigateRequest(input_text="\u200e\u200f   \u200b\u200c\u200d   \ufeff", ui_language="ar")

    with TestClient(app) as client:
        r = client.post(
            "/api/investigate",
            json={"input_text": "\u200e\u200f   \u200b\u200c\u200d   ", "ui_language": "en"},
        )
        assert r.status_code == 422

        r_too_long = client.post(
            "/api/investigate",
            json={"input_text": "أ" * 12500, "ui_language": "ar"},
        )
        assert r_too_long.status_code == 422
        body = r_too_long.json()
        assert isinstance(body["detail"], list) and len(body["detail"]) >= 1


def test_stage1_prompt_truncates_safely_for_5000_char_claim() -> None:
    class _FakeGroq:
        captured_prompt: str = ""

        async def complete_structured(self, **kwargs):
            self.captured_prompt = kwargs["user_prompt"]
            parsed = GroqInputUnderstandingSchema(
                input_language="mixed",
                atomic_claim="الصادرات غير النفطية ارتفعت بنسبة 34.5%",
                named_entities=["GASTAT"],
                dates=["2026"],
                numbers=["34.5%"],
                arabic_search_queries=["الصادرات غير النفطية"],
                english_search_queries=["Saudi non-oil exports 2026"],
                ambiguities=[],
            )
            tel = GroqCallTelemetry(
                stage="input_understanding",
                model="test-model",
                structured_mode="json_schema",
                latency_ms=10.0,
                prompt_tokens=100,
                completion_tokens=40,
                total_tokens=140,
                retries=0,
                success=True,
                error_message="",
            )
            return parsed, tel

    claim_5k = ("أَثَرُ الصادرات غير النفطية بنسبة 34.5% https://example.org/2026 " * 100)[:5000]
    req = InvestigateRequest(input_text=claim_5k, ui_language="ar")
    fake = _FakeGroq()
    norm, _tel = asyncio.run(_understand_input_with_groq(req, fake, get_settings()))  # type: ignore[arg-type]
    assert "[Truncated for normalization; original length: 5000 chars]" in fake.captured_prompt
    assert len(fake.captured_prompt) < 3800
    assert norm.input_language == "mixed"


def test_archive_probe_handles_ssrf_and_overlong_urls_safely() -> None:
    with TestClient(app) as client:
        for bad_url in (
            "http://127.0.0.1:8008/api/health",
            "http://169.254.169.254/latest/meta-data",
            "javascript:alert(1)",
        ):
            r = client.post("/api/archive/probe", json={"url": bad_url})
            assert r.status_code in {200, 400}
            if r.status_code == 200:
                assert r.json()["available"] is False

        r_over = client.post(
            "/api/archive/probe",
            json={"url": "https://example.com/" + "a" * 4500},
        )
        assert r_over.status_code == 422
