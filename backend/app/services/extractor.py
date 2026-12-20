"""Stage 3: Article content extraction (Trafilatura, Readability fallback, HTML metadata, JSON-LD)."""

from __future__ import annotations

import json
import re
from urllib.parse import urlparse

import trafilatura
from bs4 import BeautifulSoup
from readability import Document

from app.schemas import CaptureRecord, ExtractedSnapshot, SourceType
from app.services.arabic_nlp import detect_language, normalize_arabic_for_matching
from app.services.official_stats import (
    extract_official_statistics_from_html,
    merge_stat_figures_into_body,
)

_WAYBACK_TOOLBAR_RE = re.compile(
    r"<!-- BEGIN WAYBACK TOOLBAR INSERT -->.*?<!-- END WAYBACK TOOLBAR INSERT -->",
    re.DOTALL | re.IGNORECASE,
)
_WHITESPACE_LINE_RE = re.compile(r"[ \t]+")
_MULTI_NEWLINE_RE = re.compile(r"\n{3,}")


def compute_simhash_hex(text: str) -> str:
    """Compute a deterministic 64-bit SimHash hex digest over normalized character/word shingles."""
    if not text or not text.strip():
        return "0" * 16
    tokens = re.findall(r"[\w\u0600-\u06FF]+", text.lower())
    if not tokens:
        return "0" * 16

    shingles = (
        [" ".join(tokens[i : i + 3]) for i in range(len(tokens) - 2)]
        if len(tokens) >= 3
        else tokens
    )

    vector = [0] * 64
    import hashlib

    for sh in shingles:
        digest = int.from_bytes(hashlib.blake2b(sh.encode("utf-8"), digest_size=8).digest(), "big")
        for bit in range(64):
            if (digest >> bit) & 1:
                vector[bit] += 1
            else:
                vector[bit] -= 1

    fingerprint = 0
    for bit in range(64):
        if vector[bit] >= 0:
            fingerprint |= 1 << bit
    return f"{fingerprint:016x}"


def _strip_wayback_wrappers(html: str) -> str:
    cleaned = _WAYBACK_TOOLBAR_RE.sub("", html or "")
    return cleaned


def _extract_json_ld_metadata(soup: BeautifulSoup) -> dict[str, str]:
    """Parse JSON-LD NewsArticle / Article metadata cleanly."""
    meta: dict[str, str] = {}

    def _visit(node: object) -> None:
        if isinstance(node, list):
            for item in node:
                _visit(item)
            return
        if not isinstance(node, dict):
            return
        if "@graph" in node:
            _visit(node["@graph"])

        raw_type = node.get("@type", "")
        types = [raw_type] if isinstance(raw_type, str) else list(raw_type or [])
        news_types = {"NewsArticle", "Article", "ReportageNewsArticle", "AnalysisNewsArticle", "BlogPosting"}
        is_news_article = any(str(t) in news_types for t in types)
        is_web_page = any(str(t) == "WebPage" for t in types)
        if is_news_article or is_web_page or "datePublished" in node:
            cand_title = node.get("headline") if is_news_article else (node.get("name") if is_web_page else None)
            if not meta.get("title") and isinstance(cand_title, str):
                meta["title"] = cand_title.strip()
            if not meta.get("publication_date") and isinstance(node.get("datePublished"), str):
                meta["publication_date"] = node["datePublished"].strip()
            if not meta.get("modification_date") and isinstance(node.get("dateModified"), str):
                meta["modification_date"] = node["dateModified"].strip()

            pub = node.get("publisher")
            if not meta.get("publisher"):
                if isinstance(pub, dict) and isinstance(pub.get("name"), str):
                    meta["publisher"] = pub["name"].strip()
                elif isinstance(pub, str):
                    meta["publisher"] = pub.strip()

            author = node.get("author")
            if not meta.get("author"):
                if isinstance(author, dict) and isinstance(author.get("name"), str):
                    meta["author"] = author["name"].strip()
                elif isinstance(author, list) and author:
                    first = author[0]
                    if isinstance(first, dict) and isinstance(first.get("name"), str):
                        meta["author"] = first["name"].strip()
                    elif isinstance(first, str):
                        meta["author"] = first.strip()
                elif isinstance(author, str):
                    meta["author"] = author.strip()

    for script in soup.find_all("script", attrs={"type": re.compile(r"application/ld\+json", re.I)}):
        raw_json = (script.string or script.get_text() or "").strip()
        if not raw_json:
            continue
        try:
            parsed = json.loads(raw_json)
            _visit(parsed)
        except Exception:
            continue

    return meta


