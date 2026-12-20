import { CalendarSystem, NumeralMode, ThemeMode } from "@/i18n";
import { UILanguage } from "@/lib/types";

export interface AtharPrefs {
  lang: UILanguage;
  theme: ThemeMode;
  calendar: CalendarSystem;
  numerals: NumeralMode;
}

export const DEFAULT_PREFS: AtharPrefs = {
  lang: "ar",
  theme: "light",
  calendar: "gregory",
  numerals: "western",
};

export function parseAtharLang(val?: string | null): UILanguage {
  return val === "en" ? "en" : "ar";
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

export function parseAtharUserId(val?: string | null): string {
  const cleaned = (val ?? "").replace(/[^A-Za-z0-9_\-.@]/g, "").slice(0, 64);
  return cleaned || "default_user";
}

export function getOrCreateAtharUserId(): string {
  if (typeof window === "undefined") return "default_user";
  try {
    const cookieMatch = document.cookie.match(/(?:^|;\s*)athar_user_id=([^;]+)/);
    if (cookieMatch?.[1]) {
      const parsed = parseAtharUserId(decodeURIComponent(cookieMatch[1]));
      if (parsed !== "default_user") return parsed;
    }
    const existing = window.localStorage.getItem("athar_user_id");
    if (existing) {
      const parsed = parseAtharUserId(existing);
      if (parsed !== "default_user") {
        writePrefCookie("athar_user_id", parsed);
        return parsed;
      }
    }
    const rand =
      typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
        ? crypto.randomUUID().replace(/-/g, "").slice(0, 12)
        : `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 8)}`;
    const userId = `u_${rand}`;
    window.localStorage.setItem("athar_user_id", userId);
    writePrefCookie("athar_user_id", userId);
    return userId;
  } catch {
    return "default_user";
  }
}
