"use client";

import { memo, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useReducedMotion } from "framer-motion";
import {
  ChevronLeft,
  ChevronRight,
  Compass,
  Footprints,
  Pause,
  Play,
  RotateCcw,
  Share2,
} from "lucide-react";
import { SaduBackdrop, SaduDivider, SaduEdgeTrim } from "@/components/SaduPatterns";
import { ShareCardModal } from "@/components/ShareCardModal";
import {
  CalendarSystem,
  dictionaries,
  formatAtharDate,
  formatDigits,
  NumeralMode,
} from "@/i18n";
import { ExtractedSnapshot, InvestigationResult, UILanguage, VerifiedChange } from "@/lib/types";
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

interface TransitionStep {
  idx: number;
  snapA: ExtractedSnapshot;
  snapB: ExtractedSnapshot;
  changes: VerifiedChange[];
  hasChange: boolean;
}

function getSnapshotSource(snap: ExtractedSnapshot): string {
  if (snap.publisher) return snap.publisher;
  try {
    return new URL(snap.original_url).hostname.replace(/^www\./, "");
  } catch {
    return "source";
  }
}

/**
 * Memoized VersionNode slot that binds snapshot IDs without allocating inline closures across 50 cards.
 */
const MemoVersionSlot = memo(function MemoVersionSlot({
  snapshot,
  prevSnapshotId,
  index,
  isEarliest,
  hasShift,
  shiftCount,
  primaryChangeTypeLabel,
  primaryChangeId,
  isSelected,
  lang,
  calendar,
  numerals,
  onOpenComparison,
}: {
  snapshot: ExtractedSnapshot;
  prevSnapshotId: string;
  index: number;
  isEarliest: boolean;
  hasShift: boolean;
  shiftCount: number;
  primaryChangeTypeLabel?: string;
  primaryChangeId?: string;
  isSelected: boolean;
  lang: UILanguage;
  calendar: CalendarSystem;
  numerals: NumeralMode;
  onOpenComparison: (snapAId: string, snapBId: string, changeId?: string) => void;
}) {
  const handleSelect = useCallback(() => {
    onOpenComparison(prevSnapshotId, snapshot.snapshot_id, primaryChangeId);
  }, [onOpenComparison, prevSnapshotId, snapshot.snapshot_id, primaryChangeId]);

  return (
    <VersionNode
      snapshot={snapshot}
      index={index}
      isEarliest={isEarliest}
      hasShift={hasShift}
      shiftCount={shiftCount}
      primaryChangeTypeLabel={primaryChangeTypeLabel}
      isSelected={isSelected}
      lang={lang}
      calendar={calendar}
      numerals={numerals}
      onSelect={handleSelect}
    />
  );
});

/**
 * Static / entrance-animated Sadu weave SVG isolated by React.memo so hover & scrub never re-render 98+ curves.
 */
const WeaveThreadsSvg = memo(function WeaveThreadsSvg({
  investigationId,
  weaveReplaySeq,
  visibleOrdered,
  transitions,
  svgWidth,
  isRtl,
  numerals,
  prefersReduced,
}: {
  investigationId: string;
  weaveReplaySeq: number;
  visibleOrdered: ExtractedSnapshot[];
  transitions: TransitionStep[];
  svgWidth: number;
  isRtl: boolean;
  numerals: NumeralMode;
  prefersReduced: boolean | null;
}) {
  const totalNodes = Math.max(1, visibleOrdered.length);
  const colCenterX = (i: number) => {
    const visualIdx = isRtl ? totalNodes - 1 - i : i;
    return ((visualIdx + 0.5) / totalNodes) * svgWidth;
  };

  return (
    <svg
      key={`weave_${investigationId}_${weaveReplaySeq}_${visibleOrdered.length}`}
      viewBox={`0 0 ${svgWidth} 120`}
      preserveAspectRatio="none"
      className="h-[116px] w-full select-none"
      aria-hidden="true"
    >
      <defs>
        {transitions.map((tr) => {
          const x1 = colCenterX(tr.idx);
          const x2 = colCenterX(tr.idx + 1);
          const gradId = `threadGrad_${tr.idx}_${isRtl ? "rtl" : "ltr"}`;
          return (
            <linearGradient
              key={gradId}
              id={gradId}
              gradientUnits="userSpaceOnUse"
              x1={x1}
              y1="60"
              x2={x2}
              y2="60"
            >
              <stop offset="0%" stopColor="var(--color-primary)" />
              <stop
                offset="50%"
                stopColor={tr.hasChange ? "var(--color-alert-stroke)" : "var(--color-primary)"}
              />
              <stop
                offset="100%"
                stopColor={tr.hasChange ? "var(--color-alert-stroke)" : "var(--color-primary)"}
              />
            </linearGradient>
          );
        })}
      </defs>

      {/* Vertical warp guide lines spanning exact column centers */}
      {visibleOrdered.map((snap, i) => {
        const cx = colCenterX(i);
        return (
          <line
            key={snap.snapshot_id}
            x1={cx}
            y1="14"
            x2={cx}
            y2="106"
            stroke="var(--border-strong)"
            strokeWidth="1.25"
            strokeDasharray="3 4"
          />
        );
      })}

      {/* Woven weft + gold counter-warp curves animating via pathLength="100" CSS */}
      {transitions.map((tr) => {
        const x1 = colCenterX(tr.idx);
        const x2 = colCenterX(tr.idx + 1);
        const dirSign = x2 >= x1 ? 1 : -1;
        const cpOffset = Math.abs(x2 - x1) * 0.28 * dirSign;
        const gradId = `threadGrad_${tr.idx}_${isRtl ? "rtl" : "ltr"}`;
        const delayMs = prefersReduced
          ? 0
          : Math.round((tr.idx / Math.max(1, transitions.length - 1)) * 200);

        return (
          <g key={`${tr.snapA.snapshot_id}_${tr.snapB.snapshot_id}`}>
            <path
              pathLength={100}
              d={`M ${x1} 60 C ${x1 + cpOffset} 34, ${x2 - cpOffset} 86, ${x2} 60`}
              fill="none"
              stroke={`url(#${gradId})`}
              strokeWidth={tr.hasChange ? "4.2" : "3"}
              strokeLinecap="round"
              className="athar-weave-thread"
              style={{
                animationDelay: `${delayMs}ms`,
                animationDuration: prefersReduced ? "1ms" : "420ms",
              }}
            />
            <path
              pathLength={100}
              d={`M ${x1} 60 C ${x1 + cpOffset} 86, ${x2 - cpOffset} 34, ${x2} 60`}
              fill="none"
              stroke={tr.hasChange ? "var(--color-gold)" : "var(--color-primary)"}
              strokeOpacity={tr.hasChange ? "0.78" : "0.35"}
              strokeWidth="1.6"
              strokeLinecap="round"
              className="athar-weave-thread"
              style={{
                animationDelay: `${delayMs + 35}ms`,
                animationDuration: prefersReduced ? "1ms" : "420ms",
              }}
            />
          </g>
        );
      })}
    </svg>
  );
});

