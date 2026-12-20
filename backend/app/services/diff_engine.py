"""Stage 5a: Deterministic Diff Engine + Groq-assisted neutral change classification."""

from __future__ import annotations

import re
from difflib import SequenceMatcher

from pydantic import BaseModel

from app.config import Settings, get_settings
from app.schemas import (
    ChangeType,
    DeterministicChangeCandidate,
    ExtractedSnapshot,
    GroqCallTelemetry,
    GroqChangeClassificationSchema,
    SignificanceLevel,
)
from app.services.arabic_nlp import (
    normalize_arabic_for_matching,
    normalize_digits,
    split_sentences_with_offsets,
    tokenize_words_with_offsets,
)
from app.services.groq_client import GroqService
from app.services.matching import align_sentences

_NUM_TOKEN_RE = re.compile(
    r"(?<!\w)(?:[$€£]?\d+(?:[.,]\d+)?(?:\s*(?:%|٪|percent|في المائة|بالمئة|مليون|مليار|ألف|million|billion|thousand|sar|usd|ريال|دولار))?)",
    re.IGNORECASE,
)
_BARE_NUM_RE = re.compile(r"\d+(?:[.,]\d+)?")
_QUOTE_SPAN_RE = re.compile(r'["“«\']([^"”»\']{6,})["”»\']')
_EN_ENTITY_RE = re.compile(r"\b(?:[A-Z][a-zA-Z0-9&\-]{1,}(?:\s+(?:of|for|and|the|with)?\s*[A-Z][a-zA-Z0-9&\-]{1,}){0,5})\b")
_AR_ENTITY_RE = re.compile(
    r"(?:وزارة|هيئة|شركة|مؤسسة|بنك|مجلس|صندوق|وكالة|منظمة|جامعة|مركز|الأمم|المملكة|الرياض|جدة|دبي)\s+[\u0621-\u064A0-9]+(?:\s+[\u0621-\u064A0-9]+){0,3}"
)

_ATTRIBUTION_MARKERS_EN = {
    "said", "stated", "told", "reported", "according to", "claimed", "confirmed",
    "denied", "noted", "added", "announced", "spokesperson", "official", "source",
    "ministry", "authority", "citing", "cited", "revealed",
}
_ATTRIBUTION_MARKERS_AR = {
    "قال", "صرح", "أفاد", "أعلن", "أكد", "نفى", "أوضح", "أضاف", "ذكر",
    "بحسب", "وفق", "وفقا", "نقل", "مصدر", "متحدث", "مسؤول", "الوزارة", "الهيئة",
}
_CORRECTION_MARKERS = {
    "correction", "clarification", "editor's note", "editors' note", "updated",
    "amended", "retracted", "تصحيح", "توضيح", "تنويه", "تحديث", "استدراك", "تعديل",
}
_HEDGING_MARKERS = {
    "nearly", "roughly", "about", "approximately", "around", "reportedly", "allegedly",
    "might", "could", "may", "appears", "suggests", "contributed to",
    "نحو", "تقريبا", "قرابة", "زعم", "يزعم", "ربما", "قد", "يعتقد", "يرجح",
}


def extract_numbers(text: str) -> list[str]:
    """Extract normalized numeric values from Arabic or English text."""
    norm = normalize_digits(text)
    return _BARE_NUM_RE.findall(norm)


def extract_numeric_phrases(text: str) -> list[str]:
    """Extract numbers with attached units (%, SAR, million, ريال, etc.)."""
    norm = normalize_digits(text)
    return [m.group(0).strip() for m in _NUM_TOKEN_RE.finditer(norm) if m.group(0).strip()]


def extract_quotes(text: str) -> list[str]:
    return [m.group(1).strip() for m in _QUOTE_SPAN_RE.finditer(text)]


def extract_entities(text: str) -> list[str]:
    en = [m.group(0).strip() for m in _EN_ENTITY_RE.finditer(text) if len(m.group(0).strip()) > 2]
    ar = [m.group(0).strip() for m in _AR_ENTITY_RE.finditer(text)]
    # Deduplicate while preserving order
    seen: set[str] = set()
    out: list[str] = []
    for item in en + ar:
        norm = normalize_arabic_for_matching(item)
        if norm not in seen:
            seen.add(norm)
            out.append(item)
    return out


