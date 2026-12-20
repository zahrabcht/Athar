"use client";

import { ArrowLeftRight, BarChart3, Calendar, ExternalLink, FileSpreadsheet, Info } from "lucide-react";
import { SaduBackdrop, SaduEdgeTrim } from "@/components/SaduPatterns";
import {
  CalendarSystem,
  dictionaries,
  formatAtharDate,
  formatDigits,
  NumeralMode,
} from "@/i18n";
import {
  RevisionLabel,
  StatisticalChangeHighlight,
  UILanguage,
} from "@/lib/types";

interface NumericRevisionHighlightsProps {
  highlights: StatisticalChangeHighlight[];
  lang: UILanguage;
  calendar: CalendarSystem;
  numerals: NumeralMode;
  compact?: boolean;
  onInspectChange?: (snapAId: string, snapBId: string, changeId: string) => void;
}

export function RevisionStatusChip({
  label,
  lang,
}: {
  label: RevisionLabel;
  lang: UILanguage;
}) {
  const t = dictionaries[lang];
  const text = t.officialStats.labels[label] ?? t.officialStats.labels.changed;
  const styleClass =
    label === "correction"
      ? "border-[var(--color-alert)]/55 bg-[var(--color-alert-soft)] text-[var(--color-alert)]"
      : label === "revision"
        ? "border-[var(--color-gold)] bg-[var(--color-gold-soft)] text-[var(--text-primary)]"
        : "border-[var(--border-strong)] bg-[var(--bg-subtle)] text-[var(--text-secondary)]";

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${styleClass}`}
    >
      <span className="h-1.5 w-1.5 rotate-45 bg-current" aria-hidden="true" />
      <span>{text}</span>
    </span>
  );
}

function formatStatDelta(hl: StatisticalChangeHighlight, numerals: NumeralMode): string {
  if (hl.delta_absolute === null || hl.delta_absolute === undefined) return "";
  const sign = hl.delta_absolute > 0 ? "+" : "";
  const absFormatted = formatDigits(hl.delta_absolute, numerals);
  if (hl.delta_percent !== null && hl.delta_percent !== undefined) {
    const pctSign = hl.delta_percent > 0 ? "+" : "";
    return `${sign}${absFormatted} (${pctSign}${formatDigits(hl.delta_percent, numerals)}%)`;
  }
  return `${sign}${absFormatted}`;
}

/**
 * Highlights quantitative changes across tables and headline release figures
 * with Before/After values, Unit, Date, and strict Revision vs Correction vs Changed label.
 */
export function NumericRevisionHighlights({
  highlights,
  lang,
  calendar,
  numerals,
  compact = false,
  onInspectChange,
}: NumericRevisionHighlightsProps) {
  const t = dictionaries[lang];

  if (highlights.length === 0) {
    if (compact) return null;
    return (
      <section
        aria-label={t.officialStats.sectionTitle}
        className="athar-card relative overflow-hidden p-4 sm:p-6"
      >
        <SaduBackdrop />
        <SaduEdgeTrim />
        <div className="relative z-10 flex items-center gap-3 text-xs text-[var(--text-secondary)]">
          <BarChart3 className="h-4 w-4 text-[var(--color-primary)] shrink-0" aria-hidden="true" />
          <span>{t.officialStats.emptyChanges}</span>
        </div>
      </section>
    );
  }

  return (
    <section
      aria-label={t.officialStats.sectionTitle}
      className="athar-card relative overflow-hidden p-4 sm:p-5"
    >
      <SaduBackdrop />
      <SaduEdgeTrim />
      <div className="relative z-10 space-y-3.5">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <BarChart3 className="h-4 w-4 text-[var(--color-primary)] shrink-0" aria-hidden="true" />
              <h3 className="font-display text-base sm:text-lg font-bold text-[var(--text-primary)]">
                {t.officialStats.sectionTitle}
              </h3>
              <span className="rounded-full border border-[var(--color-primary)]/40 bg-[var(--color-primary-soft)] px-2.5 py-0.5 font-mono-code text-[11px] font-semibold text-[var(--color-primary)]">
                {formatDigits(highlights.length, numerals)}
              </span>
            </div>
            {!compact && (
              <p className="mt-1 text-xs text-[var(--text-secondary)]">
                {t.officialStats.sectionSubtitle}
              </p>
            )}
          </div>
        </div>

        <div className={`grid grid-cols-1 gap-3 ${compact ? "" : "lg:grid-cols-2"}`}>
          {highlights.map((hl) => {
            const deltaText = formatStatDelta(hl, numerals);
            const dateBefore = formatAtharDate(hl.date_before || hl.capture_timestamp_a, lang, calendar, numerals);
            const dateAfter = formatAtharDate(hl.date_after || hl.capture_timestamp_b, lang, calendar, numerals);
            return (
              <article
                key={hl.change_id}
                className="rounded-[12px] border border-[var(--border-sand)] bg-[var(--bg-elevated)] p-3.5 space-y-2.5"
              >
                {/* Header: Location badge + Metric label + Revision/Correction/Changed status */}
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="min-w-0 space-y-1">
                    <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                      <span className="inline-flex items-center gap-1 rounded bg-[var(--bg-subtle)] px-2 py-0.5 font-medium text-[var(--text-secondary)]">
                        <FileSpreadsheet className="h-3 w-3 text-[var(--color-gold-text)]" aria-hidden="true" />
                        <span>
                          {hl.location_kind === "table"
                            ? t.officialStats.locationTable
                            : t.officialStats.locationHeadline}
                        </span>
                      </span>
                      {hl.table_title && (
                        <span className="truncate max-w-[220px] font-medium text-[var(--text-muted)]" dir="auto">
                          {hl.table_title}
                        </span>
                      )}
                      {hl.column_label && (
                        <span className="truncate max-w-[180px] rounded border border-[var(--border-sand)] px-1.5 py-0.5 text-[10px] text-[var(--text-secondary)]" dir="auto">
                          {hl.column_label}
                        </span>
                      )}
                    </div>
                    <h4 className="text-sm font-bold text-[var(--text-primary)]" dir="auto">
                      {hl.metric_label}
                    </h4>
                  </div>

                  <RevisionStatusChip label={hl.revision_label} lang={lang} />
                </div>

                {/* Before / After Numbers + Unit + Delta */}
                <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                  <div className="rounded-[10px] border border-[var(--color-alert)]/35 bg-[var(--color-alert-soft)]/55 px-3 py-2">
                    <span className="block text-[10px] font-semibold uppercase tracking-wider text-[var(--color-alert)]">
                      {t.officialStats.beforeLabel}
                    </span>
                    <div className="mt-0.5 flex flex-wrap items-baseline gap-1.5">
                      <span className="font-mono-code text-base font-bold tabular-nums text-[var(--text-primary)] underline decoration-[var(--color-alert)] decoration-2 underline-offset-4" dir="auto">
                        {formatDigits(hl.before_value, numerals)}
                      </span>
                      {hl.unit &&
                        !hl.before_value.toLowerCase().includes(hl.unit.toLowerCase()) &&
                        !(hl.unit === "%" && /[%٪]/.test(hl.before_value)) && (
                          <span className="text-[11px] font-medium text-[var(--text-secondary)]" dir="auto">
                            {hl.unit}
                          </span>
                        )}
                    </div>
                  </div>

                  <div className="rounded-[10px] border border-[var(--color-primary)]/40 bg-[var(--color-primary-soft)]/55 px-3 py-2">
                    <span className="block text-[10px] font-semibold uppercase tracking-wider text-[var(--color-primary)]">
                      {t.officialStats.afterLabel}
                    </span>
                    <div className="mt-0.5 flex flex-wrap items-baseline gap-1.5">
                      <span className="font-mono-code text-base font-bold tabular-nums text-[var(--text-primary)] underline decoration-[var(--color-primary)] decoration-2 underline-offset-4" dir="auto">
                        {formatDigits(hl.after_value, numerals)}
                      </span>
                      {hl.unit &&
                        !hl.after_value.toLowerCase().includes(hl.unit.toLowerCase()) &&
                        !(hl.unit === "%" && /[%٪]/.test(hl.after_value)) && (
                          <span className="text-[11px] font-medium text-[var(--text-secondary)]" dir="auto">
                            {hl.unit}
                          </span>
                        )}
                    </div>
                  </div>
                </div>

                {/* Structured Metadata Bar: Unit · Period · Dates · Delta */}
                <div className="flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-[var(--border-sand)] pt-2 text-[11px] text-[var(--text-secondary)]">
                  <span>
                    <strong className="text-[var(--text-primary)]">{t.officialStats.unitLabel}:</strong>{" "}
                    <span dir="auto">{hl.unit || t.officialStats.unitUnspecified}</span>
                  </span>
                  {hl.reference_period && (
                    <span>
                      <strong className="text-[var(--text-primary)]">{t.officialStats.periodLabel}:</strong>{" "}
                      <bdi dir="auto">{formatDigits(hl.reference_period, numerals)}</bdi>
                    </span>
                  )}
                  {deltaText && (
                    <span>
                      <strong className="text-[var(--text-primary)]">{t.officialStats.deltaLabel}:</strong>{" "}
                      <bdi dir="ltr" className="font-mono-code tabular-nums">
                        {deltaText}
                      </bdi>
                    </span>
                  )}
                </div>

                {/* Chronological Version Dates + Provenance */}
                <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-[var(--text-muted)]">
                  <span className="inline-flex items-center gap-1.5">
                    <Calendar className="h-3 w-3 text-[var(--color-gold-text)] shrink-0" aria-hidden="true" />
                    <bdi>{dateBefore}</bdi>
                    <span className="inline-block rtl:-scale-x-100" aria-hidden="true">→</span>
                    <bdi>{dateAfter}</bdi>
                  </span>

                  <div className="flex flex-wrap items-center gap-2">
                    {hl.archive_url_b && (
                      <a
                        href={hl.archive_url_b}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1 font-medium text-[var(--color-primary)] hover:underline"
                      >
                        <span>{t.results.viewArchived}</span>
                        <ExternalLink className="h-3 w-3 rtl:-scale-x-100" aria-hidden="true" />
                      </a>
                    )}
                    {onInspectChange && (
                      <button
                        type="button"
                        onClick={() =>
                          onInspectChange(
                            hl.source_snapshot_a,
                            hl.source_snapshot_b,
                            hl.linked_verified_change_id || hl.change_id
                          )
                        }
                        className="inline-flex min-h-[36px] items-center gap-1 rounded-[8px] border border-[var(--border-sand)] bg-[var(--bg-surface)] px-2.5 py-1 font-semibold text-[var(--text-primary)] hover:border-[var(--color-primary)] cursor-pointer"
                      >
                        <ArrowLeftRight className="h-3 w-3" aria-hidden="true" />
                        <span>{t.officialStats.inspectComparison}</span>
                      </button>
                    )}
                  </div>
                </div>

                {/* Explicit Page Notice Basis (Honest Explanation) */}
                <div className="flex items-start gap-1.5 rounded-[8px] bg-[var(--bg-subtle)] px-2.5 py-1.5 text-[11px] text-[var(--text-secondary)]">
                  <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[var(--color-gold-text)]" aria-hidden="true" />
                  <p className="min-w-0 leading-relaxed" dir="auto">
                    {hl.revision_evidence ? (
                      <>
                        <strong className="text-[var(--text-primary)]">{t.officialStats.evidencePrefix}</strong>{" "}
                        «{hl.revision_evidence}»
                      </>
                    ) : (
                      t.officialStats.noNoticeBasis
                    )}
                  </p>
                </div>
              </article>
            );
          })}
        </div>
      </div>
    </section>
  );
}
