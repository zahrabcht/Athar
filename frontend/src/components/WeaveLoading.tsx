"use client";

import { useEffect, useState } from "react";
import { motion, useReducedMotion } from "framer-motion";
import { SaduBackdrop, SaduEdgeTrim } from "@/components/SaduPatterns";
import { dictionaries } from "@/i18n";
import { UILanguage } from "@/lib/types";

const WEAVE_ROWS = [
  { color: "var(--color-primary)", pattern: "M10 12 H310" },
  { color: "var(--color-gold)", pattern: "M10 26 L26 18 L42 26 L58 18 L74 26 L90 18 L106 26 L122 18 L138 26 L154 18 L170 26 L186 18 L202 26 L218 18 L234 26 L250 18 L266 26 L282 18 L298 26 L310 20" },
  { color: "var(--color-alert)", pattern: "M10 40 H310" },
  { color: "var(--text-primary)", pattern: "M10 54 H310" },
  { color: "var(--color-primary)", pattern: "M10 68 L26 60 L42 68 L58 60 L74 68 L90 60 L106 68 L122 60 L138 68 L154 60 L170 68 L186 60 L202 68 L218 60 L234 68 L250 60 L266 68 L282 60 L298 68 L310 62" },
  { color: "var(--color-gold)", pattern: "M10 82 H310" },
];

/**
 * Sadu-loom row-by-row weaving loading screen (replaces generic spinner).
 */
export function WeaveLoading({
  lang,
  onCancel,
}: {
  lang: UILanguage;
  onCancel?: () => void;
}) {
  const t = dictionaries[lang];
  const prefersReduced = useReducedMotion();
  const [stepIdx, setStepIdx] = useState(0);

  useEffect(() => {
    const id = setInterval(() => {
      setStepIdx((prev) => (prev + 1) % t.loading.steps.length);
    }, 2200);
    return () => clearInterval(id);
  }, [t.loading.steps.length]);

  return (
    <section
      role="status"
      aria-live="polite"
      className="athar-card relative mx-auto max-w-2xl overflow-hidden px-6 py-12 text-center"
    >
      <SaduBackdrop />
      <SaduEdgeTrim />
      <div className="relative z-10">
        <p className="font-display text-xl font-bold text-[var(--text-primary)]">
          {t.loading.title}
        </p>

      {/* SVG Sadu Textile Loom Weaving Row by Row */}
      <div className="mx-auto my-8 max-w-sm rounded-[14px] border border-[var(--border-sand)] bg-[var(--bg-subtle)] p-4">
        <svg viewBox="0 0 320 96" className="h-24 w-full">
          {/* Vertical warp threads */}
          {Array.from({ length: 16 }).map((_, i) => (
            <line
              key={i}
              x1={16 + i * 19.2}
              y1="4"
              x2={16 + i * 19.2}
              y2="92"
              stroke="var(--border-strong)"
              strokeWidth="1"
              strokeDasharray="2 3"
            />
          ))}

          {/* Horizontal weft threads woven row by row */}
          {WEAVE_ROWS.map((row, idx) => (
            <motion.path
              key={idx}
              d={row.pattern}
              fill="none"
              stroke={row.color}
              strokeWidth={idx % 3 === 1 ? "2" : "3"}
              strokeLinecap="round"
              initial={prefersReduced ? { pathLength: 1, opacity: 0.9 } : { pathLength: 0, opacity: 0.3 }}
              animate={
                prefersReduced
                  ? { pathLength: 1, opacity: 0.9 }
                  : { pathLength: [0, 1], opacity: [0.35, 1] }
              }
              transition={
                prefersReduced
                  ? undefined
                  : {
                      duration: 1.35,
                      delay: idx * 0.25,
                      repeat: Infinity,
                      repeatType: "reverse",
                      ease: "easeInOut",
                    }
              }
            />
          ))}
        </svg>
      </div>

      {/* Live Bilingual Status Lines */}
      <div className="space-y-2">
        {t.loading.steps.map((line, idx) => {
          const active = idx === stepIdx;
          return (
            <div
              key={line}
              className={`mx-auto inline-flex items-center gap-2 rounded-full px-3.5 py-1 text-sm transition ${
                active
                  ? "border border-[var(--color-gold)]/50 bg-[var(--color-gold-soft)] font-semibold text-[var(--text-primary)]"
                  : "text-[var(--text-muted)]"
              }`}
            >
              <span
                className={`h-2 w-2 rotate-45 ${
                  active ? "bg-[var(--color-alert)]" : "bg-[var(--border-strong)]"
                }`}
                aria-hidden="true"
              />
              <span>{line}</span>
            </div>
          );
        })}
      </div>

      {onCancel && (
        <div className="mt-6">
          <button
            type="button"
            onClick={onCancel}
            className="min-h-[44px] sm:min-h-[38px] rounded-[10px] border border-[var(--border-sand)] bg-[var(--bg-surface)] px-5 py-2 text-xs font-semibold text-[var(--text-secondary)] hover:border-[var(--color-alert)] hover:text-[var(--text-primary)] transition cursor-pointer"
          >
            {t.loading.cancel}
          </button>
        </div>
      )}
      </div>
    </section>
  );
}
