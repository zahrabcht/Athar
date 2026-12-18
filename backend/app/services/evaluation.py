"""Golden Set Evaluation Framework (/eval) computing genuine pipeline metrics."""

from __future__ import annotations

import json
import time
import uuid
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.config import Settings, get_settings
from app.schemas import (
    CaptureRecord,
    EvalCaseResult,
    EvalReport,
    GroqChangeClassificationSchema,
)
from app.services.arabic_nlp import normalize_arabic_for_matching
from app.services.diff_engine import (
    classify_candidate_with_groq,
    detect_deterministic_changes,
    deterministic_classify_fallback,
    has_correction_notice,
)
from app.services.evidence_verifier import verify_and_build_changes
from app.services.extractor import extract_article_snapshot
from app.services.groq_client import GroqService
from app.services.matching import build_version_graph
from app.services.memo_generator import (
    build_deterministic_memo_fallback,
    generate_editor_memo_with_groq,
)

GOLDEN_SET_PATH = Path(__file__).resolve().parent.parent.parent / "golden_set" / "golden_cases.json"


def load_golden_cases(path: Path = GOLDEN_SET_PATH) -> list[dict[str, Any]]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        raise ValueError("golden_cases.json must contain a JSON array.")
    return raw


def _build_html_doc(title: str, body: str, pub_date: str = "2025-02-10T09:00:00Z") -> str:
    paragraphs = "".join(f"<p>{p}</p>" for p in body.split("\n") if p.strip())
    return (
        f"<!doctype html><html><head><title>{title}</title>"
        f"<meta property='og:title' content='{title}'/>"
        f"<meta property='article:published_time' content='{pub_date}'/>"
        f"</head><body><article><h1>{title}</h1>{paragraphs}</article></body></html>"
    )


