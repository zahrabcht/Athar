"use client";

import { useState } from "react";
import { Check, Copy, Download, FileText } from "lucide-react";
import { dictionaries, formatDigits, NumeralMode } from "@/i18n";
import { atharApi } from "@/lib/atharApi";
import { InvestigationResult, UILanguage } from "@/lib/types";

interface MemoCardProps {
  investigation: InvestigationResult;
  lang: UILanguage;
  numerals: NumeralMode;
}

/**
 * Shareable editorial summary card: Origin · What changed · Limits + Copy & Export PDF.
 */
export function MemoCard({ investigation, lang, numerals }: MemoCardProps) {
  const t = dictionaries[lang];
  const [copied, setCopied] = useState(false);

  const memo = investigation.memo;
  if (!memo) return null;

  const isAr = lang === "ar";
  const originText = isAr ? memo.origin_ar : memo.origin_en;
  const changedText = isAr ? memo.key_findings_ar : memo.key_findings_en;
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

  const canDownloadFromBackend = !investigation.is_demo;

  return (
    <section aria-label={t.memo.title} className="athar-card p-5 sm:p-6">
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

          {canDownloadFromBackend && (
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
                <span>{t.memo.exportPdf}</span>
              </a>
            </>
          )}
        </div>
      </div>

      <div className="mt-5 grid grid-cols-1 gap-0 md:grid-cols-3">
        <div className="border-b border-[var(--border-sand)] pb-4 md:border-b-0 md:border-e md:pb-0 md:pe-6">
          <div className="mb-2 flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-[var(--color-gold-text)]">
            <span className="h-0.5 w-5 bg-[var(--color-gold)]" aria-hidden="true" />
            <span>{t.memo.origin}</span>
          </div>
          <p className="text-sm leading-[1.8] text-[var(--text-primary)]" dir="auto">
            {originText}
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
            {changedText}
          </p>
        </div>

        <div className="pt-4 md:ps-6 md:pt-0">
          <div className="mb-2 flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-[var(--color-alert)]">
            <span className="h-0.5 w-5 bg-[var(--color-alert)]" aria-hidden="true" />
            <span>{t.memo.limits}</span>
          </div>
          <p className="text-sm leading-[1.8] text-[var(--text-primary)]" dir="auto">
            {limitsText}
          </p>
        </div>
      </div>
    </section>
  );
}