def extract_attribution_markers(text: str) -> set[str]:
    norm = normalize_arabic_for_matching(text)
    found: set[str] = set()
    for marker in _ATTRIBUTION_MARKERS_EN:
        if re.search(rf"\b{re.escape(marker)}\b", norm):
            found.add(marker)
    for marker in _ATTRIBUTION_MARKERS_AR:
        norm_m = normalize_arabic_for_matching(marker)
        if norm_m in norm:
            found.add(marker)
    return found


def has_correction_notice(text: str) -> bool:
    norm = normalize_arabic_for_matching(text)
    return any(normalize_arabic_for_matching(m) in norm for m in _CORRECTION_MARKERS)


def compute_word_diff_tokens(text_a: str, text_b: str) -> list[dict[str, str]]:
    """Compute word-level diff preserving original tokens via normalized alignment."""
    toks_a = tokenize_words_with_offsets(text_a)
    toks_b = tokenize_words_with_offsets(text_b)

    norm_a = [normalize_arabic_for_matching(t[0]) or t[0] for t in toks_a]
    norm_b = [normalize_arabic_for_matching(t[0]) or t[0] for t in toks_b]

    matcher = SequenceMatcher(None, norm_a, norm_b, autojunk=False)
    diff_tokens: list[dict[str, str]] = []

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            for k in range(i2 - i1):
                diff_tokens.append({"op": "equal", "text": toks_b[j1 + k][0]})
        elif tag == "delete":
            for i in range(i1, i2):
                diff_tokens.append({"op": "delete", "text": toks_a[i][0]})
        elif tag == "insert":
            for j in range(j1, j2):
                diff_tokens.append({"op": "insert", "text": toks_b[j][0]})
        elif tag == "replace":
            for i in range(i1, i2):
                diff_tokens.append({"op": "delete", "text": toks_a[i][0]})
            for j in range(j1, j2):
                diff_tokens.append({"op": "insert", "text": toks_b[j][0]})

    return diff_tokens


