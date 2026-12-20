"""Structured table & headline-figure extractor, numeric comparator, and notice classifier
for 'official_statistics_page' sources.

Follows strict evidentiary rules:
- Extracts quantitative figures and units from HTML tables and headline KPI blocks.
- Preserves exact verbatim excerpts and character offsets.
- Marks 'correction' or 'revision' ONLY when explicit wording on the page itself says so;
  otherwise marks strictly 'changed'.
"""

from __future__ import annotations

import hashlib
import re
from difflib import SequenceMatcher
from typing import Literal

from bs4 import BeautifulSoup, Tag

from app.schemas import (
    DeterministicChangeCandidate,
    ExtractedSnapshot,
    RevisionLabel,
    StatFigure,
    StatisticalChangeHighlight,
)
from app.services.arabic_nlp import (
    normalize_arabic_for_matching,
    normalize_digits,
    tokenize_words_with_offsets,
)

_NUM_VALUE_RE = re.compile(
    r"(?P<sign>[+\-−]?)\s*\(?(?P<num>\d[\d,٬\s]*?(?:[.,٫]\d+)?|\d+(?:[.,٫]\d+)?)\)?",
)
_PURE_YEAR_RE = re.compile(r"^(?:19\d{2}|20\d{2}|14\d{2})$")

# Trailing / attached footnote markers like "(r)", "[1]", "*", "†", "(م)"
_FOOTNOTE_SUFFIX_RE = re.compile(
    r"(?:\s*(?:\((?P<p>[a-zA-Z*†‡§\u0621-\u064A]{1,4}|\d{1,2})\)|\[(?P<b>[a-zA-Z0-9*†‡]{1,4})\]|(?P<s>[*†‡§]+))\s*)+$"
)
_PAREN_CONTENT_RE = re.compile(r"\(([^()]{1,60})\)")
_UNIT_LABEL_LINE_RE = re.compile(
    r"(?:unit|units|expressed in|in)\s*[:：]\s*([^\n.;|()]{2,45})",
    re.IGNORECASE,
)
_AR_UNIT_LABEL_LINE_RE = re.compile(
    r"(?:الوحدة|بـ)\s*[:：]\s*([^\n.;|()]{2,45})"
)

# Ordered longest/most-specific first so compound units beat single tokens
_UNIT_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bpercentage\s+points?\b|\bp\.?p\.?\b", re.I), "percentage points"),
    (re.compile(r"\bbasis\s+points?\b|\bbps\b", re.I), "bps"),
    (re.compile(r"\bSAR\s+billions?\b|\bbillion\s+SAR\b", re.I), "SAR billion"),
    (re.compile(r"\bSAR\s+millions?\b|\bmillion\s+SAR\b", re.I), "SAR million"),
    (re.compile(r"\bSAR\s+thousands?\b|\bthousand\s+SAR\b", re.I), "SAR thousand"),
    (re.compile(r"\bUSD\s+billions?\b|\bbillion\s+USD\b", re.I), "USD billion"),
    (re.compile(r"\bUSD\s+millions?\b|\bmillion\s+USD\b", re.I), "USD million"),
    (re.compile(r"مليار\s+ريال(?:\s+سعودي)?"), "مليار ريال"),
    (re.compile(r"مليون\s+ريال(?:\s+سعودي)?"), "مليون ريال"),
    (re.compile(r"ألف\s+ريال(?:\s+سعودي)?"), "ألف ريال"),
    (re.compile(r"مليار\s+دولار"), "مليار دولار"),
    (re.compile(r"مليون\s+دولار"), "مليون دولار"),
    (re.compile(r"نقطة\s+مئوية|نقاط\s+مئوية"), "نقطة مئوية"),
    (re.compile(r"نقطة\s+أساس"), "نقطة أساس"),
    (re.compile(r"ألف\s+طن"), "ألف طن"),
    (re.compile(r"ألف\s+برميل"), "ألف برميل"),
    (re.compile(r"ألف\s+نسمة"), "ألف نسمة"),
    (re.compile(r"مليون\s+نسمة"), "مليون نسمة"),
    (re.compile(r"ريال\s+سعودي|ريال"), "ريال"),
    (re.compile(r"\bSAR\b|ر\.س"), "SAR"),
    (re.compile(r"\bUSD\b|\$"), "USD"),
    (re.compile(r"دولار"), "دولار"),
    (re.compile(r"€"), "EUR"),
    (re.compile(r"£"), "GBP"),
    (re.compile(r"[%٪]|(?:\bpercent\b)|(?:في\s+المائة|بالمئة|بالمائة)", re.I), "%"),
    (re.compile(r"\bindex\s+points?\b", re.I), "index points"),
    (re.compile(r"\bmetric\s+tons?\b|\btonnes?\b|\btons?\b", re.I), "tons"),
    (re.compile(r"\bbarrels?\b", re.I), "barrels"),
    (re.compile(r"\bGWh\b|\bMWh\b|\bkWh\b", re.I), "kWh/MWh/GWh"),
    (re.compile(r"\bbillions?\b", re.I), "billion"),
    (re.compile(r"\bmillions?\b", re.I), "million"),
    (re.compile(r"\bthousands?\b", re.I), "thousand"),
    (re.compile(r"مليار"), "مليار"),
    (re.compile(r"مليون"), "مليون"),
    (re.compile(r"ألف|آلاف"), "ألف"),
    (re.compile(r"طن"), "طن"),
    (re.compile(r"برميل"), "برميل"),
    (re.compile(r"نقطة"), "نقطة"),
]

_PERIOD_RE = re.compile(
    r"(?:"
    r"\bQ[1-4]\s*(?:19\d{2}|20\d{2})\b"
    r"|\b(?:19\d{2}|20\d{2})\s*-?\s*Q[1-4]\b"
    r"|\b(?:19\d{2}|20\d{2})-(?:0[1-9]|1[0-2])(?:-(?:0[1-9]|[12]\d|3[01]))?\b"
    r"|\b(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\s+(?:19\d{2}|20\d{2})\b"
    r"|(?:الربع\s+(?:الأول|الثاني|الثالث|الرابع)\s*(?:19\d{2}|20\d{2})?)"
    r"|(?:يناير|فبراير|مارس|أبريل|ابريل|مايو|يونيو|يوليو|أغسطس|اغسطس|سبتمبر|أكتوبر|اكتوبر|نوفمبر|ديسمبر)\s+(?:19\d{2}|20\d{2}|[٠-٩]{4})"
    r"|\b(?:19\d{2}|20\d{2})\b"
    r")",
    re.IGNORECASE,
)

