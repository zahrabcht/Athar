"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { MotionConfig } from "framer-motion";
import { AlertTriangle, ArrowLeft, Calendar, Hash, ShieldAlert, WifiOff } from "lucide-react";
import { ClaimInput } from "@/components/ClaimInput";
import { DiffSlider } from "@/components/DiffSlider";
import { DiagnosticsPanel, EvalPanel } from "@/components/EvalAndDiagnostics";
import { LangSwitch } from "@/components/LangSwitch";
import { MemoCard } from "@/components/MemoCard";
import { NumericRevisionHighlights } from "@/components/NumericRevisionHighlights";
import { SaduBackdrop, SaduDivider, SaduEdgeTrim } from "@/components/SaduPatterns";
import { ThemeSwitch } from "@/components/ThemeSwitch";
import { WeaveLoading } from "@/components/WeaveLoading";
import { WeaveTimeline } from "@/components/WeaveTimeline";
import { WatchListPanel } from "@/components/WatchListPanel";
import { WatchStoryControl } from "@/components/WatchModal";
import {
  CalendarSystem,
  dictionaries,
  NumeralMode,
  ThemeMode,
} from "@/i18n";
import { atharApi, buildDemoInvestigation } from "@/lib/atharApi";
import { AtharPrefs, getOrCreateAtharUserId, writePrefCookie } from "@/lib/prefs";
import {
  AtharRouteState,
  buildAtharHref,
  parseAtharUrlParams,
} from "@/lib/urlState";
import {
  InvestigationResult,
  InvestigationSummary,
  OfficialSourcesResponse,
  ScreenId,
  SourceType,
  UILanguage,
  WatchCheckReport,
  WatchCreateParams,
  WatchListResponse,
  WatchRecord,
} from "@/lib/types";

interface AtharAppProps {
  initialPrefs: AtharPrefs;
  initialRoute?: AtharRouteState;
  initialInvestigation?: InvestigationResult | null;
  initialHistory?: InvestigationSummary[];
  initialWatches?: WatchListResponse;
}

function resolveWatchTargetUrl(inv: InvestigationResult | null): string | null {
  if (!inv) return null;
  if (inv.input_type === "url" && /^https?:\/\//i.test(inv.input_text)) {
    return inv.input_text;
  }
  const snapUrl = inv.snapshots.find((s) => /^https?:\/\//i.test(s.original_url))?.original_url;
  return snapUrl ?? null;
}

function findMatchingWatch(watches: WatchRecord[], targetUrl: string | null): WatchRecord | null {
  if (!targetUrl) return null;
  const norm = targetUrl.trim().replace(/\/+$/, "").toLowerCase();
  return (
    watches.find(
      (w) =>
        w.status !== "unwatched" &&
        (w.url.trim().replace(/\/+$/, "").toLowerCase() === norm ||
          w.canonical_url.trim().replace(/\/+$/, "").toLowerCase() === norm)
    ) ?? null
  );
}

function toInvestigationSummary(res: InvestigationResult): InvestigationSummary {
  return {
    investigation_id: res.investigation_id,
    created_at: res.created_at,
    status: res.status,
    input_text: res.input_text,
    input_type: res.input_type,
    input_language: res.normalized_input?.input_language ?? res.ui_language,
    snapshot_count: res.snapshots.length,
    verified_change_count: res.verified_changes.length,
    title_preview: res.snapshots[0]?.title || res.normalized_input?.atomic_claim || res.input_text,
  };
}

function resolveSelection(
  res: InvestigationResult | null | undefined,
  route?: { a?: string; b?: string; chg?: string }
): { snapA: string; snapB: string; changeId: string } {
  if (!res || res.snapshots.length === 0) {
    return { snapA: "", snapB: "", changeId: "" };
  }
  const validSnapIds = new Set(res.snapshots.map((s) => s.snapshot_id));
  const fallbackA = res.snapshots[0].snapshot_id;
  const fallbackB = res.snapshots.length >= 2 ? res.snapshots[1].snapshot_id : fallbackA;
  const snapA = route?.a && validSnapIds.has(route.a) ? route.a : fallbackA;
  const snapB = route?.b && validSnapIds.has(route.b) ? route.b : fallbackB;
  const allChanges = [...res.verified_changes, ...res.possible_changes];
  const exactChg =
    route?.chg && allChanges.some((c) => c.change_id === route.chg)
      ? route.chg
      : allChanges.find((c) => c.source_snapshot_a === snapA && c.source_snapshot_b === snapB)
          ?.change_id ?? allChanges[0]?.change_id ?? "";
  return { snapA, snapB, changeId: exactChg };
}

function readConfirmedMap(invId?: string): Record<string, boolean> {
  if (typeof window === "undefined" || !invId) return {};
  try {
    const raw = window.localStorage.getItem(`athar_confirmed_${invId}`);
    if (!raw) return {};
    const parsed = JSON.parse(raw);
    if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
      const out: Record<string, boolean> = {};
      for (const [k, v] of Object.entries(parsed)) {
        if (v === true) out[k] = true;
      }
      return out;
    }
  } catch {
    // Ignore storage read restrictions
  }
  return {};
}

function writeConfirmedMap(invId: string | undefined, map: Record<string, boolean>) {
  if (typeof window === "undefined" || !invId) return;
  try {
    const clean: Record<string, boolean> = {};
    for (const [k, v] of Object.entries(map)) {
      if (v === true) clean[k] = true;
    }
    if (Object.keys(clean).length === 0) {
      window.localStorage.removeItem(`athar_confirmed_${invId}`);
    } else {
      window.localStorage.setItem(`athar_confirmed_${invId}`, JSON.stringify(clean));
    }
  } catch {
    // Ignore storage write restrictions
  }
}

