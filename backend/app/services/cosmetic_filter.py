"""Cosmetic noise filter and clean content hashing for ATHAR AI story watching.

Separates substantive newsroom edits (numbers, quotes, attributions, headlines, factual passages)
from recurring page chrome churn (ads, live counters, relative timestamps, related links) and minor
typographical / punctuation tweaks (`typo_or_cosmetic`).
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

from bs4 import BeautifulSoup, Tag

from app.schemas import DeterministicChangeCandidate, GroqChangeClassificationSchema
from app.services.arabic_nlp import normalize_arabic_for_matching, normalize_digits

# Token-boundary regexes prevent accidental false matches inside real words (e.g. "headline", "reading").
_AD_CLASS_TOKEN_RE = re.compile(
    r"(?:^|[\s_\-])(?:ad|ads|advert|advertisement|adbox|adslot|adbanner|adunit|"
    r"ad\-slot|ad\-banner|ad\-box|ad\-container|ad\-wrapper|adsbygoogle|sponsored|"
    r"promo|promo\-box|outbrain|taboola|dfp|gpt\-ad|commercial\-unit|"
    r"إعلان|إعلانات|مادة\-إعلانية|محتوى\-ممول)(?:$|[\s_\-])",
    re.IGNORECASE,
)

_COUNTER_CLASS_TOKEN_RE = re.compile(
    r"(?:^|[\s_\-])(?:view\-?count(?:er)?|views\-?count(?:er)?|read\-?count(?:er)?|"
    r"share\-?count(?:er)?|comment\-?count(?:er)?|comments\-?count(?:er)?|likes?\-?count(?:er)?|"
    r"visitor\-?count(?:er)?|hit\-?count(?:er)?|live\-?counter|social\-?counts?|"
    r"عدد\-المشاهدات|المشاهدات|التعليقات|مشاركات)(?:$|[\s_\-])",
    re.IGNORECASE,
)

_RELATED_CLASS_TOKEN_RE = re.compile(
    r"(?:^|[\s_\-])(?:related|related\-links|related\-articles|related\-stories|related\-news|"
    r"recommended|trending|most\-read|also\-read|read\-more|more\-stories|sidebar|widget|"
    r"newsletter\-box|مواضيع\-ذات\-صلة|أخبار\-ذات\-صلة|اقرأ\-أيضا|الأكثر\-قراءة|شاهد\-أيضا|ذات\-صلة)(?:$|[\s_\-])",
    re.IGNORECASE,
)

_TIMESTAMP_CLASS_TOKEN_RE = re.compile(
    r"(?:^|[\s_\-])(?:live\-clock|server\-time|relative\-time|time\-ago|last\-fetched|"
    r"page\-rendered\-at|current\-time|ticker\-time|clock\-widget|live\-timestamp|"
    r"meta\-updated|التوقيت\-الحي|آخر\-تحديث\-تلقائي)(?:$|[\s_\-])",
    re.IGNORECASE,
)

# Text-line noise signatures stripped before clean content hashing
_NOISE_LINE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"^\s*(?:\[?advertisement\]?|\[?ad\]?|sponsored(?:\s+content)?|إعلان(?:\s+مم[وّ]ل)?|مادة\s+إعلانية|محتوى\s+ممول)\s*[:\-–|]?", re.IGNORECASE),
    re.compile(r"^\s*[\d,\.٬٠-٩]+\s+(?:views?|reads?|readers?|comments?|shares?|likes?|reactions?|مشاهدة|مشاهدات|قراءة|تعليق(?:اً|ات)?|مشاركة|إعجاب)\s*$", re.IGNORECASE),
    re.compile(r"^\s*(?:views?|reads?|comments?|shares?|visitors?\s+online|عدد\s+المشاهدات|المشاهدات|التعليقات)\s*[:：]\s*[\d,\.٬٠-٩]+\s*$", re.IGNORECASE),
    re.compile(r"^\s*(?:updated|refreshed|rendered|last\s+(?:checked|viewed|updated)|server\s+time)\s*(?:[:：]|\s)\s*(?:\d+\s+(?:sec|second|min|minute|hour|day)s?\s+ago|just\s+now|today|\d{1,2}:\d{2}(?::\d{2})?(?:\s*(?:utc|gmt|ast|am|pm))?.*)\s*$", re.IGNORECASE),
    re.compile(r"^\s*(?:آخر\s+تحديث|تم\s+التحديث|التوقيت\s+الحالي|منذ)\s*[:：]?\s*(?:منذ\s+)?[\d٠-٩]+\s+(?:ثانية|ثوانٍ?|دقيقة|دقائق|ساعة|ساعات|يوم|أيام).*$", re.IGNORECASE),
    re.compile(r"^\s*(?:منذ|قبل)\s+[\d٠-٩]+\s+(?:ثانية|ثوانٍ?|دقيقة|دقائق|ساعة|ساعات|دقيقةً|لحظات)\s*$", re.IGNORECASE),
    re.compile(r"^\s*(?:related(?:\s+(?:links|articles|stories|reads))?|read\s+also|recommended(?:\s+for\s+you)?|trending\s+now|most\s+read|اقرأ\s+أيضاً|اقرأ\s+ايضا|مواضيع\s+ذات\s+صلة|أخبار\s+ذات\s+صلة|الأكثر\s+قراءة)\s*[:：]?\s*$", re.IGNORECASE),
)

_RELATED_HEADING_RE = re.compile(
    r"^\s*(?:related(?:\s+(?:links|articles|stories))?|read\s+also|recommended|most\s+read|trending|اقرأ\s+أيضاً|مواضيع\s+ذات\s+صلة|أخبار\s+ذات\s+صلة|الأكثر\s+قراءة)\s*$",
    re.IGNORECASE,
)

_SOFT_404_RE = re.compile(
    r"(?:\b404\b|\b410\b|page\s+not\s+found|article\s+(?:not\s+found|was\s+removed|has\s+been\s+deleted)|"
    r"content\s+(?:unavailable|removed)|story\s+no\s+longer\s+available|"
    r"الصفحة\s+غير\s+موجودة|المقال\s+غير\s+موجود|تم\s+حذف\s+(?:المقال|الخبر)|عذراً،?\s*الصفحة\s+غير\s+متاحة)",
    re.IGNORECASE,
)

_NEGATION_TOKENS = {
    "no", "not", "never", "none", "neither", "nor", "without", "cannot", "cant",
    "لا", "لم", "لن", "ليس", "ليست", "غير", "دون", "بدون", "عدم",
}

_PUNCT_ONLY_RE = re.compile(r"[\s\.,;:!?\"'«»“”‘’()\[\]{}،؛؟\-–—_+/\\|]+")


@dataclass(frozen=True)
class FilteredHtmlResult:
    cleaned_html: str
    removed_categories: list[str]
    removed_elements_count: int


def _contains_primary_story(tag: Tag) -> bool:
    """Never strip an outer wrapper that contains the main <article> / <main> or <h1>."""
    if tag.name in {"html", "body", "main", "article", "h1"}:
        return True
    return tag.find(["article", "main", "h1"]) is not None


def _attr_blob(tag: Tag) -> str:
    parts: list[str] = []
    for key in ("id", "role", "aria-label", "data-testid", "data-component", "data-role"):
        val = tag.get(key)
        if val:
            parts.append(" ".join(val) if isinstance(val, list) else str(val))
    cls = tag.get("class")
    if cls:
        parts.append(" ".join(cls) if isinstance(cls, list) else str(cls))
    return " ".join(parts)


def strip_cosmetic_noise_html(html: str) -> FilteredHtmlResult:
    """Remove ads, view/comment counters, related links, sidebars, and relative timestamps from HTML."""
    if not html or not html.strip():
        return FilteredHtmlResult(cleaned_html=html or "", removed_categories=[], removed_elements_count=0)

    soup = BeautifulSoup(html, "lxml")
    categories_hit: list[str] = []
    removed_count = 0

    def _drop(tag: Tag, category: str) -> None:
        nonlocal removed_count
        if _contains_primary_story(tag):
            return
        if category not in categories_hit:
            categories_hit.append(category)
        tag.decompose()
        removed_count += 1

    # Pass 1: Explicit semantic chrome containers & ad slots
    for tag in list(soup.find_all(True)):
        if tag.decomposed or tag.name is None:
            continue
        blob = _attr_blob(tag)

        # Ad attributes or classes
        if (
            tag.name == "ins"
            or tag.has_attr("data-ad")
            or tag.has_attr("data-ad-slot")
            or tag.has_attr("data-ad-unit")
            or (blob and _AD_CLASS_TOKEN_RE.search(blob))
        ):
            _drop(tag, "ads")
            continue

        # View/share/comment counters
        if blob and _COUNTER_CLASS_TOKEN_RE.search(blob):
            _drop(tag, "counters")
            continue

        # Related-articles blocks, navigation & sidebars
        if tag.name in {"aside", "nav", "footer"} or (blob and _RELATED_CLASS_TOKEN_RE.search(blob)):
            _drop(tag, "related_links")
            continue

        # Volatile clock / relative timestamp widgets
        if (tag.name == "time" and (tag.has_attr("data-relative") or tag.has_attr("data-live"))) or (
            blob and _TIMESTAMP_CLASS_TOKEN_RE.search(blob)
        ):
            _drop(tag, "volatile_timestamps")
            continue

    # Pass 2: Small leaf containers whose plain text is clearly boilerplate noise
    for tag in list(soup.find_all(["div", "p", "span", "small", "section", "ul"])):
        if tag.decomposed or _contains_primary_story(tag):
            continue
        text = tag.get_text(" ", strip=True)
        if not text or len(text) > 180:
            continue
        # Related section box triggered by heading
        heading = tag.find(["h2", "h3", "h4", "strong"])
        if heading and _RELATED_HEADING_RE.match(heading.get_text(" ", strip=True)):
            _drop(tag, "related_links")
            continue
        for idx, pat in enumerate(_NOISE_LINE_PATTERNS):
            if pat.match(text):
                cat = "ads" if idx == 0 else ("counters" if idx in {1, 2} else ("volatile_timestamps" if idx in {3, 4, 5} else "related_links"))
                _drop(tag, cat)
                break

    return FilteredHtmlResult(
        cleaned_html=str(soup),
        removed_categories=categories_hit,
        removed_elements_count=removed_count,
    )


def clean_extracted_text_for_hash(title: str, body_text: str) -> str:
    """Strip residual boilerplate/timestamp/counter lines while preserving all real article sentences."""
    lines_out: list[str] = []
    title_clean = (title or "").strip()
    if title_clean:
        lines_out.append(title_clean)

    for raw_line in (body_text or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if any(pat.match(line) for pat in _NOISE_LINE_PATTERNS):
            continue
        lines_out.append(line)

    return "\n".join(lines_out).strip()


def compute_text_hash(title: str, body_text: str) -> str:
    """Compute a deterministic SHA-256 digest over noise-filtered, script-normalized article text."""
    clean = clean_extracted_text_for_hash(title, body_text)
    normalized = normalize_arabic_for_matching(clean)
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def compute_raw_hash(raw_bytes: bytes) -> str:
    """Compute exact SHA-256 digest of raw response bytes (used to detect noise-only churn)."""
    return hashlib.sha256(raw_bytes or b"").hexdigest()


def looks_like_deleted_or_error_page(status_code: int, title: str, body_text: str) -> tuple[bool, str]:
    """Detect both hard HTTP 404/410 deletions and soft-404 removed-article stubs."""
    if status_code in {404, 410}:
        return True, f"HTTP {status_code}"
    combined = f"{title or ''}\n{body_text or ''}".strip()
    words = combined.split()
    if len(words) < 40 and _SOFT_404_RE.search(combined):
        return True, "Soft-404 or removed-article stub detected"
    return False, ""


def is_typo_or_cosmetic_only(
    cand: DeterministicChangeCandidate,
    classification: GroqChangeClassificationSchema,
) -> bool:
    """Verify whether a detected candidate is truly minor typo/punctuation/cosmetic noise.

    Never marks numeric, quote, attribution, headline, negation, or substantive multi-word edits
    as cosmetic.
    """
    if classification.change_type == "typo_or_cosmetic":
        # Guard against misclassified substantive factual flips
        norm_before_digits = normalize_digits(cand.before_text)
        norm_after_digits = normalize_digits(cand.after_text)
        if re.findall(r"\d+(?:[.,]\d+)?", norm_before_digits) != re.findall(
            r"\d+(?:[.,]\d+)?", norm_after_digits
        ):
            return False
        if cand.deterministic_kind in {"numeric", "quote", "attribution", "headline"}:
            return False
        toks_a = {t.lower() for t in normalize_arabic_for_matching(cand.before_text).split()}
        toks_b = {t.lower() for t in normalize_arabic_for_matching(cand.after_text).split()}
        if (toks_a & _NEGATION_TOKENS) != (toks_b & _NEGATION_TOKENS):
            return False
        return True

    # Also treat punctuation-only / pure whitespace differences if deterministic classifier returned uncertain
    if classification.change_type == "uncertain":
        stripped_a = _PUNCT_ONLY_RE.sub("", normalize_arabic_for_matching(cand.before_text))
        stripped_b = _PUNCT_ONLY_RE.sub("", normalize_arabic_for_matching(cand.after_text))
        if stripped_a and stripped_a == stripped_b:
            return True

    return False
