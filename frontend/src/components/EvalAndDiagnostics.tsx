"use client";

import { useEffect, useState } from "react";
import {
  Activity,
  AlertCircle,
  CheckCircle2,
  Cpu,
  Download,
  GitCompare,
  Loader2,
  Play,
  ShieldAlert,
} from "lucide-react";
import { atharApi } from "@/lib/atharApi";
import {
  DiagnosticsResponse,
  EvalReport,
  InvestigationResult,
  UILanguage,
} from "@/lib/types";

export function EvalPanel({ lang }: { lang: UILanguage }) {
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
      setErrorMsg(err instanceof Error ? err.message : "Failed to run evaluation.");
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
      setErrorMsg(err instanceof Error ? err.message : "Model comparison failed.");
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

  return (
    <div className="space-y-5">
      <div className="athar-card flex flex-wrap items-center justify-between gap-3 p-5">
        <div>
          <h2 className="font-display text-xl font-bold text-[var(--text-primary)]">
            {lang === "ar"
              ? "مجموعة التقييم المرجعية (٣٦ حالة ثنائية اللغة)"
              : "Golden Set Evaluation Benchmark (36 Bilingual Cases)"}
          </h2>
          <p className="text-xs text-[var(--text-secondary)]">
            {lang === "ar"
              ? "مقاييس حقيقية مستخرجة من تنفيذ خط المعالجة الفعلي."
              : "Real metrics measured by running the pipeline across 36 Arabic & English cases."}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <label className="inline-flex items-center gap-2 rounded-[10px] border border-[var(--border-sand)] bg-[var(--bg-elevated)] px-3 py-2 text-xs text-[var(--text-primary)] cursor-pointer">
            <input
              type="checkbox"
              checked={useLiveGroq}
              onChange={(e) => setUseLiveGroq(e.target.checked)}
              className="accent-[var(--color-primary)]"
            />
            {lang === "ar" ? "تشغيل عبر Groq الحي (٨ حالات)" : "Use Live Groq API (8 cases)"}
          </label>

          <button
            type="button"
            disabled={loading}
            onClick={() => runEval(useLiveGroq)}
            className="inline-flex min-h-[40px] items-center gap-1.5 rounded-[10px] bg-[var(--color-primary)] px-4 py-2 text-xs font-semibold text-[var(--color-primary-contrast)] hover:opacity-90 disabled:opacity-50 cursor-pointer"
          >
            {loading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Play className="h-3.5 w-3.5" />}
            {lang === "ar" ? "تشغيل التقييم" : "Run Evaluation"}
          </button>

          <button
            type="button"
            disabled={comparing}
            onClick={runCompare}
            className="inline-flex min-h-[40px] items-center gap-1.5 rounded-[10px] border border-[var(--color-gold)] bg-[var(--color-gold-soft)] px-3.5 py-2 text-xs font-semibold text-[var(--text-primary)] disabled:opacity-50 cursor-pointer"
          >
            {comparing ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <GitCompare className="h-3.5 w-3.5" />}
            {lang === "ar" ? "مقارنة النماذج" : "Compare 20B vs 120B"}
          </button>

          {report && (
            <button
              type="button"
              onClick={downloadMd}
              className="inline-flex min-h-[40px] items-center gap-1.5 rounded-[10px] border border-[var(--border-sand)] bg-[var(--bg-subtle)] px-3.5 py-2 text-xs font-medium text-[var(--text-primary)] cursor-pointer"
            >
              <Download className="h-3.5 w-3.5" />
              Markdown
            </button>
          )}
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
                <span>Precision: {(item.report.change_detection_precision * 100).toFixed(1)}%</span>
                <span>Recall: {(item.report.change_detection_recall * 100).toFixed(1)}%</span>
                <span>Quote Acc: {(item.report.quote_accuracy * 100).toFixed(1)}%</span>
                <span>Groq OK: {(item.report.groq_api_success_rate * 100).toFixed(1)}%</span>
                <span>Avg Latency: {item.report.avg_latency_ms} ms</span>
              </div>
            </div>
          ))}
        </div>
      )}

      {report && (
        <>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
            {[
              ["Exact Quote Accuracy", `${(report.quote_accuracy * 100).toFixed(1)}%`, true],
              ["Version Matching", `${(report.version_matching_precision * 100).toFixed(1)}%`, true],
              ["Change Precision", `${(report.change_detection_precision * 100).toFixed(1)}%`, false],
              ["Change Recall", `${(report.change_detection_recall * 100).toFixed(1)}%`, false],
              ["False Positive Rate", `${(report.false_positive_rate * 100).toFixed(1)}%`, false],
              ["Arabic Matching", `${(report.arabic_matching_performance * 100).toFixed(1)}%`, true],
              ["Memo Faithfulness", `${(report.memo_faithfulness * 100).toFixed(1)}%`, true],
              ["Snapshot Recall", `${(report.snapshot_discovery_recall * 100).toFixed(1)}%`, false],
              ["Avg Case Latency", `${report.avg_latency_ms.toFixed(1)} ms`, false],
              [
                "Groq API Success",
                report.use_live_groq ? `${(report.groq_api_success_rate * 100).toFixed(1)}%` : "Offline mode",
                false,
              ],
            ].map(([title, val, highlight]) => (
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
                  <th className="px-3.5 py-3 text-start">ID</th>
                  <th className="px-3.5 py-3 text-start">Category</th>
                  <th className="px-3.5 py-3 text-start">Lang</th>
                  <th className="px-3.5 py-3 text-start">Expected</th>
                  <th className="px-3.5 py-3 text-start">Predicted</th>
                  <th className="px-3.5 py-3 text-start">Quote Acc</th>
                  <th className="px-3.5 py-3 text-start">Result</th>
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
                      {(c.quote_exact_accuracy * 100).toFixed(0)}%
                    </td>
                    <td className="px-3.5 py-2.5">
                      {c.passed ? (
                        <span className="inline-flex items-center gap-1 rounded-full bg-[var(--color-primary-soft)] px-2 py-0.5 text-[10px] font-bold text-[var(--color-primary)]">
                          <CheckCircle2 className="h-3 w-3" /> PASS
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 rounded-full bg-[var(--color-alert-soft)] px-2 py-0.5 text-[10px] font-bold text-[var(--color-alert)]">
                          <AlertCircle className="h-3 w-3" /> FAIL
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
}: {
  lang: UILanguage;
  activeInvestigation: InvestigationResult | null;
}) {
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
        Loading diagnostics...
      </div>
    );
  }

  return (
    <div className="space-y-5">
      {diag && (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          {Object.entries(diag.configured_models).map(([role, info]) => (
            <div key={role} className="athar-card p-4">
              <div className="flex items-center justify-between text-xs">
                <span className="uppercase tracking-wider text-[var(--text-secondary)]">{role} model</span>
                <Cpu className="h-4 w-4 text-[var(--color-gold)]" />
              </div>
              <div className="mt-1.5 font-mono-code text-sm font-bold text-[var(--text-primary)]">{info.id}</div>
              <div className="mt-2 flex flex-wrap gap-1.5 text-[10px]">
                <span className="rounded bg-[var(--bg-subtle)] px-2 py-0.5 text-[var(--color-primary)]">
                  {info.capabilities.structured_output}
                </span>
                <span className="rounded bg-[var(--bg-subtle)] px-2 py-0.5 text-[var(--text-secondary)]">
                  ctx {info.capabilities.context_window.toLocaleString()}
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
                      ? "Verified on Groq"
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
            {lang === "ar" ? "حالة الربط مع Groq والمزودين" : "Live Groq & Search Integration Status"}
          </div>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <div className="rounded-[12px] border border-[var(--border-sand)] bg-[var(--bg-elevated)] p-3">
              <div className="text-[var(--text-secondary)]">GROQ_API_KEY</div>
              <div className="mt-1 font-bold text-[var(--text-primary)]">
                {diag.groq_api_key_configured ? "Configured (Backend Only)" : "Missing in .env"}
              </div>
            </div>
            <div className="rounded-[12px] border border-[var(--border-sand)] bg-[var(--bg-elevated)] p-3">
              <div className="text-[var(--text-secondary)]">Groq Endpoint</div>
              <div className="mt-1 font-bold text-[var(--text-primary)]">
                {diag.groq_live_check.reachable
                  ? `Connected (${diag.groq_live_check.available_models_count} models)`
                  : diag.groq_live_check.error || "Not connected"}
              </div>
            </div>
            <div className="rounded-[12px] border border-[var(--border-sand)] bg-[var(--bg-elevated)] p-3">
              <div className="text-[var(--text-secondary)]">Claim Search Providers</div>
              <div className="mt-1 font-bold text-[var(--text-primary)]">
                {diag.search_providers_configured.length > 0
                  ? diag.search_providers_configured.join(", ")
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
              {lang === "ar" ? "سجل استدعاءات Groq للتحقيق الحالي" : "Active Investigation Groq Telemetry"}
            </span>
            <span className="font-mono-code text-[var(--text-secondary)]">
              {activeInvestigation.diagnostics.total_tokens} tokens ·{" "}
              {activeInvestigation.diagnostics.total_latency_ms} ms
            </span>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-start">
              <thead className="border-b border-[var(--border-sand)] text-[var(--text-secondary)]">
                <tr>
                  <th className="py-2 text-start">Stage</th>
                  <th className="py-2 text-start">Model</th>
                  <th className="py-2 text-start">Mode</th>
                  <th className="py-2 text-start">Tokens</th>
                  <th className="py-2 text-start">Latency</th>
                  <th className="py-2 text-start">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border-sand)]">
                {activeInvestigation.diagnostics.groq_calls.map((c, idx) => (
                  <tr key={idx}>
                    <td className="py-2 font-mono-code text-[var(--text-primary)]">{c.stage}</td>
                    <td className="py-2 font-mono-code text-[var(--color-gold)]">{c.model}</td>
                    <td className="py-2 font-mono-code text-[var(--text-secondary)]">{c.structured_mode}</td>
                    <td className="py-2 font-mono-code text-[var(--text-primary)]">{c.total_tokens}</td>
                    <td className="py-2 font-mono-code text-[var(--text-primary)]">{c.latency_ms} ms</td>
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
        </div>
      )}

      <div className="athar-card p-5 text-xs">
        <div className="mb-2 flex items-center gap-2 font-bold text-[var(--color-alert)]">
          <ShieldAlert className="h-4 w-4" />
          {lang === "ar"
            ? "سجل الأدلة المستبعدة عند فشل المطابقة الحرفية"
            : "Dropped Evidence Audit Log (Failed Exact Verification)"}
        </div>
        {(activeInvestigation?.diagnostics.dropped_failures.length ||
          diag?.recent_verification_drops.length ||
          0) === 0 ? (
          <p className="text-[var(--text-secondary)]">
            {lang === "ar"
              ? "لم يتم استبعاد أي اقتباس لأن جميع النتائج تطابق المصدر بدقة."
              : "Zero dropped quotes — all surfaced diffs passed exact substring & offset verification."}
          </p>
        ) : (
          <ul className="space-y-1.5 font-mono-code text-[11px] text-[var(--color-alert)]">
            {(activeInvestigation?.diagnostics.dropped_failures.length
              ? activeInvestigation.diagnostics.dropped_failures
              : diag?.recent_verification_drops || []
            ).map((f, i) => (
              <li key={i} className="rounded border border-[var(--color-alert)]/30 bg-[var(--color-alert-soft)] p-2">
                [{f.candidate_id}] {f.reason}
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