_NOTICE_CLASS_RE = re.compile(
    r"(?:notice|errat|correct|revis|clarif|alert|banner|footnote|note|methodology|update|تنويه|تصحيح|مراجعة|تعديل|ملحوظة|هامش)",
    re.I,
)
_KPI_CLASS_RE = re.compile(
    r"(?:kpi|stat|metric|figure|headline|highlight|indicator|summary|callout|snapshot|number|value|key-fig|banner)",
    re.I,
)
_CHROME_CLASS_RE = re.compile(
    r"(?:nav|menu|breadcrumb|footer|copyright|cookie|sidebar|social|share|pagination|pager)",
    re.I,
)

# Explicit page wording rules for 'correction' vs 'revision' (never inferred silently)
_CORRECTION_EN_RE = re.compile(
    r"\b(?:corrections?|corrected|erratum|errata|corrigend(?:um|a)|rectified|rectification)\b",
    re.IGNORECASE,
)
_CORRECTION_EN_NEG_RE = re.compile(
    r"\b(?:no|not\s+a|without)\s+(?:corrections?|erratum|errata)\b",
    re.IGNORECASE,
)
_REVISION_EN_RE = re.compile(
    r"\b(?:revisions?|revised|revise|restated|restatement|re-?estimated)\b",
    re.IGNORECASE,
)
_REVISION_EN_NEG_RE = re.compile(
    r"\b(?:no|not\s+a|without)\s+(?:revisions?)\b",
    re.IGNORECASE,
)

# Normalized Arabic patterns (matched AFTER normalize_arabic_for_matching where ة->ه and digits normalized)
_CORRECTION_AR_RE = re.compile(
    r"(?<![\u0621-\u064A])(?:تصحيح(?:ات|ا)?|صحح(?:ت|نا)?|تم\s+تصحيح|جري\s+تصحيح|تصويب(?:ات|ا)?|استدراك|تعديل\s+خطا|خطا\s+مطبعي)(?![\u0621-\u064A])"
)
_CORRECTION_AR_NEG_RE = re.compile(
    r"(?<![\u0621-\u064A])(?:لا\s+يوجد\s+تصحيح|دون\s+تصحيح|ليس\s+تصحيحا)(?![\u0621-\u064A])"
)
_REVISION_AR_RE = re.compile(
    r"(?<![\u0621-\u064A])(?:مراجع(?:ه|ات)?|تمت\s+مراجعه|اعيدت\s+مراجعه|تقديرات\s+مراجعه|بيانات\s+مراجعه|ارقام\s+مراجعه|معدله\s+وفق\s+المراجعه)(?![\u0621-\u064A])"
)
_REVISION_AR_NEG_RE = re.compile(
    r"(?<![\u0621-\u064A])(?:لا\s+توجد\s+مراجعه|دون\s+مراجعه|ليست\s+مراجعه)(?![\u0621-\u064A])"
)

_NOTICE_SENTENCE_SPLIT_RE = re.compile(r"(?<=[\.\!\؟\n;؛])\s+|\n+")


def _strip_footnote_markers(raw: str) -> tuple[str, list[str]]:
    text = (raw or "").strip()
    markers: list[str] = []
    # Peel trailing footnote markers cleanly without touching negative signs or units like "(SAR)"
    while True:
        m = _FOOTNOTE_SUFFIX_RE.search(text)
        if not m:
            break
        tok = (m.group("p") or m.group("b") or m.group("s") or "").strip()
        # Only treat paren tokens as footnote if short (<=3 chars) & lowercase/digit/arabic-single or symbol
        if m.group("p") and not (
            re.fullmatch(r"[a-z]{1,2}|[rpce]|\d{1,2}|[*†‡§]|[\u0621-\u064A]", tok)
        ):
            break
        if tok:
            markers.insert(0, tok)
        text = text[: m.start()].strip()
    return text, markers


def parse_numeric_value(raw: str) -> float | None:
    """Parse an Arabic-Indic, Extended Arabic-Indic, or Western number cleanly."""
    cleaned, _ = _strip_footnote_markers(raw)
    if not cleaned:
        return None
    norm = normalize_digits(cleaned)
    # Strip spaces inside numbers like "1 250.5"
    m = re.search(r"([+\-−]?)\s*(?:\((\d[\d,\s]*(?:\.\d+)?)\)|(\d[\d,\s]*(?:\.\d+)?))", norm)
    if not m:
        return None
    sign = m.group(1) or ""
    is_paren_neg = m.group(2) is not None and "(" in norm and ")" in norm
    num_str = (m.group(2) or m.group(3) or "").replace(" ", "")
    if not num_str:
        return None
    # Distinguish grouped thousands commas (1,250 / 1,250,000) vs decimal comma
    if "," in num_str and "." not in num_str:
        if re.fullmatch(r"\d{1,3}(?:,\d{3})+", num_str):
            num_str = num_str.replace(",", "")
        elif num_str.count(",") == 1:
            num_str = num_str.replace(",", ".")
        else:
            num_str = num_str.replace(",", "")
    else:
        num_str = num_str.replace(",", "")

    try:
        val = float(num_str)
    except ValueError:
        return None
    if sign in {"-", "−"} or is_paren_neg:
        val = -abs(val)
    return val