export function AtharApp({
  initialPrefs,
  initialRoute,
  initialInvestigation = null,
  initialHistory,
  initialWatches,
}: AtharAppProps) {
  const initialScreen: ScreenId =
    initialRoute?.screen &&
    (initialRoute.screen === "home" ||
      initialRoute.screen === "watching" ||
      initialRoute.screen === "diagnostics" ||
      initialRoute.screen === "eval" ||
      Boolean(initialInvestigation))
      ? initialRoute.screen
      : "home";
  const initialSel = resolveSelection(initialInvestigation, initialRoute);

  const [lang, setLang] = useState<UILanguage>(initialPrefs.lang);
  const [theme, setTheme] = useState<ThemeMode>(initialPrefs.theme);
  const [calendar, setCalendar] = useState<CalendarSystem>(initialPrefs.calendar);
  const [numerals, setNumerals] = useState<NumeralMode>(initialPrefs.numerals);
  const [screen, setScreen] = useState<ScreenId>(initialScreen);

  const [inputText, setInputText] = useState(initialInvestigation?.input_text ?? "");
  const [sourceType, setSourceType] = useState<SourceType>(
    initialInvestigation?.source_type ?? "news_article"
  );
  const [officialSources, setOfficialSources] = useState<OfficialSourcesResponse | null>(null);
  const [officialSourcesLoading, setOfficialSourcesLoading] = useState(false);
  const [candidateUrlsText, setCandidateUrlsText] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [accelerating, setAccelerating] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");

  const [history, setHistory] = useState<InvestigationSummary[]>(initialHistory ?? []);
  const [historyLoaded, setHistoryLoaded] = useState(initialHistory !== undefined);
  const [activeInvestigation, setActiveInvestigation] = useState<InvestigationResult | null>(
    initialInvestigation
  );
  const [selectedSnapAId, setSelectedSnapAId] = useState(initialSel.snapA);
  const [selectedSnapBId, setSelectedSnapBId] = useState(initialSel.snapB);
  const [selectedChangeId, setSelectedChangeId] = useState(initialSel.changeId);
  const [confirmedChangeIds, setConfirmedChangeIds] = useState<Record<string, boolean>>({});
  const [watchList, setWatchList] = useState<WatchListResponse | null>(initialWatches ?? null);
  const [watchLoading, setWatchLoading] = useState(false);
  const [watchError, setWatchError] = useState("");
  const [isOffline, setIsOffline] = useState(false);

  const mainRef = useRef<HTMLElement>(null);
  const prevScreenRef = useRef<ScreenId>(initialScreen);
  const activeAbortRef = useRef<AbortController | null>(null);
  const requestSeqRef = useRef<number>(0);
  const lastFailedActionRef = useRef<(() => void) | null>(null);
  const isOfflineRef = useRef<boolean>(false);

  const t = dictionaries[lang];

  // Fallback sync ONLY when localStorage holds preferences and server cookie was absent
  useEffect(() => {
    try {
      const hasCookieLang = document.cookie.includes("athar_lang=");
      const hasCookieTheme = document.cookie.includes("athar_theme=");
      const hasCookieCal = document.cookie.includes("athar_calendar=");
      const hasCookieNum = document.cookie.includes("athar_numerals=");
      if (!hasCookieLang) {
        const lsL = window.localStorage.getItem("athar_lang");
        if (lsL === "ar" || lsL === "en") setLang(lsL);
      }
      if (!hasCookieTheme) {
        const lsT = window.localStorage.getItem("athar_theme");
        if (lsT === "dark" || lsT === "light") setTheme(lsT);
      }
      if (!hasCookieCal) {
        const lsC = window.localStorage.getItem("athar_calendar");
        if (lsC === "gregory" || lsC === "islamic-umalqura") setCalendar(lsC);
      }
      if (!hasCookieNum) {
        const lsN = window.localStorage.getItem("athar_numerals");
        if (lsN === "western" || lsN === "arabic-indic") setNumerals(lsN);
      }
    } catch {
      // ignore storage errors
    }
  }, []);

  // Persist user preferences in both cookies (zero-CLS SSR on reload) and localStorage
  useEffect(() => {
    document.documentElement.dir = lang === "ar" ? "rtl" : "ltr";
    document.documentElement.lang = lang;
    writePrefCookie("athar_lang", lang);
    try {
      window.localStorage.setItem("athar_lang", lang);
    } catch {
      // ignore
    }
  }, [lang]);

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    writePrefCookie("athar_theme", theme);
    try {
      window.localStorage.setItem("athar_theme", theme);
    } catch {
      // ignore
    }
  }, [theme]);

  useEffect(() => {
    writePrefCookie("athar_calendar", calendar);
    writePrefCookie("athar_numerals", numerals);
    try {
      window.localStorage.setItem("athar_calendar", calendar);
      window.localStorage.setItem("athar_numerals", numerals);
    } catch {
      // ignore
    }
  }, [calendar, numerals]);

  // Track live browser online/offline state for proactive UX banner & deterministic offline errors
  useEffect(() => {
    const syncOnline = () => {
      const next = typeof navigator !== "undefined" ? !navigator.onLine : false;
      isOfflineRef.current = next;
      setIsOffline(next);
    };
    const handleOfflineEvent = () => {
      isOfflineRef.current = true;
      setIsOffline(true);
    };
    const handleOnlineEvent = () => {
      isOfflineRef.current = false;
      setIsOffline(false);
    };
    syncOnline();
    window.addEventListener("online", handleOnlineEvent);
    window.addEventListener("offline", handleOfflineEvent);
    return () => {
      window.removeEventListener("online", handleOnlineEvent);
      window.removeEventListener("offline", handleOfflineEvent);
    };
  }, []);

  // Preserve keyboard focus inside main content when switching views
  useEffect(() => {
    if (prevScreenRef.current !== screen) {
      prevScreenRef.current = screen;
      requestAnimationFrame(() => {
        mainRef.current?.focus({ preventScroll: true });
      });
    }
  }, [screen]);

  const loadHistory = useCallback(async () => {
    if (isOfflineRef.current) return;
    try {
      const items = await atharApi.listInvestigations();
      setHistory(items);
      setHistoryLoaded(true);
    } catch {
      // Backend might not be reachable in static-only preview
    }
  }, []);

  // Fetch saved traces only when arriving on Home without SSR history (prevents redundant /api hits)
  useEffect(() => {
    if (screen === "home" && !historyLoaded) {
      void loadHistory();
    }
  }, [screen, historyLoaded, loadHistory]);

  const loadWatches = useCallback(async () => {
    if (isOfflineRef.current) return;
    setWatchLoading(true);
    setWatchError("");
    try {
      const data = await atharApi.listWatches();
      setWatchList(data);
    } catch (err) {
      setWatchError(err instanceof Error ? err.message : t.states.networkErrorLocalized);
    } finally {
      setWatchLoading(false);
    }
  }, [t.states.networkErrorLocalized]);

  useEffect(() => {
    // Ensure consistent per-browser watch user cookie on mount
    getOrCreateAtharUserId();
  }, []);

  useEffect(() => {
    if ((screen === "watching" || screen === "results" || screen === "comparison") && watchList === null) {
      void loadWatches();
    }
  }, [screen, watchList, loadWatches]);

  const handleSaveWatch = useCallback(
    async (params: WatchCreateParams): Promise<WatchRecord> => {
      const created = await atharApi.createWatch(params);
      await loadWatches();
      return created;
    },
    [loadWatches]
  );

  const handleCheckWatchNow = useCallback(
    async (watchId: string): Promise<WatchCheckReport> => {
      setWatchError("");
      try {
        const report = await atharApi.checkWatchNow(watchId);
        await loadWatches();
        if (
          report.new_version_stored &&
          activeInvestigation?.investigation_id &&
          report.watch.investigation_id === activeInvestigation.investigation_id
        ) {
          const refreshed = await atharApi.getInvestigation(activeInvestigation.investigation_id);
          setActiveInvestigation(refreshed);
        }
        return report;
      } catch (err) {
        const msg = err instanceof Error ? err.message : t.states.networkErrorLocalized;
        setWatchError(msg);
        throw err;
      }
    },
    [activeInvestigation, loadWatches, t.states.networkErrorLocalized]
  );

  const handleToggleWatchPause = useCallback(
    async (w: WatchRecord): Promise<void> => {
      setWatchError("");
      try {
        await atharApi.updateWatch(w.watch_id, { paused: w.status !== "paused" });
        await loadWatches();
      } catch (err) {
        setWatchError(err instanceof Error ? err.message : t.states.networkErrorLocalized);
      }
    },
    [loadWatches, t.states.networkErrorLocalized]
  );

  const handleUnwatch = useCallback(
    async (watchId: string): Promise<void> => {
      setWatchError("");
      try {
        await atharApi.unwatchStory(watchId);
        await loadWatches();
      } catch (err) {
        setWatchError(err instanceof Error ? err.message : t.states.networkErrorLocalized);
      }
    },
    [loadWatches, t.states.networkErrorLocalized]
  );

  const pushOrReplaceUrl = useCallback((mode: "push" | "replace", route: AtharRouteState) => {
    if (typeof window === "undefined") return;
    const nextHref = buildAtharHref(route);
    const currentHref = `${window.location.pathname}${window.location.search}`;
    if (nextHref === currentHref) return;
    if (mode === "push") {
      window.history.pushState(route, "", nextHref);
    } else {
      window.history.replaceState(route, "", nextHref);
    }
  }, []);

  const navigateScreen = useCallback(
    (
      targetScreen: ScreenId,
      overrides?: {
        investigation?: InvestigationResult | null;
        a?: string;
        b?: string;
        chg?: string;
        historyMode?: "push" | "replace";
      }
    ) => {
      const inv =
        overrides && "investigation" in overrides
          ? overrides.investigation
          : activeInvestigation;
      const aId = overrides?.a ?? selectedSnapAId;
      const bId = overrides?.b ?? selectedSnapBId;
      const chgId = overrides?.chg ?? selectedChangeId;
      setScreen(targetScreen);
      pushOrReplaceUrl(overrides?.historyMode ?? "push", {
        screen: targetScreen,
        id: inv?.investigation_id,
        a: aId || undefined,
        b: bId || undefined,
        chg: chgId || undefined,
      });
    },
    [activeInvestigation, selectedSnapAId, selectedSnapBId, selectedChangeId, pushOrReplaceUrl]
  );

  // Restore persisted reviewer match confirmations whenever investigation changes
  useEffect(() => {
    setConfirmedChangeIds(readConfirmedMap(activeInvestigation?.investigation_id));
  }, [activeInvestigation?.investigation_id]);

  // Keep Browser Back / Forward synchronized with URL route state
  useEffect(() => {
    const onPopState = async () => {
      const parsed = parseAtharUrlParams(new URLSearchParams(window.location.search));
      if (parsed.id && parsed.id !== activeInvestigation?.investigation_id) {
        if (parsed.id === "demo" || parsed.id === "demo_saudi_non_oil_exports") {
          const demo = buildDemoInvestigation(lang);
          const sel = resolveSelection(demo, parsed);
          setActiveInvestigation(demo);
          setInputText(demo.input_text);
          setSelectedSnapAId(sel.snapA);
          setSelectedSnapBId(sel.snapB);
          setSelectedChangeId(sel.changeId);
          setScreen(parsed.screen);
          return;
        }
        try {
          const seq = ++requestSeqRef.current;
          const loaded = await atharApi.getInvestigation(parsed.id);
          if (seq !== requestSeqRef.current) return;
          const sel = resolveSelection(loaded, parsed);
          setActiveInvestigation(loaded);
          setInputText(loaded.input_text);
          setSelectedSnapAId(sel.snapA);
          setSelectedSnapBId(sel.snapB);
          setSelectedChangeId(sel.changeId);
          setScreen(parsed.screen);
        } catch {
          setScreen("home");
        }
        return;
      }

      if (activeInvestigation && (parsed.a || parsed.b || parsed.chg)) {
        const sel = resolveSelection(activeInvestigation, parsed);
        setSelectedSnapAId(sel.snapA);
        setSelectedSnapBId(sel.snapB);
        setSelectedChangeId(sel.changeId);
      }

      if (!activeInvestigation && (parsed.screen === "results" || parsed.screen === "comparison")) {
        setScreen("home");
      } else {
        setScreen(parsed.screen);
      }
    };

    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, [activeInvestigation, lang]);

  const bindInvestigation = (res: InvestigationResult, targetScreen: ScreenId = "results") => {
    const sel = resolveSelection(res);
    setActiveInvestigation(res);
    setSelectedSnapAId(sel.snapA);
    setSelectedSnapBId(sel.snapB);
    setSelectedChangeId(sel.changeId);
    setScreen(targetScreen);
    pushOrReplaceUrl("push", {
      screen: targetScreen,
      id: res.investigation_id,
      a: sel.snapA || undefined,
      b: sel.snapB || undefined,
      chg: sel.changeId || undefined,
    });
  };

  const isBrowserOffline = () =>
    isOfflineRef.current || (typeof navigator !== "undefined" && !navigator.onLine);

  const formatActionError = (err: unknown): string => {
    const raw = err instanceof Error ? err.message : "";
    if (isBrowserOffline()) {
      return t.states.offlineError;
    }
    if (/failed to fetch|networkerror|load failed|err_internet_disconnected|network request failed/i.test(raw)) {
      return t.states.networkErrorLocalized;
    }
    return raw || t.states.networkErrorLocalized;
  };

  const loadOfficialSources = useCallback(async () => {
    setOfficialSourcesLoading(true);
    try {
      const res = await atharApi.getOfficialSources();
      setOfficialSources(res);
    } catch {
      // keep previous state silently on offline fallback
    } finally {
      setOfficialSourcesLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadOfficialSources();
  }, [loadOfficialSources]);

  const handleCancelInFlight = () => {
    requestSeqRef.current += 1;
    activeAbortRef.current?.abort();
    activeAbortRef.current = null;
    lastFailedActionRef.current = null;
    setErrorMsg("");
    setIsSubmitting(false);
    setAccelerating(false);
    setScreen("home");
  };

  const handleSubmit = async () => {
    setErrorMsg("");
    lastFailedActionRef.current = () => {
      void handleSubmit();
    };
    const cleaned = inputText.replace(/[\u200B-\u200F\u202A-\u202E\u2066-\u2069\uFEFF]/g, "").trim();
    if (cleaned.length < 3 || cleaned.length > 12000) {
      return;
    }
    if (isBrowserOffline()) {
      setErrorMsg(t.states.offlineError);
      return;
    }

    activeAbortRef.current?.abort();
    const controller = new AbortController();
    activeAbortRef.current = controller;
    const seq = ++requestSeqRef.current;

    setAccelerating(true);
    const weaveTimer = setTimeout(() => {
      if (seq === requestSeqRef.current) setIsSubmitting(true);
    }, 260);
    try {
      const candidateUrls = candidateUrlsText
        .split(/\r?\n/)
        .map((s) => s.trim())
        .filter(Boolean);
      const res = await atharApi.investigate(
        {
          input_text: cleaned,
          ui_language: lang,
          source_type: sourceType,
          max_snapshots: 6,
          candidate_urls: candidateUrls,
        },
        controller.signal
      );
      if (seq !== requestSeqRef.current) return;
      lastFailedActionRef.current = null;
      const summary = toInvestigationSummary(res);
      setHistory((prev) => [
        summary,
        ...prev.filter((item) => item.investigation_id !== summary.investigation_id),
      ]);
      setHistoryLoaded(true);
      bindInvestigation(res, "results");
    } catch (err) {
      if (seq !== requestSeqRef.current) return;
      if (err instanceof DOMException && err.name === "AbortError") return;
      setErrorMsg(formatActionError(err));
      setScreen("home");
    } finally {
      clearTimeout(weaveTimer);
      if (seq === requestSeqRef.current) {
        setIsSubmitting(false);
        setAccelerating(false);
        activeAbortRef.current = null;
      }
    }
  };

  const handleSelectSaved = async (id: string) => {
    setErrorMsg("");
    lastFailedActionRef.current = () => {
      void handleSelectSaved(id);
    };
    if (isBrowserOffline()) {
      setErrorMsg(t.states.offlineError);
      return;
    }

    activeAbortRef.current?.abort();
    const controller = new AbortController();
    activeAbortRef.current = controller;
    const seq = ++requestSeqRef.current;

    setIsSubmitting(true);
    try {
      const full = await atharApi.getInvestigation(id, controller.signal);
      if (seq !== requestSeqRef.current) return;
      lastFailedActionRef.current = null;
      setInputText(full.input_text);
      bindInvestigation(full, "results");
    } catch (err) {
      if (seq !== requestSeqRef.current) return;
      if (err instanceof DOMException && err.name === "AbortError") return;
      setErrorMsg(formatActionError(err));
      setScreen("home");
    } finally {
      if (seq === requestSeqRef.current) {
        setIsSubmitting(false);
        activeAbortRef.current = null;
      }
    }
  };

  const handleDeleteSaved = async (id: string) => {
    try {
      await atharApi.deleteInvestigation(id);
      if (activeInvestigation?.investigation_id === id) {
        setActiveInvestigation(null);
      }
      await loadHistory();
    } catch {
      // ignore
    }
  };

  const handleLaunchDemo = () => {
    setErrorMsg("");
    const demo = buildDemoInvestigation(lang);
    setInputText(demo.input_text);
    bindInvestigation(demo, "results");
  };

  const handleToggleConfirm = (changeId: string) => {
    setConfirmedChangeIds((prev) => {
      const next = {
        ...prev,
        [changeId]: !prev[changeId],
      };
      writeConfirmedMap(activeInvestigation?.investigation_id, next);
      return next;
    });
  };

  return (
    <MotionConfig reducedMotion="user">
      <div
        className={`min-h-screen flex flex-col ${lang === "ar" ? "font-arabic" : "font-latin"}`}
      >
        {/* Editorial Top Header */}
        <header className="sticky top-0 z-40 border-b border-[var(--border-sand)] bg-[var(--bg-canvas)]/92 backdrop-blur-md">
          <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-2 px-3 py-2 sm:gap-3 sm:px-6 sm:py-3">
            {/* Brand */}
            <div className="flex items-center">
              <button
                type="button"
                onClick={() => navigateScreen("home")}
                className="flex min-h-[44px] sm:min-h-[40px] items-center gap-2 text-start cursor-pointer"
              >
                <span className="flex h-8 w-8 sm:h-9 sm:w-9 items-center justify-center rounded-full border border-[var(--color-gold)]/55 bg-[var(--color-primary)] text-[var(--color-primary-contrast)]">
                  <svg viewBox="0 0 24 24" className="h-4.5 w-4.5 sm:h-5 sm:w-5" fill="none" stroke="currentColor" strokeWidth="1.7">
                    <polygon points="12,3 21,12 12,21 3,12" stroke="var(--color-gold)" />
                    <polygon points="12,7 17,12 12,17 7,12" stroke="currentColor" strokeWidth="1.2" opacity="0.7" />
                    <circle cx="12" cy="12" r="1.8" fill="var(--color-gold)" stroke="none" />
                  </svg>
                </span>
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-display text-sm sm:text-base font-bold tracking-[0.06em] text-[var(--text-primary)]">
                      {t.brand.name}
                    </span>
                    <span className="h-3.5 w-px bg-[var(--border-strong)]" aria-hidden="true" />
                    <span className="font-display text-sm sm:text-base font-bold text-[var(--color-primary)]">
                      {t.brand.arabicName}
                    </span>
                  </div>
                  <p className="hidden sm:block text-[11px] text-[var(--text-secondary)]">{t.brand.concept}</p>
                </div>
              </button>
            </div>

            {/* Theme + Lang + Desktop Calendar/Numerals */}
            <div className="flex items-center gap-1.5 lg:order-3">
              <button
                type="button"
                onClick={() =>
                  setCalendar((c) => (c === "gregory" ? "islamic-umalqura" : "gregory"))
                }
                aria-label={calendar === "gregory" ? t.toggles.gregorian : t.toggles.hijri}
                title={calendar === "gregory" ? t.toggles.gregorian : t.toggles.hijri}
                className="hidden sm:inline-flex min-h-[38px] items-center gap-1.5 rounded-[10px] px-2.5 py-1.5 text-xs font-medium text-[var(--text-secondary)] hover:bg-[var(--bg-subtle)] hover:text-[var(--text-primary)] transition cursor-pointer"
              >
                <Calendar className="h-3.5 w-3.5 text-[var(--color-gold-text)]" aria-hidden="true" />
                <span>{calendar === "gregory" ? t.toggles.gregorian : t.toggles.hijri}</span>
              </button>

              <button
                type="button"
                onClick={() => setNumerals((n) => (n === "western" ? "arabic-indic" : "western"))}
                aria-label={numerals === "western" ? t.toggles.digitsWestern : t.toggles.digitsArabic}
                title="Toggle numeral system"
                className="hidden sm:inline-flex min-h-[38px] items-center gap-1 rounded-[10px] px-2.5 py-1.5 font-mono-code text-xs font-medium text-[var(--text-secondary)] hover:bg-[var(--bg-subtle)] hover:text-[var(--text-primary)] transition cursor-pointer"
              >
                <Hash className="h-3.5 w-3.5 text-[var(--text-secondary)]" aria-hidden="true" />
                <span>{numerals === "western" ? t.toggles.digitsWestern : t.toggles.digitsArabic}</span>
              </button>

              <ThemeSwitch
                theme={theme}
                lang={lang}
                onToggle={() => setTheme((prev) => (prev === "light" ? "dark" : "light"))}
              />
              <LangSwitch lang={lang} onChange={setLang} />
            </div>

            {/* Primary Navigation */}
            <div className="flex w-full flex-wrap items-center justify-between gap-1.5 sm:gap-2 lg:w-auto lg:order-2">
              <nav
                aria-label="Primary navigation"
                className="flex flex-1 min-w-[235px] lg:flex-initial items-center gap-0.5 sm:gap-2 rounded-[12px] border border-[var(--border-sand)] bg-[var(--bg-surface)] p-1 sm:border-0 sm:bg-transparent sm:p-0 text-[11px] sm:text-xs font-semibold"
              >
                <button
                  type="button"
                  onClick={() => navigateScreen("home")}
                  className={`flex-1 lg:flex-initial whitespace-nowrap min-h-[44px] sm:min-h-[40px] rounded-[9px] sm:rounded-none px-1.5 sm:px-3 py-1.5 transition cursor-pointer ${
                    screen === "home"
                      ? "bg-[var(--color-primary)] text-[var(--color-primary-contrast)] sm:bg-transparent sm:text-[var(--text-primary)] sm:border-b-2 sm:border-[var(--color-primary)]"
                      : "text-[var(--text-secondary)] hover:text-[var(--text-primary)] sm:border-b-2 sm:border-transparent"
                  }`}
                >
                  {t.nav.home}
                </button>

                <button
                  type="button"
                  disabled={!activeInvestigation}
                  onClick={() => navigateScreen("results")}
                  className={`flex-1 lg:flex-initial whitespace-nowrap min-h-[44px] sm:min-h-[40px] rounded-[9px] sm:rounded-none px-1.5 sm:px-3 py-1.5 transition cursor-pointer disabled:opacity-35 disabled:cursor-not-allowed ${
                    screen === "results"
                      ? "bg-[var(--color-primary)] text-[var(--color-primary-contrast)] sm:bg-transparent sm:text-[var(--text-primary)] sm:border-b-2 sm:border-[var(--color-primary)]"
                      : "text-[var(--text-secondary)] hover:text-[var(--text-primary)] sm:border-b-2 sm:border-transparent"
                  }`}
                >
                  {t.nav.results}
                </button>

                <button
                  type="button"
                  disabled={!activeInvestigation || activeInvestigation.snapshots.length < 2}
                  onClick={() => navigateScreen("comparison")}
                  className={`flex-1 lg:flex-initial whitespace-nowrap min-h-[44px] sm:min-h-[40px] rounded-[9px] sm:rounded-none px-1.5 sm:px-3 py-1.5 transition cursor-pointer disabled:opacity-35 disabled:cursor-not-allowed ${
                    screen === "comparison"
                      ? "bg-[var(--color-primary)] text-[var(--color-primary-contrast)] sm:bg-transparent sm:text-[var(--text-primary)] sm:border-b-2 sm:border-[var(--color-primary)]"
                      : "text-[var(--text-secondary)] hover:text-[var(--text-primary)] sm:border-b-2 sm:border-transparent"
                  }`}
                >
                  {t.nav.comparison}
                </button>

                <button
                  type="button"
                  onClick={() => navigateScreen("watching")}
                  className={`flex-1 lg:flex-initial whitespace-nowrap min-h-[44px] sm:min-h-[40px] rounded-[9px] sm:rounded-none px-1.5 sm:px-3 py-1.5 transition cursor-pointer ${
                    screen === "watching"
                      ? "bg-[var(--color-primary)] text-[var(--color-primary-contrast)] sm:bg-transparent sm:text-[var(--text-primary)] sm:border-b-2 sm:border-[var(--color-primary)]"
                      : "text-[var(--text-secondary)] hover:text-[var(--text-primary)] sm:border-b-2 sm:border-transparent"
                  }`}
                >
                  {t.nav.watching}
                </button>

                <button
                  type="button"
                  onClick={() => navigateScreen("diagnostics")}
                  className={`hidden sm:inline-flex whitespace-nowrap min-h-[40px] items-center rounded-none px-3 py-1.5 transition cursor-pointer ${
                    screen === "diagnostics"
                      ? "text-[var(--text-primary)] border-b-2 border-[var(--color-primary)]"
                      : "text-[var(--text-secondary)] hover:text-[var(--text-primary)] border-b-2 border-transparent"
                  }`}
                >
                  {t.nav.diagnostics}
                </button>

                <button
                  type="button"
                  onClick={() => navigateScreen("eval")}
                  className={`hidden sm:inline-flex whitespace-nowrap min-h-[40px] items-center rounded-none px-3 py-1.5 transition cursor-pointer ${
                    screen === "eval"
                      ? "text-[var(--text-primary)] border-b-2 border-[var(--color-primary)]"
                      : "text-[var(--text-secondary)] hover:text-[var(--text-primary)] border-b-2 border-transparent"
                  }`}
                >
                  {t.nav.eval}
                </button>
              </nav>

              {/* Mobile Calendar + Digits */}
              <div className="flex sm:hidden items-center gap-1.5">
                <button
                  type="button"
                  onClick={() =>
                    setCalendar((c) => (c === "gregory" ? "islamic-umalqura" : "gregory"))
                  }
                  aria-label={calendar === "gregory" ? t.toggles.gregorian : t.toggles.hijri}
                  className="inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-[12px] border border-[var(--border-sand)] bg-[var(--bg-surface)] px-2 text-xs font-medium text-[var(--text-primary)] cursor-pointer"
                >
                  <Calendar className="h-4 w-4 text-[var(--color-gold-text)]" aria-hidden="true" />
                </button>
                <button
                  type="button"
                  onClick={() => setNumerals((n) => (n === "western" ? "arabic-indic" : "western"))}
                  aria-label={numerals === "western" ? t.toggles.digitsWestern : t.toggles.digitsArabic}
                  className="inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-[12px] border border-[var(--border-sand)] bg-[var(--bg-surface)] px-2 font-mono-code text-xs font-semibold text-[var(--text-primary)] cursor-pointer"
                >
                  {numerals === "western" ? t.toggles.digitsWestern : t.toggles.digitsArabic}
                </button>
              </div>
            </div>
          </div>
        </header>

        {/* Main Content */}
        <main
          ref={mainRef}
          tabIndex={-1}
          className="mx-auto w-full max-w-6xl flex-1 px-4 py-6 sm:px-6 sm:py-8 focus:outline-none"
        >
          {activeInvestigation?.is_demo && (screen === "results" || screen === "comparison") && (
            <div className="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-[14px] border border-[var(--color-gold)] bg-[var(--color-gold-soft)] px-4 py-2.5 text-xs font-semibold text-[var(--text-primary)]">
              <div className="flex flex-wrap items-center gap-2">
                <span className="whitespace-nowrap shrink-0 rounded bg-[var(--color-gold)] px-2.5 py-1 text-[11px] font-bold text-[#14213D]">
                  DEMO / تجريبي
                </span>
                <span>{t.hero.demoBanner}</span>
              </div>
              <button
                type="button"
                onClick={() => {
                  setActiveInvestigation(null);
                  setInputText("");
                  navigateScreen("home", { investigation: null });
                }}
                className="min-h-[44px] sm:min-h-[36px] px-2 underline cursor-pointer"
              >
                {t.nav.backHome}
              </button>
            </div>
          )}

          {isOffline && (
            <div
              role="status"
              className="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-[14px] border border-[var(--color-gold)] bg-[var(--color-gold-soft)] px-4 py-3 text-xs text-[var(--text-primary)]"
            >
              <div className="flex items-start gap-2.5 min-w-0 flex-1">
                <WifiOff className="mt-0.5 h-4 w-4 shrink-0 text-[var(--color-alert)]" aria-hidden="true" />
                <div>
                  <p className="font-bold">{t.states.offlineBannerTitle}</p>
                  <p className="mt-0.5 text-[var(--text-secondary)]">{t.states.offlineBannerBody}</p>
                </div>
              </div>
              <button
                type="button"
                onClick={handleLaunchDemo}
                className="min-h-[44px] sm:min-h-[36px] shrink-0 rounded-[10px] border border-[var(--color-gold)] bg-[var(--bg-surface)] px-3.5 font-semibold text-[var(--text-primary)] hover:border-[var(--color-primary)] cursor-pointer"
              >
                {t.hero.demoButton}
              </button>
            </div>
          )}

          {errorMsg && (
            <div
              role="alert"
              className="mb-5 flex flex-wrap items-start gap-3 rounded-[16px] border border-[var(--color-alert)]/45 bg-[var(--color-alert-soft)] p-4 text-sm text-[var(--text-primary)]"
            >
              <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-[var(--color-alert)]" />
              <div className="min-w-0 flex-1">
                <p className="font-bold">{t.states.errorTitle}</p>
                <p className="mt-0.5 break-words text-xs text-[var(--text-secondary)]" dir="auto">
                  {errorMsg}
                </p>
                {/timeout|timed out|504|502|408/i.test(errorMsg) ? (
                  <p className="mt-1 text-[11px] text-[var(--text-muted)]">{t.states.timeoutHint}</p>
                ) : /fetch|network|unreachable|connection/i.test(errorMsg) ? (
                  <p className="mt-1 text-[11px] text-[var(--text-muted)]">{t.states.networkErrorHint}</p>
                ) : null}
              </div>
              <div className="flex items-center gap-2">
                {lastFailedActionRef.current && (
                  <button
                    type="button"
                    onClick={() => lastFailedActionRef.current?.()}
                    className="min-h-[44px] sm:min-h-[36px] rounded-[10px] bg-[var(--color-primary)] px-3 text-xs font-semibold text-[var(--color-primary-contrast)] cursor-pointer"
                  >
                    {t.states.retry}
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => setErrorMsg("")}
                  className="min-h-[44px] sm:min-h-[36px] px-2 text-xs font-semibold underline cursor-pointer"
                >
                  {t.states.dismiss}
                </button>
              </div>
            </div>
          )}

          {isSubmitting ? (
            <WeaveLoading lang={lang} onCancel={handleCancelInFlight} />
          ) : screen === "diagnostics" ? (
            <div className="space-y-4">
              <button
                type="button"
                onClick={() => navigateScreen(activeInvestigation ? "results" : "home")}
                className="inline-flex min-h-[44px] sm:min-h-[36px] items-center gap-1.5 text-xs font-semibold text-[var(--color-primary)] hover:underline cursor-pointer"
              >
                <ArrowLeft className="h-3.5 w-3.5 rtl:-scale-x-100" />
                {activeInvestigation ? t.nav.results : t.nav.backHome}
              </button>
              <DiagnosticsPanel
                lang={lang}
                activeInvestigation={activeInvestigation}
                numerals={numerals}
              />
            </div>
          ) : screen === "eval" ? (
            <div className="space-y-4">
              <button
                type="button"
                onClick={() => navigateScreen(activeInvestigation ? "results" : "home")}
                className="inline-flex min-h-[44px] sm:min-h-[36px] items-center gap-1.5 text-xs font-semibold text-[var(--color-primary)] hover:underline cursor-pointer"
              >
                <ArrowLeft className="h-3.5 w-3.5 rtl:-scale-x-100" />
                {activeInvestigation ? t.nav.results : t.nav.backHome}
              </button>
              <EvalPanel lang={lang} numerals={numerals} />
            </div>
          ) : screen === "watching" ? (
            <WatchListPanel
              lang={lang}
              calendar={calendar}
              numerals={numerals}
              watchList={watchList}
              loading={watchLoading}
              errorMsg={watchError}
              onRefresh={loadWatches}
              onCreateWatch={handleSaveWatch}
              onCheckNow={handleCheckWatchNow}
              onTogglePause={handleToggleWatchPause}
              onUnwatch={handleUnwatch}
              onOpenInvestigation={async (invId, targetScr) => {
                try {
                  const full = await atharApi.getInvestigation(invId);
                  setInputText(full.input_text);
                  bindInvestigation(full, targetScr);
                } catch (err) {
                  setWatchError(err instanceof Error ? err.message : t.states.networkErrorLocalized);
                }
              }}
            />
          ) : screen === "home" || !activeInvestigation ? (
            <ClaimInput
              lang={lang}
              calendar={calendar}
              numerals={numerals}
              inputText={inputText}
              setInputText={setInputText}
              sourceType={sourceType}
              setSourceType={setSourceType}
              officialSources={officialSources}
              officialSourcesLoading={officialSourcesLoading}
              onRefreshOfficialSources={loadOfficialSources}
              candidateUrlsText={candidateUrlsText}
              setCandidateUrlsText={setCandidateUrlsText}
              isSubmitting={isSubmitting}
              accelerating={accelerating}
              history={history}
              onSubmit={handleSubmit}
              onSelectSaved={handleSelectSaved}
              onDeleteSaved={handleDeleteSaved}
              onLaunchDemo={handleLaunchDemo}
              onWatchUrl={async (url) => {
                setErrorMsg("");
                try {
                  await handleSaveWatch({
                    url,
                    ui_language: lang,
                    source_type: sourceType,
                    interval_minutes: watchList?.default_interval_minutes ?? 30,
                  });
                  navigateScreen("watching");
                } catch (err) {
                  setErrorMsg(formatActionError(err));
                }
              }}
              watchCount={watchList?.active_count ?? 0}
              onOpenWatching={() => navigateScreen("watching")}
              isOffline={isOffline}
            />
          ) : activeInvestigation.status === "no_archives_found" ? (
            <section className="athar-card relative overflow-hidden p-8 text-center">
              <SaduBackdrop />
              <SaduEdgeTrim />
              <div className="relative z-10 mx-auto max-w-xl space-y-3">
                <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full border border-[var(--color-gold)] bg-[var(--color-gold-soft)] text-[var(--color-alert)]">
                  <ShieldAlert className="h-6 w-6" aria-hidden="true" />
                </div>
                <h2 className="font-display text-2xl font-bold text-[var(--text-primary)]">
                  {t.states.noEarlierTitle}
                </h2>
                <p className="text-sm text-[var(--text-secondary)]" dir="auto">
                  {(lang === "ar"
                    ? activeInvestigation.empty_state_message_ar
                    : activeInvestigation.empty_state_message_en) || t.states.noEarlierBody}
                </p>
                <p className="text-xs text-[var(--text-muted)]">{t.states.noEarlierHint}</p>

                {activeInvestigation.diagnostics.discovery_notes.length > 0 && (
                  <ul
                    dir="auto"
                    className="list-disc space-y-1 rounded-[12px] border border-[var(--border-sand)] bg-[var(--bg-subtle)] p-3 ps-7 text-start font-mono-code text-[11px] text-[var(--text-secondary)]"
                  >
                    {activeInvestigation.diagnostics.discovery_notes.map((n, idx) => (
                      <li key={idx} dir="auto">
                        {n}
                      </li>
                    ))}
                  </ul>
                )}

                <div className="pt-2">
                  <button
                    type="button"
                    onClick={() => navigateScreen("home")}
                    className="inline-flex min-h-[44px] items-center gap-2 rounded-[12px] bg-[var(--color-primary)] px-5 py-2.5 text-xs font-semibold text-[var(--color-primary-contrast)] cursor-pointer"
                  >
                    <ArrowLeft className="h-3.5 w-3.5 rtl:-scale-x-100" />
                    {t.nav.backHome}
                  </button>
                </div>
              </div>
            </section>
          ) : screen === "results" ? (
            <div className="space-y-6">
              <WeaveTimeline
                investigation={activeInvestigation}
                lang={lang}
                calendar={calendar}
                numerals={numerals}
                selectedChangeId={selectedChangeId}
                onOpenComparison={(aId, bId, changeId) => {
                  const nextChg = changeId ?? selectedChangeId;
                  setSelectedSnapAId(aId);
                  setSelectedSnapBId(bId);
                  if (changeId) setSelectedChangeId(changeId);
                  navigateScreen("comparison", { a: aId, b: bId, chg: nextChg });
                }}
              />

              {(activeInvestigation.source_type === "official_statistics_page" ||
                (activeInvestigation.numeric_highlights?.length ?? 0) > 0) && (
                <NumericRevisionHighlights
                  highlights={activeInvestigation.numeric_highlights ?? []}
                  lang={lang}
                  calendar={calendar}
                  numerals={numerals}
                  onInspectChange={(aId, bId, chgId) => {
                    setSelectedSnapAId(aId);
                    setSelectedSnapBId(bId);
                    setSelectedChangeId(chgId);
                    navigateScreen("comparison", { a: aId, b: bId, chg: chgId });
                  }}
                />
              )}

              <WatchStoryControl
                lang={lang}
                numerals={numerals}
                targetUrl={resolveWatchTargetUrl(activeInvestigation)}
                title={activeInvestigation.snapshots[0]?.title || ""}
                investigationId={activeInvestigation.investigation_id}
                isDemo={Boolean(activeInvestigation.is_demo)}
                existingWatch={findMatchingWatch(
                  watchList?.watches ?? [],
                  resolveWatchTargetUrl(activeInvestigation)
                )}
                activeCount={watchList?.active_count ?? 0}
                maxPerUser={watchList?.max_per_user ?? 25}
                onSaveWatch={handleSaveWatch}
                onOpenWatching={() => navigateScreen("watching")}
              />

              <SaduDivider compact />
              <MemoCard
                investigation={activeInvestigation}
                lang={lang}
                numerals={numerals}
              />
            </div>
          ) : (
            <DiffSlider
              investigation={activeInvestigation}
              lang={lang}
              calendar={calendar}
              numerals={numerals}
              selectedSnapAId={selectedSnapAId}
              selectedSnapBId={selectedSnapBId}
              selectedChangeId={selectedChangeId}
              confirmedChangeIds={confirmedChangeIds}
              onBack={() => navigateScreen("results")}
              backLabel={t.nav.results}
              watchUrl={resolveWatchTargetUrl(activeInvestigation)}
              existingWatch={findMatchingWatch(
                watchList?.watches ?? [],
                resolveWatchTargetUrl(activeInvestigation)
              )}
              watchActiveCount={watchList?.active_count ?? 0}
              watchMaxPerUser={watchList?.max_per_user ?? 25}
              onSaveWatch={handleSaveWatch}
                onSelectChangeId={(chgId) => {
                  setSelectedChangeId(chgId);
                  if (activeInvestigation) {
                    pushOrReplaceUrl("replace", {
                      screen: "comparison",
                      id: activeInvestigation.investigation_id,
                      a: selectedSnapAId || undefined,
                      b: selectedSnapBId || undefined,
                      chg: chgId || undefined,
                    });
                  }
                }}
                onChangePair={(aId, bId) => {
                  setSelectedSnapAId(aId);
                  setSelectedSnapBId(bId);
                  if (activeInvestigation) {
                    const pairChg =
                      [
                        ...activeInvestigation.verified_changes,
                        ...activeInvestigation.possible_changes,
                      ].find(
                        (c) => c.source_snapshot_a === aId && c.source_snapshot_b === bId
                      )?.change_id ?? "";
                    setSelectedChangeId(pairChg);
                    pushOrReplaceUrl("replace", {
                      screen: "comparison",
                      id: activeInvestigation.investigation_id,
                      a: aId || undefined,
                      b: bId || undefined,
                      chg: pairChg || undefined,
                    });
                  }
                }}
                onToggleConfirm={handleToggleConfirm}
              />
          )}
        </main>

        {/* Persistent Editorial Trust Footer */}
        <footer className="border-t border-[var(--border-sand)] bg-[var(--bg-surface)]/80 py-3">
          <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-2 px-4 text-xs text-[var(--text-secondary)] sm:px-6">
            <div className="flex min-h-[44px] sm:min-h-[36px] items-center gap-2 font-semibold text-[var(--text-primary)]">
              <span className="h-2 w-2 rotate-45 bg-[var(--color-primary)]" aria-hidden="true" />
              <span>{t.trust.footer}</span>
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => navigateScreen("eval")}
                className="inline-flex min-h-[44px] min-w-[44px] sm:min-h-[36px] items-center justify-center rounded-[10px] px-3 hover:text-[var(--color-primary)] hover:underline cursor-pointer"
              >
                {t.nav.eval}
              </button>
              <button
                type="button"
                onClick={() => navigateScreen("diagnostics")}
                className="inline-flex min-h-[44px] min-w-[44px] sm:min-h-[36px] items-center justify-center rounded-[10px] px-3 hover:text-[var(--color-primary)] hover:underline cursor-pointer"
              >
                {t.nav.diagnostics}
              </button>
            </div>
          </div>
        </footer>
      </div>
    </MotionConfig>
  );
}
