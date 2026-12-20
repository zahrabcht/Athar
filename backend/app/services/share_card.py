"""Server-side Share Card PNG renderer (1080x1350 social card & 1200x630 link preview).

Renders strictly through a locked server-side template (zero raw user HTML), builds crisp
Sadu woven timelines and scannable QR deep-links via PyMuPDF + Pillow + ReportLab, includes
descriptive WCAG alt text, and labels every card neutrally as 'Version history' (no verdicts).
"""

from __future__ import annotations

import html as html_lib
import io
import os
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal
from urllib.parse import urlencode, urlparse

import pymupdf
from PIL import Image
from reportlab.graphics.barcode import qr

from app.config import Settings, get_settings
from app.schemas import CaptureRecord, ExtractedSnapshot, InvestigationDiagnostics, InvestigationResult, NormalizedInput, VerifiedChange, VersionGraph, VersionGraphEdge, EvidenceQualityBreakdown, EditorMemo

ShareFormat = Literal["card", "og"]
CardDimensions: dict[ShareFormat, tuple[int, int]] = {
    "card": (1080, 1350),
    "og": (1200, 630),
}

_CONTROL_OR_BIDI_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u200B-\u200F\u202A-\u202E\u2066-\u2069\uFEFF]+")
_ARABIC_MONTHS = {
    1: "يناير", 2: "فبراير", 3: "مارس", 4: "أبريل", 5: "مايو", 6: "يونيو",
    7: "يوليو", 8: "أغسطس", 9: "سبتمبر", 10: "أكتوبر", 11: "نوفمبر", 12: "ديسمبر",
}
_EN_MONTHS = {
    1: "Jan", 2: "Feb", 3: "Mar", 4: "Apr", 5: "May", 6: "Jun",
    7: "Jul", 8: "Aug", 9: "Sep", 10: "Oct", 11: "Nov", 12: "Dec",
}


def sanitize_card_text(raw: str | None) -> str:
    """Strip control/BiDi-spoofing characters before escaping for the locked template."""
    if not raw:
        return ""
    cleaned = _CONTROL_OR_BIDI_RE.sub("", str(raw))
    return re.sub(r"\s+", " ", cleaned).strip()


def _script_dir_and_align(text: str, card_is_ar: bool) -> tuple[str, str]:
    """Use the snippet's own script direction so English quotes/titles in AR cards never flip punctuation."""
    has_ar = any("\u0600" <= ch <= "\u06FF" for ch in (text or ""))
    has_latin = any("A" <= ch <= "Z" or "a" <= ch <= "z" for ch in (text or ""))
    if has_ar:
        return "rtl", "right"
    if has_latin:
        return "ltr", ("right" if card_is_ar else "left")
    return ("rtl", "right") if card_is_ar else ("ltr", "left")


def truncate_verbatim_short(raw: str | None, max_chars: int) -> str:
    """Shorten verbatim quote cleanly at a word boundary without paraphrasing."""
    text = sanitize_card_text(raw)
    if len(text) <= max_chars:
        return text
    cut = text[: max_chars - 1].rsplit(" ", 1)[0]
    if len(cut) < max_chars // 2:
        cut = text[: max_chars - 1]
    return f"{cut}…"


def _to_arabic_indic(value: int | str) -> str:
    mapping = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")
    return str(value).translate(mapping)


def _format_card_date(iso_str: str, lang: str) -> str:
    if not iso_str:
        return ""
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        if lang == "ar":
            return f"{_to_arabic_indic(dt.day)} {_ARABIC_MONTHS[dt.month]} {_to_arabic_indic(dt.year)}"
        return f"{dt.day:02d} {_EN_MONTHS[dt.month]} {dt.year}"
    except Exception:
        return sanitize_card_text(iso_str)[:16]


def _format_changed_n_times(count: int, lang: str) -> str:
    if lang == "ar":
        if count == 0:
            return "لم تُرصد تغييرات نصية"
        if count == 1:
            return "تغيّر مرة واحدة"
        if count == 2:
            return "تغيّر مرتين"
        if 3 <= count <= 10:
            return f"تغيّر {_to_arabic_indic(count)} مرات"
        return f"تغيّر {_to_arabic_indic(count)} مرة"
    if count == 0:
        return "Changed 0 times"
    if count == 1:
        return "Changed 1 time"
    return f"Changed {count} times"


def _resolve_font_archive_and_css() -> tuple[pymupdf.Archive | None, str]:
    """Locate Arabic+Latin fonts cleanly via PyMuPDF Archive to guarantee HarfBuzz shaping."""
    font_candidates = [
        ("C:/Windows/Fonts", "arial.ttf", "arialbd.ttf"),
        ("C:/Windows/Fonts", "tahoma.ttf", "tahomabd.ttf"),
        ("C:/Windows/Fonts", "segoeui.ttf", "segoeuib.ttf"),
        ("/usr/share/fonts/truetype/noto", "NotoSansArabic-Regular.ttf", "NotoSansArabic-Bold.ttf"),
        ("/usr/share/fonts/truetype/dejavu", "DejaVuSans.ttf", "DejaVuSans-Bold.ttf"),
    ]
    for folder, reg, bold in font_candidates:
        folder_path = Path(folder)
        reg_path = folder_path / reg
        if reg_path.exists():
            bold_name = bold if (folder_path / bold).exists() else reg
            arch = pymupdf.Archive(str(folder_path))
            css = (
                f'@font-face {{ font-family: "AtharCardFont"; src: url("{reg}"); font-weight: normal; }}\n'
                f'@font-face {{ font-family: "AtharCardFont"; src: url("{bold_name}"); font-weight: bold; }}'
            )
            return arch, css
    return None, ""