def _extract_html_meta(soup: BeautifulSoup, original_url: str) -> dict[str, str]:
    """Extract OpenGraph, standard HTML meta tags, and canonical link."""
    info: dict[str, str] = {}

    def _meta_content(*queries: tuple[str, str]) -> str:
        for attr, val in queries:
            tag = soup.find("meta", attrs={attr: re.compile(f"^{re.escape(val)}$", re.I)})
            if tag and tag.get("content"):
                return str(tag["content"]).strip()
        return ""

    info["title"] = _meta_content(
        ("property", "og:title"),
        ("name", "twitter:title"),
        ("name", "title"),
    )
    if not info["title"] and soup.title and soup.title.string:
        info["title"] = soup.title.string.strip()

    info["publication_date"] = _meta_content(
        ("property", "article:published_time"),
        ("name", "article:published_time"),
        ("name", "pubdate"),
        ("name", "publishdate"),
        ("name", "publish_date"),
        ("name", "DC.date.issued"),
        ("itemprop", "datePublished"),
    )
    info["modification_date"] = _meta_content(
        ("property", "article:modified_time"),
        ("property", "og:updated_time"),
        ("name", "lastmod"),
        ("itemprop", "dateModified"),
    )
    info["publisher"] = _meta_content(
        ("property", "og:site_name"),
        ("name", "publisher"),
        ("name", "application-name"),
    )
    info["author"] = _meta_content(
        ("name", "author"),
        ("property", "article:author"),
    )

    canonical_tag = soup.find("link", attrs={"rel": lambda r: r and "canonical" in [x.lower() for x in (r if isinstance(r, list) else [r])]})
    if canonical_tag and canonical_tag.get("href"):
        info["canonical_url"] = str(canonical_tag["href"]).strip()
    else:
        info["canonical_url"] = original_url

    if not info["publisher"]:
        host = (urlparse(original_url).hostname or "").replace("www.", "")
        info["publisher"] = host

    return info


def _clean_extracted_text(text: str) -> str:
    if not text:
        return ""
    lines = [_WHITESPACE_LINE_RE.sub(" ", ln).strip() for ln in text.replace("\r\n", "\n").splitlines()]
    joined = "\n".join(ln for ln in lines if ln)
    return _MULTI_NEWLINE_RE.sub("\n\n", joined).strip()