def extract_unit_from_text(text: str) -> str:
    """Extract canonical unit token from cell, column header, row label, or table caption."""
    if not text:
        return ""
    norm = normalize_digits(text)
    m_lbl = _UNIT_LABEL_LINE_RE.search(norm) or _AR_UNIT_LABEL_LINE_RE.search(text)
    if m_lbl:
        candidate = m_lbl.group(1).strip(" .,:;")
        if candidate and not _PURE_YEAR_RE.fullmatch(candidate):
            for pat, canonical in _UNIT_PATTERNS:
                if pat.search(candidate):
                    return canonical
            return candidate[:40]

    for pat, canonical in _UNIT_PATTERNS:
        if pat.search(norm):
            # Guard bare 'kWh/MWh/GWh' canonical so exact casing is preserved
            if canonical == "kWh/MWh/GWh":
                exact = pat.search(norm)
                return exact.group(0) if exact else "kWh"
            return canonical

    # Check parenthetical hints inside headers like "Index (points)" or "(Index 2018=100)"
    for inner in _PAREN_CONTENT_RE.findall(norm):
        s = inner.strip()
        if s and len(s) <= 32 and not _PURE_YEAR_RE.fullmatch(s) and s.lower() not in {"r", "p", "e", "preliminary", "revised"}:
            if any(ch.isalpha() or "\u0600" <= ch <= "\u06FF" or ch == "%" for ch in s):
                return s
    return ""


def _resolve_unit_hierarchy(
    raw_value: str,
    col_label: str,
    row_label: str,
    table_title: str,
    table_notes: str,
    default_unit: str = "",
) -> str:
    for candidate in (raw_value, col_label, row_label, table_title, table_notes):
        u = extract_unit_from_text(candidate)
        if u:
            return u
    return (default_unit or "").strip()


def extract_reference_period(text: str) -> str:
    """Extract statistical reference period (e.g. 'Q1 2024', 'May 2025', '2024') cleanly."""
    if not text:
        return ""
    norm = normalize_digits(text)
    m = _PERIOD_RE.search(norm)
    return m.group(0).strip() if m else ""


def _is_chrome_element(tag: Tag) -> bool:
    for node in [tag, *tag.parents]:
        if not isinstance(node, Tag):
            continue
        if node.name in {"nav", "footer", "aside"}:
            # Allow <tfoot> inside <table>
            return True
        cls_id = " ".join(
            [*(node.get("class") or []), str(node.get("id") or ""), str(node.get("role") or "")]
        )
        if _CHROME_CLASS_RE.search(cls_id) and node.name != "body":
            return True
    return False


def _expand_table_grid(rows: list[Tag]) -> list[list[tuple[str, bool]]]:
    """Expand HTML table rows into a dense 2D matrix resolving colspan/rowspan."""
    grid: list[list[tuple[str, bool] | None]] = []
    for r_idx, tr in enumerate(rows):
        while len(grid) <= r_idx:
            grid.append([])
        cells = tr.find_all(["th", "td"], recursive=False)
        c_idx = 0
        for cell in cells:
            while c_idx < len(grid[r_idx]) and grid[r_idx][c_idx] is not None:
                c_idx += 1
            txt = re.sub(r"\s+", " ", cell.get_text(" ", strip=True)).strip()
            is_hdr = cell.name == "th"
            try:
                rowspan = max(1, min(20, int(cell.get("rowspan") or 1)))
            except (TypeError, ValueError):
                rowspan = 1
            try:
                colspan = max(1, min(20, int(cell.get("colspan") or 1)))
            except (TypeError, ValueError):
                colspan = 1

            for dr in range(rowspan):
                target_r = r_idx + dr
                while len(grid) <= target_r:
                    grid.append([])
                while len(grid[target_r]) < c_idx + colspan:
                    grid[target_r].append(None)
                for dc in range(colspan):
                    if grid[target_r][c_idx + dc] is None:
                        grid[target_r][c_idx + dc] = (txt, is_hdr)
            c_idx += colspan

    max_cols = max((len(r) for r in grid), default=0)
    normalized: list[list[tuple[str, bool]]] = []
    for r in grid:
        row_out = [cell if cell is not None else ("", False) for cell in r]
        while len(row_out) < max_cols:
            row_out.append(("", False))
        normalized.append(row_out)
    return normalized


def _infer_table_title(table: Tag) -> str:
    cap = table.find("caption")
    if cap:
        t = re.sub(r"\s+", " ", cap.get_text(" ", strip=True)).strip()
        if t:
            return t[:180]
    if table.get("aria-label"):
        t = str(table["aria-label"]).strip()
        if t:
            return t[:180]
    # Look backwards up to a few sibling/parent headings
    prev = table.find_previous(["h1", "h2", "h3", "h4", "h5"])
    if prev and not _is_chrome_element(prev):
        # Ensure heading isn't separated by another <table>
        if prev.find_next("table") is table:
            t = re.sub(r"\s+", " ", prev.get_text(" ", strip=True)).strip()
            if t:
                return t[:180]
    return ""


