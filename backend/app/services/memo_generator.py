"""Stage 6: Newsroom Editor Memo Generator and Markdown/PDF Exporter."""

from __future__ import annotations

import html as html_lib
import io
from pathlib import Path

import pymupdf

from app.config import Settings, get_settings
from app.schemas import (
    EditorMemo,
    ExtractedSnapshot,
    GroqCallTelemetry,
    GroqMemoSchema,
    InvestigationResult,
    VerifiedChange,
)
from app.services.arabic_nlp import format_arabic_datetime, format_english_datetime
from app.services.groq_client import GroqService


def _trim_to_max_words(text: str, max_words: int = 150) -> str:
    words = (text or "").split()
    if len(words) <= max_words:
        return (text or "").strip()
    trimmed = " ".join(words[:max_words]).rstrip(".,;،؛ ")
    return f"{trimmed}."


def _assemble_full_memo(sections: dict[str, str], lang: str, max_words: int = 150) -> tuple[str, int]:
    if lang == "ar":
        ordered = [
            f"الأصل: {sections['origin']}",
            f"التسلسل الزمني: {sections['timeline']}",
            f"النتائج الرئيسية: {sections['key_findings']}",
            f"الأهمية التحريرية: {sections['why_it_matters']}",
            f"القيود: {sections['limitations']}",
        ]
    else:
        ordered = [
            f"Origin: {sections['origin']}",
            f"Timeline: {sections['timeline']}",
            f"Key findings: {sections['key_findings']}",
            f"Why it matters: {sections['why_it_matters']}",
            f"Limitations: {sections['limitations']}",
        ]

    combined = "\n".join(ordered)
    words = combined.split()
    if len(words) <= max_words:
        return combined, len(words)

    # Proportionally tighten each section so full memo stays <= max_words cleanly
    per_section_budget = max(14, (max_words - 14) // 5)
    tightened = []
    for line in ordered:
        prefix, _, body = line.partition(":")
        tight_body = _trim_to_max_words(body.strip(), per_section_budget)
        tightened.append(f"{prefix}: {tight_body}")
    final_text = "\n".join(tightened)
    final_words = final_text.split()
    if len(final_words) > max_words:
        final_text = _trim_to_max_words(final_text, max_words)
        final_words = final_text.split()
    return final_text, len(final_words)


def build_deterministic_memo_fallback(
    snapshots: list[ExtractedSnapshot],
    verified_changes: list[VerifiedChange],
    discovery_notes: list[str],
) -> EditorMemo:
    """Build strictly grounded bilingual memo deterministically when LLM is bypassed (e.g. offline eval)."""
    ordered = sorted(snapshots, key=lambda s: s.capture_timestamp)
    earliest = ordered[0] if ordered else None
    latest = ordered[-1] if ordered else None

    if earliest and latest:
        origin_en = (
            f"Earliest archived version found (not confirmed original) captured "
            f"{format_english_datetime(earliest.capture_iso)} ({earliest.archive_url})."
        )
        origin_ar = (
            f"أقدم نسخة مؤرشفة عُثر عليها (وليست بالضرورة الأصل المؤكد) التُقطت في "
            f"{format_arabic_datetime(earliest.capture_iso)} ({earliest.archive_url})."
        )
        timeline_en = (
            f"{len(ordered)} snapshots analyzed from {format_english_datetime(earliest.capture_iso)} "
            f"to {format_english_datetime(latest.capture_iso)}."
        )
        timeline_ar = (
            f"تم تحليل {len(ordered)} نسخ من {format_arabic_datetime(earliest.capture_iso)} "
            f"إلى {format_arabic_datetime(latest.capture_iso)}."
        )
    else:
        origin_en = "No archived capture retrieved."
        origin_ar = "لم يتم استرجاع أي نسخة مؤرشفة."
        timeline_en = "No chronological timeline available."
        timeline_ar = "لا يتوفر تسلسل زمني."

    if verified_changes:
        top = verified_changes[0]
        findings_en = (
            f"{len(verified_changes)} verified change(s) confirmed; notably {top.change_type}: "
            f"{top.explanation_en}"
        )
        findings_ar = (
            f"تم التحقق من {len(verified_changes)} تغيّر(ات) موثقة؛ أبرزها ({top.change_type}): "
            f"{top.explanation_ar}"
        )
    else:
        findings_en = "No verified substantive edits passed exact-quote verification across compared snapshots."
        findings_ar = "لم تُرصد تعديلات جوهرية موثقة اجتازت مطابقة الاقتباس الدقيق بين النسخ."

    why_en = "Visible revision history clarifies how reported figures, attributions, or wording evolved over time."
    why_ar = "توضح سجلّات التعديل كيفية تغيّر الأرقام أو الإسناد أو الصياغة عبر الزمن دون الجزم بالدوافع."

    lim_en = (
        "Earliest archive capture reflects crawler availability, not necessarily original publication; "
        + (discovery_notes[-1] if discovery_notes else "unarchived edits may exist.")
    )
    lim_ar = (
        "أقدم نسخة مؤرشفة تعكس توقيت الأرشفة وليس بالضرورة وقت النشر الأصلي، وقد توجد تعديلات غير مؤرشفة."
    )

    full_en, wc_en = _assemble_full_memo(
        {
            "origin": origin_en,
            "timeline": timeline_en,
            "key_findings": findings_en,
            "why_it_matters": why_en,
            "limitations": lim_en,
        },
        "en",
    )
    full_ar, wc_ar = _assemble_full_memo(
        {
            "origin": origin_ar,
            "timeline": timeline_ar,
            "key_findings": findings_ar,
            "why_it_matters": why_ar,
            "limitations": lim_ar,
        },
        "ar",
    )

    return EditorMemo(
        origin_en=origin_en,
        origin_ar=origin_ar,
        timeline_en=timeline_en,
        timeline_ar=timeline_ar,
        key_findings_en=findings_en,
        key_findings_ar=findings_ar,
        why_it_matters_en=why_en,
        why_it_matters_ar=why_ar,
        limitations_en=lim_en,
        limitations_ar=lim_ar,
        full_memo_en=full_en,
        full_memo_ar=full_ar,
        word_count_en=wc_en,
        word_count_ar=wc_ar,
        earliest_found_caveat="Earliest archived capture discovered is distinct from confirmed original publication.",
    )


async def generate_editor_memo_with_groq(
    snapshots: list[ExtractedSnapshot],
    verified_changes: list[VerifiedChange],
    discovery_notes: list[str],
    *,
    groq_service: GroqService,
    settings: Settings | None = None,
) -> tuple[EditorMemo, GroqCallTelemetry]:
    """Generate a concise bilingual newsroom memo (<=150 words) strictly from verified changes."""
    cfg = settings or get_settings()
    ordered = sorted(snapshots, key=lambda s: s.capture_timestamp)
    earliest = ordered[0]
    latest = ordered[-1]

    verified_summary_lines = []
    for chg in verified_changes[:8]:
        verified_summary_lines.append(
            f"- [{chg.change_id}] ({chg.change_type}, {chg.capture_timestamp_a} -> {chg.capture_timestamp_b}) "
            f"BEFORE: \"{chg.before_text[:180]}\" | AFTER: \"{chg.after_text[:180]}\" | "
            f"EXPLANATION: {chg.explanation_en}"
        )

    system_prompt = (
        "You are a senior investigative newsroom editor writing an ATHAR AI verification memo.\n"
        "Strict newsroom rules:\n"
        "1. Rely ONLY on the verified changes and archive metadata provided below.\n"
        "2. Maximum 150 words TOTAL for English sections combined, and maximum 150 words TOTAL for Arabic sections combined (aim for ~100-135 words each).\n"
        "3. Clearly distinguish 'earliest archived version found' from 'confirmed original publication'.\n"
        "4. Include zero unsupported allegations, zero intent claims, and zero recommendations about what to publish.\n"
        "5. Provide neutral, factual phrasing in both English and Arabic."
    )

    user_prompt = (
        f"Earliest capture found: {earliest.capture_iso} | URL: {earliest.archive_url} | "
        f"Declared publication_date: {earliest.publication_date or 'unspecified'}\n"
        f"Latest capture found: {latest.capture_iso} | URL: {latest.archive_url}\n"
        f"Total snapshots aligned: {len(ordered)}\n"
        f"Discovery/Archive notes: {'; '.join(discovery_notes[:5])}\n\n"
        f"VERIFIED CHANGES ONLY ({len(verified_changes)}):\n"
        + ("\n".join(verified_summary_lines) if verified_summary_lines else "None — no verified edits found.")
    )

    schema_out, telemetry = await groq_service.complete_structured(
        stage="memo_generation",
        model_id=cfg.groq_secondary_model,
        schema_cls=GroqMemoSchema,
        schema_name="athar_editor_memo",
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        temperature=0.1,
        max_completion_tokens=1200,
        allow_fallback=False,
    )

    full_en, wc_en = _assemble_full_memo(
        {
            "origin": schema_out.origin_en,
            "timeline": schema_out.timeline_en,
            "key_findings": schema_out.key_findings_en,
            "why_it_matters": schema_out.why_it_matters_en,
            "limitations": schema_out.limitations_en,
        },
        "en",
        max_words=150,
    )
    full_ar, wc_ar = _assemble_full_memo(
        {
            "origin": schema_out.origin_ar,
            "timeline": schema_out.timeline_ar,
            "key_findings": schema_out.key_findings_ar,
            "why_it_matters": schema_out.why_it_matters_ar,
            "limitations": schema_out.limitations_ar,
        },
        "ar",
        max_words=150,
    )

    memo = EditorMemo(
        origin_en=schema_out.origin_en,
        origin_ar=schema_out.origin_ar,
        timeline_en=schema_out.timeline_en,
        timeline_ar=schema_out.timeline_ar,
        key_findings_en=schema_out.key_findings_en,
        key_findings_ar=schema_out.key_findings_ar,
        why_it_matters_en=schema_out.why_it_matters_en,
        why_it_matters_ar=schema_out.why_it_matters_ar,
        limitations_en=schema_out.limitations_en,
        limitations_ar=schema_out.limitations_ar,
        full_memo_en=full_en,
        full_memo_ar=full_ar,
        word_count_en=wc_en,
        word_count_ar=wc_ar,
        earliest_found_caveat="Earliest archived version found may differ from the original first publication.",
    )
    return memo, telemetry


def render_memo_markdown(inv: InvestigationResult, lang: str = "en") -> str:
    """Render a clean editorial Markdown dossier for export."""
    memo = inv.memo
    is_ar = lang == "ar"
    lines: list[str] = []

    if is_ar:
        lines.append("# أثر للذكاء الصحفي | مذكرة التحرير الاستقصائية")
        lines.append("")
        lines.append(f"- **معرّف التحقيق:** `{inv.investigation_id}`")
        lines.append(f"- **المدخل:** {inv.input_text}")
        lines.append(f"- **الحالة:** `{inv.status}`")
        lines.append(f"- **التاريخ:** {format_arabic_datetime(inv.created_at)}")
        lines.append("")
        if memo:
            lines.append("## ملخص المحرر")
            lines.append(f"- **الأصل (أقدم نسخة مؤرشفة):** {memo.origin_ar}")
            lines.append(f"- **التسلسل الزمني:** {memo.timeline_ar}")
            lines.append(f"- **النتائج الرئيسية:** {memo.key_findings_ar}")
            lines.append(f"- **الأهمية التحريرية:** {memo.why_it_matters_ar}")
            lines.append(f"- **القيود:** {memo.limitations_ar}")
            lines.append(f"- **عدد الكلمات:** {memo.word_count_ar}")
            lines.append("")
        lines.append("## التغييرات الموثّقة")
        if not inv.verified_changes:
            lines.append("لم تُرصد تغييرات موثّقة اجتازت التحقق الدقيق.")
        for chg in inv.verified_changes:
            lines.append(f"### `{chg.change_id}` — `{chg.change_type}` ({chg.verification_status})")
            lines.append(f"- **الشرح:** {chg.explanation_ar}")
            lines.append(f"- **قبل ({format_arabic_datetime(chg.capture_timestamp_a)}):** `{chg.before_text}`")
            lines.append(f"- **بعد ({format_arabic_datetime(chg.capture_timestamp_b)}):** `{chg.after_text}`")
            lines.append(f"- **الإزاحة الحرفية:** A`[{chg.before_offset_start}:{chg.before_offset_end}]` · B`[{chg.after_offset_start}:{chg.after_offset_end}]`")
            lines.append(f"- **مصدر الأرشيف (أ):** {chg.archive_url_a}")
            lines.append(f"- **مصدر الأرشيف (ب):** {chg.archive_url_b}")
            lines.append("")
    else:
        lines.append("# ATHAR AI | Investigative Newsroom Memo")
        lines.append("")
        lines.append(f"- **Investigation ID:** `{inv.investigation_id}`")
        lines.append(f"- **Submitted Input:** {inv.input_text}")
        lines.append(f"- **Status:** `{inv.status}`")
        lines.append(f"- **Generated:** {format_english_datetime(inv.created_at)}")
        lines.append("")
        if memo:
            lines.append("## Editor Memo")
            lines.append(f"- **Origin:** {memo.origin_en}")
            lines.append(f"- **Timeline:** {memo.timeline_en}")
            lines.append(f"- **Key findings:** {memo.key_findings_en}")
            lines.append(f"- **Why it matters:** {memo.why_it_matters_en}")
            lines.append(f"- **Limitations:** {memo.limitations_en}")
            lines.append(f"- **Word count:** {memo.word_count_en} words")
            lines.append("")
        lines.append("## Verified Changes & Provenance")
        if not inv.verified_changes:
            lines.append("No verified substantive changes passed exact-quote verification.")
        for chg in inv.verified_changes:
            lines.append(f"### `{chg.change_id}` — `{chg.change_type}` ({chg.verification_status})")
            lines.append(f"- **Explanation:** {chg.explanation_en}")
            lines.append(f"- **Before ({chg.capture_timestamp_a}):** `{chg.before_text}`")
            lines.append(f"- **After ({chg.capture_timestamp_b}):** `{chg.after_text}`")
            lines.append(f"- **Offsets:** A`[{chg.before_offset_start}:{chg.before_offset_end}]` | B`[{chg.after_offset_start}:{chg.after_offset_end}]`")
            lines.append(f"- **Archive A:** {chg.archive_url_a}")
            lines.append(f"- **Archive B:** {chg.archive_url_b}")
            lines.append(f"- **Evidence Quality Score:** {chg.evidence_quality.computed_score}")
            lines.append("")

    lines.append("---")
    lines.append("*ATHAR AI reveals what changed. Humans decide what it means.*")
    return "\n".join(lines)


def _find_arabic_font_css() -> str:
    """Locate a reliable Arabic-capable TTF on Windows/Linux for PyMuPDF Story rendering."""
    candidates = [
        Path(r"C:\Windows\Fonts\tahoma.ttf"),
        Path(r"C:\Windows\Fonts\arial.ttf"),
        Path(r"C:\Windows\Fonts\segoeui.ttf"),
        Path("/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    ]
    for fpath in candidates:
        if fpath.exists():
            # PyMuPDF Story supports archive path or font-family fallback
            return str(fpath)
    return ""


def render_memo_pdf_bytes(inv: InvestigationResult, lang: str = "en") -> bytes:
    """Generate a high-craft editorial PDF dossier with proper bilingual/RTL support."""
    is_ar = lang == "ar"
    memo = inv.memo
    direction = "rtl" if is_ar else "ltr"
    align = "right" if is_ar else "left"

    esc = html_lib.escape
    font_path = _find_arabic_font_css()
    font_rule = (
        f"@font-face {{ font-family: 'AtharSans'; src: url('{font_path.replace(chr(92), '/')}'); }}"
        if font_path
        else ""
    )
    font_stack = "'AtharSans', sans-serif" if font_path else "sans-serif"

    title_text = "أثر للذكاء الصحفي · مذكرة التحرير" if is_ar else "ATHAR AI · Investigative Editor Memo"
    subtitle_text = (
        "أثر يُظهر ما تغيّر، والإنسان يقرّر ما يعنيه ذلك."
        if is_ar
        else "ATHAR AI reveals what changed. Humans decide what it means."
    )

    sections_html = ""
    if memo:
        rows = (
            [
                ("الأصل", memo.origin_ar),
                ("التسلسل الزمني", memo.timeline_ar),
                ("النتائج الرئيسية", memo.key_findings_ar),
                ("الأهمية", memo.why_it_matters_ar),
                ("القيود", memo.limitations_ar),
            ]
            if is_ar
            else [
                ("Origin", memo.origin_en),
                ("Timeline", memo.timeline_en),
                ("Key findings", memo.key_findings_en),
                ("Why it matters", memo.why_it_matters_en),
                ("Limitations", memo.limitations_en),
            ]
        )
        for label, body in rows:
            sections_html += (
                f"<div class='sec'><div class='sec-label'>{esc(label)}</div>"
                f"<div class='sec-body'>{esc(body)}</div></div>"
            )

    changes_html = ""
    for chg in inv.verified_changes[:12]:
        expl = chg.explanation_ar if is_ar else chg.explanation_en
        changes_html += f"""
        <div class='chg'>
          <div class='chg-head'>
            <span class='badge'>{esc(chg.change_type)}</span>
            <span class='status'>{esc(chg.verification_status)} · {chg.evidence_quality.computed_score:.2f}</span>
          </div>
          <div class='expl'>{esc(expl)}</div>
          <div class='quote-box'><span class='q-tag'>{'قبل' if is_ar else 'BEFORE'}:</span> {esc(chg.before_text or '[ADDED]')}</div>
          <div class='quote-box'><span class='q-tag'>{'بعد' if is_ar else 'AFTER'}:</span> {esc(chg.after_text or '[DELETED]')}</div>
          <div class='prov'>{esc(chg.archive_url_a)} -> {esc(chg.archive_url_b)}</div>
        </div>
        """

    if not changes_html:
        empty_note = "لا توجد تغييرات موثّقة في هذا التقرير." if is_ar else "No verified changes recorded in this dossier."
        changes_html = f"<p style='color:#475569'>{esc(empty_note)}</p>"

    html_doc = f"""
    <html>
    <head>
      <style>
        {font_rule}
        body {{ font-family: {font_stack}; direction: {direction}; text-align: {align}; color: #0F172A; font-size: 10pt; line-height: 1.5; }}
        .header {{ border-bottom: 2px solid #C59B27; padding-bottom: 10px; margin-bottom: 14px; }}
        .brand {{ font-size: 16pt; font-weight: bold; color: #0A1120; }}
        .tagline {{ font-size: 9pt; color: #64748B; margin-top: 3px; }}
        .meta {{ background: #F8FAFC; border: 1px solid #E2E8F0; padding: 8px 10px; margin-bottom: 14px; font-size: 8.5pt; color: #334155; }}
        h2 {{ font-size: 12pt; color: #0A1120; border-bottom: 1px solid #E2E8F0; padding-bottom: 4px; margin-top: 14px; }}
        .sec {{ margin-bottom: 8px; }}
        .sec-label {{ font-weight: bold; color: #8A6914; font-size: 9.5pt; }}
        .sec-body {{ color: #1E293B; }}
        .chg {{ border: 1px solid #CBD5E1; border-left: 3px solid #C59B27; padding: 8px 10px; margin-bottom: 10px; }}
        .chg-head {{ font-size: 8.5pt; font-weight: bold; margin-bottom: 4px; }}
        .badge {{ background: #0A1120; color: #FACC15; padding: 2px 6px; }}
        .status {{ color: #047857; margin-left: 8px; margin-right: 8px; }}
        .expl {{ margin-bottom: 6px; font-weight: bold; }}
        .quote-box {{ background: #F8FAFC; padding: 4px 6px; margin-bottom: 4px; font-size: 9pt; }}
        .q-tag {{ font-weight: bold; color: #475569; }}
        .prov {{ font-size: 7.5pt; color: #64748B; word-break: break-all; }}
      </style>
    </head>
    <body>
      <div class='header'>
        <div class='brand'>{esc(title_text)}</div>
        <div class='tagline'>{esc(subtitle_text)}</div>
      </div>
      <div class='meta'>
        <div><b>ID:</b> {esc(inv.investigation_id)} · <b>Status:</b> {esc(inv.status)} · <b>Snapshots:</b> {len(inv.snapshots)}</div>
        <div><b>Input:</b> {esc(inv.input_text[:220])}</div>
      </div>
      <h2>{'مذكرة المحرر' if is_ar else 'Editor Memo'}</h2>
      {sections_html}
      <h2>{'الأدلة والتغييرات الموثّقة' if is_ar else 'Verified Evidence & Provenance'}</h2>
      {changes_html}
    </body>
    </html>
    """

    try:
        story = pymupdf.Story(html=html_doc)
        writer_buf = io.BytesIO()
        mediabox = pymupdf.paper_rect("a4")
        where = mediabox + (36, 36, -36, -36)
        writer = pymupdf.DocumentWriter(writer_buf)
        more = True
        while more:
            dev = writer.begin_page(mediabox)
            more, _ = story.place(where)
            story.draw(dev, None)
            writer.end_page()
        writer.close()
        return writer_buf.getvalue()
    except Exception:
        # Fallback ReportLab minimal PDF
        from reportlab.lib.pagesizes import A4
        from reportlab.pdfgen import canvas

        buf = io.BytesIO()
        c = canvas.Canvas(buf, pagesize=A4)
        c.setFont("Helvetica-Bold", 14)
        c.drawString(40, 800, "ATHAR AI | Investigative Editor Memo")
        c.setFont("Helvetica", 10)
        y = 775
        for line in render_memo_markdown(inv, "en").splitlines()[:45]:
            c.drawString(40, y, line[:95])
            y -= 15
            if y < 50:
                c.showPage()
                y = 800
        c.save()
        return buf.getvalue()
