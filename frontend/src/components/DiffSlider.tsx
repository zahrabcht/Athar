"use client";

import { useMemo, useState } from "react";
import { ArrowLeft, Bell, Check, CheckCircle2, Columns2, ExternalLink, MoveHorizontal } from "lucide-react";
import { SaduBackdrop, SaduDivider, SaduEdgeTrim } from "@/components/SaduPatterns";
import { WatchSetupForm } from "@/components/WatchModal";
import {
  CalendarSystem,
  dictionaries,
  formatAtharDate,
  formatDigits,
  NumeralMode,
} from "@/i18n";
import {
  InvestigationResult,
  UILanguage,
  VerifiedChange,
  WatchCreateParams,
  WatchRecord,
  WordDiffToken,
} from "@/lib/types";
import { ChangeChip } from "./ChangeChip";
import { ConfidenceBadge, VerificationGateStrip } from "./ConfidenceBadge";
import { NumericRevisionHighlights, RevisionStatusChip } from "./NumericRevisionHighlights";

interface DiffSliderProps {
  investigation: InvestigationResult;
  lang: UILanguage;
  calendar: CalendarSystem;
  numerals: NumeralMode;
  selectedSnapAId: string;
  selectedSnapBId: string;
  selectedChangeId: string;
  confirmedChangeIds: Record<string, boolean>;
  onSelectChangeId: (id: string) => void;
  onChangePair: (aId: string, bId: string) => void;
  onToggleConfirm: (changeId: string) => void;
  onBack?: () => void;
  backLabel?: string;
  watchUrl?: string | null;
  existingWatch?: WatchRecord | null;
  watchActiveCount?: number;
  watchMaxPerUser?: number;
  onSaveWatch?: (params: WatchCreateParams) => Promise<WatchRecord>;
}

function detectScriptDir(text: string): "rtl" | "ltr" {
  return /[\u0600-\u06FF]/.test(text) ? "rtl" : "ltr";
}

function smartJoinWords(words: string[]): string {
  let out = "";
  for (const w of words) {
    if (!out) {
      out = w;
    } else if (/^[.,;:?!%)»”’،؛؟]+$/.test(w) || /^'[a-z]+$/i.test(w) || w === "'") {
      out += w;
    } else if (
      out.endsWith("'") ||
      out.endsWith("‘") ||
      out.endsWith("“") ||
      out.endsWith("«") ||
      out.endsWith("(")
    ) {
      out += w;
    } else {
      out += " " + w;
    }
  }
  return out;
}

interface DiffRun {
  op: "equal" | "delete" | "insert";
  text: string;
}

function coalesceRuns(tokens: WordDiffToken[], mode: "before" | "after"): DiffRun[] {
  const runs: DiffRun[] = [];
  let buf: string[] = [];
  let curOp: DiffRun["op"] | null = null;

  const flush = () => {
    if (curOp && buf.length > 0) {
      runs.push({ op: curOp, text: smartJoinWords(buf) });
    }
    buf = [];
    curOp = null;
  };

  for (const tok of tokens) {
    const relevant =
      tok.op === "equal" ||
      (tok.op === "delete" && mode === "before") ||
      (tok.op === "insert" && mode === "after");
    if (!relevant) continue;
    if (tok.op !== curOp) {
      flush();
      curOp = tok.op;
    }
    buf.push(tok.text);
  }
  flush();
  return runs;
}

function renderMixedPhrase(phrase: string, isRtlContext: boolean) {
  // Split URLs and standalone Latin clusters cleanly inside RTL runs
  const parts = phrase.split(/(https?:\/\/\S+)/g);
  return parts.map((part, idx) => {
    if (!part) return null;
    if (/^https?:\/\//.test(part)) {
      return (
        <bdi key={idx} dir="ltr" className="break-all font-mono-code text-[0.92em]">
          {part}
        </bdi>
      );
    }
    if (isRtlContext && /[A-Za-z]{2,}/.test(part) && !/[\u0600-\u06FF]/.test(part)) {
      return (
        <bdi key={idx} dir="auto" className="break-words">
          {part}
        </bdi>
      );
    }
    return <span key={idx}>{part}</span>;
  });
}

