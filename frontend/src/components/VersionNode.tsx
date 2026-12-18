"use client";

import { Calendar, ExternalLink } from "lucide-react";
import { SaduEdgeTrim } from "@/components/SaduPatterns";
import {
  CalendarSystem,
  dictionaries,
  formatAtharDate,
  formatDigits,
  NumeralMode,
} from "@/i18n";
import { ExtractedSnapshot, UILanguage } from "@/lib/types";

interface VersionNodeProps {
  snapshot: ExtractedSnapshot;
  index: number;
  isEarliest: boolean;
  hasShift: boolean;
  shiftCount: number;
  primaryChangeTypeLabel?: string;
  isSelected: boolean;
  lang: UILanguage;
  calendar: CalendarSystem;
  numerals: NumeralMode;
  onSelect: () => void;
}

/**
 * Individual woven thread card representing one archived snapshot version.
 */
export function VersionNode({
  snapshot,
  index,
  isEarliest,
  hasShift,
  shiftCount,
  primaryChangeTypeLabel,
  isSelected,
  lang,
  calendar,
  numerals,
  onSelect,
}: VersionNodeProps) {
  const t = dictionaries[lang];
  const domain = (() => {
    try {
      return new URL(snapshot.original_url).hostname.replace(/^www\./, "");
    } catch {
      return snapshot.publisher || "source";
    }
  })();

  const sourceName = snapshot.publisher || domain;
  const formattedCapture = formatAtharDate(snapshot.capture_iso, lang, calendar, numerals);

  const statusTag = hasShift
    ? `${formatDigits(shiftCount, numerals)} ${t.results.changedTag}`
    : isEarliest
      ? t.results.earliestTag
      : t.results.unchangedTag;

  const srType = primaryChangeTypeLabel || statusTag;
  const srNodeLabel = `${formattedCapture} · ${sourceName} · ${srType}`;

  return (
    <article
      aria-label={srNodeLabel}
      className={`athar-card relative overflow-hidden min-w-0 flex flex-col justify-between p-4 transition ${
        isSelected
          ? "border-[var(--color-gold)] ring-1 ring-[var(--color-gold)]"
          : hasShift
            ? "border-[var(--color-alert)]/55"
            : "border-[var(--border-sand)]"
      }`}
    >
      <SaduEdgeTrim />
      <div>
        <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
          <span
            className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
              hasShift
                ? "bg-[var(--color-alert-soft)] text-[var(--color-alert)]"
                : isEarliest
                  ? "bg-[var(--color-gold-soft)] text-[var(--text-primary)]"
                  : "bg-[var(--color-primary-soft)] text-[var(--color-primary)]"
            }`}
          >
            <span className="h-1.5 w-1.5 rotate-45 bg-current" aria-hidden="true" />
            {statusTag}
          </span>
          <span className="font-mono-code text-[11px] text-[var(--text-muted)]">
            #{formatDigits(index + 1, numerals)}
          </span>
        </div>

        <div
          dir="auto"
          className="break-words text-xs font-semibold text-[var(--text-secondary)]"
        >
          {sourceName}
        </div>

        <h3
          className="mt-1 line-clamp-2 break-words text-sm font-bold text-[var(--text-primary)]"
          dir="auto"
        >
          {snapshot.title || snapshot.original_url}
        </h3>

        <div className="mt-2.5 space-y-1 text-[11px] text-[var(--text-secondary)]">
          <div className="flex items-center gap-1.5">
            <Calendar className="h-3 w-3 shrink-0 text-[var(--color-gold)]" aria-hidden="true" />
            <span>
              <strong>{t.results.captureTime}:</strong>{" "}
              <span className="font-mono-code">
                {formatAtharDate(snapshot.capture_iso, lang, calendar, numerals)}
              </span>
            </span>
          </div>
          {snapshot.publication_date && (
            <div className="ps-4.5">
              <strong>{t.results.publishedTime}:</strong>{" "}
              <span className="font-mono-code">
                {formatAtharDate(snapshot.publication_date, lang, calendar, numerals)}
              </span>
            </div>
          )}
        </div>
      </div>

      <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-[var(--border-sand)] pt-2.5">
        <a
          href={snapshot.archive_url}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex min-h-[44px] sm:min-h-[38px] items-center gap-1 text-xs font-semibold text-[var(--color-primary)] hover:underline"
        >
          <span>{t.results.viewArchived}</span>
          <ExternalLink className="h-3.5 w-3.5 rtl:-scale-x-100" aria-hidden="true" />
        </a>

        {index > 0 && (
          <button
            type="button"
            onClick={onSelect}
            aria-label={`${t.results.openComparison}: ${srNodeLabel}`}
            className="min-h-[44px] sm:min-h-[38px] rounded-[10px] border border-[var(--border-sand)] bg-[var(--bg-subtle)] px-3 py-1.5 text-xs font-semibold text-[var(--text-primary)] hover:border-[var(--color-primary)] transition cursor-pointer"
          >
            {t.results.openComparison}
          </button>
        )}
      </div>
    </article>
  );
}
