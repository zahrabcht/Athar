"""Security utilities: SSRF protection, safe HTTP fetching, HTML sanitization, rate limiting, and log scrubbing."""

from __future__ import annotations

import ipaddress
import re
import socket
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from threading import Lock
from typing import Iterable
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

# Allowed schemes & ports for external article/archive fetching
ALLOWED_SCHEMES = {"http", "https"}
ALLOWED_PORTS = {None, 80, 443, 8080, 8443}
MAX_REDIRECTS = 5
MAX_DOWNLOAD_BYTES = 5 * 1024 * 1024  # 5 MB safety limit
DEFAULT_TIMEOUT = httpx.Timeout(connect=8.0, read=22.0, write=10.0, pool=8.0)

BLOCKED_HOSTNAMES = {
    "localhost",
    "localhost.localdomain",
    "ip6-localhost",
    "ip6-loopback",
    "metadata.google.internal",
    "metadata.goog",
    "metadata",
    "169.254.169.254",
    "169.254.170.2",
    "100.100.100.200",
}

BLOCKED_SUFFIXES = (".local", ".internal", ".localhost", ".localdomain", ".arpa")

_SECRET_PATTERN = re.compile(r"(gsk_[A-Za-z0-9]{10,}|Bearer\s+[A-Za-z0-9_\-\.]{12,})")


class SSRFError(Exception):
    """Raised when a URL fails SSRF validation or points to an unsafe host/IP."""


class FetchError(RuntimeError):
    """Raised when an external HTTP fetch fails safely."""


@dataclass(frozen=True)
class ConditionalFetchResponse:
    """Structured response returned by conditional_fetch_bytes for polite watch polling."""

    status_code: int
    body: bytes
    final_url: str
    headers: dict[str, str]


def redact_secrets(text: str, extra_secrets: Iterable[str] = ()) -> str:
    """Scrub API keys or bearer tokens before logging or surfacing errors."""
    if not text:
        return ""
    scrubbed = _SECRET_PATTERN.sub("[REDACTED_SECRET]", text)
    for secret in extra_secrets:
        if secret and len(secret) >= 6:
            scrubbed = scrubbed.replace(secret, "[REDACTED_SECRET]")
    return scrubbed


def _is_forbidden_ip(ip_str: str) -> bool:
    """Return True if the IP is private, loopback, link-local, multicast, CGNAT, or reserved."""
    try:
        ip = ipaddress.ip_address(ip_str)
    except ValueError:
        return True

    if (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
        or not ip.is_global
    ):
        return True

    # Explicit IPv4 CGNAT (100.64.0.0/10) check
    if isinstance(ip, ipaddress.IPv4Address):
        cgnat = ipaddress.ip_network("100.64.0.0/10")
        if ip in cgnat:
            return True

    # IPv4-mapped IPv6 addresses (e.g. ::ffff:127.0.0.1)
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        return _is_forbidden_ip(str(ip.ipv4_mapped))

    return False


def validate_public_url(url: str, *, resolve_dns: bool = True) -> str:
    """Validate URL syntax, scheme, port, hostname, and resolved IP addresses against SSRF."""
    candidate = (url or "").strip()
    if not candidate or len(candidate) > 2048:
        raise SSRFError("Invalid or overly long URL.")

    parsed = urlparse(candidate)
    scheme = parsed.scheme.lower()
    if scheme not in ALLOWED_SCHEMES:
        raise SSRFError(f"Unsupported URL scheme '{scheme}'. Only http and https are permitted.")

    if parsed.username or parsed.password:
        raise SSRFError("URLs containing embedded credentials are not permitted.")

    hostname = (parsed.hostname or "").strip().lower().rstrip(".")
    if not hostname:
        raise SSRFError("URL must include a valid hostname.")

    if parsed.port not in ALLOWED_PORTS:
        raise SSRFError(f"Port {parsed.port} is not permitted for external article retrieval.")

    if hostname in BLOCKED_HOSTNAMES or any(hostname.endswith(sfx) for sfx in BLOCKED_SUFFIXES):
        raise SSRFError(f"Access to internal or metadata hostname '{hostname}' is blocked.")

    # Direct IP literal check
    parsed_ip = None
    try:
        parsed_ip = ipaddress.ip_address(hostname)
    except ValueError:
        parsed_ip = None

    if parsed_ip is not None:
        if _is_forbidden_ip(hostname):
            raise SSRFError(f"Direct access to non-public IP '{hostname}' is blocked.")
        return candidate

    if resolve_dns:
        try:
            addr_infos = socket.getaddrinfo(hostname, parsed.port or (443 if scheme == "https" else 80))
        except socket.gaierror as exc:
            raise SSRFError(f"Could not resolve hostname '{hostname}'.") from exc

        resolved_ips = {info[4][0] for info in addr_infos if info and info[4]}
        if not resolved_ips:
            raise SSRFError(f"Hostname '{hostname}' resolved to no addresses.")
        for ip_addr in resolved_ips:
            if _is_forbidden_ip(ip_addr):
                raise SSRFError(
                    f"Hostname '{hostname}' resolved to a non-public IP address and was blocked."
                )

    return candidate