function HighlightedWording({
  tokens,
  fallbackText,
  emptyLabel,
  mode,
}: {
  tokens: WordDiffToken[];
  fallbackText: string;
  emptyLabel?: string;
  mode: "before" | "after";
}) {
  const sampleText =
    fallbackText && fallbackText !== "—"
      ? fallbackText
      : tokens.map((t) => t.text).join(" ");
  const scriptDir = detectScriptDir(sampleText);
  const runs = coalesceRuns(tokens || [], mode);

  if (runs.length === 0) {
    if (!fallbackText || fallbackText === "—") {
      return (
        <span className="block italic text-[var(--text-muted)]">
          {emptyLabel || "—"}
        </span>
      );
    }
    return (
      <span
        dir={scriptDir}
        className={`block break-words ${scriptDir === "rtl" ? "font-arabic text-right leading-[1.95]" : "font-latin text-left leading-[1.7]"}`}
      >
        {fallbackText}
      </span>
    );
  }

  return (
    <div
      dir={scriptDir}
      className={`break-words ${scriptDir === "rtl" ? "font-arabic text-right leading-[1.95]" : "font-latin text-left leading-[1.7]"}`}
    >
      {runs.map((run, i) => {
        const trailingSpace = i < runs.length - 1 ? " " : "";
        const isUrlOrLatin = /https?:\/\/|[A-Za-z]{2,}/.test(run.text);
        if (run.op === "equal") {
          return (
            <span key={i}>
              {renderMixedPhrase(run.text, scriptDir === "rtl")}
              {trailingSpace}
            </span>
          );
        }
        if (run.op === "delete") {
          return (
            <span key={i}>
              <mark
                dir={isUrlOrLatin && scriptDir === "rtl" ? "auto" : undefined}
                className="rounded-[3px] bg-[var(--color-alert-soft)] px-1 py-[1px] font-medium text-[var(--text-primary)] underline decoration-[var(--color-alert)] decoration-2 underline-offset-[5px]"
              >
                {renderMixedPhrase(run.text, scriptDir === "rtl")}
              </mark>
              {trailingSpace}
            </span>
          );
        }
        return (
          <span key={i}>
            <mark
              dir={isUrlOrLatin && scriptDir === "rtl" ? "auto" : undefined}
              className="rounded-[3px] bg-[var(--color-primary-soft)] px-1 py-[1px] font-medium text-[var(--text-primary)] underline decoration-[var(--color-primary)] decoration-2 underline-offset-[5px]"
            >
              {renderMixedPhrase(run.text, scriptDir === "rtl")}
            </mark>
            {trailingSpace}
          </span>
        );
      })}
    </div>
  );
}

/**
 * Comparison view supporting Side-by-Side and Draggable Split-Pane Slider modes,
 * underlined word diffs, WCAG AA contrast, offsets, and human confirmation.
 */
