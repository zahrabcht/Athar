"""Politeness enforcement for ATHAR AI story watching: robots.txt, cache headers, domain caps, backoff."""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import aiosqlite

from app.config import Settings, get_settings
from app.security import FetchError, SSRFError, conditional_fetch_bytes

ATHAR_WATCH_USER_AGENT = "ATHAR-AI-Journalism-Research"


@dataclass(frozen=True)
class RobotsCheckResult:
    """Outcome of checking /robots.txt for a watched URL."""

    allowed: bool
    crawl_delay_seconds: float | None = None
    reason: str = ""
    temporary_error: bool = False


@dataclass(frozen=True)
class CacheDirectives:
    """Parsed HTTP caching and rate-limiting directives from response headers."""

    etag: str = ""
    last_modified: str = ""
    cache_control: str = ""
    max_age_seconds: int | None = None
    no_store: bool = False
    retry_after_seconds: int | None = None


def extract_domain(url: str) -> str:
    """Extract normalized host[:port] domain key for politeness accounting."""
    parsed = urlparse((url or "").strip())
    return (parsed.netloc or parsed.hostname or "").lower().rstrip(".")


def parse_retry_after_seconds(raw_value: str | None, now: datetime | None = None) -> int | None:
    """Parse HTTP Retry-After header (delta-seconds or IMF-fixdate)."""
    val = (raw_value or "").strip()
    if not val:
        return None
    if val.isdigit():
        return max(1, min(86400 * 7, int(val)))
    try:
        target = parsedate_to_datetime(val)
        if target.tzinfo is None:
            target = target.replace(tzinfo=timezone.utc)
        ref = now or datetime.now(timezone.utc)
        delta = int((target - ref).total_seconds())
        return max(1, min(86400 * 7, delta))
    except Exception:
        return None


def parse_cache_headers(
    headers: dict[str, str],
    now: datetime | None = None,
) -> CacheDirectives:
    """Extract ETag, Last-Modified, Cache-Control max-age, Expires, and Retry-After."""
    lowered = {k.lower(): v for k, v in (headers or {}).items()}
    ref = now or datetime.now(timezone.utc)

    etag = lowered.get("etag", "").strip()
    last_modified = lowered.get("last-modified", "").strip()
    cc_raw = lowered.get("cache-control", "").strip()
    cc_lower = cc_raw.lower()

    no_store = "no-store" in cc_lower
    no_cache = "no-cache" in cc_lower or "must-revalidate" in cc_lower
    max_age: int | None = None

    if not no_store and not no_cache and cc_lower:
        for part in cc_lower.split(","):
            token = part.strip()
            for prefix in ("s-maxage=", "max-age="):
                if token.startswith(prefix):
                    num_part = token[len(prefix) :].strip().strip('"')
                    if num_part.isdigit():
                        candidate = max(0, min(86400 * 7, int(num_part)))
                        if max_age is None or candidate > max_age:
                            max_age = candidate

    if max_age is None and not no_store and not no_cache and lowered.get("expires"):
        try:
            exp_dt = parsedate_to_datetime(lowered["expires"].strip())
            if exp_dt.tzinfo is None:
                exp_dt = exp_dt.replace(tzinfo=timezone.utc)
            delta = int((exp_dt - ref).total_seconds())
            if delta > 0:
                max_age = min(86400 * 7, delta)
        except Exception:
            pass

    retry_after = parse_retry_after_seconds(lowered.get("retry-after"), now=ref)

    return CacheDirectives(
        etag=etag,
        last_modified=last_modified,
        cache_control=cc_raw,
        max_age_seconds=max_age,
        no_store=no_store,
        retry_after_seconds=retry_after,
    )


def compute_backoff_seconds(
    consecutive_errors: int,
    base_interval_minutes: int,
    retry_after_seconds: int | None = None,
    *,
    max_backoff_seconds: int = 86400,
) -> int:
    """Compute bounded exponential backoff respecting explicit Retry-After headers."""
    exp_factor = 2 ** max(0, min(8, consecutive_errors - 1))
    base_seconds = max(60, base_interval_minutes * 60)
    backoff = min(max_backoff_seconds, base_seconds * exp_factor)
    if retry_after_seconds is not None:
        return min(max_backoff_seconds, max(backoff, retry_after_seconds))
    return backoff