def _extract_tables_figures(
    soup: BeautifulSoup,
    *,
    default_unit: str = "",
    fallback_date: str = "",
) -> tuple[list[StatFigure], dict[str, str], list[str]]:
    figures: list[StatFigure] = []
    table_notes_map: dict[str, str] = {}
    notices: list[str] = []

    for tbl_idx, table in enumerate(soup.find_all("table")):
        if _is_chrome_element(table):
            continue
        table_title = _infer_table_title(table)

        # Collect table footer / nearby unit or revision notes
        note_chunks: list[str] = []
        tfoot = table.find("tfoot")
        if tfoot:
            txt = re.sub(r"\s+", " ", tfoot.get_text(" ", strip=True)).strip()
            if txt:
                note_chunks.append(txt)
                notices.append(txt)
        # Adjacent note paragraph right after </table>
        nxt = table.find_next_sibling(["p", "div", "small", "ul"])
        if nxt and not _is_chrome_element(nxt):
            nxt_cls = " ".join(nxt.get("class") or [])
            nxt_txt = re.sub(r"\s+", " ", nxt.get_text(" ", strip=True)).strip()
            if nxt_txt and len(nxt_txt) < 420 and (
                _NOTICE_CLASS_RE.search(nxt_cls)
                or re.search(r"^(?:note|notes|source|r\s*[:=]|[*†]|ملاحظة|تنويه|المصدر|تصحيح|مراجعة)", nxt_txt, re.I)
            ):
                note_chunks.append(nxt_txt)
                notices.append(nxt_txt)
        table_notes = " | ".join(note_chunks)
        table_notes_map[f"tbl_{tbl_idx}"] = table_notes

        thead = table.find("thead")
        if thead:
            header_rows_raw = thead.find_all("tr", recursive=False)
            tbody_list = table.find_all("tbody", recursive=False)
            if tbody_list:
                body_rows_raw = [tr for tb in tbody_list for tr in tb.find_all("tr", recursive=False)]
            else:
                body_rows_raw = [
                    tr for tr in table.find_all("tr", recursive=False) if tr.parent is not thead
                ]
        else:
            all_rows = table.find_all("tr", recursive=False)
            if not all_rows and table.find("tbody"):
                all_rows = table.find("tbody").find_all("tr", recursive=False)
            header_rows_raw = []
            body_rows_raw = []
            in_header = True
            for tr in all_rows:
                ths = tr.find_all("th", recursive=False)
                tds = tr.find_all("td", recursive=False)
                if in_header and ths and not tds:
                    header_rows_raw.append(tr)
                elif in_header and not header_rows_raw and tr is all_rows[0]:
                    # Check if row 0 contains mostly non-numeric header labels
                    cells_txt = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"], recursive=False)]
                    non_num = sum(1 for c in cells_txt if c and parse_numeric_value(c) is None or _PURE_YEAR_RE.fullmatch(normalize_digits(c.strip())))
                    if cells_txt and non_num >= max(1, len(cells_txt) - 1):
                        header_rows_raw.append(tr)
                    else:
                        in_header = False
                        body_rows_raw.append(tr)
                else:
                    in_header = False
                    body_rows_raw.append(tr)

        if not body_rows_raw:
            continue

        hdr_grid = _expand_table_grid(header_rows_raw) if header_rows_raw else []
        body_grid = _expand_table_grid(body_rows_raw)
        num_cols = max(
            max((len(r) for r in hdr_grid), default=0),
            max((len(r) for r in body_grid), default=0),
        )
        col_headers: list[str] = []
        for c in range(num_cols):
            parts: list[str] = []
            for r in hdr_grid:
                val = r[c][0].strip() if c < len(r) else ""
                if val and (not parts or parts[-1] != val):
                    parts.append(val)
            col_headers.append(" · ".join(parts))

        for r_idx, row in enumerate(body_grid):
            # Collect stub/row label columns (explicit <th> or leading non-numeric cells)
            stub_cols: set[int] = set()
            row_labels: list[str] = []
            for c_idx, (cell_txt, is_hdr) in enumerate(row):
                if is_hdr and cell_txt:
                    stub_cols.add(c_idx)
                    row_labels.append(cell_txt)
            if not stub_cols:
                # Leftmost column(s) before first non-year data number
                for c_idx, (cell_txt, _) in enumerate(row):
                    val = parse_numeric_value(cell_txt)
                    is_year = bool(_PURE_YEAR_RE.fullmatch(normalize_digits(cell_txt.strip())))
                    if val is None or is_year:
                        if cell_txt:
                            stub_cols.add(c_idx)
                            row_labels.append(cell_txt)
                    else:
                        break
                if not row_labels and row and row[0][0]:
                    stub_cols.add(0)
                    row_labels.append(row[0][0])

            metric_label = " · ".join(row_labels).strip() or f"Row {r_idx + 1}"

            for c_idx, (raw_cell, is_hdr) in enumerate(row):
                if c_idx in stub_cols:
                    continue
                cell_text = raw_cell.strip()
                if not cell_text:
                    continue
                num_val = parse_numeric_value(cell_text)
                if num_val is None:
                    continue
                col_label = col_headers[c_idx] if c_idx < len(col_headers) else f"Column {c_idx + 1}"
                stripped_val, fn_markers = _strip_footnote_markers(cell_text)
                # Guard: ignore standalone year in a column header/date cell if column explicitly says Year/Date
                if _PURE_YEAR_RE.fullmatch(normalize_digits(stripped_val)) and re.search(r"year|date|period|السنة|التاريخ", f"{col_label} {metric_label}", re.I):
                    continue

                unit = _resolve_unit_hierarchy(
                    cell_text, col_label, metric_label, table_title, table_notes, default_unit
                )
                ref_period = (
                    extract_reference_period(col_label)
                    or extract_reference_period(metric_label)
                    or extract_reference_period(table_title)
                )
                prefix = f"[Table: {table_title}] " if table_title else "[Table] "
                unit_suffix = f" ({unit})" if unit and unit.lower() not in stripped_val.lower() else ""
                excerpt = f"{prefix}{metric_label} | {col_label}: {cell_text}{unit_suffix}".strip()

                fig_seed = f"table|{tbl_idx}|{table_title}|{metric_label}|{col_label}|{c_idx}|{r_idx}"
                figures.append(
                    StatFigure(
                        figure_id=f"fig_{hashlib.blake2b(fig_seed.encode('utf-8'), digest_size=6).hexdigest()}",
                        location_kind="table",
                        metric_label=metric_label,
                        column_label=col_label,
                        table_title=table_title or f"Table {tbl_idx + 1}",
                        raw_value=cell_text,
                        numeric_value=num_val,
                        unit=unit,
                        reference_date=ref_period,
                        footnote_markers=fn_markers,
                        local_note=table_notes,
                        context_excerpt=excerpt,
                    )
                )

    return figures, table_notes_map, notices