export function DiffSlider({
  investigation,
  lang,
  calendar,
  numerals,
  selectedSnapAId,
  selectedSnapBId,
  selectedChangeId,
  confirmedChangeIds,
  onSelectChangeId,
  onChangePair,
  onToggleConfirm,
  onBack,
  backLabel,
  watchUrl = null,
  existingWatch = null,
  watchActiveCount = 0,
  watchMaxPerUser = 25,
  onSaveWatch,
}: DiffSliderProps) {
  const t = dictionaries[lang];
  const [viewMode, setViewMode] = useState<"side" | "slider">("side");
  const [sliderPct, setSliderPct] = useState<number>(50);
  const [typeFilter, setTypeFilter] = useState<string>("all");
  const [watchDrawerOpen, setWatchDrawerOpen] = useState(false);

  const allChanges = useMemo(
    () => [...investigation.verified_changes, ...investigation.possible_changes],
    [investigation.verified_changes, investigation.possible_changes]
  );

  const changesForSelectedPair = useMemo(() => {
    return allChanges.filter(
      (c) =>
        (!selectedSnapAId || c.source_snapshot_a === selectedSnapAId) &&
        (!selectedSnapBId || c.source_snapshot_b === selectedSnapBId)
    );
  }, [allChanges, selectedSnapAId, selectedSnapBId]);

  const uniqueTypes = useMemo(
    () => Array.from(new Set(changesForSelectedPair.map((c) => c.change_type))),
    [changesForSelectedPair]
  );

  const effectiveTypeFilter =
    typeFilter === "all" || uniqueTypes.includes(typeFilter as VerifiedChange["change_type"])
      ? typeFilter
      : "all";

  const pairChanges = useMemo(() => {
    return changesForSelectedPair.filter(
      (c) => effectiveTypeFilter === "all" || c.change_type === effectiveTypeFilter
    );
  }, [changesForSelectedPair, effectiveTypeFilter]);

  const activeChange: VerifiedChange | undefined =
    pairChanges.find((c) => c.change_id === selectedChangeId) || pairChanges[0];

  const pairNumericHighlights = useMemo(() => {
    const allHl = investigation.numeric_highlights ?? [];
    return allHl.filter(
      (h) =>
        (!selectedSnapAId || h.source_snapshot_a === selectedSnapAId) &&
        (!selectedSnapBId || h.source_snapshot_b === selectedSnapBId)
    );
  }, [investigation.numeric_highlights, selectedSnapAId, selectedSnapBId]);

  return (
    <section aria-label={t.comparison.title} className="space-y-2.5 sm:space-y-5">
      {/* Section Heading Landmark + Compact Back Action */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2.5">
          <span
            className="h-3 w-3 shrink-0 rotate-45 border border-[var(--color-gold)] bg-[var(--color-gold-soft)]"
            aria-hidden="true"
          />
          <h2 className="font-display text-lg sm:text-xl font-bold text-[var(--text-primary)]">
            {t.comparison.title}
          </h2>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {watchUrl && onSaveWatch && !investigation.is_demo && (
            <button
              type="button"
              aria-expanded={watchDrawerOpen}
              onClick={() => setWatchDrawerOpen((v) => !v)}
              className={`inline-flex min-h-[44px] sm:min-h-[38px] items-center gap-1.5 rounded-[10px] border px-3 py-1.5 text-xs font-semibold transition cursor-pointer ${
                existingWatch
                  ? "border-[var(--color-primary)]/50 bg-[var(--color-primary-soft)] text-[var(--color-primary)]"
                  : "border-[var(--color-gold)]/70 bg-[var(--color-gold-soft)] text-[var(--text-primary)] hover:border-[var(--color-primary)]"
              }`}
            >
              <Bell className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              <span>{existingWatch ? t.watch.watchingStory : t.watch.watchStory}</span>
            </button>
          )}

          {onBack && backLabel && (
            <button
              type="button"
              onClick={onBack}
              className="inline-flex min-h-[44px] sm:min-h-[38px] items-center gap-1.5 rounded-[10px] border border-[var(--border-sand)] bg-[var(--bg-surface)] px-3 py-1.5 text-xs font-semibold text-[var(--text-primary)] hover:border-[var(--color-primary)] transition cursor-pointer"
            >
              <ArrowLeft className="h-3.5 w-3.5 rtl:-scale-x-100" aria-hidden="true" />
              <span>{backLabel}</span>
            </button>
          )}
        </div>
      </div>

      {watchDrawerOpen && watchUrl && onSaveWatch && !investigation.is_demo && (
        <WatchSetupForm
          lang={lang}
          numerals={numerals}
          initialUrl={watchUrl}
          initialTitle={investigation.snapshots[0]?.title || ""}
          investigationId={investigation.investigation_id}
          lockUrl
          existingWatch={existingWatch}
          activeCount={watchActiveCount}
          maxPerUser={watchMaxPerUser}
          onSubmit={onSaveWatch}
          onCancel={() => setWatchDrawerOpen(false)}
          onSuccess={() => setWatchDrawerOpen(false)}
        />
      )}

      {/* Toolbar: Snapshot selector + Mode toggle */}
      <div className="athar-card relative flex flex-wrap items-center justify-between gap-2 sm:gap-3 overflow-hidden p-2.5 sm:p-4">
        <SaduEdgeTrim />
        <div className="flex w-full sm:w-auto flex-wrap items-center gap-2 sm:gap-3 text-xs">
          <label className="flex w-full sm:w-auto items-center gap-2">
            <span className="shrink-0 font-medium text-[var(--text-secondary)]">
              {t.comparison.beforeLabel}:
            </span>
            <select
              value={selectedSnapAId}
              onChange={(e) => onChangePair(e.target.value, selectedSnapBId)}
              className="min-w-0 flex-1 sm:flex-initial max-w-full min-h-[44px] sm:min-h-[40px] rounded-[10px] border border-[var(--border-sand)] bg-[var(--bg-elevated)] px-2.5 py-1.5 font-mono-code text-xs text-[var(--text-primary)]"
            >
              {investigation.snapshots.map((s, idx) => (
                <option key={s.snapshot_id} value={s.snapshot_id}>
                  {`${formatAtharDate(s.capture_iso, lang, calendar, numerals)} · (${formatDigits(idx + 1, numerals)})`}
                </option>
              ))}
            </select>
          </label>

          <label className="flex w-full sm:w-auto items-center gap-2">
            <span className="shrink-0 font-medium text-[var(--text-secondary)]">
              {t.comparison.afterLabel}:
            </span>
            <select
              value={selectedSnapBId}
              onChange={(e) => onChangePair(selectedSnapAId, e.target.value)}
              className="min-w-0 flex-1 sm:flex-initial max-w-full min-h-[44px] sm:min-h-[40px] rounded-[10px] border border-[var(--border-sand)] bg-[var(--bg-elevated)] px-2.5 py-1.5 font-mono-code text-xs text-[var(--text-primary)]"
            >
              {investigation.snapshots.map((s, idx) => (
                <option key={s.snapshot_id} value={s.snapshot_id}>
                  {`${formatAtharDate(s.capture_iso, lang, calendar, numerals)} · (${formatDigits(idx + 1, numerals)})`}
                </option>
              ))}
            </select>
          </label>
        </div>

        <div
          role="group"
          aria-label={t.comparison.title}
          className="inline-flex w-full sm:w-auto justify-between sm:justify-start rounded-[12px] border border-[var(--border-sand)] bg-[var(--bg-subtle)] p-1 text-xs font-semibold"
        >
          <button
            type="button"
            onClick={() => setViewMode("side")}
            aria-pressed={viewMode === "side"}
            className={`inline-flex flex-1 sm:flex-initial justify-center min-h-[44px] sm:min-h-[38px] items-center gap-1.5 rounded-[9px] px-3 py-1.5 transition cursor-pointer ${
              viewMode === "side"
                ? "bg-[var(--color-primary)] text-[var(--color-primary-contrast)]"
                : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
            }`}
          >
            <Columns2 className="h-3.5 w-3.5" aria-hidden="true" />
            <span>{t.comparison.modeSideBySide}</span>
          </button>
          <button
            type="button"
            onClick={() => setViewMode("slider")}
            aria-pressed={viewMode === "slider"}
            className={`inline-flex flex-1 sm:flex-initial justify-center min-h-[44px] sm:min-h-[38px] items-center gap-1.5 rounded-[9px] px-3 py-1.5 transition cursor-pointer ${
              viewMode === "slider"
                ? "bg-[var(--color-primary)] text-[var(--color-primary-contrast)]"
                : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
            }`}
          >
            <MoveHorizontal className="h-3.5 w-3.5" aria-hidden="true" />
            <span>{t.comparison.modeSlider}</span>
          </button>
        </div>
      </div>

      {/* Category Filter Pills + Color Underline Legend */}
      {changesForSelectedPair.length > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-2 sm:gap-3">
          <div className="flex w-full sm:w-auto items-center gap-1.5 sm:gap-2 overflow-x-auto pb-1 sm:flex-wrap sm:overflow-visible sm:pb-0">
            <button
              type="button"
              onClick={() => setTypeFilter("all")}
              className={`shrink-0 min-h-[44px] sm:min-h-[38px] rounded-full px-3.5 py-1.5 text-xs font-semibold transition cursor-pointer ${
                effectiveTypeFilter === "all"
                  ? "bg-[var(--text-primary)] text-[var(--bg-canvas)]"
                  : "border border-[var(--border-sand)] bg-[var(--bg-surface)] text-[var(--text-secondary)]"
              }`}
            >
              {t.comparison.allTypes} ({formatDigits(changesForSelectedPair.length, numerals)})
            </button>
            {uniqueTypes.map((ct) => {
              const count = changesForSelectedPair.filter((c) => c.change_type === ct).length;
              return (
                <button
                  key={ct}
                  type="button"
                  onClick={() => setTypeFilter(ct)}
                  className={`shrink-0 min-h-[44px] sm:min-h-[38px] rounded-full px-3.5 py-1.5 text-xs font-semibold transition cursor-pointer ${
                    effectiveTypeFilter === ct
                      ? "bg-[var(--color-primary)] text-[var(--color-primary-contrast)]"
                      : "border border-[var(--border-sand)] bg-[var(--bg-surface)] text-[var(--text-secondary)]"
                  }`}
                >
                  {t.changeTypes[ct]} ({formatDigits(count, numerals)})
                </button>
              );
            })}
          </div>

          <div className="flex items-center gap-4 text-xs text-[var(--text-secondary)]">
            <span className="border-b-2 border-[var(--color-alert)] pb-0.5">
              {t.comparison.removedLegend}
            </span>
            <span className="border-b-2 border-[var(--color-primary)] pb-0.5">
              {t.comparison.addedLegend}
            </span>
          </div>
        </div>
      )}

      {/* Highlighted Quantitative Revisions in Tables & Headline Figures for this pair */}
      {pairNumericHighlights.length > 0 && (
        <NumericRevisionHighlights
          highlights={pairNumericHighlights}
          lang={lang}
          calendar={calendar}
          numerals={numerals}
          compact
          onInspectChange={(_aId, _bId, chgId) => onSelectChangeId(chgId)}
        />
      )}

      {!activeChange ? (
        allChanges.length === 0 ? (
          <div className="athar-card relative overflow-hidden p-8 text-center text-sm text-[var(--text-secondary)]">
            <SaduBackdrop />
            <SaduEdgeTrim />
            <div className="relative z-10">
              <SaduDivider compact />
              <p className="mt-2">{t.results.noChanges}</p>
            </div>
          </div>
        ) : (
          <div className="athar-card relative space-y-3 overflow-hidden p-8 text-center">
            <SaduBackdrop />
            <SaduEdgeTrim />
            <div className="relative z-10 space-y-3">
              <p className="font-display text-base font-bold text-[var(--text-primary)]">
                {t.comparison.noPairChangesTitle}
              </p>
            <p className="mx-auto max-w-md text-xs text-[var(--text-secondary)]">
              {changesForSelectedPair.length === 0
                ? t.comparison.noPairChangesHint
                : t.comparison.noFilterMatch}
            </p>
            <button
              type="button"
              onClick={() => {
                setTypeFilter("all");
                const firstTarget = changesForSelectedPair[0] || allChanges[0];
                if (firstTarget) {
                  onChangePair(firstTarget.source_snapshot_a, firstTarget.source_snapshot_b);
                  onSelectChangeId(firstTarget.change_id);
                }
              }}
              className="inline-flex min-h-[44px] sm:min-h-[38px] items-center gap-2 rounded-[10px] bg-[var(--color-primary)] px-4 py-2 text-xs font-semibold text-[var(--color-primary-contrast)] hover:opacity-90 cursor-pointer"
            >
              {t.comparison.jumpToFirstChange}
            </button>
            </div>
          </div>
        )
      ) : (
        <div className="grid grid-cols-1 gap-3 sm:gap-5 lg:grid-cols-12">
          {/* MOBILE Change Selector Horizontal Strip (keeps Before/After diff visible in first 390x844 viewport) */}
          <div className="flex items-stretch gap-2 overflow-x-auto pb-1 snap-x lg:hidden">
            {pairChanges.map((chg, idx) => {
              const selected = chg.change_id === activeChange.change_id;
              const confirmed = Boolean(confirmedChangeIds[chg.change_id]);
              return (
                <button
                  key={`mob_${chg.change_id}`}
                  type="button"
                  onClick={() => onSelectChangeId(chg.change_id)}
                  aria-current={selected ? "true" : undefined}
                  className={`athar-card snap-start shrink-0 w-[212px] min-h-[44px] border-t-2 p-2.5 text-start transition cursor-pointer ${
                    selected
                      ? "border-[var(--color-gold)] border-t-[var(--color-gold)] bg-[var(--bg-elevated)]"
                      : "border-t-transparent"
                  }`}
                >
                  <div className="flex items-center justify-between gap-1.5">
                    <ChangeChip type={chg.change_type} lang={lang} />
                    <span className="font-mono-code text-[10px] text-[var(--text-muted)]">
                      #{formatDigits(idx + 1, numerals)}
                    </span>
                  </div>
                  <p className="mt-1 truncate text-[11px] text-[var(--text-primary)]" dir="auto">
                    {confirmed ? `✓ ${t.comparison.confirmedMatch} · ` : ""}
                    {lang === "ar" ? chg.explanation_ar : chg.explanation_en}
                  </p>
                </button>
              );
            })}
          </div>

          {/* DESKTOP Change Selector List */}
          <div className="hidden space-y-2.5 lg:block lg:col-span-4">
            {pairChanges.map((chg) => {
              const selected = chg.change_id === activeChange.change_id;
              const confirmed = Boolean(confirmedChangeIds[chg.change_id]);
              return (
                <button
                  key={chg.change_id}
                  type="button"
                  onClick={() => onSelectChangeId(chg.change_id)}
                  aria-current={selected ? "true" : undefined}
                  className={`athar-card w-full border-s-2 p-4 text-start transition cursor-pointer ${
                    selected
                      ? "border-[var(--color-gold)] border-s-[var(--color-gold)] bg-[var(--bg-elevated)]"
                      : "border-s-transparent hover:border-[var(--color-primary)]"
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <ChangeChip type={chg.change_type} lang={lang} />
                    {confirmed && (
                      <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-[var(--color-primary)]">
                        <Check className="h-3 w-3" aria-hidden="true" />
                        {t.comparison.confirmedMatch}
                      </span>
                    )}
                  </div>
                  <p className="mt-2 line-clamp-2 text-xs text-[var(--text-primary)]" dir="auto">
                    {lang === "ar" ? chg.explanation_ar : chg.explanation_en}
                  </p>
                </button>
              );
            })}
          </div>

          {/* Active Comparison Workbench */}
          <div className="athar-card relative overflow-hidden p-3 sm:p-6 lg:col-span-8">
            <SaduBackdrop />
            <SaduEdgeTrim />
            <div className="relative z-10 space-y-2.5 sm:space-y-5">
            <div className="space-y-2 border-b border-[var(--border-sand)] pb-2.5 sm:pb-4">
              <div className="flex items-center justify-between gap-2 sm:gap-3">
                <div className="flex min-w-0 flex-wrap items-center gap-1.5 sm:gap-2">
                  <ChangeChip type={activeChange.change_type} lang={lang} />
                  {(investigation.source_type === "official_statistics_page" ||
                    (activeChange.revision_label && activeChange.revision_label !== "changed")) && (
                    <RevisionStatusChip
                      label={activeChange.revision_label ?? "changed"}
                      lang={lang}
                    />
                  )}
                  <ConfidenceBadge
                    score={activeChange.evidence_quality.computed_score}
                    status={activeChange.verification_status}
                    quality={activeChange.evidence_quality}
                    lang={lang}
                    numerals={numerals}
                  />
                </div>

                <button
                  type="button"
                  onClick={() => onToggleConfirm(activeChange.change_id)}
                  aria-pressed={Boolean(confirmedChangeIds[activeChange.change_id])}
                  className={`inline-flex shrink-0 whitespace-nowrap min-h-[44px] sm:min-h-[40px] items-center gap-1.5 rounded-[12px] border px-3 sm:px-4 py-2 text-xs font-semibold transition cursor-pointer ${
                    confirmedChangeIds[activeChange.change_id]
                      ? "border-[var(--color-primary)] bg-[var(--color-primary)] text-[var(--color-primary-contrast)]"
                      : "border-[var(--border-strong)] bg-[var(--bg-subtle)] text-[var(--text-primary)] hover:border-[var(--color-primary)]"
                  }`}
                >
                  <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                  <span>
                    {confirmedChangeIds[activeChange.change_id]
                      ? t.comparison.confirmedMatch
                      : t.comparison.confirmMatch}
                  </span>
                </button>
              </div>

              <VerificationGateStrip
                quality={activeChange.evidence_quality}
                lang={lang}
              />
            </div>

            <p className="line-clamp-2 sm:line-clamp-none text-xs sm:text-sm font-medium text-[var(--text-primary)]" dir="auto">
              {lang === "ar" ? activeChange.explanation_ar : activeChange.explanation_en}
            </p>

            {/* SIDE-BY-SIDE OR DRAGGABLE SPLIT-PANE SLIDER (never slices words mid-character) */}
            {viewMode === "side" ? (
              <div className="grid grid-cols-1 gap-2.5 sm:gap-4 md:grid-cols-2">
                <div className="min-w-0 rounded-[12px] border border-[var(--border-sand)] border-t-2 border-t-[var(--color-alert)] bg-[var(--bg-elevated)] p-3 sm:p-4">
                  <div className="mb-2 sm:mb-3 flex items-center justify-between border-b border-[var(--border-sand)] pb-1.5 sm:pb-2 text-xs">
                    <span className="font-semibold uppercase tracking-wider text-[var(--color-alert)]">
                      {t.comparison.beforeLabel}
                    </span>
                    <span className="font-mono-code text-[11px] text-[var(--text-muted)]">
                      {t.comparison.charsRange}{" "}
                      <bdi dir="ltr" className="inline-block tabular-nums">
                        {formatDigits(activeChange.before_offset_start, numerals)}–
                        {formatDigits(activeChange.before_offset_end, numerals)}
                      </bdi>
                    </span>
                  </div>
                  <div className="max-h-72 overflow-y-auto pe-1 text-sm text-[var(--text-primary)]">
                    <HighlightedWording
                      tokens={activeChange.word_diff_tokens}
                      fallbackText={activeChange.before_text || ""}
                      emptyLabel={t.comparison.emptyBefore}
                      mode="before"
                    />
                  </div>
                </div>

                <div className="min-w-0 rounded-[12px] border border-[var(--border-sand)] border-t-2 border-t-[var(--color-primary)] bg-[var(--bg-elevated)] p-4">
                  <div className="mb-3 flex items-center justify-between border-b border-[var(--border-sand)] pb-2 text-xs">
                    <span className="font-semibold uppercase tracking-wider text-[var(--color-primary)]">
                      {t.comparison.afterLabel}
                    </span>
                    <span className="font-mono-code text-[11px] text-[var(--text-muted)]">
                      {t.comparison.charsRange}{" "}
                      <bdi dir="ltr" className="inline-block tabular-nums">
                        {formatDigits(activeChange.after_offset_start, numerals)}–
                        {formatDigits(activeChange.after_offset_end, numerals)}
                      </bdi>
                    </span>
                  </div>
                  <div className="max-h-72 overflow-y-auto pe-1 text-sm text-[var(--text-primary)]">
                    <HighlightedWording
                      tokens={activeChange.word_diff_tokens}
                      fallbackText={activeChange.after_text || ""}
                      emptyLabel={t.comparison.emptyAfter}
                      mode="after"
                    />
                  </div>
                </div>
              </div>
            ) : (
              /* Interactive Draggable Split-Pane Comparison Slider */
              <div className="space-y-3">
                <div className="relative overflow-hidden rounded-[14px] border border-[var(--border-strong)] bg-[var(--bg-elevated)]">
                  <div
                    className="grid grid-cols-1 md:grid-cols-[minmax(0,var(--split-left))_4px_minmax(0,1fr)]"
                    style={
                      {
                        "--split-left": `${sliderPct}%`,
                      } as React.CSSProperties
                    }
                  >
                    <div className="min-w-0 p-4 sm:p-5">
                      <div className="mb-3 flex items-center justify-between border-b border-[var(--border-sand)] pb-2 text-xs">
                        <span className="font-semibold uppercase tracking-wider text-[var(--color-alert)]">
                          {t.comparison.beforeLabel}
                        </span>
                        <span dir="ltr" className="font-mono-code tabular-nums text-[11px] text-[var(--text-muted)]">
                          {formatDigits(sliderPct, numerals)}%
                        </span>
                      </div>
                      <div className="max-h-72 overflow-y-auto pe-1 text-sm text-[var(--text-primary)]">
                        <HighlightedWording
                          tokens={activeChange.word_diff_tokens}
                          fallbackText={activeChange.before_text || ""}
                          emptyLabel={t.comparison.emptyBefore}
                          mode="before"
                        />
                      </div>
                    </div>

                    {/* Visual Najdi Gold Split Bar */}
                    <div
                      aria-hidden="true"
                      className="hidden md:flex items-center justify-center bg-[var(--color-gold)]/70"
                    >
                      <span className="flex h-6 w-6 shrink-0 rotate-45 items-center justify-center rounded-[4px] border border-[var(--color-gold)] bg-[var(--bg-canvas)] text-[var(--text-primary)]">
                        <MoveHorizontal className="h-3 w-3 -rotate-45" />
                      </span>
                    </div>

                    <div className="min-w-0 border-t border-[var(--border-sand)] md:border-t-0 p-4 sm:p-5">
                      <div className="mb-3 flex items-center justify-between border-b border-[var(--border-sand)] pb-2 text-xs">
                        <span className="font-semibold uppercase tracking-wider text-[var(--color-primary)]">
                          {t.comparison.afterLabel}
                        </span>
                        <span dir="ltr" className="font-mono-code tabular-nums text-[11px] text-[var(--text-muted)]">
                          {formatDigits(100 - sliderPct, numerals)}%
                        </span>
                      </div>
                      <div className="max-h-72 overflow-y-auto pe-1 text-sm text-[var(--text-primary)]">
                        <HighlightedWording
                          tokens={activeChange.word_diff_tokens}
                          fallbackText={activeChange.after_text || ""}
                          emptyLabel={t.comparison.emptyAfter}
                          mode="after"
                        />
                      </div>
                    </div>
                  </div>
                </div>

                {/* Accessible Range Control */}
                <div className="flex items-center gap-3">
                  <span className="text-xs font-semibold text-[var(--color-alert)]">
                    {t.comparison.beforeLabel}
                  </span>
                  <input
                    type="range"
                    min={25}
                    max={75}
                    value={sliderPct}
                    onChange={(e) => setSliderPct(Number(e.target.value))}
                    aria-label={t.comparison.sliderLabel}
                    className="h-11 sm:h-6 flex-1 cursor-pointer accent-[var(--color-gold)]"
                  />
                  <span className="text-xs font-semibold text-[var(--color-primary)]">
                    {t.comparison.afterLabel}
                  </span>
                </div>
              </div>
            )}

            {/* Provenance Links & Capture Dates (Trust Layer) */}
            <SaduDivider compact />
            <div className="relative z-10 grid grid-cols-1 gap-3 pt-1 text-xs sm:grid-cols-2">
              <div className="rounded-[12px] border border-[var(--border-sand)] bg-[var(--bg-subtle)] p-3.5">
                <div className="text-[var(--text-secondary)]">
                  {t.results.captureTime}:{" "}
                  <span className="font-mono-code text-[var(--text-primary)]">
                    {formatAtharDate(activeChange.capture_timestamp_a, lang, calendar, numerals)}
                  </span>
                </div>
                <a
                  href={activeChange.archive_url_a}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="mt-1.5 inline-flex min-h-[44px] sm:min-h-[38px] items-center gap-1.5 font-semibold text-[var(--color-primary)] hover:underline"
                >
                  <span>{t.comparison.viewSnapshotA}</span>
                  <ExternalLink className="h-3.5 w-3.5 rtl:-scale-x-100" aria-hidden="true" />
                </a>
              </div>

              <div className="rounded-[12px] border border-[var(--border-sand)] bg-[var(--bg-subtle)] p-3.5">
                <div className="text-[var(--text-secondary)]">
                  {t.results.captureTime}:{" "}
                  <span className="font-mono-code text-[var(--text-primary)]">
                    {formatAtharDate(activeChange.capture_timestamp_b, lang, calendar, numerals)}
                  </span>
                </div>
                <a
                  href={activeChange.archive_url_b}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="mt-1.5 inline-flex min-h-[44px] sm:min-h-[38px] items-center gap-1.5 font-semibold text-[var(--color-primary)] hover:underline"
                >
                  <span>{t.comparison.viewSnapshotB}</span>
                  <ExternalLink className="h-3.5 w-3.5 rtl:-scale-x-100" aria-hidden="true" />
                </a>
              </div>
            </div>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
