"""Tests for SSRF protection, HTML sanitization, rate limiting, and secret redaction."""

import pytest

from app.security import (
    SSRFError,
    SlidingWindowRateLimiter,
    redact_secrets,
    sanitize_html_fragment,
    validate_public_url,
)


@pytest.mark.parametrize(
    "unsafe_url",
    [
        "http://localhost/admin",
        "http://127.0.0.1:8000/secret",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.5/internal",
        "http://192.168.1.10/router",
        "http://172.16.0.1/status",
        "http://[::1]/loopback",
        "http://metadata.google.internal/computeMetadata/v1/",
        "http://service.local/api",
        "file:///etc/passwd",
        "javascript:alert(1)",
        "https://user:pass@example.com/article",
        "https://example.com:22/ssh",
    ],
)
def test_ssrf_blocks_unsafe_targets(unsafe_url: str) -> None:
    with pytest.raises(SSRFError):
        validate_public_url(unsafe_url, resolve_dns=False)


def test_public_ip_literal_allowed() -> None:
    assert validate_public_url("https://93.184.216.34/news/story", resolve_dns=False) == "https://93.184.216.34/news/story"


def test_html_sanitization_strips_scripts_and_handlers() -> None:
    dirty = '<p onclick="alert(1)">Hello <script>evil()</script><a href="javascript:steal()">link</a></p>'
    cleaned = sanitize_html_fragment(dirty)
    assert "<script" not in cleaned.lower()
    assert "onclick" not in cleaned.lower()
    assert "javascript:" not in cleaned.lower()
    assert "Hello" in cleaned


def test_secret_redaction() -> None:
    raw = "Failed calling Groq with key gsk_1234567890abcdefghij and Bearer super_secret_token_xyz"
    scrubbed = redact_secrets(raw, extra_secrets=["my-custom-secret"])
    assert "gsk_1234567890" not in scrubbed
    assert "super_secret_token_xyz" not in scrubbed
    assert "[REDACTED_SECRET]" in scrubbed


def test_rate_limiter_enforces_limit() -> None:
    limiter = SlidingWindowRateLimiter(max_requests_per_min=2)
    assert limiter.allow("1.2.3.4")[0] is True
    assert limiter.allow("1.2.3.4")[0] is True
    allowed, retry = limiter.allow("1.2.3.4")
    assert allowed is False
    assert retry >= 1