def _extract_headline_figures(
    soup: BeautifulSoup,
    *,
    title: str,
    table_metric_norms: set[str],
    default_unit: str = "",
    fallback_date: str = "",
) -> list[StatFigure]:
    figures: list[StatFigure] = []
    seen_keys: set[tuple[str, float]] = set()

    def _add_candidate(metric: str, raw_val: str, context: str) -> None:
        num_val = parse_numeric_value(raw_val)
        if num_val is None:
            return
        stripped_val, fn_markers = _strip_footnote_markers(raw_val)
        if _PURE_YEAR_RE.fullmatch(normalize_digits(stripped_val)):
            return
        unit = extract_unit_from_text(raw_val) or extract_unit_from_text(metric) or extract_unit_from_text(context) or default_unit
        if not unit and _PURE_YEAR_RE.fullmatch(normalize_digits(stripped_val)):
            return
        clean_metric = re.sub(r"\s+", " ", metric).strip(" :：-–—|")[:140]
        if not clean_metric or len(clean_metric) < 2:
            return
        norm_metric = normalize_arabic_for_matching(clean_metric)
        if (norm_metric, num_val) in seen_keys:
            return
        # Avoid duplicate KPI card if identical metric+value was already covered identically as top headline
        seen_keys.add((norm_metric, num_val))

        ref_period = extract_reference_period(context) or extract_reference_period(clean_metric)
        excerpt = re.sub(r"\s+", " ", context).strip()[:280]
        seed = f"headline|{norm_metric}|{raw_val}"
        figures.append(
            StatFigure(
                figure_id=f"fig_{hashlib.blake2b(seed.encode('utf-8'), digest_size=6).hexdigest()}",
                location_kind="headline_figure",
                metric_label=clean_metric,
                column_label="",
                table_title="",
                raw_value=raw_val.strip(),
                numeric_value=num_val,
                unit=unit,
                reference_date=ref_period,
                footnote_markers=fn_markers,
                context_excerpt=excerpt,
            )
        )

    # 1. Definition lists <dl> (<dt> metric -> <dd> value)
    for dl in soup.find_all("dl"):
        if _is_chrome_element(dl) or dl.find_parent("table"):
            continue
        for dt in dl.find_all("dt"):
            dd = dt.find_next_sibling("dd")
            if not dd:
                continue
            metric = dt.get_text(" ", strip=True)
            val_txt = dd.get_text(" ", strip=True)
            if parse_numeric_value(val_txt) is not None:
                _add_candidate(metric, val_txt, f"[Headline Figure] {metric}: {val_txt}")

    # 2. Semantic KPI / stat / headline cards (plus compact two-node label+value blocks outside tables & nav/footer)
    for card in soup.find_all(["div", "section", "article", "li", "figure"]):
        if _is_chrome_element(card) or card.find_parent("table") or card.find("table"):
            continue
        if card.find(["form", "button", "select", "input"]):
            continue
        cls_id = " ".join(
            [*(card.get("class") or []), str(card.get("id") or ""), str(card.get("data-testid") or "")]
        )
        has_kpi_hint = bool(_KPI_CLASS_RE.search(cls_id))
        nested_blocks = len(card.find_all(["div", "li"]))
        if nested_blocks > (6 if has_kpi_hint else 3):
            continue
        lines = [re.sub(r"\s+", " ", s).strip() for s in card.stripped_strings]
        lines = [ln for ln in lines if ln]
        if 2 <= len(lines) <= (5 if has_kpi_hint else 3):
            num_lines = [ln for ln in lines if parse_numeric_value(ln) is not None and not _PURE_YEAR_RE.fullmatch(normalize_digits(ln))]
            lbl_lines = [ln for ln in lines if ln not in num_lines and not _PERIOD_RE.fullmatch(normalize_digits(ln))]
            if len(num_lines) == 1 and lbl_lines and all(len(l) <= 90 for l in lbl_lines):
                raw_val = num_lines[0]
                if has_kpi_hint or extract_unit_from_text(raw_val) or extract_unit_from_text(" ".join(lbl_lines)):
                    metric = " · ".join(lbl_lines[:2])
                    full_ctx = f"[Headline Figure] {metric}: {raw_val}"
                    _add_candidate(metric, raw_val, full_ctx)

    # 3. Quantitative headline statements in <h1>-<h3> and lead paragraphs (containing unit)
    lead_nodes = list(soup.find_all(["h1", "h2", "h3"]))
    for p in soup.find_all("p"):
        if _is_chrome_element(p) or p.find_parent("table"):
            continue
        p_cls = " ".join(p.get("class") or [])
        if len(lead_nodes) < 12 or re.search(r"lead|summary|headline|highlight|sub|intro", p_cls, re.I):
            lead_nodes.append(p)
        elif p.find_previous(["h1", "h2"]) and p.get_text(strip=True):
            lead_nodes.append(p)
        if len(lead_nodes) >= 16:
            break

    val_unit_re = re.compile(
        r"(?P<val>[+\-−]?\d[\d,٬]*(?:[.,٫]\d+)?\s*(?:[%٪]|percentage\s+points?|pp|bps|basis\s+points?|SAR\s+(?:billion|million|thousand)|(?:billion|million|thousand)\s+(?:SAR|USD)|USD|SAR|billion|million|thousand|مليار\s+ريال|مليون\s+ريال|ريال|مليار|مليون|ألف|نقطة\s+مئوية|نقطة\s+أساس|نقطة))",
        re.IGNORECASE,
    )
    for node in [title, *lead_nodes]:
        txt = node if isinstance(node, str) else ("" if (_is_chrome_element(node) or node.find_parent("table")) else node.get_text(" ", strip=True))
        txt = re.sub(r"\s+", " ", txt).strip()
        if not txt or len(txt) > 360:
            continue
        matches = list(val_unit_re.finditer(txt))
        if not matches:
            continue
        for idx, m in enumerate(matches[:2]):
            raw_val = m.group("val").strip()
            # Derive concise metric phrase immediately preceding (or following) the figure
            before_span = txt[: m.start()].strip(" :：-–—()")
            after_span = txt[m.end() :].strip(" :：-–—.")
            words_before = before_span.split()[-6:]
            metric_guess = " ".join(words_before) if len(words_before) >= 2 else (after_span[:70] or title or "Headline indicator")
            norm_m = normalize_arabic_for_matching(metric_guess)
            if norm_m in table_metric_norms:
                continue
            _add_candidate(metric_guess, raw_val, txt)

    return figures


