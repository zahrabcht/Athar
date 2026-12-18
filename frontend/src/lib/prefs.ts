import { CalendarSystem, NumeralMode, ThemeMode } from "@/i18n";
import { UILanguage } from "@/lib/types";

export interface AtharPrefs {
  lang: UILanguage;
  theme: ThemeMode;
  calendar: CalendarSystem;
  numerals: NumeralMode;
}

export const DEFAULT_PREFS: AtharPrefs = {
  lang: "en",
  theme: "light",
  calendar: "gregory",
  numerals: "western",
};

export function parseAtharLang(val?: string | null): UILanguage {
  return val === "ar" ? "ar" : "en";
}

export function parseAtharTheme(val?: string | null): ThemeMode {
  return val === "dark" ? "dark" : "light";
}

export function parseAtharCalendar(val?: string | null): CalendarSystem {
  return val === "islamic-umalqura" ? "islamic-umalqura" : "gregory";
}

export function parseAtharNumerals(val?: string | null): NumeralMode {
  return val === "arabic-indic" ? "arabic-indic" : "western";
}

export function writePrefCookie(key: string, value: string): void {
  if (typeof document === "undefined") return;
  document.cookie = `${key}=${encodeURIComponent(value)}; path=/; max-age=31536000; SameSite=Lax`;
}
