"use client";

import { dictionaries } from "@/i18n";
import { ChangeType, UILanguage } from "@/lib/types";

interface ChangeChipProps {
  type: ChangeType;
  lang: UILanguage;
}

const ALERT_TYPES = new Set<ChangeType>([
  "numeric_change",
  "attribution_change",
  "quote_altered",
  "deleted_passage",
  "escalated",
  "stealth_edit",
]);

/**
 * Editorial chip displaying normalized change taxonomy in active language.
 */
export function ChangeChip({ type, lang }: ChangeChipProps) {
  const t = dictionaries[lang];
  const label = t.changeTypes[type] ?? type;
  const isAlert = ALERT_TYPES.has(type);
  const isPositive = type === "added_passage" || type === "correction_with_notice";

  const styleClass = isAlert
    ? "border-[var(--color-alert)]/40 bg-[var(--color-alert-soft)] text-[var(--color-alert)]"
    : isPositive
      ? "border-[var(--color-primary)]/40 bg-[var(--color-primary-soft)] text-[var(--color-primary)]"
      : "border-[var(--color-gold)]/45 bg-[var(--color-gold-soft)] text-[var(--text-primary)]";

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${styleClass}`}
    >
      <span className="h-1.5 w-1.5 rotate-45 bg-current" aria-hidden="true" />
      {label}
    </span>
  );
}
