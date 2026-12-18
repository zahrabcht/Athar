"use client";

import { AlertCircle, Check, CheckCircle2, X } from "lucide-react";
import { dictionaries, formatDigits, NumeralMode } from "@/i18n";
import {
  EvidenceQualityBreakdown,
  UILanguage,
  VerificationStatus,
} from "@/lib/types";

interface ConfidenceBadgeProps {
  score: number;
  status: VerificationStatus;
  lang: UILanguage;
  numerals: NumeralMode;
  quality?: EvidenceQualityBreakdown;
  showChecks?: boolean;
  stackChecks?: boolean;
}

/**
 * Displays deterministic evidence quality score, marks unverified / possible items
 * as needing human review ("needs human check"), and exposes passed verification gates.
 */
export function ConfidenceBadge({
  score,
  status,
  lang,
  numerals,
  quality,
  showChecks = false,
  stackChecks = false,
}: ConfidenceBadgeProps) {
  const t = dictionaries[lang];
  const isVerified = status === "VERIFIED CHANGE";
  const pct = formatDigits(`${Math.round(score * 100)}%`, numerals);

  const checks = quality
    ? [
        { key: "quoteA", ok: quality.exact_match_a, label: t.trust.checks.quoteA },
        { key: "quoteB", ok: quality.exact_match_b, label: t.trust.checks.quoteB },
        { key: "offsets", ok: quality.offsets_valid, label: t.trust.checks.offsets },
        { key: "provenance", ok: quality.provenance_valid, label: t.trust.checks.provenance },
        { key: "consistent", ok: quality.deterministic_consistent, label: t.trust.checks.consistent },
        { key: "audit", ok: quality.llm_audit_passed, label: t.trust.checks.audit },
      ]
    : null;

  const passedCount = checks ? checks.filter((c) => c.ok).length : 0;
  const checkSummaryTitle = checks
    ? `${t.trust.confidence}: ${pct} (${passedCount}/${checks.length} ${t.trust.passedOf}: ${checks
        .filter((c) => c.ok)
        .map((c) => c.label)
        .join(", ")})`
    : `${t.trust.confidence}: ${pct}`;

  return (
    <div
      className={
        stackChecks
          ? "flex w-full max-w-full flex-col items-start gap-1.5 sm:gap-2"
          : "inline-flex flex-wrap items-center gap-1.5"
      }
    >
      <span
        className={`inline-flex whitespace-nowrap items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${
          isVerified
            ? "border-[var(--color-primary)]/35 bg-[var(--color-primary-soft)] text-[var(--color-primary)]"
            : "border-[var(--color-alert)]/40 bg-[var(--color-alert-soft)] text-[var(--color-alert)]"
        }`}
        title={checkSummaryTitle}
      >
        {isVerified ? (
          <CheckCircle2 className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
        ) : (
          <AlertCircle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
        )}
        <span>{isVerified ? t.trust.verified : t.trust.needsHumanCheck}</span>
        <span className="font-mono-code">{pct}</span>
        {checks && (
          <bdi
            dir="ltr"
            className="font-mono-code text-[10px] opacity-90"
            aria-label={`${formatDigits(passedCount, numerals)} ${t.trust.passedOf}`}
          >
            ({formatDigits(passedCount, numerals)}/{formatDigits(checks.length, numerals)})
          </bdi>
        )}
      </span>

      {showChecks && checks && (
        <VerificationGateStrip quality={quality!} lang={lang} />
      )}
    </div>
  );
}

/**
 * Full-width wrapping strip listing which deterministic/LLM evidence verification gates passed.
 */
export function VerificationGateStrip({
  quality,
  lang,
}: {
  quality: EvidenceQualityBreakdown;
  lang: UILanguage;
}) {
  const t = dictionaries[lang];
  const checks = [
    { key: "quoteA", ok: quality.exact_match_a, label: t.trust.checks.quoteA },
    { key: "quoteB", ok: quality.exact_match_b, label: t.trust.checks.quoteB },
    { key: "offsets", ok: quality.offsets_valid, label: t.trust.checks.offsets },
    { key: "provenance", ok: quality.provenance_valid, label: t.trust.checks.provenance },
    { key: "consistent", ok: quality.deterministic_consistent, label: t.trust.checks.consistent },
    { key: "audit", ok: quality.llm_audit_passed, label: t.trust.checks.audit },
  ];

  return (
    <ul
      aria-label={t.trust.passedOf}
      className="flex flex-wrap items-center gap-1"
    >
      {checks.map((item) => (
        <li
          key={item.key}
          className={`inline-flex shrink-0 whitespace-nowrap items-center gap-0.5 rounded-full border px-1.5 py-0.5 text-[10px] font-medium ${
            item.ok
              ? "border-[var(--color-primary)]/25 bg-[var(--color-primary-soft)] text-[var(--color-primary)]"
              : "border-[var(--color-alert)]/30 bg-[var(--color-alert-soft)] text-[var(--color-alert)]"
          }`}
        >
          {item.ok ? (
            <Check className="h-2.5 w-2.5 shrink-0" aria-hidden="true" />
          ) : (
            <X className="h-2.5 w-2.5 shrink-0" aria-hidden="true" />
          )}
          <span>{item.label}</span>
        </li>
      ))}
    </ul>
  );
}