def compute_next_check_at(
    now: datetime,
    *,
    interval_minutes: int,
    directives: CacheDirectives | None = None,
    crawl_delay_seconds: float | None = None,
    consecutive_errors: int = 0,
) -> str:
    """Compute next ISO-8601 UTC check timestamp honoring interval, cache headers, Crawl-delay, and error backoff."""
    if consecutive_errors > 0:
        wait_seconds = compute_backoff_seconds(
            consecutive_errors,
            interval_minutes,
            retry_after_seconds=directives.retry_after_seconds if directives else None,
        )
        return (now + timedelta(seconds=wait_seconds)).isoformat()

    wait_seconds = max(60, interval_minutes * 60)
    if directives and directives.max_age_seconds is not None:
        wait_seconds = max(wait_seconds, directives.max_age_seconds)
    if directives and directives.retry_after_seconds is not None:
        wait_seconds = max(wait_seconds, directives.retry_after_seconds)
    if crawl_delay_seconds is not None and crawl_delay_seconds > 0:
        wait_seconds = max(wait_seconds, int(crawl_delay_seconds))
    return (now + timedelta(seconds=wait_seconds)).isoformat()


@dataclass
class _RobotsCacheEntry:
    parser: RobotFileParser | None
    allow_all: bool
    fetched_at_mono: float
    crawl_delay: float | None


class RobotsCache:
    """Cached, SSRF-safe robots.txt checker honoring Crawl-delay and Disallow rules."""

    def __init__(self, ttl_seconds: float = 3600.0) -> None:
        self.ttl_seconds = ttl_seconds
        self._cache: dict[str, _RobotsCacheEntry] = {}
        self._locks: dict[int, asyncio.Lock] = {}

    def _get_lock(self) -> asyncio.Lock:
        loop_id = id(asyncio.get_running_loop())
        if loop_id not in self._locks:
            self._locks[loop_id] = asyncio.Lock()
        return self._locks[loop_id]

    def clear(self) -> None:
        self._cache.clear()

    async def check_allowed(
        self,
        url: str,
        *,
        user_agent: str = ATHAR_WATCH_USER_AGENT,
        allow_local_test_targets: bool = False,
    ) -> RobotsCheckResult:
        parsed = urlparse(url)
        origin = f"{parsed.scheme}://{parsed.netloc}"
        robots_url = f"{origin}/robots.txt"

        async with self._get_lock():
            cached = self._cache.get(origin)
            now_mono = time.monotonic()
            if cached is not None and (now_mono - cached.fetched_at_mono) < self.ttl_seconds:
                if cached.allow_all or cached.parser is None:
                    return RobotsCheckResult(
                        allowed=True,
                        crawl_delay_seconds=cached.crawl_delay,
                        reason="robots.txt cached (allowed)",
                    )
                allowed = cached.parser.can_fetch(user_agent, url)
                return RobotsCheckResult(
                    allowed=allowed,
                    crawl_delay_seconds=cached.crawl_delay,
                    reason="" if allowed else f"Disallowed by {origin}/robots.txt",
                )

        # Fetch robots.txt outside the cache lock
        try:
            resp = await conditional_fetch_bytes(
                robots_url,
                headers={"Accept": "text/plain,*/*;q=0.5"},
                allow_local_test_targets=allow_local_test_targets,
            )
        except SSRFError as exc:
            return RobotsCheckResult(allowed=False, reason=str(exc))
        except FetchError as exc:
            return RobotsCheckResult(
                allowed=False,
                temporary_error=True,
                reason=f"Could not fetch robots.txt safely: {exc}",
            )

        if resp.status_code in {401, 403}:
            return RobotsCheckResult(
                allowed=False,
                reason=f"robots.txt returned HTTP {resp.status_code}; treating path as disallowed per RFC 9309.",
            )

        if resp.status_code >= 500:
            return RobotsCheckResult(
                allowed=False,
                temporary_error=True,
                reason=f"robots.txt returned HTTP {resp.status_code}; backing off before retrying.",
            )

        now_mono = time.monotonic()
        if resp.status_code == 404 or resp.status_code >= 400 or not resp.body.strip():
            entry = _RobotsCacheEntry(
                parser=None,
                allow_all=True,
                fetched_at_mono=now_mono,
                crawl_delay=None,
            )
            async with self._get_lock():
                self._cache[origin] = entry
            return RobotsCheckResult(allowed=True, reason="No restrictive robots.txt present")

        lines = resp.body.decode("utf-8", errors="replace").splitlines()
        parser = RobotFileParser()
        parser.set_url(robots_url)
        parser.parse(lines)

        delay_raw = parser.crawl_delay(user_agent)
        if delay_raw is None:
            delay_raw = parser.crawl_delay("*")
        crawl_delay = float(delay_raw) if delay_raw is not None else None

        entry = _RobotsCacheEntry(
            parser=parser,
            allow_all=False,
            fetched_at_mono=now_mono,
            crawl_delay=crawl_delay,
        )
        async with self._get_lock():
            self._cache[origin] = entry

        allowed = parser.can_fetch(user_agent, url)
        return RobotsCheckResult(
            allowed=allowed,
            crawl_delay_seconds=crawl_delay,
            reason="" if allowed else f"Disallowed by {origin}/robots.txt",
        )


