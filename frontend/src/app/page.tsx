import { cookies } from "next/headers";

import { AtharApp } from "@/components/AtharApp";
import { buildDemoInvestigation } from "@/lib/atharApi";
import {
  AtharPrefs,
  parseAtharCalendar,
  parseAtharLang,
  parseAtharNumerals,
  parseAtharTheme,
} from "@/lib/prefs";
import { InvestigationResult, InvestigationSummary } from "@/lib/types";
import { parseAtharUrlParams } from "@/lib/urlState";

const BACKEND_INTERNAL_URL =
  process.env.BACKEND_INTERNAL_URL || "http://127.0.0.1:8008";

interface HomePageProps {
  searchParams?: Promise<Record<string, string | string[] | undefined>>;
}

function slimInvestigationForSSR(inv: InvestigationResult): InvestigationResult {
  return {
    ...inv,
    snapshots: inv.snapshots.map((snap) => ({
      ...snap,
      body_text: "",
      normalized_body_for_matching: "",
    })),
  };
}

export default async function HomePage({ searchParams }: HomePageProps) {
  const cookieStore = await cookies();

  const initialPrefs: AtharPrefs = {
    lang: parseAtharLang(cookieStore.get("athar_lang")?.value),
    theme: parseAtharTheme(cookieStore.get("athar_theme")?.value),
    calendar: parseAtharCalendar(cookieStore.get("athar_calendar")?.value),
    numerals: parseAtharNumerals(cookieStore.get("athar_numerals")?.value),
  };

  const resolvedParams = (await searchParams) ?? {};
  const initialRoute = parseAtharUrlParams(resolvedParams);
  let initialInvestigation: InvestigationResult | null = null;
  let initialHistory: InvestigationSummary[] | undefined;

  if (initialRoute.id) {
    if (
      initialRoute.id === "demo" ||
      initialRoute.id === "demo_saudi_non_oil_exports"
    ) {
      initialInvestigation = slimInvestigationForSSR(
        buildDemoInvestigation(initialPrefs.lang)
      );
    } else {
      try {
        const res = await fetch(
          `${BACKEND_INTERNAL_URL}/api/investigations/${encodeURIComponent(initialRoute.id)}`,
          {
            cache: "no-store",
            signal: AbortSignal.timeout(3500),
          }
        );
        if (res.ok) {
          initialInvestigation = slimInvestigationForSSR(
            (await res.json()) as InvestigationResult
          );
        }
      } catch {
        // Degrade safely below if backend is temporarily unreachable
      }
    }
  }

  if (
    !initialInvestigation &&
    (initialRoute.screen === "results" || initialRoute.screen === "comparison")
  ) {
    initialRoute.screen = "home";
  }

  if (initialRoute.screen === "home") {
    try {
      const histRes = await fetch(
        `${BACKEND_INTERNAL_URL}/api/investigations?limit=25`,
        {
          cache: "no-store",
          signal: AbortSignal.timeout(2500),
        }
      );
      if (histRes.ok) {
        initialHistory = (await histRes.json()) as InvestigationSummary[];
      }
    } catch {
      // Client falls back gracefully if initial SSR history fetch is unavailable
    }
  }

  return (
    <AtharApp
      initialPrefs={initialPrefs}
      initialRoute={initialRoute}
      initialInvestigation={initialInvestigation}
      initialHistory={initialHistory}
    />
  );
}
