import type { Metadata } from "next";
import { cookies } from "next/headers";

import { AtharApp } from "@/components/AtharApp";
import { buildDemoInvestigation } from "@/lib/atharApi";
import {
  AtharPrefs,
  parseAtharCalendar,
  parseAtharLang,
  parseAtharNumerals,
  parseAtharTheme,
  parseAtharUserId,
} from "@/lib/prefs";
import { InvestigationResult, InvestigationSummary, ShareCardMeta, WatchListResponse } from "@/lib/types";
import { parseAtharUrlParams } from "@/lib/urlState";

const BACKEND_INTERNAL_URL =
  process.env.BACKEND_INTERNAL_URL || "http://127.0.0.1:8008";

interface HomePageProps {
  searchParams?: Promise<Record<string, string | string[] | undefined>>;
}

export async function generateMetadata({ searchParams }: HomePageProps): Promise<Metadata> {
  const cookieStore = await cookies();
  const lang = parseAtharLang(cookieStore.get("athar_lang")?.value);
  const resolvedParams = (await searchParams) ?? {};
  const route = parseAtharUrlParams(resolvedParams);

  if (!route.id) {
    return {};
  }

  let ogTitle = lang === "ar" ? "سجل النسخ · أثر" : "Version history · ATHAR AI";
  let ogAlt =
    lang === "ar"
      ? "معاينة سجل النسخ الموثّقة على منصة أثر"
      : "ATHAR AI Version history preview card showing archived wording edits without verdicts.";
  let ogDesc =
    lang === "ar"
      ? "سجل النسخ المؤرشفة والتحولات النصية — الأداة تعرض ما تغيّر."
      : "Archived story version history & exact wording comparison — ATHAR AI reveals what changed.";
  let ogImgUrl = `/api/investigations/${encodeURIComponent(route.id)}/share-card.png?format=og&lang=${lang}`;

  try {
    const res = await fetch(
      `${BACKEND_INTERNAL_URL}/api/investigations/${encodeURIComponent(route.id)}/share-meta?lang=${lang}`,
      { cache: "no-store", signal: AbortSignal.timeout(1500) }
    );
    if (res.ok) {
      const meta = (await res.json()) as ShareCardMeta;
      ogTitle = `${meta.version_history_label} · ${meta.title}`;
      ogDesc = `${meta.changed_label} · ${meta.date_range} (${meta.source})`;
      ogAlt = meta.alt_text;
      ogImgUrl = meta.og_url;
    }
  } catch {
    // Fallback cleanly to neutral route OG metadata
  }

  return {
    title: ogTitle,
    description: ogDesc,
    openGraph: {
      title: ogTitle,
      description: ogDesc,
      type: "article",
      images: [
        {
          url: ogImgUrl,
          width: 1200,
          height: 630,
          alt: ogAlt,
        },
      ],
    },
    twitter: {
      card: "summary_large_image",
      title: ogTitle,
      description: ogDesc,
      images: [{ url: ogImgUrl, alt: ogAlt }],
    },
  };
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
  const initialUserId = parseAtharUserId(cookieStore.get("athar_user_id")?.value);

  const resolvedParams = (await searchParams) ?? {};
  const initialRoute = parseAtharUrlParams(resolvedParams);
  let initialInvestigation: InvestigationResult | null = null;
  let initialHistory: InvestigationSummary[] | undefined;
  let initialWatches: WatchListResponse | undefined;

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

  if (initialRoute.screen === "home" || initialRoute.screen === "watching") {
    try {
      if (initialRoute.screen === "home") {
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
      }
      const watchRes = await fetch(`${BACKEND_INTERNAL_URL}/api/watches?limit=50`, {
        cache: "no-store",
        headers: { "X-Athar-User-Id": initialUserId },
        signal: AbortSignal.timeout(2500),
      });
      if (watchRes.ok) {
        initialWatches = (await watchRes.json()) as WatchListResponse;
      }
    } catch {
      // Client falls back gracefully if initial SSR fetch is unavailable
    }
  }

  return (
    <AtharApp
      initialPrefs={initialPrefs}
      initialRoute={initialRoute}
      initialInvestigation={initialInvestigation}
      initialHistory={initialHistory}
      initialWatches={initialWatches}
    />
  );
}
