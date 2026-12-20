"""Loader and strict validator for user-configured pages in cases/official_sources.json."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from app.config import Settings, get_settings
from app.schemas import OfficialSourceEntry, OfficialSourcesResponse
from app.security import SSRFError, validate_public_url, validate_watch_url

_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f\u200B-\u200F\u202A-\u202E\u2066-\u2069\uFEFF]+")


class OfficialSourceNotListedError(ValueError):
    """Raised when official_statistics_page mode receives a URL not present in cases/official_sources.json."""


def _clean_text(raw: object, max_len: int = 240) -> str:
    if raw is None:
        return ""
    s = _CONTROL_RE.sub("", str(raw)).strip()
    return re.sub(r"\s+", " ", s)[:max_len]


def canonicalize_official_url(url: str) -> str:
    """Normalize scheme casing, host casing, default port, and trailing slash cleanly."""
    parsed = urlparse((url or "").strip())
    scheme = (parsed.scheme or "https").lower()
    netloc = (parsed.netloc or "").lower()
    if (scheme == "http" and netloc.endswith(":80")) or (scheme == "https" and netloc.endswith(":443")):
        netloc = netloc.rsplit(":", 1)[0]
    path = parsed.path or "/"
    if len(path) > 1:
        path = path.rstrip("/")
    query_pairs = parse_qsl(parsed.query, keep_blank_values=True)
    query = urlencode(query_pairs)
    return urlunparse((scheme, netloc, path, "", query, ""))


def _stable_entry_id(canonical_url: str, raw_id: object) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_\-.]", "_", _clean_text(raw_id, 64))
    if cleaned:
        return cleaned
    digest = hashlib.sha256(canonical_url.encode("utf-8")).hexdigest()[:12]
    return f"official_{digest}"


def _parse_raw_entry(
    raw: object,
    *,
    settings: Settings,
) -> tuple[OfficialSourceEntry | None, str | None]:
    if isinstance(raw, str):
        raw_url = _clean_text(raw, 2048)
        raw_dict: dict[str, object] = {"url": raw_url}
    elif isinstance(raw, dict):
        raw_dict = raw
        raw_url = _clean_text(raw.get("url") or raw.get("href"), 2048)
    else:
        return None, "Skipped non-object/non-string entry in official_sources.json."

    if not raw_url:
        return None, "Skipped entry missing 'url' in official_sources.json."

    try:
        if settings.allow_local_watch_targets:
            validated_url = validate_watch_url(raw_url, resolve_dns=False, allow_local_test_targets=True)
        else:
            validated_url = validate_public_url(raw_url, resolve_dns=False)
    except SSRFError as exc:
        return None, f"Skipped unsafe URL ({type(exc).__name__}): {raw_url[:100]}"

    canonical = canonicalize_official_url(validated_url)
    host = (urlparse(canonical).hostname or "").replace("www.", "")
    label = _clean_text(raw_dict.get("label") or raw_dict.get("title") or raw_dict.get("name"), 220) or host
    label_ar = _clean_text(raw_dict.get("label_ar") or raw_dict.get("title_ar") or raw_dict.get("name_ar"), 220)
    authority = _clean_text(raw_dict.get("authority") or raw_dict.get("ministry") or raw_dict.get("publisher"), 180)
    authority_ar = _clean_text(raw_dict.get("authority_ar") or raw_dict.get("publisher_ar"), 180)
    default_unit = _clean_text(raw_dict.get("default_unit") or raw_dict.get("unit"), 60)
    notes = _clean_text(raw_dict.get("notes") or raw_dict.get("description"), 300)

    raw_tags = raw_dict.get("tags") or []
    tags: list[str] = []
    if isinstance(raw_tags, list):
        for t in raw_tags[:10]:
            cleaned_tag = _clean_text(t, 40)
            if cleaned_tag:
                tags.append(cleaned_tag)

    entry = OfficialSourceEntry(
        id=_stable_entry_id(canonical, raw_dict.get("id")),
        url=validated_url,
        canonical_url=canonical,
        label=label,
        label_ar=label_ar,
        authority=authority,
        authority_ar=authority_ar,
        default_unit=default_unit,
        tags=tags,
        notes=notes,
    )
    return entry, None


def load_official_sources(
    path: Path | None = None,
    *,
    settings: Settings | None = None,
) -> OfficialSourcesResponse:
    """Read ONLY pages listed in cases/official_sources.json (never returning hardcoded examples)."""
    cfg = settings or get_settings()
    target_path = path or cfg.official_sources_path
    display_path = "cases/official_sources.json"
    try:
        # Show relative path if inside project workspace, otherwise basename for clarity
        if len(target_path.parts) >= 2 and target_path.parts[-2].lower() == "cases":
            display_path = f"cases/{target_path.name}"
        else:
            display_path = target_path.name
    except Exception:
        display_path = "cases/official_sources.json"

    if not target_path.exists():
        return OfficialSourcesResponse(
            sources=[],
            registry_path=display_path,
            exists=False,
            count=0,
            warnings=["cases/official_sources.json was not found; zero official statistics pages loaded."],
        )

    try:
        raw_text = target_path.read_text(encoding="utf-8").strip()
        if not raw_text:
            return OfficialSourcesResponse(
                sources=[],
                registry_path=display_path,
                exists=True,
                count=0,
                warnings=[],
            )
        payload = json.loads(raw_text)
    except Exception as exc:
        return OfficialSourcesResponse(
            sources=[],
            registry_path=display_path,
            exists=True,
            count=0,
            warnings=[f"Invalid JSON in {display_path}: {type(exc).__name__}"],
        )

    if isinstance(payload, dict):
        items = payload.get("sources", [])
    elif isinstance(payload, list):
        items = payload
    else:
        return OfficialSourcesResponse(
            sources=[],
            registry_path=display_path,
            exists=True,
            count=0,
            warnings=[f"Expected JSON object with 'sources' array or JSON list in {display_path}."],
        )

    if not isinstance(items, list):
        return OfficialSourcesResponse(
            sources=[],
            registry_path=display_path,
            exists=True,
            count=0,
            warnings=[f"'sources' field in {display_path} must be a list."],
        )

    entries: list[OfficialSourceEntry] = []
    warnings: list[str] = []
    seen_canonical: set[str] = set()
    for item in items:
        entry, warn = _parse_raw_entry(item, settings=cfg)
        if warn:
            warnings.append(warn)
        if entry is not None:
            if entry.canonical_url in seen_canonical:
                continue
            seen_canonical.add(entry.canonical_url)
            entries.append(entry)

    return OfficialSourcesResponse(
        sources=entries,
        registry_path=display_path,
        exists=True,
        count=len(entries),
        warnings=warnings,
    )


def find_official_source_by_url(
    url: str,
    *,
    settings: Settings | None = None,
) -> OfficialSourceEntry | None:
    """Return the listed OfficialSourceEntry matching `url`, or None if not in cases/official_sources.json."""
    target_canon = canonicalize_official_url(url)
    catalog = load_official_sources(settings=settings)
    for entry in catalog.sources:
        if entry.canonical_url == target_canon:
            return entry
    return None


def require_official_source_listed(
    url: str,
    *,
    settings: Settings | None = None,
) -> OfficialSourceEntry:
    """Enforce that `url` is explicitly listed in cases/official_sources.json."""
    match = find_official_source_by_url(url, settings=settings)
    if match is None:
        raise OfficialSourceNotListedError(
            "Only URLs listed in cases/official_sources.json are allowed for the 'official statistics page' source type."
        )
    return match