def detect_deterministic_changes(
    snap_a: ExtractedSnapshot,
    snap_b: ExtractedSnapshot,
    *,
    max_candidates: int = 20,
) -> list[DeterministicChangeCandidate]:
    """Run deterministic code-based comparison between two chronological snapshots."""
    candidates: list[DeterministicChangeCandidate] = []
    pair_prefix = f"{snap_a.capture_timestamp}_{snap_b.capture_timestamp}"
    idx_counter = 0

    # 1. Headline comparison
    title_a = (snap_a.title or "").strip()
    title_b = (snap_b.title or "").strip()
    if title_a and title_b and normalize_arabic_for_matching(title_a) != normalize_arabic_for_matching(title_b):
        idx_counter += 1
        nums_a = extract_numbers(title_a)
        nums_b = extract_numbers(title_b)
        candidates.append(
            DeterministicChangeCandidate(
                candidate_id=f"cand_{pair_prefix}_{idx_counter:03d}",
                snapshot_a_id=snap_a.snapshot_id,
                snapshot_b_id=snap_b.snapshot_id,
                deterministic_kind="headline",
                before_text=title_a,
                after_text=title_b,
                before_start=0,
                before_end=len(title_a),
                after_start=0,
                after_end=len(title_b),
                before_field="title",
                after_field="title",
                numeric_details=f"{nums_a} -> {nums_b}" if nums_a != nums_b else "",
                word_diff_tokens=compute_word_diff_tokens(title_a, title_b),
            )
        )

    # 2. Sentence-level alignment on body_text
    sents_a = split_sentences_with_offsets(snap_a.body_text)
    sents_b = split_sentences_with_offsets(snap_b.body_text)
    aligned = align_sentences(sents_a, sents_b)

    for ia, jb, sim in aligned:
        if len(candidates) >= max_candidates:
            break

        if ia is not None and jb is not None:
            sent_a, a_start, a_end = sents_a[ia]
            sent_b, b_start, b_end = sents_b[jb]
            if normalize_arabic_for_matching(sent_a) == normalize_arabic_for_matching(sent_b):
                continue

            idx_counter += 1
            nums_a = extract_numbers(sent_a)
            nums_b = extract_numbers(sent_b)
            phrases_a = extract_numeric_phrases(sent_a)
            phrases_b = extract_numeric_phrases(sent_b)

            quotes_a = extract_quotes(sent_a)
            quotes_b = extract_quotes(sent_b)
            norm_qa = [normalize_arabic_for_matching(q) for q in quotes_a]
            norm_qb = [normalize_arabic_for_matching(q) for q in quotes_b]

            attr_a = extract_attribution_markers(sent_a)
            attr_b = extract_attribution_markers(sent_b)

            ent_a = extract_entities(sent_a)
            ent_b = extract_entities(sent_b)
            norm_ea = {normalize_arabic_for_matching(e) for e in ent_a}
            norm_eb = {normalize_arabic_for_matching(e) for e in ent_b}

            numeric_changed = nums_a != nums_b
            quote_changed = (bool(quotes_a) or bool(quotes_b)) and norm_qa != norm_qb
            entity_changed = norm_ea != norm_eb
            attribution_changed = (attr_a != attr_b) or (bool(attr_a or attr_b) and entity_changed)

            if numeric_changed:
                det_kind = "numeric"
            elif quote_changed:
                det_kind = "quote"
            elif attribution_changed:
                det_kind = "attribution"
            elif entity_changed:
                det_kind = "entity"
            else:
                det_kind = "sentence_replace"

            candidates.append(
                DeterministicChangeCandidate(
                    candidate_id=f"cand_{pair_prefix}_{idx_counter:03d}",
                    snapshot_a_id=snap_a.snapshot_id,
                    snapshot_b_id=snap_b.snapshot_id,
                    deterministic_kind=det_kind,
                    before_text=sent_a,
                    after_text=sent_b,
                    before_start=a_start,
                    before_end=a_end,
                    after_start=b_start,
                    after_end=b_end,
                    before_field="body",
                    after_field="body",
                    numeric_details=(
                        f"Numbers changed: {phrases_a or nums_a} -> {phrases_b or nums_b}"
                        if numeric_changed
                        else ""
                    ),
                    attribution_details=(
                        f"Attribution markers: {sorted(attr_a)} -> {sorted(attr_b)}"
                        if attribution_changed
                        else ""
                    ),
                    entity_details=(
                        f"Entities: {ent_a[:4]} -> {ent_b[:4]}"
                        if entity_changed
                        else ""
                    ),
                    word_diff_tokens=compute_word_diff_tokens(sent_a, sent_b),
                )
            )

        elif ia is not None and jb is None:
            sent_a, a_start, a_end = sents_a[ia]
            if len(sent_a.strip()) < 12:
                continue
            idx_counter += 1
            candidates.append(
                DeterministicChangeCandidate(
                    candidate_id=f"cand_{pair_prefix}_{idx_counter:03d}",
                    snapshot_a_id=snap_a.snapshot_id,
                    snapshot_b_id=snap_b.snapshot_id,
                    deterministic_kind="deletion",
                    before_text=sent_a,
                    after_text="",
                    before_start=a_start,
                    before_end=a_end,
                    after_start=0,
                    after_end=0,
                    before_field="body",
                    after_field="body",
                    word_diff_tokens=[{"op": "delete", "text": sent_a}],
                )
            )

        elif ia is None and jb is not None:
            sent_b, b_start, b_end = sents_b[jb]
            if len(sent_b.strip()) < 12:
                continue
            idx_counter += 1
            candidates.append(
                DeterministicChangeCandidate(
                    candidate_id=f"cand_{pair_prefix}_{idx_counter:03d}",
                    snapshot_a_id=snap_a.snapshot_id,
                    snapshot_b_id=snap_b.snapshot_id,
                    deterministic_kind="addition",
                    before_text="",
                    after_text=sent_b,
                    before_start=0,
                    before_end=0,
                    after_start=b_start,
                    after_end=b_end,
                    before_field="body",
                    after_field="body",
                    word_diff_tokens=[{"op": "insert", "text": sent_b}],
                )
            )

    return candidates