def extract_explicit_notices_from_soup(soup: BeautifulSoup) -> list[str]:
    """Collect visible page-level notice banners, release notes, and explicit notes (excluding <table> & chrome)."""
    notices: list[str] = []
    seen: set[str] = set()

    def _add(txt: str) -> None:
        cleaned = re.sub(r"\s+", " ", txt).strip()
        if len(cleaned) < 4 or len(cleaned) > 600:
            return
        norm = normalize_arabic_for_matching(cleaned)
        if norm and norm not in seen:
            seen.add(norm)
            notices.append(cleaned)

    for el in soup.find_all(["div", "p", "aside", "section", "blockquote", "span", "li", "small"]):
        if _is_chrome_element(el) or el.find_parent("table") or el.find("table"):
            continue
        cls_id = " ".join([*(el.get("class") or []), str(el.get("id") or ""), str(el.get("role") or "")])
        txt = el.get_text(" ", strip=True)
        if not txt:
            continue
        if el.name in {"aside", "blockquote"} or _NOTICE_CLASS_RE.search(cls_id) or (
            el.get("role") in {"note", "status", "alert"}
        ):
            if len(txt) <= 600:
                _add(txt)
        elif el.name in {"p", "li", "small"} and len(txt) <= 450:
            if (
                _CORRECTION_EN_RE.search(txt)
                or _REVISION_EN_RE.search(txt)
                or _CORRECTION_AR_RE.search(normalize_arabic_for_matching(txt))
                or _REVISION_AR_RE.search(normalize_arabic_for_matching(txt))
                or re.search(r"^\s*(?:\([rce*]\)|\[[rce*]\]|[*†])\s*[:=]?\s*", txt, re.I)
            ):
                _add(txt)

    return notices


def extract_official_statistics_from_html(
    cleaned_html: str,
    *,
    title: str = "",
    default_unit: str = "",
    fallback_date: str = "",
) -> tuple[list[StatFigure], list[str]]:
    """Extract tables, headline figures, and explicit page notices from cleaned release HTML."""
    soup = BeautifulSoup(cleaned_html or "", "lxml")
    for junk in soup.select("#wm-ipp-base, #donato, #playback, script, style, noscript, svg"):
        junk.decompose()

    table_figs, _, _ = _extract_tables_figures(
        soup, default_unit=default_unit, fallback_date=fallback_date
    )
    table_metric_norms = {normalize_arabic_for_matching(f.metric_label) for f in table_figs if f.metric_label}

    headline_figs = _extract_headline_figures(
        soup,
        title=title,
        table_metric_norms=table_metric_norms,
        default_unit=default_unit,
        fallback_date=fallback_date,
    )
    page_notices = extract_explicit_notices_from_soup(soup)
    return table_figs + headline_figs, page_notices


def merge_stat_figures_into_body(
    body_text: str,
    stat_figures: list[StatFigure],
) -> tuple[str, list[StatFigure]]:
    """Ensure every StatFigure's context_excerpt has exact char offsets in body_text."""
    if not stat_figures:
        return body_text, stat_figures

    updated_body = (body_text or "").strip()
    missing_lines: list[str] = []
    existing_norm = normalize_arabic_for_matching(updated_body)

    for fig in stat_figures:
        excerpt = fig.context_excerpt.strip()
        if not excerpt:
            continue
        if excerpt in updated_body:
            continue
        # Only append structured canonical line if exact excerpt is absent from prose body
        missing_lines.append(excerpt)

    if missing_lines:
        # Deduplicate preserving order
        seen_l: set[str] = set()
        unique_lines: list[str] = []
        for ln in missing_lines:
            if ln not in seen_l:
                seen_l.add(ln)
                unique_lines.append(ln)
        block = "\n".join(unique_lines)
        updated_body = f"{updated_body}\n\n{block}".strip() if updated_body else block

    resolved: list[StatFigure] = []
    for fig in stat_figures:
        ex = fig.context_excerpt.strip()
        idx = updated_body.find(ex) if ex else -1
        if idx >= 0:
            resolved.append(
                fig.model_copy(update={"char_start": idx, "char_end": idx + len(ex)})
            )
        else:
            resolved.append(fig)

    return updated_body, resolved


def _match_cue_in_text(text: str) -> tuple[RevisionLabel, str] | None:
    """Return ('correction'|'revision', short_evidence) ONLY when text explicitly states one."""
    if not text or not text.strip():
        return None
    segments = [s.strip() for s in _NOTICE_SENTENCE_SPLIT_RE.split(text) if s.strip()]
    for seg in segments:
        norm_seg = normalize_arabic_for_matching(seg)
        # 1. Explicit correction wording (highest specificity)
        if _CORRECTION_EN_RE.search(seg) and not _CORRECTION_EN_NEG_RE.search(seg):
            return "correction", seg[:220]
        if _CORRECTION_AR_RE.search(norm_seg) and not _CORRECTION_AR_NEG_RE.search(norm_seg):
            return "correction", seg[:220]

    for seg in segments:
        norm_seg = normalize_arabic_for_matching(seg)
        # 2. Explicit revision wording
        if _REVISION_EN_RE.search(seg) and not _REVISION_EN_NEG_RE.search(seg):
            return "revision", seg[:220]
        if _REVISION_AR_RE.search(norm_seg) and not _REVISION_AR_NEG_RE.search(norm_seg):
            return "revision", seg[:220]

    return None