class DomainRateCoordinator:
    """Enforces per-domain minimum cooldown and hourly request caps backed by SQLite."""

    def __init__(self, db_path, settings: Settings | None = None) -> None:
        self.db_path = db_path
        self.settings = settings or get_settings()
        self._locks: dict[int, asyncio.Lock] = {}

    def _get_lock(self) -> asyncio.Lock:
        loop_id = id(asyncio.get_running_loop())
        if loop_id not in self._locks:
            self._locks[loop_id] = asyncio.Lock()
        return self._locks[loop_id]

    async def check_and_record(
        self,
        url: str,
        *,
        now: datetime | None = None,
        crawl_delay_seconds: float | None = None,
        bypass_min_interval: bool = False,
    ) -> tuple[bool, int, str]:
        """Check per-domain frequency budget and record the attempt if permitted.

        Returns (allowed, wait_seconds, reason).
        """
        domain = extract_domain(url)
        if not domain:
            return False, 60, "Invalid domain"

        ref = now or datetime.now(timezone.utc)
        min_gap = float(self.settings.watch_domain_min_interval_seconds)
        if crawl_delay_seconds is not None and crawl_delay_seconds > min_gap:
            min_gap = float(crawl_delay_seconds)
        max_per_hour = max(1, int(self.settings.watch_domain_max_per_hour))
        one_hour_ago_iso = (ref - timedelta(hours=1)).isoformat()

        async with self._get_lock():
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute(
                    """
                    CREATE TABLE IF NOT EXISTS domain_fetch_log (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        domain TEXT NOT NULL,
                        fetched_at TEXT NOT NULL
                    )
                    """
                )
                # Clean old records beyond 1 hour window
                await db.execute(
                    "DELETE FROM domain_fetch_log WHERE fetched_at < ?",
                    (one_hour_ago_iso,),
                )

                cur = await db.execute(
                    "SELECT fetched_at FROM domain_fetch_log WHERE domain = ? ORDER BY id DESC",
                    (domain,),
                )
                rows = await cur.fetchall()
                recent_times: list[datetime] = []
                for (ts_raw,) in rows:
                    try:
                        dt = datetime.fromisoformat(ts_raw)
                        if dt.tzinfo is None:
                            dt = dt.replace(tzinfo=timezone.utc)
                        recent_times.append(dt)
                    except ValueError:
                        continue

                if len(recent_times) >= max_per_hour:
                    oldest_in_window = recent_times[-1]
                    wait_sec = max(
                        1, int((oldest_in_window + timedelta(hours=1) - ref).total_seconds()) + 1
                    )
                    await db.commit()
                    return (
                        False,
                        wait_sec,
                        f"Domain hourly cap ({max_per_hour}/hr) reached for {domain}; retrying in {wait_sec}s.",
                    )

                if recent_times and min_gap > 0 and not bypass_min_interval:
                    elapsed = (ref - recent_times[0]).total_seconds()
                    if elapsed < min_gap:
                        wait_sec = max(1, int(min_gap - elapsed) + 1)
                        await db.commit()
                        return (
                            False,
                            wait_sec,
                            f"Domain politeness cooldown active for {domain}; retrying in {wait_sec}s.",
                        )

                await db.execute(
                    "INSERT INTO domain_fetch_log (domain, fetched_at) VALUES (?, ?)",
                    (domain, ref.isoformat()),
                )
                await db.commit()
                return True, 0, ""