def deterministic_classify_fallback(
    cand: DeterministicChangeCandidate,
    snap_b_has_notice: bool = False,
) -> GroqChangeClassificationSchema:
    """Deterministic classification used only in offline/non-LLM tests (never impersonating Groq)."""
    kind = cand.deterministic_kind
    if kind == "headline":
        ctype: ChangeType = "headline_change"
        sig: SignificanceLevel = "high" if cand.numeric_details else "medium"
        en = "The article headline was revised between archived snapshots."
        ar = "تم تعديل عنوان المقال بين النسختين المؤرشفتين."
    elif kind == "numeric":
        ctype = "numeric_change"
        sig = "high"
        if cand.location_kind in {"table", "headline_figure"}:
            unit_part = f" ({cand.unit})" if cand.unit else ""
            if cand.revision_label == "correction":
                en = f"Official statistics figure corrected in {cand.location_kind.replace('_', ' ')}: {cand.numeric_details}{unit_part}."
                ar = f"تصحيح رقم إحصائي رسمي ({'الجدول' if cand.location_kind == 'table' else 'المؤشر الرئيسي'}): {cand.numeric_details}{unit_part}."
            elif cand.revision_label == "revision":
                en = f"Official statistics figure revised in {cand.location_kind.replace('_', ' ')}: {cand.numeric_details}{unit_part}."
                ar = f"مراجعة رقم إحصائي رسمي ({'الجدول' if cand.location_kind == 'table' else 'المؤشر الرئيسي'}): {cand.numeric_details}{unit_part}."
            else:
                en = f"Statistical figure changed in {cand.location_kind.replace('_', ' ')}: {cand.numeric_details}{unit_part} (no revision or correction label stated on page)."
                ar = f"تغيّر رقم إحصائي ({'الجدول' if cand.location_kind == 'table' else 'المؤشر الرئيسي'}): {cand.numeric_details}{unit_part} (دون تصريح بعبارة مراجعة أو تصحيح في الصفحة)."
        else:
            en = f"A quantitative figure changed ({cand.numeric_details})."
            ar = f"تغيّر رقم أو نسبة واردة في النص ({cand.numeric_details})."
    elif kind == "quote":
        ctype = "quote_altered"
        sig = "high"
        en = "Text inside quotation marks differs between the two captured versions."
        ar = "طرأ تعديل على نص مقتبس بين النسختين."
    elif kind == "attribution":
        ctype = "attribution_change"
        sig = "high"
        en = "Source attribution wording or attributed entity changed."
        ar = "تغيّر إسناد التصريح أو الجهة المنسوب إليها الخبر."
    elif kind == "deletion":
        if snap_b_has_notice:
            ctype = "correction_with_notice"
            sig = "medium"
            en = "A passage present in the earlier capture is absent in the later capture alongside an update notice."
            ar = "تمت إزالة فقرة من النسخة الأقدم مع وجود تنويه بالتعديل في النسخة الأحدث."
        else:
            ctype = "deleted_passage"
            sig = "medium"
            en = "A sentence present in the earlier capture does not appear in the later capture."
            ar = "حُذفت جملة كانت موجودة في النسخة الأقدم من النسخة الأحدث."
    elif kind == "addition":
        if has_correction_notice(cand.after_text):
            ctype = "correction_with_notice"
            sig = "medium"
            en = "An update or clarification notice was added in the later capture."
            ar = "أُضيف تنويه أو توضيح تحريري في النسخة الأحدث."
        else:
            ctype = "added_passage"
            sig = "medium"
            en = "A new passage appears in the later capture that was absent earlier."
            ar = "أُضيفت فقرة جديدة في النسخة الأحدث لم تكن موجودة سابقاً."
    else:
        norm_a = normalize_arabic_for_matching(cand.before_text)
        norm_b = normalize_arabic_for_matching(cand.after_text)
        ratio = SequenceMatcher(None, norm_a, norm_b).ratio()
        tokens_a = set(norm_a.split())
        tokens_b = set(norm_b.split())
        hedges_a = sum(1 for h in _HEDGING_MARKERS if normalize_arabic_for_matching(h) in tokens_a or normalize_arabic_for_matching(h) in norm_a)
        hedges_b = sum(1 for h in _HEDGING_MARKERS if normalize_arabic_for_matching(h) in tokens_b or normalize_arabic_for_matching(h) in norm_b)

        deleted_toks = [t["text"] for t in cand.word_diff_tokens if t["op"] == "delete"]
        inserted_toks = [t["text"] for t in cand.word_diff_tokens if t["op"] == "insert"]
        is_spelling_tweak = (
            len(deleted_toks) == 1
            and len(inserted_toks) == 1
            and SequenceMatcher(
                None,
                normalize_arabic_for_matching(deleted_toks[0]),
                normalize_arabic_for_matching(inserted_toks[0]),
            ).ratio()
            >= 0.72
        )

        if hedges_b > hedges_a:
            ctype = "softened"
            sig = "medium"
            en = "Qualifying or hedging language increased in the later version."
            ar = "تم تلطيف الصياغة أو إضافة عبارات تحفظية في النسخة الأحدث."
        elif hedges_a > hedges_b:
            ctype = "escalated"
            sig = "medium"
            en = "Qualifying language was removed, resulting in stronger phrasing."
            ar = "أُزيلت عبارات التحفظ مما جعل الصياغة أكثر حسماً في النسخة الأحدث."
        elif is_spelling_tweak or (ratio >= 0.96 and not cand.numeric_details and not cand.entity_details):
            ctype = "typo_or_cosmetic"
            sig = "low"
            en = "Minor phrasing or spelling adjustment detected with minimal semantic shift."
            ar = "تعديل طفيف في الصياغة أو الإملاء دون تغيير جوهري في المعنى."
        elif snap_b_has_notice:
            ctype = "correction_with_notice"
            sig = "medium"
            en = "Wording changed in an article carrying an explicit correction or update notice."
            ar = "عُدّلت الصياغة في مقال يتضمن تنويهاً بالتصحيح أو التحديث."
        else:
            ctype = "uncertain"
            sig = "medium"
            en = "The wording changed between archived captures; editorial intent cannot be inferred from text alone."
            ar = "تغيّرت الصياغة بين النسختين المؤرشفتين دون إمكانية الجزم بالسبب من النص وحده."

    return GroqChangeClassificationSchema(
        change_type=ctype,
        significance=sig,
        neutral_explanation_en=en,
        neutral_explanation_ar=ar,
        editorial_caution="ATHAR AI reveals what changed; humans decide what it means.",
    )