def _draw_qr_vector(page: pymupdf.Page, rect: pymupdf.Rect, url: str) -> None:
    """Draw a scannable vector QR matrix inside `rect` using ReportLab + PyMuPDF vector shapes."""
    widget = qr.QrCodeWidget(url, barBorder=0)
    widget.qr.make()
    mod_count = widget.qr.getModuleCount()
    quiet = 2
    total_mods = mod_count + quiet * 2
    cell = min(rect.width, rect.height) / total_mods

    # Crisp Ivory/White QR frame with thin sand-strong border
    sh_bg = page.new_shape()
    sh_bg.draw_rect(rect)
    sh_bg.finish(fill=(1.0, 0.992, 0.973), color=(0.722, 0.655, 0.557), width=1.4)
    sh_bg.commit()

    dark = (0.078, 0.129, 0.239)  # #14213D Night Indigo
    sh = page.new_shape()
    for r in range(mod_count):
        for c in range(mod_count):
            if widget.qr.isDark(r, c):
                x0 = rect.x0 + (c + quiet) * cell
                y0 = rect.y0 + (r + quiet) * cell
                sh.draw_rect(pymupdf.Rect(x0, y0, x0 + cell + 0.15, y0 + cell + 0.15))
    sh.finish(fill=dark, color=None)
    sh.commit()


def _select_key_change(inv: InvestigationResult) -> VerifiedChange | None:
    pool = inv.verified_changes or inv.possible_changes
    if not pool:
        return None
    prio = {
        "numeric_change": 0,
        "quote_altered": 1,
        "attribution_change": 2,
        "headline_change": 3,
        "deleted_passage": 4,
        "added_passage": 5,
        "escalated": 6,
        "softened": 7,
    }
    ordered = sorted(pool, key=lambda c: prio.get(c.change_type, 8))
    return ordered[0]


@dataclass(frozen=True)
class ShareCardMetadata:
    investigation_id: str
    lang: Literal["en", "ar"]
    version_history_label: str
    title: str
    source: str
    changed_count: int
    changed_label: str
    date_range: str
    before_excerpt: str
    after_excerpt: str
    share_url: str
    card_url: str
    og_url: str
    alt_text: str
    is_demo: bool


def extract_share_card_metadata(
    inv: InvestigationResult,
    *,
    lang: Literal["en", "ar"] = "en",
    public_base_url: str | None = None,
) -> ShareCardMetadata:
    """Derive safe plain-text card metadata and accessible alt text without any verdict wording."""
    base = (public_base_url or get_settings().public_base_url or "http://127.0.0.1:3000").rstrip("/")
    is_ar = lang == "ar"
    is_demo = bool(inv.investigation_id in {"demo", "demo_saudi_non_oil_exports"})

    raw_title = (
        (inv.snapshots[0].title if inv.snapshots and inv.snapshots[0].title else "")
        or inv.normalized_input.atomic_claim
        or inv.input_text
    )
    title = sanitize_card_text(raw_title)

    # Extract concise publisher or host as source
    raw_source = ""
    if inv.snapshots:
        raw_source = inv.snapshots[0].publisher or ""
        if not raw_source and inv.snapshots[0].original_url:
            raw_source = urlparse(inv.snapshots[0].original_url).hostname or ""
    if not raw_source and inv.input_type == "url":
        raw_source = urlparse(inv.input_text).hostname or inv.input_text
    if not raw_source:
        raw_source = "أثر للأرشفة" if is_ar else "ATHAR Archive"
    source = truncate_verbatim_short(raw_source.removeprefix("www."), 68)

    changed_count = len(inv.verified_changes)
    changed_label = _format_changed_n_times(changed_count, lang)

    if inv.snapshots:
        ordered = sorted(inv.snapshots, key=lambda s: s.capture_timestamp)
        d1 = _format_card_date(ordered[0].capture_iso, lang)
        d2 = _format_card_date(ordered[-1].capture_iso, lang)
        date_range = d1 if d1 == d2 else (f"{d1} – {d2}" if not is_ar else f"{d1} ← {d2}")
    else:
        date_range = _format_card_date(inv.created_at, lang)

    key_chg = _select_key_change(inv)
    if key_chg is not None:
        before_raw = key_chg.before_text or (
            "[إضافة جديدة لم ترد في النسخة الأقدم]" if is_ar else "[Added passage not in earlier copy]"
        )
        after_raw = key_chg.after_text or (
            "[عبارة محذوفة من النسخة الأحدث]" if is_ar else "[Removed passage absent in later copy]"
        )
    else:
        before_raw = (
            "لم تُرصد تعديلات نصية موثّقة بين النسخ المتاحة."
            if is_ar
            else "All captured versions matched without substantive wording shifts."
        )
        after_raw = before_raw

    before_short = truncate_verbatim_short(before_raw, 160)
    after_short = truncate_verbatim_short(after_raw, 160)

    qs = urlencode({"id": inv.investigation_id, "screen": "results"})
    share_url = f"{base}/?{qs}"
    card_url = f"{base}/api/investigations/{inv.investigation_id}/share-card.png?format=card&lang={lang}"
    og_url = f"{base}/api/investigations/{inv.investigation_id}/share-card.png?format=og&lang={lang}"

    version_history_label = "سجل النسخ" if is_ar else "Version history"
    if is_ar:
        alt_text = (
            f"بطاقة {version_history_label} من منصة أثر: «{truncate_verbatim_short(title, 90)}» "
            f"(المصدر: {source}). {changed_label} خلال الفترة {date_range}. "
            f"قبل: «{truncate_verbatim_short(before_raw, 90)}». "
            f"بعد: «{truncate_verbatim_short(after_raw, 90)}». "
            f"تتضمن مساراً زمنياً منسوجاً ورمز استجابة سريعة لفتح سجل النسخ الكامل."
        )
    else:
        alt_text = (
            f"ATHAR AI {version_history_label} card for \"{truncate_verbatim_short(title, 90)}\" "
            f"(Source: {source}). {changed_label} across {date_range}. "
            f"Before: \"{truncate_verbatim_short(before_raw, 90)}\". "
            f"After: \"{truncate_verbatim_short(after_raw, 90)}\". "
            f"Includes a woven version timeline and deep-link QR code."
        )

    return ShareCardMetadata(
        investigation_id=inv.investigation_id,
        lang=lang,
        version_history_label=version_history_label,
        title=title,
        source=source,
        changed_count=changed_count,
        changed_label=changed_label,
        date_range=date_range,
        before_excerpt=before_short,
        after_excerpt=after_short,
        share_url=share_url,
        card_url=card_url,
        og_url=og_url,
        alt_text=alt_text,
        is_demo=is_demo,
    )


