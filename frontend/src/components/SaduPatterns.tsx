"use client";

import { useId } from "react";

/**
 * Abstract Najdi / Sadu geometric background tile (triangles, diamonds, stepped lines).
 * Rendered strictly at 4-6% opacity for calm editorial readability.
 */
export function SaduBackdrop({ className = "" }: { className?: string }) {
  const rawId = useId();
  const patternId = `sadu-najdi-tile-${rawId.replace(/:/g, "")}`;

  return (
    <div
      aria-hidden="true"
      className={`pointer-events-none absolute inset-0 overflow-hidden ${className}`}
      style={{ opacity: "var(--pattern-opacity)" }}
    >
      <svg className="h-full w-full" xmlns="http://www.w3.org/2000/svg">
        <defs>
          <pattern
            id={patternId}
            width="64"
            height="64"
            patternUnits="userSpaceOnUse"
          >
            {/* Stepped Najdi border lines */}
            <path
              d="M0 16 H16 V8 H48 V16 H64 M0 48 H16 V56 H48 V48 H64"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.2"
            />
            {/* Sadu central diamond & inner triangles */}
            <polygon
              points="32,14 48,32 32,50 16,32"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.2"
            />
            <polygon
              points="32,22 40,32 32,42 24,32"
              fill="currentColor"
              fillOpacity="0.45"
            />
            <polygon points="0,32 8,24 8,40" fill="currentColor" fillOpacity="0.35" />
            <polygon points="64,32 56,24 56,40" fill="currentColor" fillOpacity="0.35" />
          </pattern>
        </defs>
        <rect width="100%" height="100%" fill={`url(#${patternId})`} />
      </svg>
    </div>
  );
}

/**
 * Subtle 10px Najdi stepped architectural trim positioned flush along a card's top inner edge.
 * Strictly pinned to var(--pattern-opacity) (5%–5.5%) with zero layout shift.
 */
export function SaduEdgeTrim({ className = "" }: { className?: string }) {
  const rawId = useId();
  const trimId = `sadu-edge-trim-${rawId.replace(/:/g, "")}`;

  return (
    <div
      aria-hidden="true"
      className={`pointer-events-none absolute inset-x-0 top-0 h-2.5 overflow-hidden text-[var(--text-primary)] ${className}`}
      style={{ opacity: "var(--pattern-opacity)" }}
    >
      <svg className="h-full w-full" xmlns="http://www.w3.org/2000/svg">
        <defs>
          <pattern id={trimId} width="24" height="10" patternUnits="userSpaceOnUse">
            <path
              d="M0 9 H5 L9 3 H15 L19 9 H24"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.1"
              strokeLinejoin="miter"
            />
            <polygon points="12,4 14.5,6.5 12,9 9.5,6.5" fill="currentColor" fillOpacity="0.7" />
          </pattern>
        </defs>
        <rect width="100%" height="100%" fill={`url(#${trimId})`} />
      </svg>
    </div>
  );
}

/**
 * Clean Sadu stepped geometric section divider.
 */
export function SaduDivider({ compact = false }: { compact?: boolean }) {
  return (
    <div className={`${compact ? "my-2" : "my-4"} flex items-center gap-3`} aria-hidden="true">
      <div className="h-px flex-1 bg-[var(--border-sand)]" />
      <svg viewBox="0 0 84 16" className="h-3.5 w-20 text-[var(--color-gold)]">
        <path
          d="M2 8 H18 L24 3 L30 8 L36 13 L42 8 L48 3 L54 8 L60 13 L66 8 H82"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.4"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
        <polygon points="42,4 46,8 42,12 38,8" fill="currentColor" />
      </svg>
      <div className="h-px flex-1 bg-[var(--border-sand)]" />
    </div>
  );
}

/**
 * Subtle horizon line of desert footprints stepping quietly beneath the command bar.
 * Speeds up smoothly when `accelerating` is true; stays static under prefers-reduced-motion.
 */
export function DesertFootprintsTrail({ accelerating }: { accelerating: boolean }) {
  const footprints = [0, 1, 2, 3, 4, 5, 6, 7];

  return (
    <div
      aria-hidden="true"
      className="pointer-events-none mt-6 flex items-center gap-3 overflow-hidden opacity-65"
    >
      <div className="h-px flex-1 bg-[var(--border-sand)]" />
      <svg viewBox="0 0 560 44" className="h-9 w-full max-w-md shrink-0 text-[var(--color-gold-text)]">
        <path
          d="M10 22 Q140 12 280 22 T550 21"
          fill="none"
          stroke="currentColor"
          strokeWidth="0.85"
          strokeDasharray="3 6"
          opacity="0.45"
        />
        {footprints.map((idx) => {
          const baseX = 36 + idx * 70;
          const isUpper = idx % 2 === 0;
          const y = isUpper ? 15 : 28;
          return (
            <g
              key={idx}
              transform={`translate(${baseX}, ${y}) rotate(${isUpper ? -6 : 6})`}
            >
              <g
                className={
                  accelerating ? "athar-footprint-step athar-footprint-step--fast" : "athar-footprint-step"
                }
                style={{
                  animationDelay: `${(idx * (accelerating ? 0.08 : 0.35)).toFixed(2)}s`,
                }}
              >
                {/* Minimalist stylized sand footprint */}
                <ellipse cx="0" cy="0" rx="5.2" ry="3" fill="currentColor" />
                <ellipse cx="-6.8" cy="0" rx="2.4" ry="2" fill="currentColor" opacity="0.85" />
              </g>
            </g>
          );
        })}
      </svg>
      <div className="h-px flex-1 bg-[var(--border-sand)]" />
    </div>
  );
}