class BatchClassificationItem(BaseModel):
    candidate_id: str
    change_type: ChangeType
    significance: SignificanceLevel
    neutral_explanation_en: str
    neutral_explanation_ar: str
    editorial_caution: str


class BatchClassificationSchema(BaseModel):
    items: list[BatchClassificationItem]


async def classify_candidates_batch_with_groq(
    candidates: list[DeterministicChangeCandidate],
    *,
    notice_by_candidate: dict[str, bool],
    groq_service: GroqService,
    settings: Settings | None = None,
) -> tuple[dict[str, GroqChangeClassificationSchema], GroqCallTelemetry]:
    """Classify up to 10 pre-detected deterministic diffs in a single Groq structured call."""
    cfg = settings or get_settings()
    model_id = cfg.groq_classifier_model

    system_prompt = (
        "You are an objective investigative journalism diff analyst for ATHAR AI.\n"
        "You ONLY classify deterministic text diffs already computed in code.\n"
        "For EVERY candidate_id listed, return one entry in `items`.\n"
        "Allowed change_type values: numeric_change, attribution_change, quote_altered, "
        "softened, escalated, deleted_passage, added_passage, headline_change, "
        "typo_or_cosmetic, correction_with_notice, stealth_edit, uncertain.\n"
        "CRITICAL EDITORIAL RULES:\n"
        "1. NEVER claim intent, malice, cover-up, or misinformation.\n"
        "2. Do NOT use 'stealth_edit' simply because text changed; only use 'stealth_edit' if a major "
        "factual/numeric/quote/attribution change occurred AND there is NO correction notice, and even then describe it neutrally.\n"
        "3. Base explanations strictly on the exact BEFORE and AFTER text provided.\n"
        "4. Write concise neutral_explanation_en (English) and neutral_explanation_ar (Arabic)."
    )

    blocks = []
    for cand in candidates:
        blocks.append(
            f"---\n"
            f"candidate_id: {cand.candidate_id}\n"
            f"deterministic_kind: {cand.deterministic_kind}\n"
            f"location_kind: {cand.location_kind}\n"
            f"unit: {cand.unit or 'unspecified'}\n"
            f"explicit_page_label: {cand.revision_label}\n"
            f"field: {cand.before_field} -> {cand.after_field}\n"
            f"numeric_details: {cand.numeric_details or 'none'}\n"
            f"attribution_details: {cand.attribution_details or 'none'}\n"
            f"entity_details: {cand.entity_details or 'none'}\n"
            f"article_b_has_correction_notice: {notice_by_candidate.get(cand.candidate_id, False)}\n"
            f"BEFORE TEXT: {cand.before_text[:350] or '[NONE — PASSAGE ADDED]'}\n"
            f"AFTER TEXT: {cand.after_text[:350] or '[NONE — PASSAGE DELETED]'}"
        )

    batch_out, telemetry = await groq_service.complete_structured(
        stage="diff_classification_batch",
        model_id=model_id,
        schema_cls=BatchClassificationSchema,
        schema_name="athar_change_classification_batch",
        system_prompt=system_prompt,
        user_prompt="\n".join(blocks),
        temperature=0.0,
        max_completion_tokens=4096,
        allow_fallback=False,
    )

    cls_map = {
        item.candidate_id: GroqChangeClassificationSchema(
            change_type=item.change_type,
            significance=item.significance,
            neutral_explanation_en=item.neutral_explanation_en,
            neutral_explanation_ar=item.neutral_explanation_ar,
            editorial_caution=item.editorial_caution,
        )
        for item in batch_out.items
    }
    return cls_map, telemetry