def _draw_background_and_chrome(
    page: pymupdf.Page,
    w: float,
    h: float,
    *,
    is_ar: bool,
    logo_cx: float,
    logo_cy: float,
) -> None:
    """Paint Desert Sand canvas, subtle Sadu diamond lattice, Ivory card frame, and ATHAR diamond emblem."""
    sand = (0.957, 0.922, 0.867)       # #F4EBDD
    ivory = (0.980, 0.961, 0.925)      # #FAF5EC
    border = (0.847, 0.788, 0.706)     # #D8C9B4
    palm = (0.059, 0.318, 0.196)       # #0F5132
    gold = (0.788, 0.635, 0.294)       # #C9A24B
    terracotta = (0.710, 0.325, 0.235) # #B5533C

    pad = 28.0 if h < 700 else 40.0

    # Full-bleed Desert Sand backdrop
    sh = page.new_shape()
    sh.draw_rect(pymupdf.Rect(0, 0, w, h))
    sh.finish(fill=sand, color=None)
    sh.commit()

    # Subtle Najdi Sadu repeating diamond lattice (~5% opacity on background sand)
    sh_pat = page.new_shape()
    step = 48.0
    for y in range(16, int(h), int(step)):
        for x in range(16, int(w), int(step)):
            d = 12.0
            sh_pat.draw_polyline(
                [
                    pymupdf.Point(x, y - d),
                    pymupdf.Point(x + d, y),
                    pymupdf.Point(x, y + d),
                    pymupdf.Point(x - d, y),
                    pymupdf.Point(x, y - d),
                ]
            )
    sh_pat.finish(color=gold, stroke_opacity=0.09, width=1.0)
    sh_pat.commit()

    # Main Ivory card container
    card_rect = pymupdf.Rect(pad, pad, w - pad, h - pad)
    sh_card = page.new_shape()
    sh_card.draw_rect(card_rect)
    sh_card.finish(fill=ivory, color=border, width=1.5)
    sh_card.commit()

    # Top Najdi Sadu geometric border trim along top inside card
    seg_w = (w - 2 * pad) / 3.0
    trim_h = 6.0
    sh_trim = page.new_shape()
    sh_trim.draw_rect(pymupdf.Rect(pad, pad, pad + seg_w, pad + trim_h))
    sh_trim.finish(fill=palm, color=None)
    sh_trim.commit()

    sh_trim2 = page.new_shape()
    sh_trim2.draw_rect(pymupdf.Rect(pad + seg_w, pad, pad + 2 * seg_w, pad + trim_h))
    sh_trim2.finish(fill=gold, color=None)
    sh_trim2.commit()

    sh_trim3 = page.new_shape()
    sh_trim3.draw_rect(pymupdf.Rect(pad + 2 * seg_w, pad, w - pad, pad + trim_h))
    sh_trim3.finish(fill=terracotta, color=None)
    sh_trim3.commit()

    # Geometric ATHAR AI logo badge (circle + nested gold/ivory diamonds)
    r_outer = 24.0 if h < 700 else 30.0
    r_d1 = r_outer * 0.56
    r_d2 = r_outer * 0.24
    sh_logo = page.new_shape()
    sh_logo.draw_circle(pymupdf.Point(logo_cx, logo_cy), r_outer)
    sh_logo.finish(fill=palm, color=gold, width=2.0)
    sh_logo.commit()

    sh_d1 = page.new_shape()
    sh_d1.draw_polyline(
        [
            pymupdf.Point(logo_cx, logo_cy - r_d1),
            pymupdf.Point(logo_cx + r_d1, logo_cy),
            pymupdf.Point(logo_cx, logo_cy + r_d1),
            pymupdf.Point(logo_cx - r_d1, logo_cy),
            pymupdf.Point(logo_cx, logo_cy - r_d1),
        ]
    )
    sh_d1.finish(color=gold, width=2.0)
    sh_d1.commit()

    sh_d2 = page.new_shape()
    sh_d2.draw_circle(pymupdf.Point(logo_cx, logo_cy), r_d2)
    sh_d2.finish(fill=gold, color=None)
    sh_d2.commit()