def validate_watch_url(
    url: str,
    *,
    resolve_dns: bool = True,
    allow_local_test_targets: bool = False,
) -> str:
    """Validate watched URL against SSRF rules.

    By default (production), strictly delegates to `validate_public_url`.
    Only when `allow_local_test_targets=True` (explicit test harness config, never production defaults)
    are loopback `127.0.0.1` / `localhost` targets on ephemeral HTTP ports permitted while still rejecting
    unsafe schemes, embedded credentials, non-loopback private networks, and cloud metadata endpoints.
    """
    if not allow_local_test_targets:
        return validate_public_url(url, resolve_dns=resolve_dns)

    candidate = (url or "").strip()
    if not candidate or len(candidate) > 2048:
        raise SSRFError("Invalid or overly long URL.")
    parsed = urlparse(candidate)
    scheme = parsed.scheme.lower()
    if scheme not in ALLOWED_SCHEMES:
        raise SSRFError(f"Unsupported URL scheme '{scheme}'. Only http and https are permitted.")
    if parsed.username or parsed.password:
        raise SSRFError("URLs containing embedded credentials are not permitted.")
    hostname = (parsed.hostname or "").strip().lower().rstrip(".")
    if hostname in {"127.0.0.1", "localhost", "::1"}:
        return candidate
    return validate_public_url(url, resolve_dns=resolve_dns)


async def _safe_fetch_raw(
    url: str,
    *,
    headers: dict[str, str] | None = None,
    timeout: httpx.Timeout = DEFAULT_TIMEOUT,
    max_bytes: int = MAX_DOWNLOAD_BYTES,
    client: httpx.AsyncClient | None = None,
    allow_local_test_targets: bool = False,
    raise_for_http_error: bool = True,
) -> ConditionalFetchResponse:
    """Internal shared fetch implementation enforcing per-hop SSRF validation and byte limits."""
    current_url = validate_watch_url(
        url, resolve_dns=True, allow_local_test_targets=allow_local_test_targets
    )
    request_headers = {
        "User-Agent": "ATHAR-AI-Journalism-Research/1.0 (+https://github.com/athar-ai; investigative-archive-client)",
        "Accept": "text/html,application/xhtml+xml,application/json,text/plain;q=0.9,*/*;q=0.8",
        **(headers or {}),
    }

    owns_client = client is None
    if owns_client:
        client = httpx.AsyncClient(timeout=timeout, follow_redirects=False)

    try:
        for hop in range(MAX_REDIRECTS + 1):
            validate_watch_url(
                current_url,
                resolve_dns=True,
                allow_local_test_targets=allow_local_test_targets,
            )
            async with client.stream("GET", current_url, headers=request_headers) as response:
                if response.status_code in {301, 302, 303, 307, 308}:
                    location = response.headers.get("location")
                    if not location:
                        raise FetchError(f"Redirect response ({response.status_code}) missing Location header.")
                    if hop >= MAX_REDIRECTS:
                        raise FetchError("Exceeded maximum safe redirect hops.")
                    next_url = urljoin(current_url, location)
                    validate_watch_url(
                        next_url,
                        resolve_dns=True,
                        allow_local_test_targets=allow_local_test_targets,
                    )
                    current_url = next_url
                    continue

                if raise_for_http_error and response.status_code >= 400:
                    raise FetchError(f"Remote host returned HTTP {response.status_code}.")

                if response.status_code == 304:
                    return ConditionalFetchResponse(
                        status_code=304,
                        body=b"",
                        final_url=str(response.url),
                        headers={k.lower(): v for k, v in response.headers.items()},
                    )

                content_length = response.headers.get("content-length")
                if content_length and content_length.isdigit() and int(content_length) > max_bytes:
                    raise FetchError(
                        f"Response size ({int(content_length)} bytes) exceeds safety limit ({max_bytes} bytes)."
                    )

                chunks: list[bytes] = []
                total = 0
                async for chunk in response.aiter_bytes(chunk_size=65536):
                    total += len(chunk)
                    if total > max_bytes:
                        raise FetchError(f"Response exceeded safety limit of {max_bytes} bytes.")
                    chunks.append(chunk)

                return ConditionalFetchResponse(
                    status_code=response.status_code,
                    body=b"".join(chunks),
                    final_url=str(response.url),
                    headers={k.lower(): v for k, v in response.headers.items()},
                )

        raise FetchError("Too many redirects while fetching URL.")
    except SSRFError:
        raise
    except httpx.TimeoutException as exc:
        raise FetchError("External request timed out.") from exc
    except httpx.RequestError as exc:
        raise FetchError(f"External network error: {type(exc).__name__}") from exc
    finally:
        if owns_client:
            await client.aclose()