def classify_revision_label(
    *,
    fig_a: StatFigure | None = None,
    fig_b: StatFigure | None = None,
    snap_b: ExtractedSnapshot | None = None,
) -> tuple[RevisionLabel, str]:
    """Mark 'correction' vs 'revision' ONLY when the page says so; otherwise strictly 'changed'.

    Never guesses 'revision' from plain 'Updated' / 'تحديث' banners or silent figure changes.
    """
    local_parts: list[str] = []
    if fig_b is not None:
        for txt in (
            fig_b.column_label,
            fig_b.metric_label,
            fig_b.table_title,
            fig_b.context_excerpt,
            fig_b.local_note,
        ):
            if txt:
                local_parts.append(txt)

    # Check footnote markers in local table note first
    markers_b = [m.lower() for m in (fig_b.footnote_markers if fig_b else [])]
    if markers_b and fig_b and fig_b.local_note:
        for line in _NOTICE_SENTENCE_SPLIT_RE.split(fig_b.local_note):
            for mk in markers_b:
                if re.search(rf"(?:^|\s|\(|\[){re.escape(mk)}(?:\)|\]|\s)*[:=\-]?", line, re.I):
                    hit = _match_cue_in_text(line)
                    if hit is not None:
                        return hit

    for chunk in local_parts:
        hit = _match_cue_in_text(chunk)
        if hit is not None:
            return hit

    if snap_b is not None:
        # Check footnote marker definitions & page-level notice banners
        for notice in snap_b.explicit_notices:
            if markers_b:
                for mk in markers_b:
                    if re.search(rf"(?:^|\s|\(|\[){re.escape(mk)}(?:\)|\]|\s)*[:=\-]?", notice, re.I):
                        hit = _match_cue_in_text(notice)
                        if hit is not None:
                            return hit
            hit = _match_cue_in_text(notice)
            if hit is not None:
                return hit

        # Collect table-scoped notes across OTHER figures so a local table footnote (e.g. tfoot '(r)')
        # never leaks to unrelated KPIs or separate tables on the same page.
        other_table_notes = {
            normalize_arabic_for_matching(part.strip())
            for other in (snap_b.stat_figures or [])
            if other is not fig_b and other.local_note
            for part in other.local_note.split("|")
            if part.strip()
        }

        # Check title & non-synthetic page prose excluding table-scoped footnotes
        prose_lines = []
        for ln in (snap_b.body_text or "").splitlines():
            stripped = ln.strip()
            if not stripped or stripped.startswith("[Table:") or stripped.startswith("[Headline Figure]"):
                continue
            norm_ln = normalize_arabic_for_matching(stripped)
            if any(tn and (norm_ln in tn or tn in norm_ln) for tn in other_table_notes):
                continue
            prose_lines.append(ln)
        for page_text in (snap_b.title, "\n".join(prose_lines)):
            hit = _match_cue_in_text(page_text)
            if hit is not None:
                return hit

    return "changed", ""


def _figure_identity_key(fig: StatFigure) -> tuple[str, str, str, str]:
    return (
        fig.location_kind,
        normalize_arabic_for_matching(fig.table_title),
        normalize_arabic_for_matching(fig.metric_label),
        normalize_arabic_for_matching(fig.column_label),
    )


def _best_snapshot_date(snap: ExtractedSnapshot, fig: StatFigure) -> str:
    return (
        fig.reference_date
        or snap.modification_date
        or snap.publication_date
        or snap.capture_iso
    )


