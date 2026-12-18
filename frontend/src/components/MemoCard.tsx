"use client";

import { useState } from "react";
import { Check, ChevronDown, ChevronUp, Copy, Download, FileText } from "lucide-react";
import { SaduBackdrop, SaduDivider, SaduEdgeTrim } from "@/components/SaduPatterns";
import { dictionaries, formatDigits, NumeralMode } from "@/i18n";
import { atharApi } from "@/lib/atharApi";
import { InvestigationResult, UILanguage } from "@/lib/types";

interface MemoCardProps {
  investigation: InvestigationResult;
  lang: UILanguage;
  numerals: NumeralMode;
}

function escapeHtml(raw: string): string {
  return raw
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function buildClientMarkdown(investigation: InvestigationResult, lang: UILanguage): string {
  const isAr = lang === "ar";
  const memo = investigation.memo;
  if (!memo) return "";

  const origin = isAr ? memo.origin_ar : memo.origin_en;
  const timeline = isAr ? memo.timeline_ar : memo.timeline_en;
  const changed = isAr ? memo.key_findings_ar : memo.key_findings_en;
  const whyMatters = isAr ? memo.why_it_matters_ar : memo.why_it_matters_en;
  const limits = isAr ? memo.limitations_ar : memo.limitations_en;

  const lines: string[] = [
    `# ${isAr ? "مذكرة أثر التحريرية" : "ATHAR AI — Editor Investigative Memo"}`,
    "",
    investigation.is_demo
      ? isAr
        ? "> **ملاحظة:** بيانات DEMO / تجريبي توضيحية وليست بحثاً حياً في الأرشيف."
        : "> **Note:** DEMO / تجريبي sample fixture, not live archive search."
      : `> ${isAr ? "معرّف التحقيق" : "Investigation ID"}: \`${investigation.investigation_id}\``,
    "",
    `## ${isAr ? "الأصل" : "Origin"}`,
    origin,
    "",
    `_${isAr ? "أقدم نسخة مؤرشفة قد تختلف عن لحظة النشر الأولى." : memo.earliest_found_caveat}_`,
    "",
    `## ${isAr ? "السياق الزمني" : "Timeline"}`,
    timeline,
    "",
    `## ${isAr ? "ما الذي تغيّر" : "Key Findings"}`,
    changed,
    "",
    `## ${isAr ? "لماذا يهمّ هذا التغيّر" : "Why It Matters"}`,
    whyMatters,
    "",
    `## ${isAr ? "الحدود والقيود" : "Limitations"}`,
    limits,
    "",
    `## ${isAr ? "روابط المصادر المؤرشفة" : "Archived Sources"}`,
    ...investigation.snapshots.map(
      (s, i) => `- #${i + 1} (${s.capture_iso}) — ${s.publisher || s.title}: ${s.archive_url}`
    ),
    "",
    `---`,
    isAr ? "الأداة تعرض وأنت تقرّر — ATHAR AI" : "ATHAR AI — The tool shows, you decide",
  ];
  return lines.join("\n");
}

function buildPrintableMemoHtml(investigation: InvestigationResult, lang: UILanguage): string {
  const isAr = lang === "ar";
  const memo = investigation.memo;
  if (!memo) return "";

  const t = dictionaries[lang];
  const origin = escapeHtml(isAr ? memo.origin_ar : memo.origin_en);
  const timeline = escapeHtml(isAr ? memo.timeline_ar : memo.timeline_en);
  const changed = escapeHtml(isAr ? memo.key_findings_ar : memo.key_findings_en);
  const whyMatters = escapeHtml(isAr ? memo.why_it_matters_ar : memo.why_it_matters_en);
  const limits = escapeHtml(isAr ? memo.limitations_ar : memo.limitations_en);

  const sourcesRows = investigation.snapshots
    .map(
      (s, i) =>
        `<li><strong>#${i + 1}</strong> · ${escapeHtml(s.publisher || s.title)} (${escapeHtml(
          s.capture_iso
        )})<br/><span class="url">${escapeHtml(s.archive_url)}</span></li>`
    )
    .join("");

  return `<!DOCTYPE html>
<html lang="${lang}" dir="${isAr ? "rtl" : "ltr"}">
<head>
<meta charset="utf-8" />
<title>${escapeHtml(t.memo.title)}</title>
<style>
  @page { size: A4; margin: 18mm; }
  body { font-family: system-ui, -apple-system, 'Segoe UI', sans-serif; color: #14213D; background: #fff; margin: 0; padding: 24px; line-height: 1.75; }
  .head { border-bottom: 2px solid #0F5132; padding-bottom: 12px; margin-bottom: 16px; display: flex; justify-content: space-between; align-items: center; }
  .brand { font-weight: 800; font-size: 18px; color: #0F5132; }
  .demo-pill { display: inline-block; padding: 4px 10px; border-radius: 6px; border: 1px solid #C9A24B; background: #FBF6E8; color: #7C5C14; font-size: 11px; font-weight: 700; }
  .grid { display: grid; grid-template-columns: 1fr; gap: 12px; }
  .box { border: 1px solid #E5D9C5; border-radius: 8px; padding: 12px 14px; page-break-inside: avoid; }
  .lbl { font-size: 11px; font-weight: 800; text-transform: uppercase; letter-spacing: 0.08em; margin-bottom: 4px; color: #0F5132; }
  .lbl.warn { color: #B5533C; }
  .lbl.gold { color: #9A7420; }
  .url { font-family: monospace; font-size: 11px; color: #555; word-break: break-all; }
  ul { padding-inline-start: 18px; margin: 6px 0 0; font-size: 12px; }
  footer { margin-top: 20px; border-top: 1px solid #E5D9C5; padding-top: 10px; font-size: 11px; color: #6B6257; text-align: center; }
</style>
</head>
<body>
  <div class="head">
    <div class="brand">ATHAR AI | أثر — ${escapeHtml(t.memo.title)}</div>
    ${investigation.is_demo ? '<span class="demo-pill">DEMO / تجريبي</span>' : ""}
  </div>
  <div class="grid">
    <div class="box"><div class="lbl gold">${escapeHtml(t.memo.origin)}</div><div>${origin}</div></div>
    <div class="box"><div class="lbl">${escapeHtml(t.memo.timeline)}</div><div>${timeline}</div></div>
    <div class="box"><div class="lbl">${escapeHtml(t.memo.whatChanged)}</div><div>${changed}</div></div>
    <div class="box"><div class="lbl">${escapeHtml(t.memo.whyItMatters)}</div><div>${whyMatters}</div></div>
    <div class="box"><div class="lbl warn">${escapeHtml(t.memo.limits)}</div><div>${limits}</div></div>
    <div class="box"><div class="lbl">${isAr ? "المصادر المؤرشفة" : "Archived Sources"}</div><ul>${sourcesRows}</ul></div>
  </div>
  <footer>${escapeHtml(t.trust.footer)}</footer>
</body>
</html>`;
}

function renderBidiSafe(text: string) {
  // Isolate embedded ASCII time/code parentheticals like (12:55 UTC) so RTL sentence periods never jump left
  const parts = text.split(/(\([A-Za-z0-9:.\s/-]+\))/g);
  return parts.map((part, idx) =>
    /^\([A-Za-z0-9:.\s/-]+\)$/.test(part) ? (
      <bdi key={idx} dir="ltr">
        {part}
      </bdi>
    ) : (
      <span key={idx}>{part}</span>
    )
  );
}

/**
 * Shareable editorial summary card: Origin · Timeline · What changed · Why it matters · Limits + Copy & Export (Markdown & PDF).
 */
export function MemoCard({ investigation, lang, numerals }: MemoCardProps) {
  const t = dictionaries[lang];
  const [copied, setCopied] = useState(false);
  const [showContext, setShowContext] = useState(false);

  const memo = investigation.memo;
  if (!memo) return null;

  const isAr = lang === "ar";
  const originText = isAr ? memo.origin_ar : memo.origin_en;
  const timelineText = isAr ? memo.timeline_ar : memo.timeline_en;
  const changedText = isAr ? memo.key_findings_ar : memo.key_findings_en;
  const whyMattersText = isAr ? memo.why_it_matters_ar : memo.why_it_matters_en;
  const limitsText = isAr ? memo.limitations_ar : memo.limitations_en;
  const fullMemo = isAr ? memo.full_memo_ar : memo.full_memo_en;
  const wordCount = isAr ? memo.word_count_ar : memo.word_count_en;

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(fullMemo);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // Clipboard fallback ignored if blocked
    }
  };

  const handleDemoMarkdownExport = () => {
    const md = buildClientMarkdown(investigation, lang);
    const blob = new Blob([md], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `athar-memo-${investigation.investigation_id}-${lang}.md`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleDemoPdfPrint = () => {
    const html = buildPrintableMemoHtml(investigation, lang);
    if (!html || typeof document === "undefined") return;
    const iframe = document.createElement("iframe");
    iframe.style.position = "fixed";
    iframe.style.right = "0";
    iframe.style.bottom = "0";
    iframe.style.width = "0";
    iframe.style.height = "0";
    iframe.style.border = "0";
    iframe.setAttribute("aria-hidden", "true");
    document.body.appendChild(iframe);
    const doc = iframe.contentDocument || iframe.contentWindow?.document;
    if (doc) {
      doc.open();
      doc.write(html);
      doc.close();
      setTimeout(() => {
        try {
          iframe.contentWindow?.focus();
          iframe.contentWindow?.print();
        } finally {
          setTimeout(() => iframe.remove(), 1200);
        }
      }, 150);
    } else {
      iframe.remove();
    }
  };

  const canDownloadFromBackend = !investigation.is_demo;

  return (
    <section aria-label={t.memo.title} className="athar-card relative overflow-hidden p-5 sm:p-6">
      <SaduBackdrop />
      <SaduEdgeTrim />
      <div className="relative z-10">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border-sand)] pb-4">
        <div className="flex flex-wrap items-center gap-2.5">
          <span
            className="h-3 w-3 shrink-0 rotate-45 border border-[var(--color-gold)] bg-[var(--color-gold-soft)]"
            aria-hidden="true"
          />
          <h2 className="font-display text-lg font-bold text-[var(--text-primary)]">
            {t.memo.title}
          </h2>
          <span className="whitespace-nowrap shrink-0 rounded-full border border-[var(--border-sand)] bg-[var(--bg-subtle)] px-3 py-0.5 font-mono-code text-[11px] font-medium text-[var(--text-secondary)]">
            {formatDigits(wordCount, numerals)} {t.memo.words}
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={handleCopy}
            className="inline-flex min-h-[44px] sm:min-h-[40px] items-center gap-1.5 rounded-[10px] bg-[var(--color-primary)] px-4 py-2 text-xs font-semibold text-[var(--color-primary-contrast)] hover:opacity-90 transition cursor-pointer"
          >
            {copied ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
            <span>{copied ? t.memo.copied : t.memo.copy}</span>
          </button>

          {canDownloadFromBackend ? (
            <>
              <a
                href={atharApi.getExportMarkdownUrl(investigation.investigation_id, lang)}
                download
                className="inline-flex min-h-[44px] sm:min-h-[40px] items-center gap-1.5 rounded-[10px] border border-[var(--border-sand)] bg-[var(--bg-subtle)] px-3.5 py-2 text-xs font-medium text-[var(--text-primary)] hover:border-[var(--color-gold)] transition"
              >
                <FileText className="h-3.5 w-3.5" aria-hidden="true" />
                <span>{t.memo.exportMd}</span>
              </a>

              <a
                href={atharApi.getExportPdfUrl(investigation.investigation_id, lang)}
                download
                className="inline-flex min-h-[44px] sm:min-h-[40px] items-center gap-1.5 rounded-[10px] border border-[var(--color-gold)]/70 bg-[var(--color-gold-soft)] px-3.5 py-2 text-xs font-semibold text-[var(--text-primary)] hover:border-[var(--color-gold)] transition"
              >
                <Download className="h-3.5 w-3.5" aria-hidden="true" />
                <span>
                  {lang === "ar" ? (
                    <>
                      تصدير ملف <bdi dir="ltr">PDF</bdi>
                    </>
                  ) : (
                    t.memo.exportPdf
                  )}
                </span>
              </a>
            </>
          ) : (
            <>
              <button
                type="button"
                onClick={handleDemoMarkdownExport}
                className="inline-flex min-h-[44px] sm:min-h-[40px] items-center gap-1.5 rounded-[10px] border border-[var(--border-sand)] bg-[var(--bg-subtle)] px-3.5 py-2 text-xs font-medium text-[var(--text-primary)] hover:border-[var(--color-gold)] transition cursor-pointer"
              >
                <FileText className="h-3.5 w-3.5" aria-hidden="true" />
                <span>{t.memo.exportMd}</span>
              </button>

              <button
                type="button"
                onClick={handleDemoPdfPrint}
                className="inline-flex min-h-[44px] sm:min-h-[40px] items-center gap-1.5 rounded-[10px] border border-[var(--color-gold)]/70 bg-[var(--color-gold-soft)] px-3.5 py-2 text-xs font-semibold text-[var(--text-primary)] hover:border-[var(--color-gold)] transition cursor-pointer"
              >
                <Download className="h-3.5 w-3.5" aria-hidden="true" />
                <span>
                  {lang === "ar" ? (
                    <>
                      تصدير ملف <bdi dir="ltr">PDF</bdi>
                    </>
                  ) : (
                    t.memo.exportPdf
                  )}
                </span>
              </button>
            </>
          )}
        </div>
      </div>

      {/* Primary 3-column newsroom broadsheet */}
      <div className="mt-5 grid grid-cols-1 gap-0 md:grid-cols-3">
        <div className="border-b border-[var(--border-sand)] pb-4 md:border-b-0 md:border-e md:pb-0 md:pe-6">
          <div className="mb-2 flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-[var(--color-gold-text)]">
            <span className="h-0.5 w-5 bg-[var(--color-gold)]" aria-hidden="true" />
            <span>{t.memo.origin}</span>
          </div>
          <p className="text-sm leading-[1.8] text-[var(--text-primary)]" dir="auto">
            {renderBidiSafe(originText)}
          </p>
          <p className="mt-2.5 text-[11px] text-[var(--text-secondary)]">
            {t.memo.originCaveat}
          </p>
        </div>

        <div className="border-b border-[var(--border-sand)] py-4 md:border-b-0 md:border-e md:px-6 md:py-0">
          <div className="mb-2 flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-[var(--color-primary)]">
            <span className="h-0.5 w-5 bg-[var(--color-primary)]" aria-hidden="true" />
            <span>{t.memo.whatChanged}</span>
          </div>
          <p className="text-sm leading-[1.8] text-[var(--text-primary)]" dir="auto">
            {renderBidiSafe(changedText)}
          </p>
        </div>

        <div className="pt-4 md:ps-6 md:pt-0">
          <div className="mb-2 flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-[var(--color-alert)]">
            <span className="h-0.5 w-5 bg-[var(--color-alert)]" aria-hidden="true" />
            <span>{t.memo.limits}</span>
          </div>
          <p className="text-sm leading-[1.8] text-[var(--text-primary)]" dir="auto">
            {renderBidiSafe(limitsText)}
          </p>
        </div>
      </div>

      {/* Editorial Context: Timeline & Why It Matters */}
      {(timelineText || whyMattersText) && (
        <div className="mt-4 pt-1">
          <SaduDivider compact />
          <button
            type="button"
            onClick={() => setShowContext((v) => !v)}
            aria-expanded={showContext}
            className="inline-flex min-h-[44px] sm:min-h-[36px] items-center gap-1.5 text-xs font-semibold text-[var(--text-secondary)] hover:text-[var(--text-primary)] cursor-pointer"
          >
            {showContext ? (
              <ChevronUp className="h-3.5 w-3.5" aria-hidden="true" />
            ) : (
              <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
            )}
            <span>{showContext ? t.memo.hideContext : t.memo.showContext}</span>
          </button>

          {showContext && (
            <div className="mt-2.5 grid grid-cols-1 gap-4 rounded-[12px] border border-[var(--border-sand)] bg-[var(--bg-subtle)]/75 p-4 md:grid-cols-2">
              {timelineText && (
                <div>
                  <div className="mb-1 text-[11px] font-bold uppercase tracking-wider text-[var(--color-gold-text)]">
                    {t.memo.timeline}
                  </div>
                  <p className="text-xs leading-[1.8] text-[var(--text-primary)]" dir="auto">
                    {renderBidiSafe(timelineText)}
                  </p>
                </div>
              )}
              {whyMattersText && (
                <div>
                  <div className="mb-1 text-[11px] font-bold uppercase tracking-wider text-[var(--color-primary)]">
                    {t.memo.whyItMatters}
                  </div>
                  <p className="text-xs leading-[1.8] text-[var(--text-primary)]" dir="auto">
                    {renderBidiSafe(whyMattersText)}
                  </p>
                </div>
              )}
            </div>
          )}
        </div>
      )}
      </div>
    </section>
  );
}
