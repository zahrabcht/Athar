import { cookies } from "next/headers";
import { AtharApp } from "@/components/AtharApp";
import {
  parseAtharCalendar,
  parseAtharLang,
  parseAtharNumerals,
  parseAtharTheme,
} from "@/lib/prefs";

export default async function HomePage() {
  const cookieStore = await cookies();
  const initialPrefs = {
    lang: parseAtharLang(cookieStore.get("athar_lang")?.value),
    theme: parseAtharTheme(cookieStore.get("athar_theme")?.value),
    calendar: parseAtharCalendar(cookieStore.get("athar_calendar")?.value),
    numerals: parseAtharNumerals(cookieStore.get("athar_numerals")?.value),
  };

  return <AtharApp initialPrefs={initialPrefs} />;
}