def diff_official_stat_figures(
    snap_a: ExtractedSnapshot,
    snap_b: ExtractedSnapshot,
) -> tuple[list[StatisticalChangeHighlight], list[DeterministicChangeCandidate]]:
    """Compare structured table & headline figures across snapshots cleanly.

    Returns (StatisticalChangeHighlight list, corresponding DeterministicChangeCandidate list
    anchored with exact character offsets in Snapshot A and Snapshot B).
    """
    figs_a = list(snap_a.stat_figures or [])
    figs_b = list(snap_b.stat_figures or [])
    if not figs_a or not figs_b:
        return [], []

    # Pair Snapshot A -> Snapshot B cleanly
    matched_pairs: list[tuple[StatFigure, StatFigure]] = []
    used_b: set[str] = set()

    # Pass 1: exact normalized identity key
    by_key_b: dict[tuple[str, str, str, str], list[StatFigure]] = {}
    for fb in figs_b:
        by_key_b.setdefault(_figure_identity_key(fb), []).append(fb)

    unmatched_a: list[StatFigure] = []
    for fa in figs_a:
        key = _figure_identity_key(fa)
        pool = [cand for cand in by_key_b.get(key, []) if cand.figure_id not in used_b]
        if pool:
            fb = pool[0]
            used_b.add(fb.figure_id)
            matched_pairs.append((fa, fb))
        else:
            unmatched_a.append(fa)

    # Pass 2: tolerant alignment within same location_kind & table (handles minor wording shifts in row/KPI label)
    for fa in unmatched_a:
        best_fb: StatFigure | None = None
        best_score = 0.0
        fa_label = normalize_arabic_for_matching(f"{fa.metric_label} {fa.column_label}")
        fa_tbl = normalize_arabic_for_matching(fa.table_title)
        for fb in figs_b:
            if fb.figure_id in used_b or fb.location_kind != fa.location_kind:
                continue
            if fa.location_kind == "table" and fa_tbl and normalize_arabic_for_matching(fb.table_title):
                if SequenceMatcher(None, fa_tbl, normalize_arabic_for_matching(fb.table_title)).ratio() < 0.72:
                    continue
            fb_label = normalize_arabic_for_matching(f"{fb.metric_label} {fb.column_label}")
            sim = SequenceMatcher(None, fa_label, fb_label).ratio()
            toks_a_lbl = set(fa_label.split())
            toks_b_lbl = set(fb_label.split())
            jaccard = (
                len(toks_a_lbl & toks_b_lbl) / max(1, len(toks_a_lbl | toks_b_lbl))
                if (toks_a_lbl and toks_b_lbl)
                else 0.0
            )
            same_unit = bool(fa.unit and fb.unit and fa.unit == fb.unit)
            if same_unit:
                sim += 0.08
            threshold = 0.72 if fa.location_kind == "table" else (0.58 if same_unit or jaccard >= 0.45 else 0.72)
            if (sim >= threshold or (fa.location_kind == "headline_figure" and same_unit and jaccard >= 0.45)) and sim > best_score:
                best_score = sim
                best_fb = fb
        if best_fb is not None:
            used_b.add(best_fb.figure_id)
            matched_pairs.append((fa, best_fb))

    highlights: list[StatisticalChangeHighlight] = []
    candidates: list[DeterministicChangeCandidate] = []
    pair_prefix = f"stat_{snap_a.capture_timestamp}_{snap_b.capture_timestamp}"

    for idx, (fa, fb) in enumerate(matched_pairs, start=1):
        # Ignore purely cosmetic formatting differences (e.g., "1,250" vs "1250") when unit & value match
        val_differs = abs(fa.numeric_value - fb.numeric_value) > 1e-9
        unit_differs = (fa.unit or "").lower() != (fb.unit or "").lower()
        if not val_differs and not unit_differs:
            continue

        unit = fb.unit or fa.unit
        delta_abs = round(fb.numeric_value - fa.numeric_value, 6) if val_differs else 0.0
        delta_pct: float | None = None
        if val_differs and abs(fa.numeric_value) > 1e-9:
            delta_pct = round(((fb.numeric_value - fa.numeric_value) / abs(fa.numeric_value)) * 100.0, 2)

        rev_label, rev_evidence = classify_revision_label(fig_a=fa, fig_b=fb, snap_b=snap_b)

        date_before = _best_snapshot_date(snap_a, fa)
        date_after = _best_snapshot_date(snap_b, fb)
        ref_period = fb.reference_date or fa.reference_date

        ex_a = fa.context_excerpt or fa.raw_value
        ex_b = fb.context_excerpt or fb.raw_value
        before_field: Literal["title", "body"] = "body"
        after_field: Literal["title", "body"] = "body"

        b_start, b_end = fa.char_start, fa.char_end
        if not (0 <= b_start < b_end <= len(snap_a.body_text) and snap_a.body_text[b_start:b_end] == ex_a):
            pos_a = snap_a.body_text.find(ex_a)
            if pos_a >= 0:
                b_start, b_end = pos_a, pos_a + len(ex_a)
            elif ex_a in snap_a.title:
                t_pos = snap_a.title.find(ex_a)
                b_start, b_end = t_pos, t_pos + len(ex_a)
                before_field = "title"

        a_start, a_end = fb.char_start, fb.char_end
        if not (0 <= a_start < a_end <= len(snap_b.body_text) and snap_b.body_text[a_start:a_end] == ex_b):
            pos_b = snap_b.body_text.find(ex_b)
            if pos_b >= 0:
                a_start, a_end = pos_b, pos_b + len(ex_b)
            elif ex_b in snap_b.title:
                t_pos = snap_b.title.find(ex_b)
                a_start, a_end = t_pos, t_pos + len(ex_b)
                after_field = "title"

        cid = f"stat_chg_{pair_prefix}_{idx:03d}"
        unit_label = f" {unit}" if unit else ""

        # Lightweight token diff using existing word tokenizer
        toks_a = tokenize_words_with_offsets(ex_a)
        toks_b = tokenize_words_with_offsets(ex_b)
        norm_a = [normalize_arabic_for_matching(t[0]) or t[0] for t in toks_a]
        norm_b = [normalize_arabic_for_matching(t[0]) or t[0] for t in toks_b]
        sm = SequenceMatcher(None, norm_a, norm_b, autojunk=False)
        word_diff_tokens: list[dict[str, str]] = []
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag == "equal":
                for k in range(i2 - i1):
                    word_diff_tokens.append({"op": "equal", "text": toks_b[j1 + k][0]})
            elif tag == "delete":
                for i in range(i1, i2):
                    word_diff_tokens.append({"op": "delete", "text": toks_a[i][0]})
            elif tag == "insert":
                for j in range(j1, j2):
                    word_diff_tokens.append({"op": "insert", "text": toks_b[j][0]})
            elif tag == "replace":
                for i in range(i1, i2):
                    word_diff_tokens.append({"op": "delete", "text": toks_a[i][0]})
                for j in range(j1, j2):
                    word_diff_tokens.append({"op": "insert", "text": toks_b[j][0]})

        cand = DeterministicChangeCandidate(
            candidate_id=cid,
            snapshot_a_id=snap_a.snapshot_id,
            snapshot_b_id=snap_b.snapshot_id,
            deterministic_kind="numeric",
            before_text=ex_a,
            after_text=ex_b,
            before_start=b_start,
            before_end=b_end,
            after_start=a_start,
            after_end=a_end,
            before_field=before_field,
            after_field=after_field,
            numeric_details=f"{fa.raw_value} -> {fb.raw_value}{unit_label} [{rev_label}]",
            word_diff_tokens=word_diff_tokens,
            location_kind=fb.location_kind,
            revision_label=rev_label,
            revision_evidence=rev_evidence,
            unit=unit,
        )
        candidates.append(cand)

        highlights.append(
            StatisticalChangeHighlight(
                change_id=cid,
                linked_verified_change_id=cid,
                location_kind=fb.location_kind,
                metric_label=fb.metric_label or fa.metric_label,
                column_label=fb.column_label or fa.column_label,
                table_title=fb.table_title or fa.table_title,
                before_value=fa.raw_value,
                after_value=fb.raw_value,
                before_numeric=fa.numeric_value,
                after_numeric=fb.numeric_value,
                delta_absolute=delta_abs,
                delta_percent=delta_pct,
                unit=unit,
                date_before=date_before,
                date_after=date_after,
                reference_period=ref_period,
                capture_timestamp_a=snap_a.capture_timestamp,
                capture_timestamp_b=snap_b.capture_timestamp,
                archive_url_a=snap_a.archive_url,
                archive_url_b=snap_b.archive_url,
                source_snapshot_a=snap_a.snapshot_id,
                source_snapshot_b=snap_b.snapshot_id,
                before_excerpt=ex_a,
                after_excerpt=ex_b,
                revision_label=rev_label,
                revision_evidence=rev_evidence,
            )
        )

    return highlights, candidates


def attach_verified_ids_to_highlights(
    highlights: list[StatisticalChangeHighlight],
    changes: list[object],
) -> list[StatisticalChangeHighlight]:
    """Link each StatisticalChangeHighlight to its corresponding VerifiedChange.change_id."""
    if not highlights or not changes:
        return highlights

    by_suffix: dict[str, str] = {}
    by_pair_excerpts: dict[tuple[str, str, str, str], str] = {}
    for chg in changes:
        chg_id = getattr(chg, "change_id", "")
        if not chg_id:
            continue
        if len(chg_id) >= 7:
            by_suffix[chg_id[-7:]] = chg_id
        key = (
            getattr(chg, "source_snapshot_a", ""),
            getattr(chg, "source_snapshot_b", ""),
            getattr(chg, "before_text", ""),
            getattr(chg, "after_text", ""),
        )
        by_pair_excerpts[key] = chg_id

    linked: list[StatisticalChangeHighlight] = []
    for h in highlights:
        exact_key = (
            h.source_snapshot_a,
            h.source_snapshot_b,
            h.before_excerpt,
            h.after_excerpt,
        )
        matched_id = (
            by_pair_excerpts.get(exact_key)
            or by_suffix.get(h.change_id[-7:])
            or h.linked_verified_change_id
        )
        linked.append(h.model_copy(update={"linked_verified_change_id": matched_id}))
    return linked