def _draw_mini_woven_timeline(
    page: pymupdf.Page,
    box: pymupdf.Rect,
    inv: InvestigationResult,
    *,
    is_ar: bool,
) -> None:
    """Draw vector Sadu woven timeline directly from snapshot & change data."""
    ivory_box = (0.945, 0.910, 0.855)  # warm sand subtle inset
    border = (0.847, 0.788, 0.706)
    palm = (0.059, 0.318, 0.196)
    terracotta = (0.710, 0.325, 0.235)
    gold = (0.788, 0.635, 0.294)

    sh_bg = page.new_shape()
    sh_bg.draw_rect(box)
    sh_bg.finish(fill=ivory_box, color=border, width=1.0)
    sh_bg.commit()

    snaps = sorted(inv.snapshots, key=lambda s: s.capture_timestamp)
    if len(snaps) > 10:
        # Spread evenly preserving first and last
        indices = [round(i * (len(snaps) - 1) / 9) for i in range(10)]
        snaps = [snaps[i] for i in indices]

    changed_snap_ids = {
        c.source_snapshot_b for c in (inv.verified_changes + inv.possible_changes)
    }

    margin_x = 46.0
    left_x = box.x0 + margin_x
    right_x = box.x1 - margin_x
    mid_y = (box.y0 + box.y1) / 2.0

    count = max(1, len(snaps))
    xs: list[float] = []
    for idx in range(count):
        frac = 0.5 if count == 1 else idx / (count - 1)
        if is_ar:
            xs.append(right_x - frac * (right_x - left_x))
        else:
            xs.append(left_x + frac * (right_x - left_x))

    # Draw braided weft transitions
    for idx in range(len(snaps) - 1):
        x1 = xs[idx]
        x2 = xs[idx + 1]
        has_shift = snaps[idx + 1].snapshot_id in changed_snap_ids
        stroke_col = terracotta if has_shift else palm
        sign = 1.0 if x2 >= x1 else -1.0
        cp = abs(x2 - x1) * 0.32 * sign
        amp = 18.0 if box.height > 80 else 12.0

        sh_t1 = page.new_shape()
        sh_t1.draw_bezier(
            pymupdf.Point(x1, mid_y),
            pymupdf.Point(x1 + cp, mid_y - amp),
            pymupdf.Point(x2 - cp, mid_y + amp),
            pymupdf.Point(x2, mid_y),
        )
        sh_t1.finish(color=stroke_col, width=4.0 if has_shift else 3.0)
        sh_t1.commit()

        sh_t2 = page.new_shape()
        sh_t2.draw_bezier(
            pymupdf.Point(x1, mid_y),
            pymupdf.Point(x1 + cp, mid_y + amp),
            pymupdf.Point(x2 - cp, mid_y - amp),
            pymupdf.Point(x2, mid_y),
        )
        sh_t2.finish(color=gold if has_shift else palm, stroke_opacity=0.65 if has_shift else 0.35, width=1.8)
        sh_t2.commit()

    # Draw origin circle + diamond shift knots / continuity nodes
    for idx, snap in enumerate(snaps):
        cx = xs[idx]
        is_origin = idx == 0
        is_shift = idx > 0 and snap.snapshot_id in changed_snap_ids
        sh_n = page.new_shape()
        if is_origin:
            sh_n.draw_circle(pymupdf.Point(cx, mid_y), 9.0)
            sh_n.finish(fill=gold, color=(1, 1, 1), width=2.0)
        elif is_shift:
            r = 10.5
            sh_n.draw_polyline(
                [
                    pymupdf.Point(cx, mid_y - r),
                    pymupdf.Point(cx + r, mid_y),
                    pymupdf.Point(cx, mid_y + r),
                    pymupdf.Point(cx - r, mid_y),
                    pymupdf.Point(cx, mid_y - r),
                ]
            )
            sh_n.finish(fill=terracotta, color=(1, 1, 1), width=2.0)
        else:
            sh_n.draw_circle(pymupdf.Point(cx, mid_y), 7.5)
            sh_n.finish(fill=palm, color=(1, 1, 1), width=1.8)
        sh_n.commit()


def _render_text_boxes_pdf(
    width: float,
    height: float,
    boxes: list[tuple[pymupdf.Rect, str]],
    *,
    archive: pymupdf.Archive | None,
    font_css: str,
) -> bytes:
    """Render all locked HTML text boxes onto a single transparent PDF page using HarfBuzz shaping."""
    buf = io.BytesIO()
    mediabox = pymupdf.Rect(0, 0, width, height)
    writer = pymupdf.DocumentWriter(buf)
    dev = writer.begin_page(mediabox)
    for rect, html_fragment in boxes:
        doc_html = (
            "<!doctype html><html><head><meta charset='utf-8'><style>"
            f"{font_css}\n"
            "html,body{margin:0;padding:0;background:transparent;font-family:'AtharCardFont',sans-serif;}"
            "</style></head><body>"
            f"{html_fragment}"
            "</body></html>"
        )
        story = pymupdf.Story(html=doc_html, archive=archive)
        story.place(rect)
        story.draw(dev, None)
    writer.end_page()
    writer.close()
    return buf.getvalue()