async def classify_candidate_with_groq(
    cand: DeterministicChangeCandidate,
    *,
    snap_b_has_notice: bool,
    groq_service: GroqService,
    settings: Settings | None = None,
) -> tuple[GroqChangeClassificationSchema, GroqCallTelemetry]:
    """Use Groq ONLY to classify and neutrally explain a pre-identified deterministic diff."""
    cfg = settings or get_settings()
    model_id = cfg.groq_classifier_model

    system_prompt = (
        "You are an objective investigative journalism diff analyst for ATHAR AI.\n"
        "You ONLY classify a deterministic text diff that was already computed in code.\n"
        "Allowed change_type values: numeric_change, attribution_change, quote_altered, "
        "softened, escalated, deleted_passage, added_passage, headline_change, "
        "typo_or_cosmetic, correction_with_notice, stealth_edit, uncertain.\n"
        "CRITICAL EDITORIAL RULES:\n"
        "1. NEVER claim intent, malice, cover-up, or misinformation.\n"
        "2. Do NOT use 'stealth_edit' simply because text changed; only use 'stealth_edit' if a major "
        "factual/numeric/quote/attribution change occurred AND there is NO correction notice, and even then describe it neutrally.\n"
        "3. Base explanations strictly on the exact BEFORE and AFTER text provided.\n"
        "4. Write concise neutral_explanation_en (English) and neutral_explanation_ar (Arabic)."
    )

    user_prompt = (
        f"Deterministic kind: {cand.deterministic_kind}\n"
        f"Field: {cand.before_field} -> {cand.after_field}\n"
        f"Numeric details: {cand.numeric_details or 'none'}\n"
        f"Attribution details: {cand.attribution_details or 'none'}\n"
        f"Entity details: {cand.entity_details or 'none'}\n"
        f"Article B contains explicit correction/update notice: {snap_b_has_notice}\n\n"
        f"BEFORE TEXT:\n{cand.before_text or '[NONE — PASSAGE ADDED]'}\n\n"
        f"AFTER TEXT:\n{cand.after_text or '[NONE — PASSAGE DELETED]'}"
    )

    return await groq_service.complete_structured(
        stage="diff_classification",
        model_id=model_id,
        schema_cls=GroqChangeClassificationSchema,
        schema_name="athar_change_classification",
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        temperature=0.0,
        max_completion_tokens=700,
        allow_fallback=False,
    )
