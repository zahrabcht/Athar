"use client";

import { Languages } from "lucide-react";
import { dictionaries } from "@/i18n";
import { UILanguage } from "@/lib/types";

interface LangSwitchProps {
  lang: UILanguage;
  onChange: (lang: UILanguage) => void;
}

/**
 * One-tap bilingual AR / EN switch preserving application state.
 */
export function LangSwitch({ lang, onChange }: LangSwitchProps) {
  const t = dictionaries[lang];
  return (
    <div
      role="group"
      aria-label={t.toggles.switchLang}
      className="inline-flex items-center rounded-[12px] border border-[var(--border-sand)] bg-[var(--bg-subtle)] p-0.5 text-xs font-semibold"
    >
      <span className="hidden sm:inline-flex px-1.5 text-[var(--text-secondary)]" aria-hidden="true">
        <Languages className="h-3.5 w-3.5" />
      </span>
      <button
        type="button"
        onClick={() => onChange("en")}
        aria-pressed={lang === "en"}
        className={`min-h-[44px] sm:min-h-[38px] min-w-[44px] rounded-[9px] px-3 py-1.5 transition cursor-pointer ${
          lang === "en"
            ? "bg-[var(--color-primary)] text-[var(--color-primary-contrast)]"
            : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
        }`}
      >
        EN
      </button>
      <button
        type="button"
        onClick={() => onChange("ar")}
        aria-pressed={lang === "ar"}
        className={`min-h-[44px] sm:min-h-[38px] min-w-[44px] rounded-[9px] px-3 py-1.5 font-arabic transition cursor-pointer ${
          lang === "ar"
            ? "bg-[var(--color-primary)] text-[var(--color-primary-contrast)]"
            : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
        }`}
      >
        عربي
      </button>
    </div>
  );
}
