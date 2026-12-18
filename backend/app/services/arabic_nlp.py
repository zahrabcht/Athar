"""Arabic & Bilingual NLP utilities with exact original-text offset preservation."""

from __future__ import annotations

import re
from datetime import datetime, timezone

from app.schemas import LanguageCode

# Arabic Unicode ranges & diacritics
_ARABIC_LETTER_RE = re.compile(r"[\u0621-\u064A\u066E-\u066F\u0671-\u06D3]")
_LATIN_LETTER_RE = re.compile(r"[A-Za-z]")

_DIACRITICS_SET = {
    chr(cp)
    for cp in (
        list(range(0x064B, 0x0660))
        + [0x0670]
        + list(range(0x06D6, 0x06EE))
    )
}
_TATWEEL = "\u0640"

_ALEF_FORMS = {"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا"}
_CHAR_NORMALIZATION_MAP = {
    **_ALEF_FORMS,
    "ى": "ي",
    "ة": "ه",
    "ؤ": "و",
    "ئ": "ي",
    "،": ",",
    "؛": ";",
    "؟": "?",
    "«": '"',
    "»": '"',
    "“": '"',
    "”": '"',
    "‘": "'",
    "’": "'",
    # Arabic-Indic digits (٠-٩)
    "٠": "0",
    "١": "1",
    "٢": "2",
    "٣": "3",
    "٤": "4",
    "٥": "5",
    "٦": "6",
    "٧": "7",
    "٨": "8",
    "٩": "9",
    # Extended Arabic-Indic / Persian digits (۰-۹)
    "۰": "0",
    "۱": "1",
    "۲": "2",
    "۳": "3",
    "۴": "4",
    "۵": "5",
    "۶": "6",
    "۷": "7",
    "۸": "8",
    "۹": "9",
    # Decimal / thousands separators
    "٫": ".",
    "٬": ",",
    "٪": "%",
}

_ARABIC_MONTHS = {
    1: "يناير",
    2: "فبراير",
    3: "مارس",
    4: "أبريل",
    5: "مايو",
    6: "يونيو",
    7: "يوليو",
    8: "أغسطس",
    9: "سبتمبر",
    10: "أكتوبر",
    11: "نوفمبر",
    12: "ديسمبر",
}


def detect_language(text: str) -> LanguageCode:
    """Detect whether text is Arabic, English, mixed, or unknown."""
    if not text or not text.strip():
        return "unknown"
    ar_count = len(_ARABIC_LETTER_RE.findall(text))
    en_count = len(_LATIN_LETTER_RE.findall(text))
    total = ar_count + en_count
    if total == 0:
        return "unknown"
    ar_ratio = ar_count / total
    en_ratio = en_count / total
    if ar_ratio >= 0.70:
        return "ar"
    if en_ratio >= 0.70:
        return "en"
    return "mixed"


def normalize_digits(text: str) -> str:
    """Convert Arabic-Indic and Extended Arabic-Indic digits to ASCII digits for comparison."""
    if not text:
        return ""
    return "".join(
        _CHAR_NORMALIZATION_MAP.get(ch, ch) if ch in "٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٫٬٪" else ch
        for ch in text
    )


def normalize_arabic_for_matching(text: str) -> str:
    """Normalize Arabic diacritics, tatweel, alef forms, digits, and whitespace for matching only.

    Note: NEVER use output as a displayed evidence quote; always preserve original text for evidence.
    """
    if not text:
        return ""
    out: list[str] = []
    prev_space = False
    for ch in text:
        if ch in _DIACRITICS_SET or ch == _TATWEEL:
            continue
        mapped = _CHAR_NORMALIZATION_MAP.get(ch, ch).lower()
        if mapped.isspace():
            if not prev_space and out:
                out.append(" ")
            prev_space = True
        else:
            out.append(mapped)
            prev_space = False
    return "".join(out).strip()


