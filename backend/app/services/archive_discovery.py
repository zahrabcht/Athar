"""Real archive discovery (Wayback CDX API, Memento TimeMap, Snapshot retrieval, and optional configured search)."""

from __future__ import annotations

import asyncio
import hashlib
import re
from datetime import datetime, timezone
from urllib.parse import quote, urlencode

import httpx

from app.config import Settings, get_settings
from app.schemas import ArchiveAvailabilityProbe, CaptureRecord
from app.security import DEFAULT_TIMEOUT, FetchError, SSRFError, safe_fetch_bytes, validate_public_url

WAYBACK_CDX_URL = "https://web.archive.org/cdx/search/cdx"
WAYBACK_TIMEMAP_URL = "https://web.archive.org/web/timemap/link/"
WAYBACK_WEB_BASE = "https://web.archive.org/web"

_MEMENTO_LINE_RE = re.compile(
    r'<(?P<uri>[^>]+)>\s*;\s*rel="(?P<rel>[^"]+)"(?:\s*;\s*datetime="(?P<dt>[^"]+)")?',
    re.IGNORECASE,
)
_WAYBACK_TS_FROM_URL_RE = re.compile(r"/web/(\d{14})(?:id_)?/")


def wayback_timestamp_to_iso(ts: str) -> str:
    """Convert YYYYMMDDhhmmss Wayback timestamp into ISO-8601 UTC string."""
    clean = re.sub(r"\D", "", ts or "")
    if len(clean) >= 14:
        try:
            dt = datetime.strptime(clean[:14], "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)
            return dt.isoformat()
        except ValueError:
            pass
    if len(clean) >= 8:
        try:
            dt = datetime.strptime(clean[:8], "%Y%m%d").replace(tzinfo=timezone.utc)
            return dt.isoformat()
        except ValueError:
            pass
    return datetime.now(timezone.utc).isoformat()


def _make_capture_id(url: str, timestamp: str, provider: str) -> str:
    digest = hashlib.sha256(f"{provider}|{timestamp}|{url}".encode("utf-8")).hexdigest()[:12]
    return f"cap_{timestamp}_{digest}"


def _select_spread_captures(captures: list[CaptureRecord], max_snapshots: int) -> list[CaptureRecord]:
    """Deduplicate timestamps and select up to max_snapshots captures spread chronologically.

    Prioritizes earliest capture, latest capture, and captures whose content digest changed,
    while maintaining even temporal spacing across the article's archive lifespan.
    """
    if not captures:
        return []

    # Sort chronologically and deduplicate exact timestamp collisions
    sorted_caps = sorted(captures, key=lambda c: c.capture_timestamp)
    dedup_ts: list[CaptureRecord] = []
    seen_ts: set[str] = set()
    for cap in sorted_caps:
        if cap.capture_timestamp not in seen_ts:
            seen_ts.add(cap.capture_timestamp)
            dedup_ts.append(cap)

    if len(dedup_ts) <= max_snapshots:
        return dedup_ts

    # Collect captures with digest transitions (first capture of each distinct digest run)
    digest_change_indices: list[int] = [0]
    last_digest = dedup_ts[0].digest
    for idx in range(1, len(dedup_ts) - 1):
        d = dedup_ts[idx].digest
        if d and d != last_digest:
            digest_change_indices.append(idx)
            last_digest = d
    if (len(dedup_ts) - 1) not in digest_change_indices:
        digest_change_indices.append(len(dedup_ts) - 1)

    if len(digest_change_indices) <= max_snapshots:
        chosen = set(digest_change_indices)
        # Fill remaining slots evenly across timeline
        step = (len(dedup_ts) - 1) / max(1, max_snapshots - 1)
        pos = 0.0
        while len(chosen) < max_snapshots and int(round(pos)) < len(dedup_ts):
            chosen.add(int(round(pos)))
            pos += step
        # Ensure sequential fill if rounding collided
        for idx in range(len(dedup_ts)):
            if len(chosen) >= max_snapshots:
                break
            chosen.add(idx)
        return [dedup_ts[i] for i in sorted(chosen)[:max_snapshots]]

    # Spread across digest-changing indices evenly, always keeping earliest & latest
    chosen_indices: list[int] = [digest_change_indices[0]]
    inner_pool = digest_change_indices[1:-1]
    slots_needed = max_snapshots - 2
    if slots_needed > 0 and inner_pool:
        for k in range(slots_needed):
            pool_idx = round(k * (len(inner_pool) - 1) / max(1, slots_needed - 1)) if slots_needed > 1 else len(inner_pool) // 2
            cand = inner_pool[pool_idx]
            if cand not in chosen_indices:
                chosen_indices.append(cand)
    chosen_indices.append(digest_change_indices[-1])
    chosen_indices = sorted(set(chosen_indices))[:max_snapshots]
    return [dedup_ts[i] for i in chosen_indices]


class ArchiveDiscoveryService:
    """Real Wayback CDX + Memento archive discovery and retrieval."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    async def probe_url_availability(self, url: str) -> ArchiveAvailabilityProbe:
        """Fast CDX probe checking whether archived captures exist for a URL."""
        try:
            clean_url = validate_public_url(url, resolve_dns=True)
        except SSRFError as exc:
            return ArchiveAvailabilityProbe(
                url=url,
                available=False,
                capture_count=0,
                message=f"Blocked or invalid URL: {exc}",
            )

        try:
            captures, notes = await self.query_wayback_cdx(clean_url, limit=50)
            if not captures:
                captures, m_notes = await self.query_memento_timemap(clean_url, limit=50)
                notes.extend(m_notes)
            if not captures:
                return ArchiveAvailabilityProbe(
                    url=clean_url,
                    available=False,
                    capture_count=0,
                    message="No archived snapshots found in Wayback Machine or Memento for this URL.",
                )
            captures.sort(key=lambda c: c.capture_timestamp)
            return ArchiveAvailabilityProbe(
                url=clean_url,
                available=True,
                capture_count=len(captures),
                earliest_capture_iso=captures[0].capture_iso,
                latest_capture_iso=captures[-1].capture_iso,
                message=f"Found {len(captures)} archived capture(s) in Wayback Machine.",
            )
        except Exception as exc:
            return ArchiveAvailabilityProbe(
                url=clean_url,
                available=False,
                capture_count=0,
                message=f"Archive probe unavailable: {type(exc).__name__}",
            )

    async def query_wayback_cdx(
        self, url: str, *, limit: int = 200
    ) -> tuple[list[CaptureRecord], list[str]]:
        """Query real Wayback CDX API for HTTP 200 HTML/text captures."""
        clean_url = validate_public_url(url, resolve_dns=True)
        params = urlencode(
            [
                ("url", clean_url),
                ("output", "json"),
                ("fl", "timestamp,original,mimetype,statuscode,digest,length"),
                ("filter", "statuscode:200"),
                ("limit", str(limit)),
            ]
        )
        cdx_endpoint = f"{WAYBACK_CDX_URL}?{params}"
        notes: list[str] = []

        try:
            raw_bytes, _, _, _ = await safe_fetch_bytes(
                cdx_endpoint,
                timeout=httpx.Timeout(connect=8.0, read=20.0, write=8.0, pool=8.0),
            )
        except (FetchError, SSRFError) as exc:
            notes.append(f"Wayback CDX query failed: {exc}")
            return [], notes

        try:
            import json

            rows = json.loads(raw_bytes.decode("utf-8", errors="replace"))
        except Exception:
            notes.append("Wayback CDX returned non-JSON response.")
            return [], notes

        if not isinstance(rows, list) or len(rows) <= 1:
            notes.append("Wayback CDX returned zero captures for this exact URL.")
            return [], notes

        header = rows[0]
        col_idx = {name: i for i, name in enumerate(header)} if isinstance(header, list) else {}
        captures: list[CaptureRecord] = []

        for row in rows[1:]:
            if not isinstance(row, list):
                continue
            ts = str(row[col_idx.get("timestamp", 0)])
            orig = str(row[col_idx.get("original", 1)])
            mime = str(row[col_idx.get("mimetype", 2)]).lower()
            status = str(row[col_idx.get("statuscode", 3)])
            digest = str(row[col_idx.get("digest", 4)])

            # Skip non-HTML assets (images, feeds, json blobs unless xhtml/html)
            if mime and not any(allowed in mime for allowed in ("html", "xhtml", "text/plain", "unk")):
                continue
            if not re.fullmatch(r"\d{8,14}", ts):
                continue

            archive_url = f"{WAYBACK_WEB_BASE}/{ts}/{orig}"
            captures.append(
                CaptureRecord(
                    capture_id=_make_capture_id(orig, ts, "wayback_cdx"),
                    original_url=orig,
                    archive_url=archive_url,
                    capture_timestamp=ts,
                    capture_iso=wayback_timestamp_to_iso(ts),
                    status_code=status,
                    mime_type=mime or "text/html",
                    digest=digest,
                    source_provider="wayback_cdx",
                )
            )

        notes.append(f"Wayback CDX discovered {len(captures)} eligible capture(s).")
        return captures, notes

    async def query_memento_timemap(
        self, url: str, *, limit: int = 120
    ) -> tuple[list[CaptureRecord], list[str]]:
        """Query Memento Link TimeMap endpoint as an archival discovery standard."""
        clean_url = validate_public_url(url, resolve_dns=True)
        timemap_url = f"{WAYBACK_TIMEMAP_URL}{quote(clean_url, safe=':/?&=%')}"
        notes: list[str] = []

        try:
            raw_bytes, _, _, _ = await safe_fetch_bytes(
                timemap_url,
                timeout=httpx.Timeout(connect=8.0, read=18.0, write=8.0, pool=8.0),
            )
        except (FetchError, SSRFError) as exc:
            notes.append(f"Memento TimeMap query failed: {exc}")
            return [], notes

        text = raw_bytes.decode("utf-8", errors="replace")
        captures: list[CaptureRecord] = []
        for line in text.splitlines():
            m = _MEMENTO_LINE_RE.search(line)
            if not m:
                continue
            rel = m.group("rel").lower()
            if "memento" not in rel:
                continue
            uri = m.group("uri").strip()
            ts_match = _WAYBACK_TS_FROM_URL_RE.search(uri)
            if not ts_match:
                continue
            ts = ts_match.group(1)
            captures.append(
                CaptureRecord(
                    capture_id=_make_capture_id(clean_url, ts, "memento"),
                    original_url=clean_url,
                    archive_url=uri,
                    capture_timestamp=ts,
                    capture_iso=wayback_timestamp_to_iso(ts),
                    source_provider="memento",
                )
            )
            if len(captures) >= limit:
                break

        notes.append(f"Memento TimeMap discovered {len(captures)} capture(s).")
        return captures, notes

    async def discover_url_captures(
        self, url: str, *, max_snapshots: int = 10
    ) -> tuple[list[CaptureRecord], list[str]]:
        """Discover and select up to max_snapshots chronologically spread archive captures."""
        clean_url = validate_public_url(url, resolve_dns=True)
        notes: list[str] = []

        cdx_caps, cdx_notes = await self.query_wayback_cdx(clean_url, limit=250)
        notes.extend(cdx_notes)

        all_caps = list(cdx_caps)
        if not all_caps:
            mem_caps, mem_notes = await self.query_memento_timemap(clean_url, limit=120)
            notes.extend(mem_notes)
            all_caps.extend(mem_caps)

        if not all_caps:
            return [], notes

        selected = _select_spread_captures(all_caps, min(10, max(2, max_snapshots)))
        notes.append(
            f"Selected {len(selected)} chronologically spread capture(s) from {len(all_caps)} total candidate(s)."
        )
        return selected, notes

    async def fetch_capture_html(self, capture: CaptureRecord) -> tuple[str, str]:
        """Retrieve real archived HTML for a capture. Returns (html, retrieval_note)."""
        # Prefer Wayback id_ modifier (raw archived response without Wayback toolbar wrapper)
        if capture.source_provider in {"wayback_cdx", "memento"}:
            raw_archive_url = f"{WAYBACK_WEB_BASE}/{capture.capture_timestamp}id_/{capture.original_url}"
            for candidate_url in (raw_archive_url, capture.archive_url):
                try:
                    raw_bytes, _, _, headers = await safe_fetch_bytes(
                        candidate_url,
                        timeout=DEFAULT_TIMEOUT,
                    )
                    encoding = "utf-8"
                    ctype = headers.get("content-type", "")
                    m_enc = re.search(r"charset=([A-Za-z0-9_\-]+)", ctype, re.IGNORECASE)
                    if m_enc:
                        encoding = m_enc.group(1)
                    html = raw_bytes.decode(encoding, errors="replace")
                    return html, f"Fetched from {candidate_url}"
                except (FetchError, SSRFError) as exc:
                    last_err = str(exc)
                    continue
            raise FetchError(f"Could not retrieve archived capture {capture.capture_timestamp}: {last_err}")

        raw_bytes, _, _, headers = await safe_fetch_bytes(capture.archive_url, timeout=DEFAULT_TIMEOUT)
        encoding = "utf-8"
        ctype = headers.get("content-type", "")
        m_enc = re.search(r"charset=([A-Za-z0-9_\-]+)", ctype, re.IGNORECASE)
        if m_enc:
            encoding = m_enc.group(1)
        return raw_bytes.decode(encoding, errors="replace"), f"Fetched from {capture.archive_url}"

    async def fetch_live_capture_if_needed(self, url: str) -> CaptureRecord | None:
        """Fetch live URL ONLY as a distinct current snapshot when paired with an older archive capture."""
        clean_url = validate_public_url(url, resolve_dns=True)
        now_dt = datetime.now(timezone.utc)
        ts = now_dt.strftime("%Y%m%d%H%M%S")
        return CaptureRecord(
            capture_id=_make_capture_id(clean_url, ts, "live_url"),
            original_url=clean_url,
            archive_url=clean_url,
            capture_timestamp=ts,
            capture_iso=now_dt.isoformat(),
            source_provider="live_url",
        )

    async def discover_urls_for_claim(
        self,
        queries_en: list[str],
        queries_ar: list[str],
        candidate_urls: list[str],
    ) -> tuple[list[str], list[str]]:
        """Discover real article URLs for a claim ONLY via configured search providers or explicit candidate URLs."""
        discovered: list[str] = []
        notes: list[str] = []

        for u in candidate_urls:
            try:
                validated = validate_public_url(u, resolve_dns=True)
                if validated not in discovered:
                    discovered.append(validated)
            except SSRFError as exc:
                notes.append(f"Skipped unsafe candidate URL '{u}': {exc}")

        if discovered:
            notes.append(f"Accepted {len(discovered)} user-supplied candidate URL(s) for archive discovery.")

        if self.settings.tavily_api_key:
            urls, t_notes = await self._search_tavily(queries_en + queries_ar)
            notes.extend(t_notes)
            for u in urls:
                if u not in discovered:
                    discovered.append(u)

        if self.settings.brave_search_api_key and len(discovered) < 5:
            urls, b_notes = await self._search_brave(queries_en + queries_ar)
            notes.extend(b_notes)
            for u in urls:
                if u not in discovered:
                    discovered.append(u)

        if not self.settings.search_providers_configured and not discovered:
            notes.append(
                "Claim-based web search requires TAVILY_API_KEY or BRAVE_SEARCH_API_KEY (none configured), "
                "or provide article URL(s) directly. ATHAR AI never invents archive URLs."
            )

        return discovered[:5], notes

    async def _search_tavily(self, queries: list[str]) -> tuple[list[str], list[str]]:
        urls: list[str] = []
        notes: list[str] = []
        query = next((q.strip() for q in queries if q and q.strip()), "")
        if not query:
            return urls, notes
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(
                    "https://api.tavily.com/search",
                    json={
                        "api_key": self.settings.tavily_api_key,
                        "query": query,
                        "search_depth": "basic",
                        "max_results": 5,
                    },
                )
                resp.raise_for_status()
                data = resp.json()
                for item in data.get("results", []):
                    cand = item.get("url", "")
                    if cand:
                        try:
                            urls.append(validate_public_url(cand, resolve_dns=True))
                        except SSRFError:
                            continue
                notes.append(f"Tavily search returned {len(urls)} valid URL(s).")
        except Exception as exc:
            notes.append(f"Tavily search error: {type(exc).__name__}")
        return urls, notes

    async def _search_brave(self, queries: list[str]) -> tuple[list[str], list[str]]:
        urls: list[str] = []
        notes: list[str] = []
        query = next((q.strip() for q in queries if q and q.strip()), "")
        if not query:
            return urls, notes
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.get(
                    "https://api.search.brave.com/res/v1/web/search",
                    params={"q": query, "count": 5},
                    headers={"X-Subscription-Token": self.settings.brave_search_api_key},
                )
                resp.raise_for_status()
                data = resp.json()
                for item in data.get("web", {}).get("results", []):
                    cand = item.get("url", "")
                    if cand:
                        try:
                            urls.append(validate_public_url(cand, resolve_dns=True))
                        except SSRFError:
                            continue
                notes.append(f"Brave search returned {len(urls)} valid URL(s).")
        except Exception as exc:
            notes.append(f"Brave search error: {type(exc).__name__}")
        return urls, notes
