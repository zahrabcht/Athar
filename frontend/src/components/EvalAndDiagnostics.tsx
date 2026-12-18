"use client";

import { useEffect, useState } from "react";
import {
  Activity,
  AlertCircle,
  CheckCircle2,
  Cpu,
  Download,
  GitCompare,
  Info,
  Loader2,
  Play,
  ShieldAlert,
} from "lucide-react";
import { formatDigits, NumeralMode } from "@/i18n";
import { atharApi } from "@/lib/atharApi";
import {
  DiagnosticsResponse,
  EvalReport,
  InvestigationResult,
  UILanguage,
} from "@/lib/types";

export function EvalPanel({
  lang,
  numerals = "western",
}: {
  lang: UILanguage;
  numerals?: NumeralMode;
}) {
  const isAr = lang === "ar";
  const [report, setReport] = useState<EvalReport | null>(null);
  const [loading, setLoading] = useState(false);
  const [useLiveGroq, setUseLiveGroq] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const [comparing, setComparing] = useState(false);
  const [comparison, setComparison] = useState<{
    model_a: { model_id: string; report: EvalReport };
    model_b: { model_id: string; report: EvalReport };
  } | null>(null);

  const runEval = async (live: boolean) => {
    setLoading(true);
    setErrorMsg("");
    try {
      const res = await atharApi.runEval(live, live ? 8 : 36);
      setReport(res);
    } catch (err) {
      setErrorMsg(
        err instanceof Error
          ? err.message
          : isAr
            ? "تعذّر تشغيل التقييم."
            : "Failed to run evaluation."
      );
    } finally {
      setLoading(false);
    }
  };

  const runCompare = async () => {
    setComparing(true);
    setErrorMsg("");
    try {
      const res = await atharApi.compareModels("openai/gpt-oss-20b", "openai/gpt-oss-120b", 6);
      setComparison(res);
    } catch (err) {
      setErrorMsg(
        err instanceof Error
          ? err.message
          : isAr
            ? "تعذّرت مقارنة النماذج."
            : "Model comparison failed."
      );
    } finally {
      setComparing(false);
    }
  };

  useEffect(() => {
    runEval(false);
  }, []);

  const downloadMd = () => {
    if (!report) return;
    const blob = new Blob([report.markdown_report], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `athar-eval-${report.eval_id}.md`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const kpiCards = report
    ? [
        [
          isAr ? "دقة الاقتباس الحرفي" : "Exact Quote Accuracy",
          `${formatDigits((report.quote_accuracy * 100).toFixed(1), numerals)}%`,
          true,
        ],
        [
          isAr ? "دقة مطابقة النسخ" : "Version Matching",
          `${formatDigits((report.version_matching_precision * 100).toFixed(1), numerals)}%`,
          true,
        ],
        [
          isAr ? "دقة رصد التغيّر" : "Change Precision",
          `${formatDigits((report.change_detection_precision * 100).toFixed(1), numerals)}%`,
          false,
        ],
        [
          isAr ? "شمولية الرصد" : "Change Recall",
          `${formatDigits((report.change_detection_recall * 100).toFixed(1), numerals)}%`,
          false,
        ],
        [
          isAr ? "نسبة الإيجابيات الكاذبة" : "False Positive Rate",
          `${formatDigits((report.false_positive_rate * 100).toFixed(1), numerals)}%`,
          false,
        ],
        [
          isAr ? "أداء المطابقة العربية" : "Arabic Matching",
          `${formatDigits((report.arabic_matching_performance * 100).toFixed(1), numerals)}%`,
          true,
        ],
        [
          isAr ? "أمانة المذكرة التحريرية" : "Memo Faithfulness",
          `${formatDigits((report.memo_faithfulness * 100).toFixed(1), numerals)}%`,
          true,
        ],
        [
          isAr ? "استرجاع اللقطات" : "Snapshot Recall",
          `${formatDigits((report.snapshot_discovery_recall * 100).toFixed(1), numerals)}%`,
          false,
        ],
        [
          isAr ? "متوسط زمن الحالة" : "Avg Case Latency",
          `${formatDigits(report.avg_latency_ms.toFixed(1), numerals)} ms`,
          false,
        ],
        [
          isAr ? "نجاح استدعاء Groq" : "Groq API Success",
          report.use_live_groq
            ? `${formatDigits((report.groq_api_success_rate * 100).toFixed(1), numerals)}%`
            : isAr
              ? "وضع دون اتصال"
              : "Offline mode",
          false,
        ],
      ]
    : [];

  return (
    <div className="space-y-5">
      <div className="athar-card space-y-3 p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="font-display text-xl font-bold text-[var(--text-primary)]">
              {isAr
                ? "مجموعة التقييم المرجعية (٣٦ حالة ثنائية اللغة)"
                : "Golden Set Evaluation Benchmark (36 Bilingual Cases)"}
            </h2>
            <p className="text-xs text-[var(--text-secondary)]">
              {isAr
                ? "مقاييس حقيقية مستخرجة من تنفيذ خط المعالجة والمحقق الحرفي على الحالات المرجعية."
                : "Measured directly by running the deterministic diffing & quote-verification pipeline across 36 curated bilingual cases."}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <label className="inline-flex min-h-[44px] sm:min-h-[40px] items-center gap-2 rounded-[10px] border border-[var(--border-sand)] bg-[var(--bg-elevated)] px-3 py-2 text-xs text-[var(--text-primary)] cursor-pointer">
              <input
                type="checkbox"
                checked={useLiveGroq}
                onChange={(e) => setUseLiveGroq(e.target.checked)}
                className="accent-[var(--color-primary)]"
              />
              {isAr ? "تشغيل عبر Groq الحي (٨ حالات)" : "Use Live Groq API (8 cases)"}
            </label>

            <button
              type="button"
              disabled={loading}
              onClick={() => runEval(useLiveGroq)}
              className="inline-flex min-h-[44px] sm:min-h-[40px] items-center gap-1.5 rounded-[10px] bg-[var(--color-primary)] px-4 py-2 text-xs font-semibold text-[var(--color-primary-contrast)] hover:opacity-90 disabled:opacity-50 cursor-pointer"
            >
              {loading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Play className="h-3.5 w-3.5" />}
              {isAr ? "تشغيل التقييم" : "Run Evaluation"}
            </button>

            <button
              type="button"
              disabled={comparing}
              onClick={runCompare}
              className="inline-flex min-h-[44px] sm:min-h-[40px] items-center gap-1.5 rounded-[10px] border border-[var(--color-gold)] bg-[var(--color-gold-soft)] px-3.5 py-2 text-xs font-semibold text-[var(--text-primary)] disabled:opacity-50 cursor-pointer"
            >
              {comparing ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <GitCompare className="h-3.5 w-3.5" />}
              {isAr ? "مقارنة 20B مقابل 120B" : "Compare 20B vs 120B"}
            </button>

            {report && (
              <button
                type="button"
                onClick={downloadMd}
                className="inline-flex min-h-[44px] sm:min-h-[40px] items-center gap-1.5 rounded-[10px] border border-[var(--border-sand)] bg-[var(--bg-subtle)] px-3.5 py-2 text-xs font-medium text-[var(--text-primary)] cursor-pointer"
              >
                <Download className="h-3.5 w-3.5" />
                {isAr ? "تقرير ماركداون" : "Markdown"}
              </button>
            )}
          </div>
        </div>

        {/* Honest Clarifier Notice */}
        <div className="flex items-start gap-2 rounded-[10px] border border-[var(--border-sand)] bg-[var(--bg-subtle)] px-3.5 py-2.5 text-xs text-[var(--text-secondary)]">
          <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[var(--color-gold-text)]" aria-hidden="true" />
          <span>
            {report?.use_live_groq
              ? isAr
                ? "الوضع الحي مفعّل: يتم استدعاء نماذج Groq فعلياً لتصنيف التغيّرات وصياغة المذكرات على ٨ حالات مع تتبّع نسبة النجاح وزمن الاستجابة."
                : "Live Groq mode active: invoking live Groq inference across 8 bilingual cases to measure real API reliability, classification, and latency."
              : isAr
                ? "يعرض التقييم الافتراضي خط الأساس الحتمي للتحقّق من الاقتباسات دون اتصال. فعّل «تشغيل عبر Groq الحي» أو «مقارنة النماذج» لاختبار الاستدلال السحابي الحي."
                : "Initial run measures the Offline Deterministic Baseline (diffing + exact substring/offset quote verification across 36 curated cases). Tick 'Use Live Groq API' or click 'Compare 20B vs 120B' to benchmark live LLM inference."}
          </span>
        </div>
      </div>

      {errorMsg && (
        <div className="rounded-[14px] border border-[var(--color-alert)]/40 bg-[var(--color-alert-soft)] p-3.5 text-xs text-[var(--text-primary)]">
          {errorMsg}
        </div>
      )}

      {comparison && (
        <div className="athar-card grid grid-cols-1 gap-4 p-4 sm:grid-cols-2">
          {[comparison.model_a, comparison.model_b].map((item) => (
            <div key={item.model_id} className="rounded-[12px] border border-[var(--border-sand)] bg-[var(--bg-elevated)] p-4 text-xs">
              <div className="mb-2 font-mono-code font-bold text-[var(--color-primary)]">{item.model_id}</div>
              <div className="grid grid-cols-2 gap-2 text-[var(--text-primary)]">
                <span>{isAr ? "الدقة:" : "Precision:"} {(item.report.change_detection_precision * 100).toFixed(1)}%</span>
                <span>{isAr ? "الاسترجاع:" : "Recall:"} {(item.report.change_detection_recall * 100).toFixed(1)}%</span>
                <span>{isAr ? "دقة الاقتباس:" : "Quote Acc:"} {(item.report.quote_accuracy * 100).toFixed(1)}%</span>
                <span>{isAr ? "نجاح Groq:" : "Groq OK:"} {(item.report.groq_api_success_rate * 100).toFixed(1)}%</span>
                <span>{isAr ? "متوسط الزمن:" : "Avg Latency:"} {item.report.avg_latency_ms} ms</span>
              </div>
            </div>
          ))}
        </div>
      )}

      {report && (
        <>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
            {kpiCards.map(([title, val, highlight]) => (
              <div
                key={String(title)}
                className={`athar-card p-3.5 ${
                  highlight ? "border-[var(--color-primary)]/45" : ""
                }`}
              >
                <div className="text-[11px] text-[var(--text-secondary)]">{title}</div>
                <div className="mt-1 font-mono-code text-lg font-bold text-[var(--text-primary)]">{val}</div>
              </div>
            ))}
          </div>

          <div className="athar-card overflow-x-auto">
            <table className="w-full text-start text-xs">
              <thead className="border-b border-[var(--border-sand)] bg-[var(--bg-subtle)] text-[var(--text-secondary)]">
                <tr>
                  <th className="px-3.5 py-3 text-start">{isAr ? "المعرّف" : "ID"}</th>
                  <th className="px-3.5 py-3 text-start">{isAr ? "الفئة" : "Category"}</th>
                  <th className="px-3.5 py-3 text-start">{isAr ? "اللغة" : "Lang"}</th>
                  <th className="px-3.5 py-3 text-start">{isAr ? "المتوقع" : "Expected"}</th>
                  <th className="px-3.5 py-3 text-start">{isAr ? "الناتج" : "Predicted"}</th>
                  <th className="px-3.5 py-3 text-start">{isAr ? "دقة الاقتباس" : "Quote Acc"}</th>
                  <th className="px-3.5 py-3 text-start">{isAr ? "النتيجة" : "Result"}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border-sand)]">
                {report.case_results.map((c) => (
                  <tr key={c.case_id} className="hover:bg-[var(--bg-subtle)]/50">
                    <td className="px-3.5 py-2.5 font-mono-code text-[var(--text-primary)]">{c.case_id}</td>
                    <td className="px-3.5 py-2.5 text-[var(--text-primary)]">{c.category}</td>
                    <td className="px-3.5 py-2.5 uppercase font-mono-code text-[var(--text-secondary)]">{c.language}</td>
                    <td className="px-3.5 py-2.5 font-mono-code text-[var(--text-secondary)]">
                      {c.expected_change_types.join(", ") || "none"}
                    </td>
                    <td className="px-3.5 py-2.5 font-mono-code text-[var(--text-secondary)]">
                      {c.predicted_change_types.join(", ") || "none"}
                    </td>
                    <td className="px-3.5 py-2.5 font-mono-code text-[var(--color-primary)]">
                      {formatDigits((c.quote_exact_accuracy * 100).toFixed(0), numerals)}%
                    </td>
                    <td className="px-3.5 py-2.5">
                      {c.passed ? (
                        <span className="inline-flex items-center gap-1 rounded-full bg-[var(--color-primary-soft)] px-2 py-0.5 text-[10px] font-bold text-[var(--color-primary)]">
                          <CheckCircle2 className="h-3 w-3" /> {isAr ? "ناجح" : "PASS"}
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 rounded-full bg-[var(--color-alert-soft)] px-2 py-0.5 text-[10px] font-bold text-[var(--color-alert)]">
                          <AlertCircle className="h-3 w-3" /> {isAr ? "إخفاق" : "FAIL"}
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}

export function DiagnosticsPanel({
  lang,
  activeInvestigation,
  numerals = "western",
}: {
  lang: UILanguage;
  activeInvestigation: InvestigationResult | null;
  numerals?: NumeralMode;
}) {
  const isAr = lang === "ar";
  const [diag, setDiag] = useState<DiagnosticsResponse | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    atharApi
      .getDiagnostics()
      .then(setDiag)
      .catch(() => setDiag(null))
      .finally(() => setLoading(false));
  }, [activeInvestigation?.investigation_id]);

  if (loading) {
    return (
      <div className="flex items-center justify-center py-12 text-xs text-[var(--text-secondary)]">
        <Loader2 className="me-2 h-4 w-4 animate-spin text-[var(--color-primary)]" />
        {isAr ? "جارٍ فحص حالة الخادم ونماذج Groq..." : "Loading live diagnostics..."}
      </div>
    );
  }

  const roleLabels: Record<string, string> = isAr
    ? {
        primary: "النموذج الأساسي (التطبيع)",
        secondary: "النموذج الثانوي (المذكّرة)",
        classifier: "نموذج التصنيف والتدقيق",
      }
    : {
        primary: "primary model",
        secondary: "secondary model",
        classifier: "classifier model",
      };

  const activeDrops = activeInvestigation
    ? activeInvestigation.diagnostics.dropped_failures
    : diag?.recent_verification_drops || [];

  return (
    <div className="space-y-5">
      {diag && (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          {Object.entries(diag.configured_models).map(([role, info]) => (
            <div key={role} className="athar-card p-4">
              <div className="flex items-center justify-between text-xs">
                <span className="uppercase tracking-wider text-[var(--text-secondary)]">
                  {roleLabels[role] || role}
                </span>
                <Cpu className="h-4 w-4 text-[var(--color-gold)]" />
              </div>
              <div className="mt-1.5 font-mono-code text-sm font-bold text-[var(--text-primary)]" dir="ltr">
                {info.id}
              </div>
              <div className="mt-2 flex flex-wrap gap-1.5 text-[10px]">
                <span className="rounded bg-[var(--bg-subtle)] px-2 py-0.5 text-[var(--color-primary)]" dir="ltr">
                  {info.capabilities.structured_output}
                </span>
                <span className="rounded bg-[var(--bg-subtle)] px-2 py-0.5 text-[var(--text-secondary)]" dir="ltr">
                  ctx {formatDigits(info.capabilities.context_window.toLocaleString(), numerals)}
                </span>
                {diag.groq_live_check.configured_models_present?.[role] !== undefined && (
                  <span
                    className={`rounded px-2 py-0.5 ${
                      diag.groq_live_check.configured_models_present[role]
                        ? "bg-[var(--color-primary-soft)] text-[var(--color-primary)]"
                        : "bg-[var(--color-alert-soft)] text-[var(--color-alert)]"
                    }`}
                  >
                    {diag.groq_live_check.configured_models_present[role]
                      ? isAr
                        ? "موثّق على Groq"
                        : "Verified on Groq"
                      : isAr
                        ? "غير متحقق عبر الشبكة"
                        : "Unverified online"}
                  </span>
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      {diag && (
        <div className="athar-card p-5 text-xs">
          <div className="mb-3 flex items-center gap-2 font-bold text-[var(--text-primary)]">
            <Activity className="h-4 w-4 text-[var(--color-primary)]" />
            {isAr ? "حالة الربط الحي مع Groq ومحركات البحث" : "Live Groq & Search Integration Status"}
          </div>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <div className="rounded-[12px] border border-[var(--border-sand)] bg-[var(--bg-elevated)] p-3">
              <div className="text-[var(--text-secondary)]" dir="ltr">GROQ_API_KEY</div>
              <div className="mt-1 font-bold text-[var(--text-primary)]">
                {diag.groq_api_key_configured
                  ? isAr
                    ? "مُعدّ في الخادم فقط (سري)"
                    : "Configured (Backend Only)"
                  : isAr
                    ? "غير موجود في .env"
                    : "Missing in .env"}
              </div>
            </div>
            <div className="rounded-[12px] border border-[var(--border-sand)] bg-[var(--bg-elevated)] p-3">
              <div className="text-[var(--text-secondary)]">
                {isAr ? "نقطة اتصال Groq" : "Groq Endpoint"}
              </div>
              <div className="mt-1 font-bold text-[var(--text-primary)]">
                {diag.groq_live_check.reachable
                  ? isAr
                    ? `متصل (${formatDigits(diag.groq_live_check.available_models_count, numerals)} نموذجاً)`
                    : `Connected (${diag.groq_live_check.available_models_count} models)`
                  : diag.groq_live_check.error || (isAr ? "غير متصل" : "Not connected")}
              </div>
            </div>
            <div className="rounded-[12px] border border-[var(--border-sand)] bg-[var(--bg-elevated)] p-3">
              <div className="text-[var(--text-secondary)]">
                {isAr ? "مزودو البحث للادعاءات" : "Claim Search Providers"}
              </div>
              <div className="mt-1 font-bold text-[var(--text-primary)]">
                {diag.search_providers_configured.length > 0
                  ? diag.search_providers_configured.join(", ")
                  : isAr
                    ? "غير مفعّل (وضع الروابط المباشرة)"
                    : "None configured (URL / candidate URLs mode)"}
              </div>
            </div>
          </div>
        </div>
      )}

      {activeInvestigation && (
        <div className="athar-card p-5 text-xs">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <span className="font-bold text-[var(--text-primary)]">
              {isAr ? "سجل استدعاءات Groq للتحقيق الحالي" : "Active Investigation Groq Telemetry"}
            </span>
            {!activeInvestigation.is_demo && (
              <span className="font-mono-code text-[var(--text-secondary)]">
                {isAr
                  ? `${formatDigits(activeInvestigation.diagnostics.total_tokens, numerals)} رمزاً · ${formatDigits(activeInvestigation.diagnostics.total_latency_ms, numerals)} م.ث`
                  : `${formatDigits(activeInvestigation.diagnostics.total_tokens, numerals)} tokens · ${formatDigits(activeInvestigation.diagnostics.total_latency_ms, numerals)} ms`}
              </span>
            )}
          </div>

          {activeInvestigation.is_demo || activeInvestigation.diagnostics.groq_calls.length === 0 ? (
            <p className="rounded-[10px] border border-[var(--border-sand)] bg-[var(--bg-subtle)] px-3.5 py-2.5 text-[var(--text-secondary)]">
              {activeInvestigation.is_demo
                ? isAr
                  ? "العينة التجريبية DEMO تعمل محلياً دون استدعاءات Groq. أرسل رابط مقال حقيقي لعرض سجل التوكنز وزمن الاستجابة الفعلي."
                  : "DEMO / تجريبي fixture executes locally without live Groq API calls. Submit a real article URL to inspect live token & latency telemetry."
                : isAr
                  ? "لم تُسجّل استدعاءات Groq لهذا التحقيق."
                  : "No live Groq inference calls were recorded for this investigation."}
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-start">
                <thead className="border-b border-[var(--border-sand)] text-[var(--text-secondary)]">
                  <tr>
                    <th className="py-2 text-start">{isAr ? "المرحلة" : "Stage"}</th>
                    <th className="py-2 text-start">{isAr ? "النموذج" : "Model"}</th>
                    <th className="py-2 text-start">{isAr ? "الوضع" : "Mode"}</th>
                    <th className="py-2 text-start">{isAr ? "التوكنز" : "Tokens"}</th>
                    <th className="py-2 text-start">{isAr ? "الزمن" : "Latency"}</th>
                    <th className="py-2 text-start">{isAr ? "الحالة" : "Status"}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border-sand)]">
                  {activeInvestigation.diagnostics.groq_calls.map((c, idx) => (
                    <tr key={idx}>
                      <td className="py-2 font-mono-code text-[var(--text-primary)]">{c.stage}</td>
                      <td className="py-2 font-mono-code text-[var(--color-gold)]">{c.model}</td>
                      <td className="py-2 font-mono-code text-[var(--text-secondary)]">{c.structured_mode}</td>
                      <td className="py-2 font-mono-code text-[var(--text-primary)]">
                        {formatDigits(c.total_tokens, numerals)}
                      </td>
                      <td className="py-2 font-mono-code text-[var(--text-primary)]">
                        {formatDigits(c.latency_ms, numerals)} ms
                      </td>
                      <td className="py-2 font-semibold">
                        {c.success ? (
                          <span className="text-[var(--color-primary)]">OK</span>
                        ) : (
                          <span className="text-[var(--color-alert)]">{c.error_message || "ERR"}</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      <div className="athar-card p-5 text-xs">
        <div className="mb-2 flex items-center gap-2 font-bold text-[var(--color-alert)]">
          <ShieldAlert className="h-4 w-4" />
          {activeInvestigation
            ? isAr
              ? "الأدلة المستبعدة في هذا التتبّع عند فشل المطابقة الحرفية"
              : "Active Investigation — Dropped Evidence Audit Log"
            : isAr
              ? "سجل الأدلة المستبعدة تاريخياً عند فشل المطابقة الحرفية"
              : "Recent Verification Drops Across Stored Traces"}
        </div>
        {activeDrops.length === 0 ? (
          <p className="text-[var(--text-secondary)]">
            {isAr
              ? "لم يتم استبعاد أي اقتباس لأن جميع النتائج تطابق المصدر بدقة."
              : "Zero dropped quotes — all surfaced diffs passed exact substring & offset verification."}
          </p>
        ) : (
          <ul dir="auto" className="space-y-1.5 font-mono-code text-[11px] text-[var(--color-alert)]">
            {activeDrops.map((f, i) => (
              <li
                key={i}
                dir="ltr"
                className="rounded border border-[var(--color-alert)]/30 bg-[var(--color-alert-soft)] p-2 text-start"
              >
                [{f.candidate_id}] {f.reason}
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