def normalize_with_char_map(original_text: str) -> tuple[str, list[int]]:
    """Return (normalized_text, index_map) mapping each normalized index back to original_text index."""
    if not original_text:
        return "", []
    norm_chars: list[str] = []
    index_map: list[int] = []
    prev_space = False
    for idx, ch in enumerate(original_text):
        if ch in _DIACRITICS_SET or ch == _TATWEEL:
            continue
        mapped = _CHAR_NORMALIZATION_MAP.get(ch, ch).lower()
        if mapped.isspace():
            if not prev_space and norm_chars:
                norm_chars.append(" ")
                index_map.append(idx)
            prev_space = True
        else:
            norm_chars.append(mapped)
            index_map.append(idx)
            prev_space = False

    while norm_chars and norm_chars[-1] == " ":
        norm_chars.pop()
        index_map.pop()

    return "".join(norm_chars), index_map


def split_sentences_with_offsets(text: str) -> list[tuple[str, int, int]]:
    """Split bilingual Arabic/English text into sentences while returning exact (sentence, start, end) offsets."""
    if not text:
        return []

    results: list[tuple[str, int, int]] = []
    n = len(text)
    start = 0
    i = 0

    while i < n:
        ch = text[i]
        is_break = False

        if ch in {"\n", "\r"}:
            is_break = True
        elif ch in {"!", "?", "؟"}:
            is_break = True
        elif ch == ".":
            prev_ch = text[i - 1] if i > 0 else ""
            next_ch = text[i + 1] if i + 1 < n else ""
            # Do not break inside decimal numbers (e.g. 11.4 or ١١.٤) or abbreviations like U.S.
            if prev_ch.isdigit() and next_ch.isdigit():
                is_break = False
            elif i + 1 < n and not next_ch.isspace() and next_ch not in {'"', "'", "»", ")", "]"}:
                is_break = False
            else:
                is_break = True

        if is_break:
            # Consume closing quote/punctuation right after sentence break
            end = i + 1
            while end < n and text[end] in {'"', "'", "»", "”", ")", "]"}:
                end += 1
            raw_slice = text[start:end]
            stripped = raw_slice.strip()
            if stripped:
                leading_ws = len(raw_slice) - len(raw_slice.lstrip())
                trailing_ws = len(raw_slice) - len(raw_slice.rstrip())
                exact_start = start + leading_ws
                exact_end = end - trailing_ws
                results.append((text[exact_start:exact_end], exact_start, exact_end))
            start = end
            i = end
            continue
        i += 1

    if start < n:
        raw_slice = text[start:n]
        stripped = raw_slice.strip()
        if stripped:
            leading_ws = len(raw_slice) - len(raw_slice.lstrip())
            trailing_ws = len(raw_slice) - len(raw_slice.rstrip())
            exact_start = start + leading_ws
            exact_end = n - trailing_ws
            results.append((text[exact_start:exact_end], exact_start, exact_end))

    return results


def tokenize_words_with_offsets(text: str) -> list[tuple[str, int, int]]:
    """Tokenize words/numbers/punctuation preserving exact character spans in original text."""
    pattern = re.compile(r"[\w\u0600-\u06FF.%٪$€£]+|[^\s\w\u0600-\u06FF]")
    return [(m.group(0), m.start(), m.end()) for m in pattern.finditer(text)]


def format_arabic_datetime(iso_str: str) -> str:
    """Format an ISO timestamp into readable Arabic editorial date notation."""
    if not iso_str:
        return ""
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        dt_utc = dt.astimezone(timezone.utc)
        month_name = _ARABIC_MONTHS.get(dt_utc.month, str(dt_utc.month))
        return f"{dt_utc.day} {month_name} {dt_utc.year} · {dt_utc.strftime('%H:%M')} ت.ع"
    except ValueError:
        return iso_str


def format_english_datetime(iso_str: str) -> str:
    """Format an ISO timestamp into readable English editorial date notation."""
    if not iso_str:
        return ""
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        dt_utc = dt.astimezone(timezone.utc)
        return dt_utc.strftime("%d %b %Y at %H:%M UTC")
    except ValueError:
        return iso_str
