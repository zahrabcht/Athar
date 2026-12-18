"use client";

import { useMemo, useRef, useState } from "react";
import { motion, useReducedMotion } from "framer-motion";
import {
  CalendarSystem,
  dictionaries,
  formatAtharDate,
  formatDigits,
  NumeralMode,
} from "@/i18n";
import { InvestigationResult, UILanguage, VerifiedChange } from "@/lib/types";
import { ChangeChip } from "./ChangeChip";
import { ConfidenceBadge } from "./ConfidenceBadge";
import { VersionNode } from "./VersionNode";

interface WeaveTimelineProps {
  investigation: InvestigationResult;
  lang: UILanguage;
  calendar: CalendarSystem;
  numerals: NumeralMode;
  selectedChangeId: string;
  onOpenComparison: (snapAId: string, snapBId: string, changeId?: string) => void;
}

/**
 * Signature Sadu Woven Timeline:
 * - Horizontal SVG weave on desktop (`md:block`), vertical on mobile (`md:hidden`).
 * - Synchronized LTR and Arabic RTL coordinates so every SVG bead, thread, and knot
 *   aligns directly above its corresponding VersionNode card.
 */
export function WeaveTimeline({
  investigation,
  lang,
  calendar,
  numerals,
  selectedChangeId,
  onOpenComparison,
}: WeaveTimelineProps) {
  const t = dictionaries[lang];
  const prefersReduced = useReducedMotion();
  const [hoveredStepIdx, setHoveredStepIdx] = useState<number | null>(null);
  const knotRefs = useRef<(HTMLButtonElement | null)[]>([]);
  const isRtl = lang === "ar";

  const ordered = useMemo(
    () =>
      [...investigation.snapshots].sort((a, b) =>
        a.capture_timestamp.localeCompare(b.capture_timestamp)
      ),
    [investigation.snapshots]
  );

  const allChanges = useMemo(
    () => [...investigation.verified_changes, ...investigation.possible_changes],
    [investigation.verified_changes, investigation.possible_changes]
  );

  const transitions = useMemo(() => {
    return ordered.slice(0, -1).map((snapA, idx) => {
      const snapB = ordered[idx + 1];
      const stepChanges = allChanges.filter(
        (c) =>
          c.source_snapshot_a === snapA.snapshot_id &&
          c.source_snapshot_b === snapB.snapshot_id
      );
      return {
        idx,
        snapA,
        snapB,
        changes: stepChanges,
        hasChange: stepChanges.length > 0,
      };
    });
  }, [ordered, allChanges]);

  // Normalized 0..1000 SVG canvas matching N equal grid columns
  const totalNodes = Math.max(1, ordered.length);
  const svgWidth = 1000;
  const colCenterX = (i: number) => {
    const visualIdx = isRtl ? totalNodes - 1 - i : i;
    return ((visualIdx + 0.5) / totalNodes) * svgWidth;
  };

  const handleKeyDown = (e: React.KeyboardEvent, idx: number) => {
    let next = idx;
    if (e.key === "ArrowRight") next = isRtl ? idx - 1 : idx + 1;
    else if (e.key === "ArrowLeft") next = isRtl ? idx + 1 : idx - 1;
    else if (e.key === "ArrowDown") next = idx + 1;
    else if (e.key === "ArrowUp") next = idx - 1;
    else return;

    if (next >= 0 && next < transitions.length) {
      e.preventDefault();
      knotRefs.current[next]?.focus();
      setHoveredStepIdx(next);
    }
  };

  const previewTransition =
    hoveredStepIdx !== null ? transitions[hoveredStepIdx] : transitions.find((tr) => tr.hasChange);

  const previewChange: VerifiedChange | undefined = previewTransition?.changes[0];

  return (
    <section aria-label={t.results.timelineTitle} className="athar-card p-5 sm:p-6">
      <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="font-display text-xl font-bold text-[var(--text-primary)]">
            {t.results.timelineTitle}
          </h2>
          <p className="mt-1 max-w-3xl text-xs sm:text-sm text-[var(--text-secondary)]">
            {t.results.timelineSubtitle}
          </p>
        </div>
        <div className="flex items-center gap-4 text-xs font-medium text-[var(--text-secondary)]">
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-5 rounded-full bg-[var(--color-primary)]" aria-hidden="true" />
            {t.results.unchangedTag}
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-5 rounded-full bg-[var(--color-alert-stroke)]" aria-hidden="true" />
            {t.results.changedTag}
          </span>
        </div>
      </div>

      {/* DESKTOP: Horizontal Woven SVG Textile Timeline (LTR & RTL synchronized) */}
      <div className="hidden md:block">
        <div className="overflow-x-auto pb-2">
          <div style={{ minWidth: `${Math.max(680, ordered.length * 240)}px` }} className="relative">
            {/* Force dir="ltr" on the SVG wrapper so x=0..1000 matches colCenterX math directly */}
            <div dir="ltr" className="relative">
              <svg
                viewBox={`0 0 ${svgWidth} 112`}
                preserveAspectRatio="none"
                className="h-28 w-full"
                aria-hidden="true"
              >
                {/* Vertical warp guide ticks aligned over each card center */}
                {ordered.map((snap, i) => {
                  const cx = colCenterX(i);
                  return (
                    <line
                      key={snap.snapshot_id}
                      x1={cx}
                      y1="14"
                      x2={cx}
                      y2="100"
                      stroke="var(--border-strong)"
                      strokeWidth="1.2"
                      strokeDasharray="3 4"
                    />
                  );
                })}

                {/* Woven thread segments shifting palm green -> terracotta on changes */}
                {transitions.map((tr) => {
                  const x1 = colCenterX(tr.idx);
                  const x2 = colCenterX(tr.idx + 1);
                  const midX = (x1 + x2) / 2;
                  const dirSign = x2 >= x1 ? 1 : -1;
                  const cpOffset = Math.abs(x2 - x1) * 0.28 * dirSign;
                  const gradId = `threadGrad_${tr.idx}_${isRtl ? "rtl" : "ltr"}`;

                  return (
                    <g key={`${tr.snapA.snapshot_id}_${tr.snapB.snapshot_id}`}>
                      <defs>
                        <linearGradient
                          id={gradId}
                          gradientUnits="userSpaceOnUse"
                          x1={x1}
                          y1="56"
                          x2={x2}
                          y2="56"
                        >
                          <stop offset="0%" stopColor="var(--color-primary)" />
                          <stop
                            offset="50%"
                            stopColor={
                              tr.hasChange ? "var(--color-alert-stroke)" : "var(--color-primary)"
                            }
                          />
                          <stop
                            offset="100%"
                            stopColor={
                              tr.hasChange ? "var(--color-alert-stroke)" : "var(--color-primary)"
                            }
                          />
                        </linearGradient>
                      </defs>

                      <motion.path
                        d={`M ${x1} 56 C ${x1 + cpOffset} 32, ${x2 - cpOffset} 80, ${x2} 56`}
                        fill="none"
                        stroke={`url(#${gradId})`}
                        strokeWidth={tr.hasChange ? "4.5" : "3"}
                        strokeLinecap="round"
                        initial={prefersReduced ? { pathLength: 1 } : { pathLength: 0 }}
                        animate={{ pathLength: 1 }}
                        transition={{ duration: 0.35, delay: tr.idx * 0.08 }}
                      />
                      <motion.path
                        d={`M ${x1} 56 C ${x1 + cpOffset} 80, ${x2 - cpOffset} 32, ${x2} 56`}
                        fill="none"
                        stroke={tr.hasChange ? "var(--color-gold)" : "var(--color-primary)"}
                        strokeOpacity={tr.hasChange ? "0.75" : "0.35"}
                        strokeWidth="1.6"
                        strokeDasharray={tr.hasChange ? "none" : "4 4"}
                        initial={prefersReduced ? { pathLength: 1 } : { pathLength: 0 }}
                        animate={{ pathLength: 1 }}
                        transition={{ duration: 0.35, delay: tr.idx * 0.08 }}
                      />

                      {/* Midpoint Sadu diamond knot */}
                      <polygon
                        points={`${midX},45 ${midX + 10},56 ${midX},67 ${midX - 10},56`}
                        fill={tr.hasChange ? "var(--color-alert-stroke)" : "var(--bg-surface)"}
                        stroke={tr.hasChange ? "var(--color-gold)" : "var(--color-primary)"}
                        strokeWidth="2"
                      />
                    </g>
                  );
                })}

                {/* Version anchor beads aligned cleanly above cards */}
                {ordered.map((snap, i) => {
                  const cx = colCenterX(i);
                  const incomingChanged = transitions[i - 1]?.hasChange;
                  return (
                    <g key={snap.snapshot_id}>
                      <circle
                        cx={cx}
                        cy="56"
                        r="8.5"
                        fill="var(--bg-surface)"
                        stroke={
                          incomingChanged ? "var(--color-alert-stroke)" : "var(--color-primary)"
                        }
                        strokeWidth="3"
                      />
                      <circle
                        cx={cx}
                        cy="56"
                        r="3.5"
                        fill={
                          i === 0
                            ? "var(--color-gold)"
                            : incomingChanged
                              ? "var(--color-alert-stroke)"
                              : "var(--color-primary)"
                        }
                      />
                    </g>
                  );
                })}
              </svg>

              {/* Accessible 44x44 knot buttons directly over SVG midpoint diamonds */}
              {transitions.map((tr) => {
                const midX = (colCenterX(tr.idx) + colCenterX(tr.idx + 1)) / 2;
                const midPct = (midX / svgWidth) * 100;
                const knotLabel = tr.hasChange
                  ? `${t.results.changedTag}: ${formatDigits(tr.changes.length, numerals)} (${formatAtharDate(
                      tr.snapB.capture_iso,
                      lang,
                      calendar,
                      numerals
                    )})`
                  : `${t.results.unchangedTag} (${formatAtharDate(
                      tr.snapB.capture_iso,
                      lang,
                      calendar,
                      numerals
                    )})`;

                return (
                  <button
                    key={`knot_${tr.idx}`}
                    ref={(el) => {
                      knotRefs.current[tr.idx] = el;
                    }}
                    type="button"
                    style={{ left: `${midPct}%`, top: "34px" }}
                    onMouseEnter={() => setHoveredStepIdx(tr.idx)}
                    onFocus={() => setHoveredStepIdx(tr.idx)}
                    onKeyDown={(e) => handleKeyDown(e, tr.idx)}
                    onClick={() =>
                      onOpenComparison(
                        tr.snapA.snapshot_id,
                        tr.snapB.snapshot_id,
                        tr.changes[0]?.change_id
                      )
                    }
                    aria-label={knotLabel}
                    title={knotLabel}
                    className="absolute -translate-x-1/2 h-11 w-11 rounded-full bg-transparent cursor-pointer focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)]"
                  />
                );
              })}
            </div>

            {/* Aligned VersionNode grid matching exact column centers */}
            <div
              className="grid gap-4"
              style={{
                gridTemplateColumns: `repeat(${ordered.length}, minmax(0, 1fr))`,
              }}
            >
              {ordered.map((snap, i) => {
                const incoming = transitions[i - 1];
                const isSelected = incoming?.changes.some(
                  (c) => c.change_id === selectedChangeId
                );
                return (
                  <VersionNode
                    key={snap.snapshot_id}
                    snapshot={snap}
                    index={i}
                    isEarliest={i === 0}
                    hasShift={Boolean(incoming?.hasChange)}
                    shiftCount={incoming?.changes.length ?? 0}
                    isSelected={Boolean(isSelected)}
                    lang={lang}
                    calendar={calendar}
                    numerals={numerals}
                    onSelect={() => {
                      const prev = ordered[Math.max(0, i - 1)];
                      onOpenComparison(
                        prev.snapshot_id,
                        snap.snapshot_id,
                        incoming?.changes[0]?.change_id
                      );
                    }}
                  />
                );
              })}
            </div>
          </div>
        </div>
      </div>

      {/* MOBILE: Vertical Woven SVG Timeline */}
      <div className="space-y-4 md:hidden">
        {ordered.map((snap, i) => {
          const incoming = transitions[i - 1];
          const isSelected = incoming?.changes.some((c) => c.change_id === selectedChangeId);
          return (
            <div key={snap.snapshot_id} className="relative ps-7">
              <svg
                viewBox="0 0 24 120"
                className="pointer-events-none absolute start-0 top-0 h-full w-6"
                aria-hidden="true"
              >
                <line
                  x1="12"
                  y1="0"
                  x2="12"
                  y2="120"
                  stroke={incoming?.hasChange ? "var(--color-alert-stroke)" : "var(--color-primary)"}
                  strokeWidth="3"
                />
                {incoming?.hasChange ? (
                  <polygon
                    points="12,14 19,21 12,28 5,21"
                    fill="var(--color-alert-stroke)"
                    stroke="var(--color-gold)"
                    strokeWidth="1.5"
                  />
                ) : (
                  <circle
                    cx="12"
                    cy="21"
                    r="5"
                    fill="var(--bg-surface)"
                    stroke="var(--color-primary)"
                    strokeWidth="2.5"
                  />
                )}
              </svg>

              <VersionNode
                snapshot={snap}
                index={i}
                isEarliest={i === 0}
                hasShift={Boolean(incoming?.hasChange)}
                shiftCount={incoming?.changes.length ?? 0}
                isSelected={Boolean(isSelected)}
                lang={lang}
                calendar={calendar}
                numerals={numerals}
                onSelect={() => {
                  const prev = ordered[Math.max(0, i - 1)];
                  onOpenComparison(
                    prev.snapshot_id,
                    snap.snapshot_id,
                    incoming?.changes[0]?.change_id
                  );
                }}
              />
            </div>
          );
        })}
      </div>

      {/* Hover / Focus Knot Preview Card */}
      {previewTransition && (
        <div className="mt-5 rounded-[14px] border border-[var(--border-sand)] bg-[var(--bg-subtle)] p-4">
          {previewChange ? (
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="space-y-1.5">
                <div className="flex flex-wrap items-center gap-2">
                  <ChangeChip type={previewChange.change_type} lang={lang} />
                  <ConfidenceBadge
                    score={previewChange.evidence_quality.computed_score}
                    status={previewChange.verification_status}
                    lang={lang}
                    numerals={numerals}
                  />
                </div>
                <p className="text-sm text-[var(--text-primary)]" dir="auto">
                  {lang === "ar" ? previewChange.explanation_ar : previewChange.explanation_en}
                </p>
              </div>
              <button
                type="button"
                onClick={() =>
                  onOpenComparison(
                    previewTransition.snapA.snapshot_id,
                    previewTransition.snapB.snapshot_id,
                    previewChange.change_id
                  )
                }
                className="min-h-[42px] rounded-[12px] bg-[var(--color-primary)] px-4 py-2 text-xs font-semibold text-[var(--color-primary-contrast)] hover:opacity-90 transition cursor-pointer"
              >
                {t.results.openComparison}
              </button>
            </div>
          ) : (
            <p className="text-xs text-[var(--text-secondary)]">{t.results.noChanges}</p>
          )}
        </div>
      )}

      {(investigation.version_graph?.rejected_unrelated_ids.length ?? 0) > 0 && (
        <div className="mt-4 rounded-[12px] border border-[var(--color-gold)]/45 bg-[var(--color-gold-soft)] p-3 text-xs text-[var(--text-primary)]">
          <strong className="block mb-1">{t.results.rejectedTitle}</strong>
          <ul className="list-disc ps-5 space-y-0.5 text-[var(--text-secondary)]">
            {investigation.version_graph?.matching_notes.map((note, idx) => (
              <li key={idx}>{note}</li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