def extract_article_snapshot(
    html: str,
    capture: CaptureRecord,
    *,
    source_type: SourceType = "news_article",
    default_unit: str = "",
) -> ExtractedSnapshot:
    """Extract clean article text, dates, provenance, and normalized Arabic/English matching forms."""
    cleaned_html = _strip_wayback_wrappers(html)
    warnings: list[str] = []

    soup = BeautifulSoup(cleaned_html, "lxml")
    for wb_el in soup.select("#wm-ipp-base, #donato, #playback, script, style"):
        if wb_el.name in {"div", "header"} or wb_el.get("id") in {"wm-ipp-base", "donato", "playback"}:
            wb_el.decompose()

    json_ld_meta = _extract_json_ld_metadata(soup)
    html_meta = _extract_html_meta(soup, capture.original_url)

    # Primary extraction: Trafilatura
    body_text = ""
    extraction_method = "trafilatura"
    try:
        traf_text = trafilatura.extract(
            cleaned_html,
            url=capture.original_url,
            include_comments=False,
            include_tables=True,
            favor_precision=True,
            deduplicate=True,
        )
        body_text = _clean_extracted_text(traf_text or "")
    except Exception as exc:
        warnings.append(f"Trafilatura failed: {type(exc).__name__}")

    traf_meta = None
    try:
        traf_meta = trafilatura.extract_metadata(cleaned_html, default_url=capture.original_url)
    except Exception:
        traf_meta = None

    # Fallback: readability-lxml + BeautifulSoup
    if len(body_text) < 80:
        try:
            doc = Document(cleaned_html)
            readable_html = doc.summary(html_partial=True)
            readable_soup = BeautifulSoup(readable_html, "lxml")
            paragraphs = [
                p.get_text(" ", strip=True)
                for p in readable_soup.find_all(["p", "h1", "h2", "h3", "blockquote", "li"])
            ]
            fallback_text = _clean_extracted_text("\n".join(paragraphs))
            if len(fallback_text) > len(body_text):
                body_text = fallback_text
                extraction_method = "readability_lxml"
                if not json_ld_meta.get("title") and doc.short_title():
                    json_ld_meta.setdefault("title", doc.short_title().strip())
        except Exception as exc:
            warnings.append(f"Readability fallback failed: {type(exc).__name__}")

    # Last resort: direct article/main/p extraction via BeautifulSoup
    if len(body_text) < 50:
        container = soup.find("article") or soup.find("main") or soup.body or soup
        paragraphs = [p.get_text(" ", strip=True) for p in container.find_all(["p", "blockquote"])]
        bs_text = _clean_extracted_text("\n".join(paragraphs))
        if len(bs_text) > len(body_text):
            body_text = bs_text
            extraction_method = "beautifulsoup_fallback"

    if not body_text:
        warnings.append("No substantive article body text could be extracted from capture HTML.")

    title = (
        json_ld_meta.get("title")
        or (traf_meta.title.strip() if traf_meta and traf_meta.title else "")
        or html_meta.get("title", "")
    )
    publication_date = (
        json_ld_meta.get("publication_date")
        or html_meta.get("publication_date")
        or (traf_meta.date.strip() if traf_meta and traf_meta.date else "")
        or None
    )
    modification_date = (
        json_ld_meta.get("modification_date")
        or html_meta.get("modification_date")
        or None
    )
    publisher = (
        json_ld_meta.get("publisher")
        or (traf_meta.sitename.strip() if traf_meta and traf_meta.sitename else "")
        or html_meta.get("publisher", "")
    )
    author = (
        json_ld_meta.get("author")
        or (traf_meta.author.strip() if traf_meta and traf_meta.author else "")
        or html_meta.get("author", "")
    )
    canonical_url = html_meta.get("canonical_url") or capture.original_url

    # Prevent headline duplication at the top of extracted body_text (common with <h1> inside <article>)
    if title and body_text:
        lines = body_text.splitlines()
        if lines and normalize_arabic_for_matching(lines[0]) == normalize_arabic_for_matching(title):
            body_text = "\n".join(lines[1:]).strip()

    stat_figures = []
    explicit_notices: list[str] = []
    if source_type == "official_statistics_page":
        fallback_dt = modification_date or publication_date or capture.capture_iso[:10]
        stat_figures, explicit_notices = extract_official_statistics_from_html(
            cleaned_html,
            title=title,
            default_unit=default_unit,
            fallback_date=fallback_dt,
        )
        body_text, stat_figures = merge_stat_figures_into_body(body_text, stat_figures)

    normalized_body = normalize_arabic_for_matching(body_text)
    simhash_hex = compute_simhash_hex(normalized_body or normalize_arabic_for_matching(title))
    lang = detect_language(f"{title}\n{body_text}")

    return ExtractedSnapshot(
        snapshot_id=f"snap_{capture.capture_timestamp}_{capture.capture_id[-6:]}",
        capture_id=capture.capture_id,
        archive_url=capture.archive_url,
        original_url=capture.original_url,
        canonical_url=canonical_url,
        capture_timestamp=capture.capture_timestamp,
        capture_iso=capture.capture_iso,
        publication_date=publication_date,
        modification_date=modification_date,
        publisher=publisher,
        author=author,
        title=title,
        body_text=body_text,
        normalized_body_for_matching=normalized_body,
        language=lang,
        simhash=simhash_hex,
        word_count=len(body_text.split()),
        extraction_method=extraction_method,
        extraction_warnings=warnings,
        source_type=source_type,
        stat_figures=stat_figures,
        explicit_notices=explicit_notices,
    )
