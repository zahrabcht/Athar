import ar from "./ar.json";
import en from "./en.json";
import { UILanguage } from "@/lib/types";

export const dictionaries = { en, ar } as const;
export type TranslationDict = typeof en;

export type CalendarSystem = "gregory" | "islamic-umalqura";
export type NumeralMode = "western" | "arabic-indic";
export type ThemeMode = "light" | "dark";

const ARABIC_INDIC_DIGITS = ["٠", "١", "٢", "٣", "٤", "٥", "٦", "٧", "٨", "٩"];

const DATE_FORMATTER_CACHE = new Map<string, Intl.DateTimeFormat>();

function getCachedFormatter(lang: UILanguage, calendar: CalendarSystem): Intl.DateTimeFormat {
  const key = `${lang}_${calendar}`;
  let fmt = DATE_FORMATTER_CACHE.get(key);
  if (!fmt) {
    const locale =
      lang === "ar"
        ? `ar-SA-u-ca-${calendar}-nu-latn`
        : `en-GB-u-ca-${calendar}-nu-latn`;
    fmt = new Intl.DateTimeFormat(locale, {
      day: "numeric",
      month: "short",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
      timeZone: "UTC",
    });
    DATE_FORMATTER_CACHE.set(key, fmt);
  }
  return fmt;
}

/** Convert Western digits 0-9 into Arabic-Indic ٠-٩ when enabled by the user. */
export function formatDigits(value: string | number, mode: NumeralMode): string {
  const str = String(value);
  if (mode === "western") return str;
  return str.replace(/\d/g, (d) => ARABIC_INDIC_DIGITS[Number(d)] ?? d);
}

/** Format an ISO timestamp in Gregorian or Umm al-Qura Hijri with active digit preference. */
export function formatAtharDate(
  iso: string | null | undefined,
  lang: UILanguage,
  calendar: CalendarSystem,
  numerals: NumeralMode
): string {
  if (!iso) {
    return lang === "ar" ? "غير محدد" : "Unspecified";
  }
  try {
    let normalized = iso.trim();
    const compactMatch = /^(\d{4})(\d{2})(\d{2})(\d{2})(\d{2})(\d{2})$/.exec(normalized);
    if (compactMatch) {
      const [, y, m, d, hh, mm, ss] = compactMatch;
      normalized = `${y}-${m}-${d}T${hh}:${mm}:${ss}Z`;
    }
    const dt = new Date(normalized);
    if (Number.isNaN(dt.getTime())) return formatDigits(iso, numerals);
    const formatted = getCachedFormatter(lang, calendar).format(dt);
    const tzLabel = lang === "ar" ? "ت.ع" : "UTC";
    return formatDigits(`${formatted} ${tzLabel}`, numerals);
  } catch {
    return formatDigits(iso, numerals);
  }
}