def render_share_card_png(
    inv: InvestigationResult,
    *,
    fmt: ShareFormat = "card",
    lang: Literal["en", "ar"] = "en",
    settings: Settings | None = None,
) -> tuple[bytes, ShareCardMetadata]:
    """Render a pixel-exact 1080x1350 ('card') or 1200x630 ('og') PNG using a safe server template."""
    cfg = settings or get_settings()
    meta = extract_share_card_metadata(inv, lang=lang, public_base_url=cfg.public_base_url)
    width, height = CardDimensions[fmt]
    is_ar = lang == "ar"
    direction = "rtl" if is_ar else "ltr"
    align = "right" if is_ar else "left"
    esc = html_lib.escape

    archive, font_css = _resolve_font_archive_and_css()
    doc = pymupdf.open()
    page = doc.new_page(width=width, height=height)
    text_boxes: list[tuple[pymupdf.Rect, str]] = []

    pad = 28.0 if fmt == "og" else 40.0
    inner_l = pad + 44.0
    inner_r = width - pad - 44.0

    # 1. Paint Desert Sand background, subtle Sadu lattice, Ivory card frame, and ATHAR diamond logo
    logo_r = 24.0 if fmt == "og" else 30.0
    logo_cy = pad + (52.0 if fmt == "og" else 68.0)
    logo_cx = (inner_r - logo_r) if is_ar else (inner_l + logo_r)
    _draw_background_and_chrome(
        page, width, height, is_ar=is_ar, logo_cx=logo_cx, logo_cy=logo_cy
    )

    # Shared neutral strings (ZERO verdict language)
    brand_title = "ATHAR AI | أثر"
    ver_label = esc(meta.version_history_label)
    demo_inline = (
        '<span style="color:#7A5A12;font-weight:bold;"> &nbsp;·&nbsp; <span dir="ltr">DEMO</span> / <span dir="rtl">تجريبي</span></span>'
        if meta.is_demo
        else ""
    )
    before_lbl = "قبل التعديل" if is_ar else "BEFORE"
    after_lbl = "بعد التعديل" if is_ar else "AFTER"
    footer_note = "الأداة تعرض ما تغيّر — أثر" if is_ar else "ATHAR AI · The tool shows, you decide"
    qr_cue = "امسح الرمز لفتح سجل النسخ الكامل" if is_ar else "Scan QR to inspect full version history"

    if fmt == "card":
        # ===== 1080 x 1350 VERTICAL SOCIAL CARD =====
        # Prominent opposite-end "Version history" pill + Brand next to logo
        pill_w = 240.0
        pill_h = 46.0
        pill_rect = (
            pymupdf.Rect(inner_l, pad + 45, inner_l + pill_w, pad + 45 + pill_h)
            if is_ar
            else pymupdf.Rect(inner_r - pill_w, pad + 45, inner_r, pad + 45 + pill_h)
        )
        sh_pill = page.new_shape()
        sh_pill.draw_rect(pill_rect)
        sh_pill.finish(fill=(0.910, 0.953, 0.929), color=(0.059, 0.318, 0.196), width=1.4)
        sh_pill.commit()
        text_boxes.append((
            pymupdf.Rect(pill_rect.x0 + 8, pill_rect.y0 + 11, pill_rect.x1 - 8, pill_rect.y1 - 6),
            f"<div style='text-align:center;font-size:18px;font-weight:bold;color:#0F5132;'>{ver_label}</div>",
        ))

        head_x0 = inner_l + pill_w + 18 if is_ar else inner_l + 78
        head_x1 = inner_r - 78 if is_ar else inner_r - pill_w - 18
        text_boxes.append((
            pymupdf.Rect(head_x0, pad + 42, head_x1, pad + 104),
            (
                f"<div dir='{direction}' style='text-align:{align};color:#14213D;'>"
                f"<div style='font-size:25px;font-weight:bold;letter-spacing:0.4px;'>{esc(brand_title)}</div>"
                f"<div style='margin-top:2px;font-size:15px;color:#585046;'>{'منصة تتبّع النسخ الصحفية' if is_ar else 'Archival Story Traceability'}</div>"
                f"</div>"
            ),
        ))

        # Source + Title
        src_dir, src_align = _script_dir_and_align(meta.source, is_ar)
        title_dir, title_align = _script_dir_and_align(meta.title, is_ar)
        text_boxes.append((
            pymupdf.Rect(inner_l, 166, inner_r, 344),
            (
                f"<div style='text-align:{align};'>"
                f"<div dir='{direction}' style='font-size:19px;font-weight:bold;color:#7A5A12;text-align:{align};'><span dir='{src_dir}'>{esc(meta.source)}</span>{demo_inline}</div>"
                f"<div dir='{title_dir}' style='margin-top:10px;font-size:36px;font-weight:bold;line-height:1.35;color:#14213D;text-align:{title_align};'>"
                f"{esc(truncate_verbatim_short(meta.title, 115))}</div>"
                f"</div>"
            ),
        ))

        # Changed N times & Date range strip
        text_boxes.append((
            pymupdf.Rect(inner_l, 356, inner_r, 412),
            (
                f"<div dir='{direction}' style='text-align:{align};font-size:21px;font-weight:bold;'>"
                f"<span style='color:#8F3520;'>{esc(meta.changed_label)}</span>"
                f"<span style='color:#8A7F72;'> &nbsp;·&nbsp; </span>"
                f"<span style='color:#0F5132;'>{esc(meta.date_range)}</span>"
                f"</div>"
            ),
        ))

        # Mini Woven Sadu Timeline Box
        timeline_box = pymupdf.Rect(inner_l, 424, inner_r, 550)
        _draw_mini_woven_timeline(page, timeline_box, inv, is_ar=is_ar)

        # Verbatim BEFORE Box
        sh_b = page.new_shape()
        b_rect = pymupdf.Rect(inner_l, 580, inner_r, 782)
        sh_b.draw_rect(b_rect)
        sh_b.finish(fill=(0.984, 0.941, 0.925), color=(0.710, 0.325, 0.235), width=1.6)
        sh_b.commit()
        b_dir, b_align = _script_dir_and_align(meta.before_excerpt, is_ar)
        text_boxes.append((
            pymupdf.Rect(b_rect.x0 + 22, b_rect.y0 + 18, b_rect.x1 - 22, b_rect.y1 - 14),
            (
                f"<div style='text-align:{align};'>"
                f"<div dir='{direction}' style='font-size:17px;font-weight:bold;color:#8F3520;letter-spacing:0.6px;text-align:{align};'>{esc(before_lbl)}</div>"
                f"<div dir='{b_dir}' style='margin-top:10px;font-size:24px;line-height:1.45;color:#14213D;text-align:{b_align};'>"
                f"{esc(truncate_verbatim_short(meta.before_excerpt, 155))}</div>"
                f"</div>"
            ),
        ))

        # Verbatim AFTER Box
        sh_a = page.new_shape()
        a_rect = pymupdf.Rect(inner_l, 804, inner_r, 1006)
        sh_a.draw_rect(a_rect)
        sh_a.finish(fill=(0.933, 0.965, 0.945), color=(0.059, 0.318, 0.196), width=1.6)
        sh_a.commit()
        a_dir, a_align = _script_dir_and_align(meta.after_excerpt, is_ar)
        text_boxes.append((
            pymupdf.Rect(a_rect.x0 + 22, a_rect.y0 + 18, a_rect.x1 - 22, a_rect.y1 - 14),
            (
                f"<div style='text-align:{align};'>"
                f"<div dir='{direction}' style='font-size:17px;font-weight:bold;color:#0F5132;letter-spacing:0.6px;text-align:{align};'>{esc(after_lbl)}</div>"
                f"<div dir='{a_dir}' style='margin-top:10px;font-size:24px;line-height:1.45;color:#14213D;text-align:{a_align};'>"
                f"{esc(truncate_verbatim_short(meta.after_excerpt, 155))}</div>"
                f"</div>"
            ),
        ))

        # Bottom QR & Neutral Provenance Footer Band
        qr_size = 196.0
        qr_y0 = 1044.0
        qr_rect = (
            pymupdf.Rect(inner_l, qr_y0, inner_l + qr_size, qr_y0 + qr_size)
            if is_ar
            else pymupdf.Rect(inner_r - qr_size, qr_y0, inner_r, qr_y0 + qr_size)
        )
        _draw_qr_vector(page, qr_rect, meta.share_url)

        foot_x0 = inner_l + qr_size + 28 if is_ar else inner_l
        foot_x1 = inner_r if is_ar else inner_r - qr_size - 28
        text_boxes.append((
            pymupdf.Rect(foot_x0, qr_y0 + 22, foot_x1, qr_y0 + qr_size),
            (
                f"<div style='text-align:{align};'>"
                f"<div dir='{direction}' style='font-size:22px;font-weight:bold;color:#14213D;text-align:{align};'>{esc(qr_cue)}</div>"
                f"<div dir='ltr' style='margin-top:10px;font-size:15px;color:#585046;text-align:{align};'>{esc(truncate_verbatim_short(meta.share_url, 60))}</div>"
                f"<div dir='{direction}' style='margin-top:18px;font-size:18px;font-weight:bold;color:#0F5132;text-align:{align};'>{esc(footer_note)}</div>"
                f"</div>"
            ),
        ))
    else:
        # ===== 1200 x 630 LINK PREVIEW (OG) =====
        pill_w = 200.0
        pill_h = 38.0
        pill_rect = (
            pymupdf.Rect(inner_l, pad + 32, inner_l + pill_w, pad + 32 + pill_h)
            if is_ar
            else pymupdf.Rect(inner_r - pill_w, pad + 32, inner_r, pad + 32 + pill_h)
        )
        sh_pill = page.new_shape()
        sh_pill.draw_rect(pill_rect)
        sh_pill.finish(fill=(0.910, 0.953, 0.929), color=(0.059, 0.318, 0.196), width=1.4)
        sh_pill.commit()
        text_boxes.append((
            pymupdf.Rect(pill_rect.x0 + 6, pill_rect.y0 + 8, pill_rect.x1 - 6, pill_rect.y1 - 4),
            f"<div style='text-align:center;font-size:16px;font-weight:bold;color:#0F5132;'>{ver_label}</div>",
        ))

        head_x0 = inner_l + pill_w + 16 if is_ar else inner_l + 68
        head_x1 = inner_r - 68 if is_ar else inner_r - pill_w - 16
        text_boxes.append((
            pymupdf.Rect(head_x0, pad + 34, head_x1, pad + 82),
            (
                f"<div dir='{direction}' style='text-align:{align};font-size:21px;font-weight:bold;color:#14213D;'>"
                f"{esc(brand_title)}</div>"
            ),
        ))

        qr_size = 148.0
        rail_w = 186.0
        main_x0 = inner_l + rail_w + 26 if is_ar else inner_l
        main_x1 = inner_r if is_ar else inner_r - rail_w - 26
        qr_x0 = inner_l + 10 if is_ar else inner_r - qr_size - 6
        qr_rect = pymupdf.Rect(qr_x0, 122, qr_x0 + qr_size, 122 + qr_size)
        _draw_qr_vector(page, qr_rect, meta.share_url)

        text_boxes.append((
            pymupdf.Rect(qr_x0 - 12, 276, qr_x0 + qr_size + 14, 344),
            (
                f"<div dir='{direction}' style='text-align:center;font-size:13px;font-weight:bold;color:#585046;'>"
                f"{esc(qr_cue)}</div>"
            ),
        ))

        og_src_dir, _ = _script_dir_and_align(meta.source, is_ar)
        og_title_dir, og_title_align = _script_dir_and_align(meta.title, is_ar)
        text_boxes.append((
            pymupdf.Rect(main_x0, 114, main_x1, 258),
            (
                f"<div style='text-align:{align};'>"
                f"<div dir='{direction}' style='font-size:16px;font-weight:bold;color:#7A5A12;text-align:{align};'>"
                f"<span dir='{og_src_dir}'>{esc(truncate_verbatim_short(meta.source, 44))}</span>{demo_inline} &nbsp;·&nbsp; "
                f"<span style='color:#8F3520;'>{esc(meta.changed_label)}</span>"
                f" &nbsp;·&nbsp; <span style='color:#0F5132;'>{esc(meta.date_range)}</span></div>"
                f"<div dir='{og_title_dir}' style='margin-top:8px;font-size:28px;font-weight:bold;line-height:1.3;color:#14213D;text-align:{og_title_align};'>"
                f"{esc(truncate_verbatim_short(meta.title, 85))}</div>"
                f"</div>"
            ),
        ))

        _draw_mini_woven_timeline(page, pymupdf.Rect(main_x0, 266, main_x1, 340), inv, is_ar=is_ar)

        half_gap = 16.0
        half_w = (inner_r - inner_l - half_gap) / 2.0
        left_box = pymupdf.Rect(inner_l, 362, inner_l + half_w, 530)
        right_box = pymupdf.Rect(inner_l + half_w + half_gap, 362, inner_r, 530)
        before_box = right_box if is_ar else left_box
        after_box = left_box if is_ar else right_box

        og_b_dir, og_b_align = _script_dir_and_align(meta.before_excerpt, is_ar)
        sh_b = page.new_shape()
        sh_b.draw_rect(before_box)
        sh_b.finish(fill=(0.984, 0.941, 0.925), color=(0.710, 0.325, 0.235), width=1.4)
        sh_b.commit()
        text_boxes.append((
            pymupdf.Rect(before_box.x0 + 16, before_box.y0 + 14, before_box.x1 - 16, before_box.y1 - 10),
            (
                f"<div style='text-align:{align};'>"
                f"<div dir='{direction}' style='font-size:14px;font-weight:bold;color:#8F3520;text-align:{align};'>{esc(before_lbl)}</div>"
                f"<div dir='{og_b_dir}' style='margin-top:6px;font-size:18px;line-height:1.42;color:#14213D;text-align:{og_b_align};'>"
                f"{esc(truncate_verbatim_short(meta.before_excerpt, 96))}</div></div>"
            ),
        ))

        og_a_dir, og_a_align = _script_dir_and_align(meta.after_excerpt, is_ar)
        sh_a = page.new_shape()
        sh_a.draw_rect(after_box)
        sh_a.finish(fill=(0.933, 0.965, 0.945), color=(0.059, 0.318, 0.196), width=1.4)
        sh_a.commit()
        text_boxes.append((
            pymupdf.Rect(after_box.x0 + 16, after_box.y0 + 14, after_box.x1 - 16, after_box.y1 - 10),
            (
                f"<div style='text-align:{align};'>"
                f"<div dir='{direction}' style='font-size:14px;font-weight:bold;color:#0F5132;text-align:{align};'>{esc(after_lbl)}</div>"
                f"<div dir='{og_a_dir}' style='margin-top:6px;font-size:18px;line-height:1.42;color:#14213D;text-align:{og_a_align};'>"
                f"{esc(truncate_verbatim_short(meta.after_excerpt, 96))}</div></div>"
            ),
        ))

        text_boxes.append((
            pymupdf.Rect(inner_l, 546, inner_r, height - pad - 8),
            (
                f"<div dir='{direction}' style='text-align:{align};font-size:15px;font-weight:bold;color:#0F5132;'>"
                f"{esc(footer_note)}</div>"
            ),
        ))

    text_pdf_bytes = _render_text_boxes_pdf(
        width, height, text_boxes, archive=archive, font_css=font_css
    )
    text_doc = pymupdf.open(stream=text_pdf_bytes, filetype="pdf")
    page.show_pdf_page(page.rect, text_doc, 0, overlay=True)

    pix = page.get_pixmap(matrix=pymupdf.Matrix(1, 1), alpha=False)
    return pix.tobytes("png"), meta