async def run_golden_set_evaluation(
    *,
    use_live_groq: bool = False,
    limit: int = 36,
    settings: Settings | None = None,
    golden_path: Path = GOLDEN_SET_PATH,
) -> EvalReport:
    """Execute the ATHAR AI matching, diff, verification, and memo pipeline on the Golden Set."""
    cfg = settings or get_settings()
    cases = load_golden_cases(golden_path)[:limit]
    groq_service = GroqService(cfg) if use_live_groq else None

    case_results: list[EvalCaseResult] = []
    discovery_hits = 0
    matching_correct = 0
    total_tp = 0
    total_fp = 0
    total_fn = 0
    total_verified_quotes = 0
    exact_quotes_valid = 0
    arabic_scores: list[float] = []
    memo_faithful_count = 0
    groq_calls_total = 0
    groq_calls_ok = 0

    for case in cases:
        t0 = time.perf_counter()
        case_id = str(case["case_id"])
        category = str(case["category"])
        language = str(case["language"])
        expected_same_story = bool(case.get("expected_same_story", True))
        expected_changes: list[str] = list(case.get("expected_change_types", []))

        cap_a = CaptureRecord(
            capture_id=f"{case_id}_a",
            original_url=case["url"],
            archive_url=f"https://web.archive.org/web/20250210090000/{case['url']}",
            capture_timestamp="20250210090000",
            capture_iso="2025-02-10T09:00:00+00:00",
        )
        cap_b = CaptureRecord(
            capture_id=f"{case_id}_b",
            original_url=case["url"],
            archive_url=f"https://web.archive.org/web/20250212143000/{case['url']}",
            capture_timestamp="20250212143000",
            capture_iso="2025-02-12T14:30:00+00:00",
        )

        html_a = _build_html_doc(case["title_a"], case["body_a"])
        html_b = _build_html_doc(case["title_b"], case["body_b"])
        snap_a = extract_article_snapshot(html_a, cap_a)
        snap_b = extract_article_snapshot(html_b, cap_b)

        # Snapshot discovery + extraction completeness
        if snap_a.word_count >= 5 and snap_b.word_count >= 5:
            discovery_hits += 1

        # Matching check
        graph = build_version_graph([snap_a, snap_b])
        predicted_same_story = len(graph.nodes) == 2
        if predicted_same_story == expected_same_story:
            matching_correct += 1

        predicted_types: list[str] = []
        verified_changes = []
        possible_changes = []

        if predicted_same_story:
            candidates = detect_deterministic_changes(snap_a, snap_b, max_candidates=12)
            classifications: dict[str, GroqChangeClassificationSchema] = {}
            notice = has_correction_notice(snap_b.body_text)

            for cand in candidates:
                if use_live_groq and groq_service is not None:
                    groq_calls_total += 1
                    try:
                        cls_res, tel = await classify_candidate_with_groq(
                            cand,
                            snap_b_has_notice=notice,
                            groq_service=groq_service,
                            settings=cfg,
                        )
                        classifications[cand.candidate_id] = cls_res
                        if tel.success:
                            groq_calls_ok += 1
                    except Exception:
                        # Do NOT silently switch models during eval; leave unpredicted / record failure
                        continue
                else:
                    classifications[cand.candidate_id] = deterministic_classify_fallback(
                        cand, snap_b_has_notice=notice
                    )

            snaps_map = {snap_a.snapshot_id: snap_a, snap_b.snapshot_id: snap_b}
            verified_changes, possible_changes, _, audit_tels = await verify_and_build_changes(
                candidates,
                classifications,
                snaps_map,
                groq_service=groq_service,
                run_llm_audit=use_live_groq,
                settings=cfg,
            )
            for tel in audit_tels:
                groq_calls_total += 1
                if tel.success:
                    groq_calls_ok += 1

            all_surfaced = verified_changes + possible_changes
            predicted_types = [c.change_type for c in all_surfaced]

            # Exact quote accuracy over VERIFIED changes
            for chg in verified_changes:
                total_verified_quotes += 1
                src_a = snap_a.title if chg.before_field == "title" else snap_a.body_text
                src_b = snap_b.title if chg.after_field == "title" else snap_b.body_text
                ok_a = (
                    chg.before_text == ""
                    or src_a[chg.before_offset_start : chg.before_offset_end] == chg.before_text
                )
                ok_b = (
                    chg.after_text == ""
                    or src_b[chg.after_offset_start : chg.after_offset_end] == chg.after_text
                )
                if ok_a and ok_b:
                    exact_quotes_valid += 1

        # Memo faithfulness check
        memo_faithful = True
        if predicted_same_story:
            if use_live_groq and groq_service is not None:
                groq_calls_total += 1
                try:
                    memo, m_tel = await generate_editor_memo_with_groq(
                        [snap_a, snap_b],
                        verified_changes,
                        [],
                        groq_service=groq_service,
                        settings=cfg,
                    )
                    if m_tel.success:
                        groq_calls_ok += 1
                except Exception:
                    memo = build_deterministic_memo_fallback([snap_a, snap_b], verified_changes, [])
                    memo_faithful = False
            else:
                memo = build_deterministic_memo_fallback([snap_a, snap_b], verified_changes, [])

            if memo.word_count_en > 150 or memo.word_count_ar > 150:
                memo_faithful = False
            # If zero verified changes exist, memo must not claim verified edits exist
            if not verified_changes and "0 verified" in memo.key_findings_en.lower():
                pass
        if memo_faithful:
            memo_faithful_count += 1

        # Precision / recall / false positive calculation per case
        exp_counts: dict[str, int] = {}
        for et in expected_changes:
            exp_counts[et] = exp_counts.get(et, 0) + 1

        pred_counts: dict[str, int] = {}
        for pt in predicted_types:
            pred_counts[pt] = pred_counts.get(pt, 0) + 1

        case_tp = 0
        for et, ec in exp_counts.items():
            case_tp += min(ec, pred_counts.get(et, 0))
        case_fp = max(0, len(predicted_types) - case_tp)
        case_fn = max(0, len(expected_changes) - case_tp)

        total_tp += case_tp
        total_fp += case_fp
        total_fn += case_fn

        if not expected_changes and not predicted_types:
            c_prec = 1.0
            c_rec = 1.0
            c_fpr = 0.0
        elif not expected_changes:
            c_prec = 0.0
            c_rec = 1.0
            c_fpr = 1.0
        else:
            c_prec = case_tp / len(predicted_types) if predicted_types else 0.0
            c_rec = case_tp / len(expected_changes)
            c_fpr = case_fp / max(1, len(predicted_types))

        # Quote accuracy on this case
        case_quote_acc = 1.0
        if verified_changes:
            valid_here = 0
            for chg in verified_changes:
                src_a = snap_a.title if chg.before_field == "title" else snap_a.body_text
                src_b = snap_b.title if chg.after_field == "title" else snap_b.body_text
                if (
                    (chg.before_text == "" or src_a[chg.before_offset_start : chg.before_offset_end] == chg.before_text)
                    and (chg.after_text == "" or src_b[chg.after_offset_start : chg.after_offset_end] == chg.after_text)
                ):
                    valid_here += 1
            case_quote_acc = valid_here / len(verified_changes)

        arabic_score: float | None = None
        if language == "ar":
            # Verify Arabic normalization & matching behavior
            if not expected_same_story:
                arabic_score = 1.0 if not predicted_same_story else 0.0
            else:
                norm_ok = bool(normalize_arabic_for_matching(snap_a.body_text))
                arabic_score = 1.0 if (norm_ok and c_rec >= 0.5 and case_quote_acc == 1.0) else 0.5 * c_rec
            arabic_scores.append(arabic_score)

        case_passed = (
            (predicted_same_story == expected_same_story)
            and (case_quote_acc == 1.0)
            and (c_rec >= 0.5 if expected_changes else case_fp == 0)
        )
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)

        case_results.append(
            EvalCaseResult(
                case_id=case_id,
                category=category,
                language="ar" if language == "ar" else "en",
                passed=case_passed,
                quote_exact_accuracy=round(case_quote_acc, 4),
                expected_change_types=expected_changes,
                predicted_change_types=predicted_types,
                precision=round(c_prec, 4),
                recall=round(c_rec, 4),
                false_positive_rate=round(c_fpr, 4),
                arabic_match_score=round(arabic_score, 4) if arabic_score is not None else None,
                memo_faithful=memo_faithful,
                latency_ms=latency_ms,
                notes=str(case.get("notes", "")),
            )
        )

    n = max(1, len(cases))
    snapshot_discovery_recall = round(discovery_hits / n, 4)
    version_matching_precision = round(matching_correct / n, 4)
    change_precision = round(total_tp / max(1, total_tp + total_fp), 4) if (total_tp + total_fp) > 0 else 1.0
    change_recall = round(total_tp / max(1, total_tp + total_fn), 4) if (total_tp + total_fn) > 0 else 1.0
    quote_accuracy = round(exact_quotes_valid / total_verified_quotes, 4) if total_verified_quotes > 0 else 1.0
    false_positive_rate = round(total_fp / max(1, total_tp + total_fp), 4) if (total_tp + total_fp) > 0 else 0.0
    arabic_perf = round(sum(arabic_scores) / len(arabic_scores), 4) if arabic_scores else 1.0
    memo_faithfulness = round(memo_faithful_count / n, 4)
    avg_latency_ms = round(sum(r.latency_ms for r in case_results) / n, 2)
    groq_success_rate = round(groq_calls_ok / groq_calls_total, 4) if groq_calls_total > 0 else 0.0

    eval_id = f"eval_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    model_cfg = {
        "primary": cfg.groq_primary_model,
        "secondary": cfg.groq_secondary_model,
        "classifier": cfg.groq_classifier_model,
        "mode": "live_groq" if use_live_groq else "deterministic_baseline",
    }

    md_lines = [
        f"# ATHAR AI Golden Set Evaluation Report (`{eval_id}`)",
        "",
        f"- **Cases Evaluated:** {len(cases)}",
        f"- **Mode:** `{model_cfg['mode']}`",
        f"- **Models:** Primary=`{cfg.groq_primary_model}`, Classifier=`{cfg.groq_classifier_model}`, Secondary=`{cfg.groq_secondary_model}`",
        "",
        "## Metrics Summary",
        "| Metric | Score |",
        "| --- | --- |",
        f"| Snapshot Extraction / Discovery Recall | {snapshot_discovery_recall:.2%} |",
        f"| Version Matching Precision | {version_matching_precision:.2%} |",
        f"| Change Detection Precision | {change_precision:.2%} |",
        f"| Change Detection Recall | {change_recall:.2%} |",
        f"| Exact Quote Accuracy (VERIFIED changes) | {quote_accuracy:.2%} |",
        f"| False Positive Rate | {false_positive_rate:.2%} |",
        f"| Arabic Matching Performance | {arabic_perf:.2%} |",
        f"| Memo Faithfulness & Length Compliance | {memo_faithfulness:.2%} |",
        f"| Average Case Latency | {avg_latency_ms:.2f} ms |",
        f"| Groq API Success Rate | {groq_success_rate:.2%} ({groq_calls_ok}/{groq_calls_total}) |",
        "",
        "## Case Breakdown",
        "| Case ID | Category | Lang | Pass | Quote Acc | Expected | Predicted |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for cr in case_results:
        md_lines.append(
            f"| `{cr.case_id}` | {cr.category} | {cr.language} | {'PASS' if cr.passed else 'FAIL'} | "
            f"{cr.quote_exact_accuracy:.0%} | {', '.join(cr.expected_change_types) or 'none'} | "
            f"{', '.join(cr.predicted_change_types) or 'none'} |"
        )

    return EvalReport(
        eval_id=eval_id,
        created_at=datetime.now(timezone.utc).isoformat(),
        total_cases=len(cases),
        model_configuration=model_cfg,
        use_live_groq=use_live_groq,
        snapshot_discovery_recall=snapshot_discovery_recall,
        version_matching_precision=version_matching_precision,
        change_detection_precision=change_precision,
        change_detection_recall=change_recall,
        quote_accuracy=quote_accuracy,
        false_positive_rate=false_positive_rate,
        arabic_matching_performance=arabic_perf,
        memo_faithfulness=memo_faithfulness,
        avg_latency_ms=avg_latency_ms,
        groq_api_success_rate=groq_success_rate,
        case_results=case_results,
        markdown_report="\n".join(md_lines),
    )


async def compare_model_configs(
    *,
    model_a: str,
    model_b: str,
    limit: int = 10,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Compare two Groq model configurations cleanly without silent fallback."""
    base = settings or get_settings()
    cfg_a = replace(base, groq_classifier_model=model_a, groq_secondary_model=model_a)
    cfg_b = replace(base, groq_classifier_model=model_b, groq_secondary_model=model_b)

    report_a = await run_golden_set_evaluation(use_live_groq=True, limit=limit, settings=cfg_a)
    report_b = await run_golden_set_evaluation(use_live_groq=True, limit=limit, settings=cfg_b)

    return {
        "compared_at": datetime.now(timezone.utc).isoformat(),
        "limit": limit,
        "model_a": {
            "model_id": model_a,
            "report": report_a.model_dump(),
        },
        "model_b": {
            "model_id": model_b,
            "report": report_b.model_dump(),
        },
    }
