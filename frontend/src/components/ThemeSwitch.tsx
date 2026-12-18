"use client";

import { Moon, Sun } from "lucide-react";
import { dictionaries, ThemeMode } from "@/i18n";
import { UILanguage } from "@/lib/types";

interface ThemeSwitchProps {
  theme: ThemeMode;
  lang: UILanguage;
  onToggle: () => void;
}

/**
 * Desert Sand (light) / Night Indigo (dark) theme switcher.
 */
export function ThemeSwitch({ theme, lang, onToggle }: ThemeSwitchProps) {
  const t = dictionaries[lang];
  const isDark = theme === "dark";

  return (
    <button
      type="button"
      onClick={onToggle}
      aria-label={isDark ? t.toggles.themeLight : t.toggles.themeDark}
      title={isDark ? t.toggles.themeLight : t.toggles.themeDark}
      className="inline-flex min-h-[44px] sm:min-h-[40px] min-w-[44px] items-center justify-center gap-1.5 rounded-[12px] border border-[var(--border-sand)] bg-[var(--bg-surface)] px-2.5 sm:px-3 py-1.5 text-xs font-medium text-[var(--text-primary)] hover:border-[var(--color-gold)] transition cursor-pointer"
    >
      {isDark ? (
        <Sun className="h-3.5 w-3.5 text-[var(--color-gold)]" />
      ) : (
        <Moon className="h-3.5 w-3.5 text-[var(--text-primary)]" />
      )}
      <span className="hidden sm:inline">
        {isDark ? t.toggles.themeLight : t.toggles.themeDark}
      </span>
    </button>
  );
}