def build_backend_demo_investigation(lang: Literal["en", "ar"] = "en") -> InvestigationResult:
    """Explicitly labeled DEMO / تجريبي payload matching the Saudi non-oil exports pitch case."""
    caps = [
        CaptureRecord(
            capture_id="demo_cap_1",
            original_url="https://www.stats.gov.sa/demo-gastat-q1-2024",
            archive_url="https://web.archive.org/web/20240418093000/https://www.stats.gov.sa/",
            capture_timestamp="20240418093000",
            capture_iso="2024-04-18T09:30:00+00:00",
            digest="DEMO_DIGEST_1",
        ),
        CaptureRecord(
            capture_id="demo_cap_2",
            original_url="https://www.aleqt.com/demo-exports-q1",
            archive_url="https://web.archive.org/web/20240421131500/https://www.aleqt.com/",
            capture_timestamp="20240421131500",
            capture_iso="2024-04-21T13:15:00+00:00",
            digest="DEMO_DIGEST_2",
        ),
        CaptureRecord(
            capture_id="demo_cap_3",
            original_url="https://www.asharqbusiness.com/demo-exports-clarified",
            archive_url="https://web.archive.org/web/20240502110000/https://www.asharqbusiness.com/",
            capture_timestamp="20240502110000",
            capture_iso="2024-05-02T11:00:00+00:00",
            digest="DEMO_DIGEST_3",
        ),
    ]
    snaps = [
        ExtractedSnapshot(
            snapshot_id="demo_snap_1",
            capture_id="demo_cap_1",
            archive_url=caps[0].archive_url,
            original_url=caps[0].original_url,
            canonical_url=caps[0].original_url,
            capture_timestamp="20240418093000",
            capture_iso="2024-04-18T09:30:00+00:00",
            publisher="General Authority for Statistics (GASTAT) — DEMO",
            title="Q1 2024 International Trade Bulletin (DEMO)",
            body_text="Preliminary estimates show total non-oil exports (including re-exports) rose 15% in Q1 2024.",
            language="en",
            simhash="demo0001aabbccdd",
            word_count=15,
            extraction_method="demo_sample",
        ),
        ExtractedSnapshot(
            snapshot_id="demo_snap_2",
            capture_id="demo_cap_2",
            archive_url=caps[1].archive_url,
            original_url=caps[1].original_url,
            canonical_url=caps[1].original_url,
            capture_timestamp="20240421131500",
            capture_iso="2024-04-21T13:15:00+00:00",
            publisher="Al Eqtisadiah — DEMO",
            title="Non-oil exports jump nearly 15% (DEMO)",
            body_text="Non-oil exports jumped by nearly 15% in Q1, supported by re-exports.",
            language="en",
            simhash="demo0002aabbccdd",
            word_count=13,
            extraction_method="demo_sample",
        ),
        ExtractedSnapshot(
            snapshot_id="demo_snap_3",
            capture_id="demo_cap_3",
            archive_url=caps[2].archive_url,
            original_url=caps[2].original_url,
            canonical_url=caps[2].original_url,
            capture_timestamp="20240502110000",
            capture_iso="2024-05-02T11:00:00+00:00",
            publisher="Asharq Business — DEMO",
            title="National non-oil exports grow 11.4% (DEMO)",
            body_text="National non-oil exports (excluding re-exports) grew 11.4%, reaching 15% once re-exported goods are included.",
            language="en",
            simhash="demo0003aabbccdd",
            word_count=15,
            extraction_method="demo_sample",
        ),
    ]
    qual = EvidenceQualityBreakdown(
        exact_match_a=True,
        exact_match_b=True,
        offsets_valid=True,
        provenance_valid=True,
        deterministic_consistent=True,
        llm_audit_passed=True,
        computed_score=1.0,
    )
    chgs = [
        VerifiedChange(
            change_id="demo_chg_1",
            before_text="Preliminary estimates show total non-oil exports (including re-exports) rose 15% in Q1 2024.",
            after_text="National non-oil exports (excluding re-exports) grew 11.4%, reaching 15% once re-exported goods are included.",
            source_snapshot_a="demo_snap_1",
            source_snapshot_b="demo_snap_3",
            before_offset_start=0,
            before_offset_end=89,
            after_offset_start=0,
            after_offset_end=108,
            archive_url_a=caps[0].archive_url,
            archive_url_b=caps[2].archive_url,
            capture_timestamp_a="20240418093000",
            capture_timestamp_b="20240502110000",
            change_type="numeric_change",
            explanation_en="Direct national exports grew 11.4% while 15% included re-exports.",
            explanation_ar="نمت الصادرات الوطنية المباشرة 11.4% بينما شملت نسبة 15% إعادة التصدير.",
            significance="high",
            verification_status="VERIFIED CHANGE",
            evidence_quality=qual,
        )
    ]
    return InvestigationResult(
        investigation_id="demo_saudi_non_oil_exports",
        created_at="2024-05-02T11:30:00+00:00",
        status="completed",
        input_text="Saudi non-oil exports rose 15% in Q1 2024",
        input_type="claim",
        ui_language=lang,
        normalized_input=NormalizedInput(
            input_type="claim",
            input_language="en",
            atomic_claim="Saudi non-oil exports rose 15% in Q1 2024.",
            named_entities=["GASTAT", "Saudi Arabia"],
            dates=["Q1 2024"],
            numbers=["15%"],
            arabic_search_queries=[],
            english_search_queries=[],
            ambiguities=[],
        ),
        captures=caps,
        snapshots=snaps,
        version_graph=VersionGraph(
            nodes=["demo_snap_1", "demo_snap_2", "demo_snap_3"],
            edges=[
                VersionGraphEdge(
                    from_snapshot_id="demo_snap_1",
                    to_snapshot_id="demo_snap_2",
                    from_timestamp="20240418093000",
                    to_timestamp="20240421131500",
                    similarity_score=0.72,
                    same_story=True,
                    alignment_method="demo_fixture",
                ),
                VersionGraphEdge(
                    from_snapshot_id="demo_snap_2",
                    to_snapshot_id="demo_snap_3",
                    from_timestamp="20240421131500",
                    to_timestamp="20240502110000",
                    similarity_score=0.68,
                    same_story=True,
                    alignment_method="demo_fixture",
                ),
            ],
        ),
        verified_changes=chgs,
        possible_changes=[],
        memo=EditorMemo(
            origin_en="DEMO fixture",
            origin_ar="بيانات تجريبية",
            timeline_en="DEMO",
            timeline_ar="تجريبي",
            key_findings_en="DEMO",
            key_findings_ar="تجريبي",
            why_it_matters_en="DEMO",
            why_it_matters_ar="تجريبي",
            limitations_en="DEMO",
            limitations_ar="تجريبي",
            full_memo_en="DEMO",
            full_memo_ar="تجريبي",
            word_count_en=1,
            word_count_ar=1,
            earliest_found_caveat="DEMO",
        ),
        diagnostics=InvestigationDiagnostics(
            configured_primary_model="DEMO",
            configured_secondary_model="DEMO",
            configured_classifier_model="DEMO",
        ),
    )
