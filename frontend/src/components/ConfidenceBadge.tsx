"use client";

import { AlertCircle, CheckCircle2 } from "lucide-react";
import { dictionaries, formatDigits, NumeralMode } from "@/i18n";
import { UILanguage, VerificationStatus } from "@/lib/types";

interface ConfidenceBadgeProps {
  score: number;
  status: VerificationStatus;
  lang: UILanguage;
  numerals: NumeralMode;
}

/**
 * Displays deterministic evidence quality score and clearly marks unverified / possible items
 * as needing human verification ("needs human check").
 */
export function ConfidenceBadge({
  score,
  status,
  lang,
  numerals,
}: ConfidenceBadgeProps) {
  const t = dictionaries[lang];
  const isVerified = status === "VERIFIED CHANGE";
  const pct = formatDigits(`${Math.round(score * 100)}%`, numerals);

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${
        isVerified
          ? "border-[var(--color-primary)]/35 bg-[var(--color-primary-soft)] text-[var(--color-primary)]"
          : "border-[var(--color-alert)]/40 bg-[var(--color-alert-soft)] text-[var(--color-alert)]"
      }`}
      title={`${t.trust.confidence}: ${pct}`}
    >
      {isVerified ? (
        <CheckCircle2 className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
      ) : (
        <AlertCircle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
      )}
      <span>{isVerified ? t.trust.verified : t.trust.needsHumanCheck}</span>
      <span className="font-mono-code opacity-85">{pct}</span>
    </span>
  );
}