async def safe_fetch_bytes(
    url: str,
    *,
    headers: dict[str, str] | None = None,
    timeout: httpx.Timeout = DEFAULT_TIMEOUT,
    max_bytes: int = MAX_DOWNLOAD_BYTES,
    client: httpx.AsyncClient | None = None,
) -> tuple[bytes, str, int, dict[str, str]]:
    """Fetch URL safely with SSRF validation on every redirect hop and strict size cap."""
    res = await _safe_fetch_raw(
        url,
        headers=headers,
        timeout=timeout,
        max_bytes=max_bytes,
        client=client,
        allow_local_test_targets=False,
        raise_for_http_error=True,
    )
    return res.body, res.final_url, res.status_code, res.headers


async def conditional_fetch_bytes(
    url: str,
    *,
    if_none_match: str = "",
    if_modified_since: str = "",
    headers: dict[str, str] | None = None,
    timeout: httpx.Timeout = DEFAULT_TIMEOUT,
    max_bytes: int = MAX_DOWNLOAD_BYTES,
    client: httpx.AsyncClient | None = None,
    allow_local_test_targets: bool = False,
) -> ConditionalFetchResponse:
    """Fetch a watched URL with HTTP conditional cache headers and structured HTTP status handling."""
    req_headers = dict(headers or {})
    if if_none_match.strip():
        req_headers["If-None-Match"] = if_none_match.strip()
    if if_modified_since.strip():
        req_headers["If-Modified-Since"] = if_modified_since.strip()

    return await _safe_fetch_raw(
        url,
        headers=req_headers,
        timeout=timeout,
        max_bytes=max_bytes,
        client=client,
        allow_local_test_targets=allow_local_test_targets,
        raise_for_http_error=False,
    )


def sanitize_html_fragment(html: str) -> str:
    """Strip executable tags, inline event handlers, and javascript: URIs from HTML."""
    if not html:
        return ""
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style", "iframe", "object", "embed", "noscript", "svg"]):
        tag.decompose()

    for element in soup.find_all(True):
        attrs = dict(element.attrs)
        for attr_name, attr_val in attrs.items():
            lower_attr = attr_name.lower()
            if lower_attr.startswith("on"):
                del element.attrs[attr_name]
            elif lower_attr in {"href", "src", "action"}:
                val_str = " ".join(attr_val) if isinstance(attr_val, list) else str(attr_val)
                if val_str.strip().lower().startswith(("javascript:", "data:", "vbscript:")):
                    del element.attrs[attr_name]

    return str(soup)


class SlidingWindowRateLimiter:
    """Thread-safe per-client IP sliding-window rate limiter."""

    def __init__(self, max_requests_per_min: int = 30) -> None:
        self.max_requests = max(1, max_requests_per_min)
        self.window_seconds = 60.0
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def allow(self, client_key: str) -> tuple[bool, int]:
        """Check whether request is allowed; returns (allowed, retry_after_seconds)."""
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            bucket = self._buckets[client_key]
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= self.max_requests:
                oldest = bucket[0]
                retry_after = max(1, int(self.window_seconds - (now - oldest)) + 1)
                return False, retry_after
            bucket.append(now)
            return True, 0