/**
 * Signature ATHAR AI Sadu Woven Timeline:
 * - Animated staggered loom weave on load & replay at locked 60fps.
 * - Multi-ring GPU-composited radial glow on knot hover, focus, or scrub.
 * - Zero-rerender rAF time scrubber supporting 3, 12, and 50+ versions smoothly.
 * - Interactive "Follow the footprints" guided chronological tour.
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
  const isRtl = lang === "ar";

  const [hoveredStepIdx, setHoveredStepIdx] = useState<number | null>(null);
  const [onlyChanged, setOnlyChanged] = useState(false);
  const [showAllMobile, setShowAllMobile] = useState(false);
  const [weaveReplaySeq, setWeaveReplaySeq] = useState(0);
  const [shareOpen, setShareOpen] = useState(false);

  // Scrubber & "Follow the footprints" state (continuous drag mutates DOM refs directly for 60fps)
  const [activeNodeIdx, setActiveNodeIdx] = useState<number>(0);
  const [tourOpen, setTourOpen] = useState(false);
  const [tourPlaying, setTourPlaying] = useState(false);

  const scrollRef = useRef<HTMLDivElement>(null);
  const rangeRef = useRef<HTMLInputElement>(null);
  const shuttleRef = useRef<HTMLDivElement>(null);
  const activeIdxRef = useRef<number>(0);
  const scrubRafRef = useRef<number | null>(null);
  const pendingFractionRef = useRef<number>(0);
  const knotRefs = useRef<(HTMLButtonElement | null)[]>([]);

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

  const fullTransitions = useMemo<TransitionStep[]>(() => {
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

  const incomingChangeBySnapId = useMemo(() => {
    const map = new Map<string, VerifiedChange[]>();
    for (const tr of fullTransitions) {
      map.set(tr.snapB.snapshot_id, tr.changes);
    }
    return map;
  }, [fullTransitions]);

  const filteredOrdered = useMemo(() => {
    if (!onlyChanged || ordered.length <= 2) return ordered;
    return ordered.filter((snap, idx) => {
      if (idx === 0) return true;
      return (incomingChangeBySnapId.get(snap.snapshot_id)?.length ?? 0) > 0;
    });
  }, [ordered, onlyChanged, incomingChangeBySnapId]);

  const visibleOrdered = filteredOrdered;
  const mobileVisibleOrdered = useMemo(() => {
    if (visibleOrdered.length <= 12 || showAllMobile) return visibleOrdered;
    return visibleOrdered.slice(0, 12);
  }, [visibleOrdered, showAllMobile]);

  const transitions = useMemo<TransitionStep[]>(() => {
    return visibleOrdered.slice(0, -1).map((snapA, idx) => {
      const snapB = visibleOrdered[idx + 1];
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
  }, [visibleOrdered, allChanges]);

  const totalNodes = Math.max(1, visibleOrdered.length);
  const svgWidth = Math.max(1060, totalNodes * 240);
  const colCenterX = useCallback(
    (i: number) => {
      const visualIdx = isRtl ? totalNodes - 1 - i : i;
      return ((visualIdx + 0.5) / totalNodes) * svgWidth;
    },
    [isRtl, totalNodes, svgWidth]
  );

  // Move Shuttle marker + scroll position via direct DOM updates inside rAF (0 React re-renders)
  const syncDomScrubPosition = useCallback(
    (fraction01: number, smoothScroll = false) => {
      pendingFractionRef.current = fraction01;
      if (scrubRafRef.current !== null) cancelAnimationFrame(scrubRafRef.current);
      scrubRafRef.current = requestAnimationFrame(() => {
        const frac = pendingFractionRef.current;
        const scroller = scrollRef.current;
        if (scroller) {
          const maxScroll = Math.max(0, scroller.scrollWidth - scroller.clientWidth);
          if (maxScroll > 0) {
            const visualRatio = isRtl ? 1 - frac : frac;
            const targetLeft = Math.max(0, Math.min(maxScroll, visualRatio * maxScroll));
            if (smoothScroll && !prefersReduced) {
              scroller.scrollTo({ left: targetLeft, behavior: "smooth" });
            } else {
              scroller.scrollLeft = targetLeft;
            }
          }
        }
        const shuttle = shuttleRef.current;
        if (shuttle) {
          const visualNodePos =
            totalNodes > 1
              ? ((isRtl ? 1 - frac : frac) * (totalNodes - 1) + 0.5) / totalNodes
              : 0.5;
          shuttle.style.left = `${(Math.max(0, Math.min(1, visualNodePos)) * 100).toFixed(3)}%`;
        }
      });
    },
    [isRtl, prefersReduced, totalNodes]
  );

  // Sync range element & initial scroll position when trace or language changes (no idle halo on mount)
  useEffect(() => {
    activeIdxRef.current = 0;
    setActiveNodeIdx(0);
    setHoveredStepIdx(null);
    setTourPlaying(false);
    if (rangeRef.current) rangeRef.current.value = "0";
    syncDomScrubPosition(0, false);
  }, [investigation.investigation_id, isRtl, totalNodes, transitions, syncDomScrubPosition]);

  // "Follow the footprints" auto-step timer (paused cleanly under prefers-reduced-motion)
  useEffect(() => {
    if (!tourOpen || !tourPlaying || prefersReduced || visibleOrdered.length < 2) return;
    const id = setInterval(() => {
      const next = activeIdxRef.current + 1;
      if (next >= visibleOrdered.length) {
        setTourPlaying(false);
        return;
      }
      const frac = next / Math.max(1, visibleOrdered.length - 1);
      activeIdxRef.current = next;
      setActiveNodeIdx(next);
      setHoveredStepIdx(next > 0 ? next - 1 : 0);
      if (rangeRef.current) rangeRef.current.value = String(Math.round(frac * 1000));
      syncDomScrubPosition(frac, true);
    }, 2400);
    return () => clearInterval(id);
  }, [tourOpen, tourPlaying, prefersReduced, visibleOrdered.length, syncDomScrubPosition]);

  useEffect(() => {
    return () => {
      if (scrubRafRef.current !== null) cancelAnimationFrame(scrubRafRef.current);
    };
  }, []);

  const jumpToNode = useCallback(
    (idx: number, smooth = true) => {
      if (visibleOrdered.length === 0) return;
      const clamped = Math.max(0, Math.min(visibleOrdered.length - 1, idx));
      const frac = visibleOrdered.length > 1 ? clamped / (visibleOrdered.length - 1) : 0;
      activeIdxRef.current = clamped;
      setActiveNodeIdx(clamped);
      setHoveredStepIdx(clamped > 0 ? clamped - 1 : 0);
      if (rangeRef.current) rangeRef.current.value = String(Math.round(frac * 1000));
      syncDomScrubPosition(frac, smooth);
    },
    [visibleOrdered.length, syncDomScrubPosition]
  );

  // During high-frequency dragging: update shuttle + scroll directly in rAF; ONLY setState when crossing a node boundary
  const handleScrubInput = useCallback(
    (rawVal: number) => {
      const clamped = Math.max(0, Math.min(1000, rawVal));
      const frac = clamped / 1000;
      syncDomScrubPosition(frac, false);
      if (visibleOrdered.length > 1) {
        const nearest = Math.round(frac * (visibleOrdered.length - 1));
        if (nearest !== activeIdxRef.current) {
          activeIdxRef.current = nearest;
          setActiveNodeIdx(nearest);
          setHoveredStepIdx(nearest > 0 ? nearest - 1 : 0);
        }
      }
    },
    [visibleOrdered.length, syncDomScrubPosition]
  );

  const handleKeyDown = useCallback(
    (e: React.KeyboardEvent, idx: number) => {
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
        jumpToNode(next + 1, true);
      }
    },
    [isRtl, transitions.length, jumpToNode]
  );

  const tourNodesIndices = useMemo(() => {
    const n = visibleOrdered.length;
    if (n <= 18) return visibleOrdered.map((_, i) => i);
    const picked = new Set<number>([0, n - 1]);
    visibleOrdered.forEach((_, i) => {
      if (i > 0 && transitions[i - 1]?.hasChange) picked.add(i);
    });
    const step = Math.ceil(n / 14);
    for (let i = 0; i < n; i += step) picked.add(i);
    return Array.from(picked).sort((a, b) => a - b);
  }, [visibleOrdered, transitions]);

  if (ordered.length === 0) {
    return (
      <section
        aria-label={t.results.timelineTitle}
        className="athar-card relative overflow-hidden p-6 text-center text-sm text-[var(--text-secondary)]"
      >
        <SaduBackdrop />
        <SaduEdgeTrim />
        <div className="relative z-10 space-y-2">
          <SaduDivider compact />
          <p>{t.results.noSnapshots}</p>
        </div>
      </section>
    );
  }

  const previewTransition =
    hoveredStepIdx !== null ? transitions[hoveredStepIdx] : transitions.find((tr) => tr.hasChange);

  const previewChange: VerifiedChange | undefined = previewTransition?.changes[0];

  const activeSnap = visibleOrdered[activeNodeIdx] ?? visibleOrdered[0];
  const activeIncoming = activeNodeIdx > 0 ? transitions[activeNodeIdx - 1] : undefined;
  const activeFirstChange = activeIncoming?.changes[0];
  const activeDateLabel = activeSnap
    ? formatAtharDate(activeSnap.capture_iso, lang, calendar, numerals)
    : "";
  const activeSourceLabel = activeSnap ? getSnapshotSource(activeSnap) : "";

  const nextShiftNodeIdx = visibleOrdered.findIndex((_snap, i) => {
    if (i <= activeNodeIdx || i === 0) return false;
    return Boolean(transitions[i - 1]?.hasChange);
  });

  const activeAnchorLeftPct = (colCenterX(activeNodeIdx) / svgWidth) * 100;

  return (
    <section aria-label={t.results.timelineTitle} className="athar-card relative overflow-hidden p-4 sm:p-6">
      <SaduBackdrop />
      <SaduEdgeTrim />
      <div className="relative z-10">
      {/* Header + Controls */}
      <div className="mb-3.5 sm:mb-5 flex flex-wrap items-start justify-between gap-2.5 sm:gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="font-display text-xl font-bold text-[var(--text-primary)]">
              {t.results.timelineTitle}
            </h2>
            {investigation.source_type === "official_statistics_page" && (
              <span className="inline-flex items-center gap-1.5 rounded-full border border-[var(--color-gold)] bg-[var(--color-gold-soft)] px-2.5 py-0.5 text-[11px] font-semibold text-[var(--text-primary)]">
                <span className="h-1.5 w-1.5 rotate-45 bg-[var(--color-primary)]" aria-hidden="true" />
                <span>{t.officialStats.badgeLabel}</span>
                {investigation.official_source?.authority && (
                  <span className="text-[var(--text-secondary)]" dir="auto">
                    · {lang === "ar"
                      ? investigation.official_source.authority_ar || investigation.official_source.authority
                      : investigation.official_source.authority}
                  </span>
                )}
              </span>
            )}
          </div>
          <p className="mt-1 max-w-3xl text-xs sm:text-sm text-[var(--text-secondary)]">
            {t.results.timelineSubtitle}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs font-medium text-[var(--text-secondary)]">
          <div className="flex items-center gap-3 pe-1">
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-5 rounded-full bg-[var(--color-primary)]" aria-hidden="true" />
              {t.results.unchangedTag}
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-5 rounded-full bg-[var(--color-alert-stroke)]" aria-hidden="true" />
              {t.results.changedTag}
            </span>
          </div>

          {ordered.length > 6 && (
            <div className="inline-flex rounded-[10px] border border-[var(--border-sand)] bg-[var(--bg-subtle)] p-0.5 text-[11px]">
              <button
                type="button"
                onClick={() => setOnlyChanged(false)}
                aria-pressed={!onlyChanged}
                className={`min-h-[44px] sm:min-h-[36px] rounded-[8px] px-2.5 font-semibold transition cursor-pointer ${
                  !onlyChanged
                    ? "bg-[var(--color-primary)] text-[var(--color-primary-contrast)]"
                    : "text-[var(--text-secondary)]"
                }`}
              >
                {t.results.filterAllVersions} ({formatDigits(ordered.length, numerals)})
              </button>
              <button
                type="button"
                onClick={() => setOnlyChanged(true)}
                aria-pressed={onlyChanged}
                className={`min-h-[44px] sm:min-h-[36px] rounded-[8px] px-2.5 font-semibold transition cursor-pointer ${
                  onlyChanged
                    ? "bg-[var(--color-alert)] text-white"
                    : "text-[var(--text-secondary)]"
                }`}
              >
                {t.results.filterChangedOnly}
              </button>
            </div>
          )}

          {visibleOrdered.length >= 2 && (
            <>
              <button
                type="button"
                onClick={() => {
                  setTourOpen((prev) => {
                    const next = !prev;
                    if (next) jumpToNode(0, true);
                    else setTourPlaying(false);
                    return next;
                  });
                }}
                aria-expanded={tourOpen}
                className={`inline-flex min-h-[44px] sm:min-h-[38px] items-center gap-1.5 rounded-[10px] border px-3 py-1.5 text-xs font-semibold transition cursor-pointer ${
                  tourOpen
                    ? "border-[var(--color-gold)] bg-[var(--color-gold-soft)] text-[var(--text-primary)]"
                    : "border-[var(--border-sand)] bg-[var(--bg-surface)] text-[var(--text-primary)] hover:border-[var(--color-gold)]"
                }`}
              >
                <Footprints className="h-3.5 w-3.5 text-[var(--color-gold-text)]" aria-hidden="true" />
                <span>{tourOpen ? t.results.exitFootprints : t.results.followFootprints}</span>
              </button>

              <button
                type="button"
                onClick={() => setWeaveReplaySeq((s) => s + 1)}
                aria-label={t.results.replayWeave}
                title={t.results.replayWeave}
                className="inline-flex min-h-[44px] min-w-[44px] sm:min-h-[38px] sm:min-w-[38px] items-center justify-center gap-1.5 rounded-[10px] border border-[var(--border-sand)] bg-[var(--bg-surface)] px-2.5 text-xs font-medium text-[var(--text-primary)] hover:border-[var(--color-primary)] transition cursor-pointer"
              >
                <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                <span className="hidden xl:inline">{t.results.replayWeave}</span>
              </button>
            </>
          )}

          <button
            type="button"
            onClick={() => setShareOpen(true)}
            className="inline-flex min-h-[44px] sm:min-h-[38px] items-center gap-1.5 rounded-[10px] bg-[var(--color-primary)] px-3.5 py-1.5 text-xs font-semibold text-[var(--color-primary-contrast)] hover:opacity-90 transition cursor-pointer"
          >
            <Share2 className="h-3.5 w-3.5" aria-hidden="true" />
            <span>{t.share.button}</span>
          </button>
        </div>
      </div>

      {/* Smooth Continuous Time Scrubber (rAF-driven, 60fps across 3, 12, and 50 versions) */}
      {visibleOrdered.length >= 2 && (
        <div
          dir={isRtl ? "rtl" : "ltr"}
          className="mb-3.5 sm:mb-5 rounded-[14px] border border-[var(--border-sand)] bg-[var(--bg-subtle)]/75 px-3.5 py-2.5 sm:px-4 sm:py-3"
        >
          <div className="mb-1.5 sm:mb-2 flex flex-wrap items-center justify-between gap-2 text-xs">
            <div className="flex flex-wrap items-center gap-2">
              <Compass className="h-3.5 w-3.5 text-[var(--color-gold-text)]" aria-hidden="true" />
              <bdi dir="ltr" className="font-mono-code font-semibold text-[var(--text-primary)]">
                #{formatDigits(activeNodeIdx + 1, numerals)} /{" "}
                {formatDigits(visibleOrdered.length, numerals)}
              </bdi>
              <span className="text-[var(--text-muted)]">·</span>
              <span className="font-mono-code text-[var(--text-primary)]">{activeDateLabel}</span>
              <span className="text-[var(--text-muted)]">·</span>
              <span dir="auto" className="font-medium text-[var(--text-secondary)]">
                {activeSourceLabel}
              </span>
            </div>

            {activeIncoming?.hasChange ? (
              <span className="inline-flex items-center gap-1 rounded-full bg-[var(--color-alert-soft)] px-2.5 py-0.5 text-[11px] font-semibold text-[var(--color-alert)]">
                <span className="h-1.5 w-1.5 rotate-45 bg-current" aria-hidden="true" />
                {formatDigits(activeIncoming.changes.length, numerals)} {t.results.changedTag}
              </span>
            ) : (
              <span className="text-[11px] text-[var(--text-muted)]">
                {activeNodeIdx === 0 ? t.results.earliestTag : t.results.unchangedTag}
              </span>
            )}
          </div>

          <div className="relative flex items-center gap-3">
            <span className="hidden sm:inline font-mono-code text-[11px] text-[var(--text-muted)] shrink-0">
              {t.results.scrubEarliest}
            </span>

            <div className="relative flex-1">
              <div
                aria-hidden="true"
                className="pointer-events-none absolute inset-x-2 top-1/2 h-3 -translate-y-1/2"
              >
                {visibleOrdered.map((snap, i) => {
                  const pct = (i / Math.max(1, visibleOrdered.length - 1)) * 100;
                  const shifted = i > 0 && transitions[i - 1]?.hasChange;
                  return (
                    <span
                      key={snap.snapshot_id}
                      style={{ insetInlineStart: `${pct}%` }}
                      className={`absolute top-1/2 -translate-x-1/2 rtl:translate-x-1/2 -translate-y-1/2 ${
                        shifted
                          ? "h-2.5 w-2.5 rotate-45 bg-[var(--color-alert-stroke)] ring-1 ring-[var(--color-gold)]"
                          : "h-1.5 w-1.5 rounded-full bg-[var(--border-strong)]"
                      }`}
                    />
                  );
                })}
              </div>

              <input
                ref={rangeRef}
                type="range"
                min={0}
                max={1000}
                defaultValue={0}
                onInput={(e) => handleScrubInput(Number((e.target as HTMLInputElement).value))}
                aria-label={t.results.scrubTime}
                className="relative z-10 h-11 sm:h-7 w-full cursor-pointer accent-[var(--color-gold)] opacity-90"
              />
            </div>

            <span className="hidden sm:inline font-mono-code text-[11px] text-[var(--text-muted)] shrink-0">
              {t.results.scrubLatest}
            </span>
          </div>
        </div>
      )}

      {/* Interactive "Follow the footprints" Guided Mode */}
      {tourOpen && visibleOrdered.length >= 2 && (
        <div
          role="region"
          aria-label={t.results.followFootprints}
          className="mb-5 rounded-[14px] border border-[var(--color-gold)]/65 bg-[var(--color-gold-soft)]/55 p-4"
        >
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2 text-xs font-bold text-[var(--text-primary)]">
              <Footprints className="h-4 w-4 text-[var(--color-gold-text)]" aria-hidden="true" />
              <span>
                {t.results.stepOf} {formatDigits(activeNodeIdx + 1, numerals)} {t.results.of}{" "}
                {formatDigits(visibleOrdered.length, numerals)}
              </span>
            </div>

            <div className="flex flex-wrap items-center gap-1.5">
              <button
                type="button"
                disabled={activeNodeIdx === 0}
                onClick={() => jumpToNode(activeNodeIdx - 1, true)}
                className="inline-flex min-h-[44px] sm:min-h-[34px] items-center gap-1 rounded-[9px] border border-[var(--border-sand)] bg-[var(--bg-surface)] px-2.5 text-xs font-semibold text-[var(--text-primary)] disabled:opacity-40 cursor-pointer"
              >
                <ChevronLeft className="h-3.5 w-3.5 rtl:-scale-x-100" aria-hidden="true" />
                <span>{t.results.prevStep}</span>
              </button>

              {!prefersReduced && (
                <button
                  type="button"
                  onClick={() => setTourPlaying((p) => !p)}
                  aria-pressed={tourPlaying}
                  className="inline-flex min-h-[44px] sm:min-h-[34px] items-center gap-1 rounded-[9px] border border-[var(--color-primary)]/40 bg-[var(--bg-surface)] px-3 text-xs font-semibold text-[var(--color-primary)] cursor-pointer"
                >
                  {tourPlaying ? (
                    <Pause className="h-3.5 w-3.5" aria-hidden="true" />
                  ) : (
                    <Play className="h-3.5 w-3.5 rtl:-scale-x-100" aria-hidden="true" />
                  )}
                  <span>{tourPlaying ? t.results.pausePlay : t.results.autoPlay}</span>
                </button>
              )}

              <button
                type="button"
                disabled={activeNodeIdx >= visibleOrdered.length - 1}
                onClick={() => jumpToNode(activeNodeIdx + 1, true)}
                className="inline-flex min-h-[44px] sm:min-h-[34px] items-center gap-1 rounded-[9px] border border-[var(--border-sand)] bg-[var(--bg-surface)] px-2.5 text-xs font-semibold text-[var(--text-primary)] disabled:opacity-40 cursor-pointer"
              >
                <span>{t.results.nextStep}</span>
                <ChevronRight className="h-3.5 w-3.5 rtl:-scale-x-100" aria-hidden="true" />
              </button>

              {nextShiftNodeIdx >= 0 && (
                <button
                  type="button"
                  onClick={() => jumpToNode(nextShiftNodeIdx, true)}
                  className="inline-flex min-h-[44px] sm:min-h-[34px] items-center gap-1 rounded-[9px] bg-[var(--color-alert)] px-3 text-xs font-semibold text-white hover:opacity-90 cursor-pointer"
                >
                  <Footprints className="h-3 w-3" aria-hidden="true" />
                  <span>{t.results.nextShift}</span>
                </button>
              )}
            </div>
          </div>

          {/* Clickable Footprint Stepping Stones */}
          <div className="my-3 flex items-center gap-1.5 overflow-x-auto pb-1">
            {tourNodesIndices.map((idx) => {
              const visited = idx <= activeNodeIdx;
              const current = idx === activeNodeIdx;
              const shifted = idx > 0 && transitions[idx - 1]?.hasChange;
              const snap = visibleOrdered[idx];
              const stepLabel = `${formatAtharDate(snap.capture_iso, lang, calendar, numerals)} · ${getSnapshotSource(snap)}`;
              return (
                <button
                  key={snap.snapshot_id}
                  type="button"
                  onClick={() => jumpToNode(idx, true)}
                  aria-label={stepLabel}
                  title={stepLabel}
                  className={`flex min-h-[44px] min-w-[44px] sm:min-h-[32px] sm:min-w-[32px] shrink-0 items-center justify-center rounded-full border transition cursor-pointer ${
                    current
                      ? "border-[var(--color-gold)] bg-[var(--color-primary)] text-[var(--color-primary-contrast)] scale-105"
                      : shifted
                        ? visited
                          ? "border-[var(--color-alert)] bg-[var(--color-alert-soft)] text-[var(--color-alert)]"
                          : "border-[var(--color-alert)]/45 bg-[var(--bg-surface)] text-[var(--color-alert)]"
                        : visited
                          ? "border-[var(--color-primary)]/45 bg-[var(--color-primary-soft)] text-[var(--color-primary)]"
                          : "border-[var(--border-sand)] bg-[var(--bg-surface)] text-[var(--text-muted)]"
                  }`}
                >
                  <span className="font-mono-code text-[10px] font-bold">
                    {formatDigits(idx + 1, numerals)}
                  </span>
                </button>
              );
            })}
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[var(--border-sand)] pt-2.5 text-xs">
            <p className="text-[var(--text-primary)] leading-relaxed" dir="auto">
              {activeNodeIdx === 0 ? (
                <>
                  <strong>{t.results.tourOriginMsg}</strong> {activeSourceLabel} ({activeDateLabel}).
                </>
              ) : activeFirstChange ? (
                <>
                  <strong className="text-[var(--color-alert)]">{t.results.tourChangedMsg}</strong>{" "}
                  {lang === "ar"
                    ? activeFirstChange.explanation_ar
                    : activeFirstChange.explanation_en}
                </>
              ) : (
                <>
                  {t.results.tourSteadyMsg} {activeDateLabel} ({activeSourceLabel}).
                </>
              )}
            </p>

            {activeIncoming?.hasChange && activeFirstChange && (
              <button
                type="button"
                onClick={() =>
                  onOpenComparison(
                    activeIncoming.snapA.snapshot_id,
                    activeIncoming.snapB.snapshot_id,
                    activeFirstChange.change_id
                  )
                }
                className="min-h-[44px] sm:min-h-[34px] shrink-0 rounded-[9px] bg-[var(--color-primary)] px-3.5 text-xs font-semibold text-[var(--color-primary-contrast)] cursor-pointer"
              >
                {t.results.openComparison}
              </button>
            )}
          </div>
        </div>
      )}

      {/* DESKTOP: Horizontal Woven SVG Textile Timeline */}
      <div className="hidden md:block">
        <div ref={scrollRef} dir="ltr" className="overflow-x-auto pb-2">
          <div
            style={{ width: visibleOrdered.length <= 4 ? "100%" : `${svgWidth}px`, minWidth: "680px" }}
            className="relative"
          >
            <div dir="ltr" className="relative">
              <WeaveThreadsSvg
                investigationId={investigation.investigation_id}
                weaveReplaySeq={weaveReplaySeq}
                visibleOrdered={visibleOrdered}
                transitions={transitions}
                svgWidth={svgWidth}
                isRtl={isRtl}
                numerals={numerals}
                prefersReduced={prefersReduced}
              />

              {/* Snapshot Anchor Beads (HTML geometric circles aligned 1:1 over column centers) */}
              {visibleOrdered.map((snap, i) => {
                const cxPct = (colCenterX(i) / svgWidth) * 100;
                const incomingChanged = transitions[i - 1]?.hasChange;
                const dotColor =
                  i === 0
                    ? "var(--color-gold)"
                    : incomingChanged
                      ? "var(--color-alert-stroke)"
                      : "var(--color-primary)";
                return (
                  <span
                    key={`bead_${snap.snapshot_id}`}
                    aria-hidden="true"
                    style={{
                      left: `${cxPct}%`,
                      top: "58px",
                      borderColor: incomingChanged ? "var(--color-alert-stroke)" : "var(--color-primary)",
                    }}
                    className="pointer-events-none absolute -translate-x-1/2 -translate-y-1/2 flex h-[18px] w-[18px] items-center justify-center rounded-full border-[2.5px] bg-[var(--bg-surface)]"
                  >
                    <span
                      style={{ backgroundColor: dotColor }}
                      className="h-2 w-2 rounded-full"
                    />
                  </span>
                );
              })}

              {/* Active Snapshot Anchor Ring */}
              <div
                aria-hidden="true"
                style={{ left: `${activeAnchorLeftPct}%`, top: "58px" }}
                className="pointer-events-none absolute -translate-x-1/2 -translate-y-1/2 h-8 w-8 rounded-full border border-dashed border-[var(--color-gold)] transition-[left] duration-150"
              />

              {/* Moving Gold Shuttle Scrubber Bead over weave (updated directly in rAF) */}
              {visibleOrdered.length >= 2 && (
                <div
                  ref={shuttleRef}
                  aria-hidden="true"
                  style={{ left: "0%" }}
                  className="pointer-events-none absolute top-[12px] -translate-x-1/2 h-2.5 w-2.5 rotate-45 border border-[var(--color-gold)] bg-[var(--color-gold)]"
                />
              )}

              {/* Accessible 44x44 knot hit targets + sibling geometric diamonds (avoids nested text name mismatch) */}
              {transitions.map((tr) => {
                const midX = (colCenterX(tr.idx) + colCenterX(tr.idx + 1)) / 2;
                const midPct = (midX / svgWidth) * 100;
                const sourceB = getSnapshotSource(tr.snapB);
                const dateB = formatAtharDate(tr.snapB.capture_iso, lang, calendar, numerals);
                const firstTypeLabel = tr.hasChange
                  ? t.changeTypes[tr.changes[0].change_type] ?? t.results.changedTag
                  : t.results.unchangedTag;
                const knotLabel = tr.hasChange
                  ? `${dateB} · ${sourceB} · ${firstTypeLabel} (${formatDigits(tr.changes.length, numerals)})`
                  : `${dateB} · ${sourceB} · ${firstTypeLabel}`;
                const isActiveKnot =
                  hoveredStepIdx === tr.idx || (tourOpen && activeNodeIdx === tr.idx + 1);

                return (
                  <div key={`knot_${tr.idx}`}>
                    <span
                      aria-hidden="true"
                      style={{
                        left: `${midPct}%`,
                        top: "58px",
                        backgroundColor: tr.hasChange ? "#9E3E28" : "var(--bg-surface)",
                        borderColor: tr.hasChange ? "var(--color-gold)" : "var(--color-primary)",
                      }}
                      className={`pointer-events-none absolute -translate-x-1/2 -translate-y-1/2 flex h-5 w-5 rotate-45 items-center justify-center border-2 transition-transform duration-150 ${
                        isActiveKnot
                          ? "scale-125 ring-2 ring-[var(--color-gold)] ring-offset-2 ring-offset-[var(--bg-surface)]"
                          : ""
                      }`}
                    >
                      {tr.hasChange && (
                        <span className="-rotate-45 font-mono-code text-[9px] font-bold leading-none text-white">
                          {formatDigits(tr.changes.length, numerals)}
                        </span>
                      )}
                    </span>

                    <button
                      ref={(el) => {
                        knotRefs.current[tr.idx] = el;
                      }}
                      type="button"
                      style={{ left: `${midPct}%`, top: "36px" }}
                      onMouseEnter={() => {
                        setHoveredStepIdx(tr.idx);
                        if (activeIdxRef.current !== tr.idx + 1) {
                          activeIdxRef.current = tr.idx + 1;
                          setActiveNodeIdx(tr.idx + 1);
                        }
                      }}
                      onMouseLeave={() => {
                        setHoveredStepIdx((prev) => (prev === tr.idx ? null : prev));
                      }}
                      onFocus={() => {
                        setHoveredStepIdx(tr.idx);
                        if (activeIdxRef.current !== tr.idx + 1) {
                          activeIdxRef.current = tr.idx + 1;
                          setActiveNodeIdx(tr.idx + 1);
                        }
                      }}
                      onBlur={() => {
                        setHoveredStepIdx((prev) => (prev === tr.idx ? null : prev));
                      }}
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
                  </div>
                );
              })}
            </div>

            {/* Aligned MemoVersionSlot grid */}
            <div
              dir={isRtl ? "rtl" : "ltr"}
              className="grid gap-4"
              style={{
                gridTemplateColumns: `repeat(${visibleOrdered.length}, minmax(0, 1fr))`,
              }}
            >
              {visibleOrdered.map((snap, i) => {
                const incoming = transitions[i - 1];
                const isSelected =
                  i === activeNodeIdx ||
                  Boolean(incoming?.changes.some((c) => c.change_id === selectedChangeId));
                const primaryTypeLabel = incoming?.hasChange
                  ? t.changeTypes[incoming.changes[0].change_type] ?? t.results.changedTag
                  : undefined;
                const prevId = visibleOrdered[Math.max(0, i - 1)].snapshot_id;
                return (
                  <MemoVersionSlot
                    key={snap.snapshot_id}
                    snapshot={snap}
                    prevSnapshotId={prevId}
                    index={i}
                    isEarliest={i === 0}
                    hasShift={Boolean(incoming?.hasChange)}
                    shiftCount={incoming?.changes.length ?? 0}
                    primaryChangeTypeLabel={primaryTypeLabel}
                    primaryChangeId={incoming?.changes[0]?.change_id}
                    isSelected={isSelected}
                    lang={lang}
                    calendar={calendar}
                    numerals={numerals}
                    onOpenComparison={onOpenComparison}
                  />
                );
              })}
            </div>
          </div>
        </div>
      </div>

      {/* MOBILE: Compact Mini-Weave Overview + Vertical Woven SVG Timeline */}
      <div className="space-y-3 md:hidden">
        {visibleOrdered.length >= 2 && (
          <div className="rounded-[12px] border border-[var(--border-sand)] bg-[var(--bg-subtle)]/65 px-3 py-2">
            <div className="mb-1 flex items-center justify-between text-[11px] font-medium text-[var(--text-secondary)]">
              <span>{t.results.miniWeaveLabel}</span>
              <span className="font-mono-code text-[10px]">
                {formatDigits(visibleOrdered.length, numerals)} ·{" "}
                <span className="text-[var(--color-alert)] font-semibold">
                  {formatDigits(transitions.filter((tr) => tr.hasChange).length, numerals)} {t.results.changedTag}
                </span>
              </span>
            </div>

            <div dir="ltr" className="overflow-x-auto">
              <div
                className="relative h-11"
                style={{
                  width: visibleOrdered.length <= 6 ? "100%" : `${visibleOrdered.length * 48}px`,
                }}
              >
                <svg
                  viewBox="0 0 320 44"
                  preserveAspectRatio="none"
                  className="h-11 w-full select-none"
                  aria-hidden="true"
                >
                  {transitions.map((tr) => {
                    const xA =
                      (((isRtl ? visibleOrdered.length - 1 - tr.idx : tr.idx) + 0.5) /
                        visibleOrdered.length) *
                      320;
                    const xB =
                      (((isRtl ? visibleOrdered.length - 1 - (tr.idx + 1) : tr.idx + 1) + 0.5) /
                        visibleOrdered.length) *
                      320;
                    const dirSign = xB >= xA ? 1 : -1;
                    const cp = Math.abs(xB - xA) * 0.28 * dirSign;
                    return (
                      <g key={`mini_${tr.idx}`}>
                        <path
                          d={`M ${xA} 22 C ${xA + cp} 11, ${xB - cp} 33, ${xB} 22`}
                          fill="none"
                          stroke={tr.hasChange ? "var(--color-alert-stroke)" : "var(--color-primary)"}
                          strokeWidth={tr.hasChange ? "2.6" : "2"}
                          strokeLinecap="round"
                        />
                        <path
                          d={`M ${xA} 22 C ${xA + cp} 33, ${xB - cp} 11, ${xB} 22`}
                          fill="none"
                          stroke="var(--color-gold)"
                          strokeOpacity={tr.hasChange ? "0.7" : "0.28"}
                          strokeWidth="1.1"
                          strokeLinecap="round"
                        />
                      </g>
                    );
                  })}
                </svg>

                {/* Midpoint terracotta/green diamond markers along the mini-weave strip */}
                {transitions.map((tr) => {
                  const visA = isRtl ? visibleOrdered.length - 1 - tr.idx : tr.idx;
                  const visB = isRtl ? visibleOrdered.length - 1 - (tr.idx + 1) : tr.idx + 1;
                  const midPct = (((visA + visB) / 2 + 0.5) / visibleOrdered.length) * 100;
                  return (
                    <span
                      key={`mini_knot_${tr.idx}`}
                      aria-hidden="true"
                      style={{
                        left: `${midPct}%`,
                        top: "22px",
                        backgroundColor: tr.hasChange ? "#9E3E28" : "var(--bg-surface)",
                        borderColor: tr.hasChange ? "var(--color-gold)" : "var(--color-primary)",
                      }}
                      className="pointer-events-none absolute -translate-x-1/2 -translate-y-1/2 flex h-3 w-3 rotate-45 items-center justify-center border"
                    >
                      {tr.hasChange && (
                        <span className="-rotate-45 font-mono-code text-[7px] font-bold leading-none text-white">
                          {formatDigits(tr.changes.length, numerals)}
                        </span>
                      )}
                    </span>
                  );
                })}

                {visibleOrdered.map((snap, i) => {
                  const visualIdx = isRtl ? visibleOrdered.length - 1 - i : i;
                  const pct = ((visualIdx + 0.5) / visibleOrdered.length) * 100;
                  const incomingShift = i > 0 && transitions[i - 1]?.hasChange;
                  const active = i === activeNodeIdx;
                  const miniLabel = `${formatAtharDate(snap.capture_iso, lang, calendar, numerals)} · ${getSnapshotSource(snap)}`;
                  return (
                    <button
                      key={`mini_btn_${snap.snapshot_id}`}
                      type="button"
                      onClick={() => jumpToNode(i, true)}
                      aria-label={miniLabel}
                      title={miniLabel}
                      style={{ left: `${pct}%`, top: "0px" }}
                      className="absolute -translate-x-1/2 flex h-11 min-w-[44px] items-center justify-center bg-transparent cursor-pointer"
                    >
                      <span
                        aria-hidden="true"
                        className={`flex h-3.5 w-3.5 items-center justify-center rounded-full border-2 bg-[var(--bg-surface)] transition-transform ${
                          active
                            ? "scale-125 ring-2 ring-[var(--color-gold)]"
                            : ""
                        }`}
                        style={{
                          borderColor:
                            i === 0
                              ? "var(--color-gold)"
                              : incomingShift
                                ? "var(--color-alert-stroke)"
                                : "var(--color-primary)",
                        }}
                      >
                        <span
                          className="h-1.5 w-1.5 rounded-full"
                          style={{
                            backgroundColor:
                              i === 0
                                ? "var(--color-gold)"
                                : incomingShift
                                  ? "var(--color-alert-stroke)"
                                  : "var(--color-primary)",
                          }}
                        />
                      </span>
                    </button>
                  );
                })}
              </div>
            </div>
          </div>
        )}

        {mobileVisibleOrdered.map((snap, i) => {
          const incoming = transitions[i - 1];
          const isSelected =
            i === activeNodeIdx ||
            Boolean(incoming?.changes.some((c) => c.change_id === selectedChangeId));
          const primaryTypeLabel = incoming?.hasChange
            ? t.changeTypes[incoming.changes[0].change_type] ?? t.results.changedTag
            : undefined;
          const prevId = visibleOrdered[Math.max(0, i - 1)].snapshot_id;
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

              <MemoVersionSlot
                snapshot={snap}
                prevSnapshotId={prevId}
                index={i}
                isEarliest={i === 0}
                hasShift={Boolean(incoming?.hasChange)}
                shiftCount={incoming?.changes.length ?? 0}
                primaryChangeTypeLabel={primaryTypeLabel}
                primaryChangeId={incoming?.changes[0]?.change_id}
                isSelected={isSelected}
                lang={lang}
                calendar={calendar}
                numerals={numerals}
                onOpenComparison={onOpenComparison}
              />
            </div>
          );
        })}

        {visibleOrdered.length > 12 && !showAllMobile && (
          <div className="pt-2 text-center">
            <button
              type="button"
              onClick={() => setShowAllMobile(true)}
              className="min-h-[44px] rounded-[12px] border border-[var(--border-strong)] bg-[var(--bg-subtle)] px-5 py-2 text-xs font-semibold text-[var(--text-primary)] hover:border-[var(--color-gold)] transition cursor-pointer"
            >
              {t.results.showAllVersions} ({formatDigits(visibleOrdered.length, numerals)})
            </button>
          </div>
        )}
      </div>

      {visibleOrdered.length === 1 && (
        <div className="mt-4 rounded-[14px] border border-[var(--color-gold)]/50 bg-[var(--color-gold-soft)] p-4 text-xs text-[var(--text-primary)]">
          {t.results.singleVersionNote}
        </div>
      )}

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
                    quality={previewChange.evidence_quality}
                    showChecks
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
                className="min-h-[44px] sm:min-h-[40px] rounded-[12px] bg-[var(--color-primary)] px-4 py-2 text-xs font-semibold text-[var(--color-primary-contrast)] hover:opacity-90 transition cursor-pointer"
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
      </div>
      <ShareCardModal
        investigationId={investigation.investigation_id}
        uiLang={lang}
        open={shareOpen}
        onClose={() => setShareOpen(false)}
      />
    </section>
  );
}
