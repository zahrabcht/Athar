"use client";

import { useState } from "react";
import {
  AlertTriangle,
  Bell,
  BellOff,
  CheckCircle2,
  Clock,
  ExternalLink,
  Eye,
  FileWarning,
  Info,
  Loader2,
  Mail,
  MessageCircle,
  PauseCircle,
  PlayCircle,
  Plus,
  RefreshCw,
  ShieldAlert,
  Trash2,
  WifiOff,
} from "lucide-react";
import { SaduBackdrop, SaduDivider, SaduEdgeTrim } from "@/components/SaduPatterns";
import { WatchSetupForm } from "@/components/WatchModal";
import {
  CalendarSystem,
  dictionaries,
  formatAtharDate,
  formatDigits,
  NumeralMode,
} from "@/i18n";
import { atharApi } from "@/lib/atharApi";
import {
  UILanguage,
  WatchCheckReport,
  WatchCreateParams,
  WatchListResponse,
  WatchNotificationRecord,
  WatchRecord,
} from "@/lib/types";

interface WatchListPanelProps {
  lang: UILanguage;
  calendar: CalendarSystem;
  numerals: NumeralMode;
  watchList: WatchListResponse | null;
  loading: boolean;
  errorMsg: string;
  onRefresh: () => Promise<void>;
  onCreateWatch: (params: WatchCreateParams) => Promise<WatchRecord>;
  onCheckNow: (watchId: string) => Promise<WatchCheckReport>;
  onTogglePause: (watch: WatchRecord) => Promise<void>;
  onUnwatch: (watchId: string) => Promise<void>;
  onOpenInvestigation: (investigationId: string, screen: "results" | "comparison") => Promise<void>;
}

type WatchFilter = "all" | "changed" | "issues";

function statusStyle(status: WatchRecord["status"]): string {
  switch (status) {
    case "changed":
      return "border-[var(--color-gold)] bg-[var(--color-gold-soft)] text-[var(--text-primary)]";
    case "watching":
      return "border-[var(--color-primary)]/40 bg-[var(--color-primary-soft)] text-[var(--color-primary)]";
    case "cosmetic_only":
    case "paused":
      return "border-[var(--border-strong)] bg-[var(--bg-subtle)] text-[var(--text-secondary)]";
    case "offline":
    case "error":
    case "deleted":
    case "blocked_robots":
      return "border-[var(--color-alert)]/45 bg-[var(--color-alert-soft)] text-[var(--color-alert)]";
    default:
      return "border-[var(--border-sand)] bg-[var(--bg-subtle)] text-[var(--text-muted)]";
  }
}

function StatusIcon({ status }: { status: WatchRecord["status"] }) {
  switch (status) {
    case "changed":
      return <Bell className="h-3 w-3 shrink-0 text-[var(--color-gold-text)]" aria-hidden="true" />;
    case "watching":
      return <Eye className="h-3 w-3 shrink-0 text-[var(--color-primary)]" aria-hidden="true" />;
    case "offline":
      return <WifiOff className="h-3 w-3 shrink-0" aria-hidden="true" />;
    case "deleted":
      return <FileWarning className="h-3 w-3 shrink-0" aria-hidden="true" />;
    case "blocked_robots":
    case "error":
      return <ShieldAlert className="h-3 w-3 shrink-0" aria-hidden="true" />;
    case "paused":
      return <PauseCircle className="h-3 w-3 shrink-0" aria-hidden="true" />;
    default:
      return <Clock className="h-3 w-3 shrink-0" aria-hidden="true" />;
  }
}

export function WatchListPanel({
  lang,
  calendar,
  numerals,
  watchList,
  loading,
  errorMsg,
  onRefresh,
  onCreateWatch,
  onCheckNow,
  onTogglePause,
  onUnwatch,
  onOpenInvestigation,
}: WatchListPanelProps) {
  const t = dictionaries[lang];
  const isAr = lang === "ar";

  const [showAddForm, setShowAddForm] = useState(false);
  const [filter, setFilter] = useState<WatchFilter>("all");
  const [checkingId, setCheckingId] = useState<string | null>(null);
  const [unwatchingId, setUnwatchingId] = useState<string | null>(null);
  const [checkFeedbackByWatch, setCheckFeedbackByWatch] = useState<
    Record<string, { outcome: WatchCheckReport["outcome"]; notes: string[] }>
  >({});
  const [expandedNotifs, setExpandedNotifs] = useState<Record<string, WatchNotificationRecord[] | "loading">>({});

  const watches = watchList?.watches ?? [];
  const activeCount = watchList?.active_count ?? watches.length;
  const maxPerUser = watchList?.max_per_user ?? 25;
  const defaultInterval = watchList?.default_interval_minutes ?? 30;

  const filteredWatches = watches.filter((w) => {
    if (filter === "changed") return w.change_count > 0 || w.status === "changed";
    if (filter === "issues") {
      return (
        w.status === "offline" ||
        w.status === "error" ||
        w.status === "deleted" ||
        w.status === "blocked_robots"
      );
    }
    return true;
  });

  const handleCheckNowClick = async (watchId: string) => {
    setCheckingId(watchId);
    try {
      const report = await onCheckNow(watchId);
      setCheckFeedbackByWatch((prev) => ({
        ...prev,
        [watchId]: { outcome: report.outcome, notes: report.notes },
      }));
      if (expandedNotifs[watchId] && expandedNotifs[watchId] !== "loading") {
        const latestNotifs = await atharApi.listWatchNotifications(watchId);
        setExpandedNotifs((prev) => ({ ...prev, [watchId]: latestNotifs }));
      }
    } catch {
      // Error surfaced cleanly by parent errorMsg state
    } finally {
      setCheckingId(null);
    }
  };

  const handleToggleAlerts = async (watchId: string) => {
    if (expandedNotifs[watchId]) {
      setExpandedNotifs((prev) => {
        const next = { ...prev };
        delete next[watchId];
        return next;
      });
      return;
    }
    setExpandedNotifs((prev) => ({ ...prev, [watchId]: "loading" }));
    try {
      const items = await atharApi.listWatchNotifications(watchId);
      setExpandedNotifs((prev) => ({ ...prev, [watchId]: items }));
    } catch {
      setExpandedNotifs((prev) => ({ ...prev, [watchId]: [] }));
    }
  };

  const formatOutcomeFeedback = (outcome: WatchCheckReport["outcome"]): string => {
    switch (outcome) {
      case "changed":
        return t.watch.checkFeedbackChanged;
      case "typo_or_cosmetic_suppressed":
        return t.watch.checkFeedbackCosmetic;
      case "cosmetic_filtered":
        return t.watch.checkFeedbackNoise;
      case "offline":
        return t.watch.checkFeedbackOffline;
      case "deleted":
        return t.watch.checkFeedbackDeleted;
      case "blocked_robots":
        return t.watch.checkFeedbackRobots;
      case "deferred_rate_limit":
        return t.watch.checkFeedbackRateLimit;
      default:
        return t.watch.checkFeedbackUnchanged;
    }
  };

  return (
    <section aria-label={t.watch.panelTitle} className="space-y-4">
      {/* Header Card */}
      <div className="athar-card relative overflow-hidden p-4 sm:p-6">
        <SaduBackdrop />
        <SaduEdgeTrim />
        <div className="relative z-10 space-y-3">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="font-display text-xl font-bold text-[var(--text-primary)]">
                  {t.watch.panelTitle}
                </h2>
                <span className="inline-flex items-center rounded-full border border-[var(--color-gold)]/55 bg-[var(--color-gold-soft)] px-2.5 py-0.5 font-mono-code text-[11px] font-semibold text-[var(--text-primary)]">
                  {formatDigits(activeCount, numerals)} / {formatDigits(maxPerUser, numerals)}
                </span>
                <span className="inline-flex items-center gap-1 rounded-full border border-[var(--border-sand)] bg-[var(--bg-subtle)] px-2.5 py-0.5 text-[11px] font-medium text-[var(--text-secondary)]">
                  <Clock className="h-3 w-3 text-[var(--color-primary)]" aria-hidden="true" />
                  {t.watch.intervalEvery} {formatDigits(defaultInterval, numerals)} {t.watch.minutesUnit}
                </span>
              </div>
              <p className="mt-1 max-w-3xl text-xs sm:text-sm text-[var(--text-secondary)]">
                {t.watch.panelSubtitle}
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() => void onRefresh()}
                disabled={loading}
                aria-label={t.watch.refresh}
                className="inline-flex min-h-[44px] sm:min-h-[38px] items-center gap-1.5 rounded-[10px] border border-[var(--border-sand)] bg-[var(--bg-surface)] px-3 py-1.5 text-xs font-semibold text-[var(--text-primary)] hover:border-[var(--color-primary)] disabled:opacity-50 cursor-pointer"
              >
                <RefreshCw
                  className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`}
                  aria-hidden="true"
                />
                <span>{t.watch.refresh}</span>
              </button>

              <button
                type="button"
                aria-expanded={showAddForm}
                onClick={() => setShowAddForm((v) => !v)}
                className="inline-flex min-h-[44px] sm:min-h-[38px] items-center gap-1.5 rounded-[10px] bg-[var(--color-primary)] px-4 py-1.5 text-xs font-semibold text-[var(--color-primary-contrast)] hover:opacity-90 cursor-pointer"
              >
                <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                <span>{t.watch.addWatch}</span>
              </button>
            </div>
          </div>

          {/* Transparent provider configuration notice */}
          <div className="flex items-start gap-2 rounded-[10px] border border-[var(--border-sand)] bg-[var(--bg-subtle)]/80 px-3 py-2 text-[11px] text-[var(--text-secondary)]">
            <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[var(--color-gold-text)]" aria-hidden="true" />
            <span>
              {watchList?.email_provider_configured || watchList?.whatsapp_provider_configured
                ? `${t.watch.providerConfiguredNotice} (${[
                    watchList.email_provider_configured ? t.watch.notifyEmail : null,
                    watchList.whatsapp_provider_configured ? t.watch.notifyWhatsapp : null,
                  ]
                    .filter(Boolean)
                    .join(" · ")})`
                : t.watch.providerUnconfiguredNotice}
            </span>
          </div>

          {showAddForm && (
            <WatchSetupForm
              lang={lang}
              numerals={numerals}
              activeCount={activeCount}
              maxPerUser={maxPerUser}
              onSubmit={onCreateWatch}
              onCancel={() => setShowAddForm(false)}
              onSuccess={() => setShowAddForm(false)}
            />
          )}

          {/* Filter tabs */}
          {watches.length > 0 && (
            <div className="flex flex-wrap items-center gap-1.5 pt-1">
              {(
                [
                  ["all", `${t.watch.filters.all} (${formatDigits(watches.length, numerals)})`],
                  [
                    "changed",
                    `${t.watch.filters.changed} (${formatDigits(
                      watches.filter((w) => w.change_count > 0 || w.status === "changed").length,
                      numerals
                    )})`,
                  ],
                  [
                    "issues",
                    `${t.watch.filters.issues} (${formatDigits(
                      watches.filter((w) =>
                        ["offline", "error", "deleted", "blocked_robots"].includes(w.status)
                      ).length,
                      numerals
                    )})`,
                  ],
                ] as const
              ).map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  onClick={() => setFilter(key)}
                  aria-pressed={filter === key}
                  className={`min-h-[44px] sm:min-h-[34px] rounded-full px-3 py-1 text-xs font-semibold transition cursor-pointer ${
                    filter === key
                      ? "bg-[var(--text-primary)] text-[var(--bg-canvas)]"
                      : "border border-[var(--border-sand)] bg-[var(--bg-surface)] text-[var(--text-secondary)]"
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Explicit Error State */}
      {errorMsg && (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-3 rounded-[14px] border border-[var(--color-alert)]/45 bg-[var(--color-alert-soft)] p-4 text-xs text-[var(--text-primary)]"
        >
          <div className="flex items-start gap-2.5 min-w-0 flex-1">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[var(--color-alert)]" aria-hidden="true" />
            <div>
              <p className="font-bold">{t.watch.errorTitle}</p>
              <p className="mt-0.5 text-[var(--text-secondary)]" dir="auto">
                {errorMsg}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => void onRefresh()}
            className="min-h-[44px] sm:min-h-[36px] shrink-0 rounded-[10px] bg-[var(--color-primary)] px-3.5 font-semibold text-[var(--color-primary-contrast)] cursor-pointer"
          >
            {t.watch.retry}
          </button>
        </div>
      )}

      {/* Loading State */}
      {loading && watches.length === 0 ? (
        <div className="athar-card relative overflow-hidden p-8 text-center" role="status">
          <SaduBackdrop />
          <div className="relative z-10 mx-auto max-w-md space-y-3">
            <Loader2 className="mx-auto h-6 w-6 animate-spin text-[var(--color-primary)]" aria-hidden="true" />
            <p className="text-sm font-semibold text-[var(--text-primary)]">
              {isAr ? "جارٍ تحميل قائمة المراقبة..." : "Loading watched stories..."}
            </p>
          </div>
        </div>
      ) : filteredWatches.length === 0 ? (
        /* Honest Editorial Empty State */
        <div className="athar-card relative overflow-hidden p-8 text-center">
          <SaduBackdrop />
          <SaduEdgeTrim />
          <div className="relative z-10 mx-auto max-w-lg space-y-3">
            <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full border border-[var(--color-gold)] bg-[var(--color-gold-soft)] text-[var(--color-primary)]">
              <BellOff className="h-5 w-5" aria-hidden="true" />
            </div>
            <h3 className="font-display text-lg font-bold text-[var(--text-primary)]">
              {t.watch.emptyTitle}
            </h3>
            <p className="text-xs sm:text-sm text-[var(--text-secondary)] leading-relaxed">
              {t.watch.emptyBody}
            </p>
            <SaduDivider compact />
            <div className="pt-1">
              <button
                type="button"
                onClick={() => setShowAddForm(true)}
                className="inline-flex min-h-[44px] items-center gap-1.5 rounded-[10px] bg-[var(--color-primary)] px-4 py-2 text-xs font-semibold text-[var(--color-primary-contrast)] cursor-pointer"
              >
                <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                <span>{t.watch.addWatch}</span>
              </button>
            </div>
          </div>
        </div>
      ) : (
        /* Watched Stories List */
        <div className="space-y-3">
          {filteredWatches.map((w) => {
            const feedback = checkFeedbackByWatch[w.watch_id];
            const notifDrawer = expandedNotifs[w.watch_id];
            const statusText = t.watch.statuses[w.status] ?? w.status;

            return (
              <article
                key={w.watch_id}
                className="athar-card relative overflow-hidden border-s-4 border-s-[var(--color-primary)] p-4 sm:p-5"
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="min-w-0 flex-1 space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span
                        className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${statusStyle(
                          w.status
                        )}`}
                      >
                        <StatusIcon status={w.status} />
                        <span>{statusText}</span>
                      </span>
                      <span className="font-mono-code text-[11px] text-[var(--text-muted)]">
                        <bdi dir="ltr">{w.domain}</bdi>
                      </span>
                    </div>

                    <h3 className="font-display text-base font-bold text-[var(--text-primary)]" dir="auto">
                      {w.title || w.url}
                    </h3>

                    <a
                      href={w.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex min-h-[44px] sm:min-h-[28px] max-w-full items-center gap-1 break-all font-mono-code text-[11px] text-[var(--color-primary)] hover:underline"
                    >
                      <bdi dir="ltr" className="truncate max-w-[300px] sm:max-w-[540px]">
                        {w.url}
                      </bdi>
                      <ExternalLink className="h-3 w-3 shrink-0" aria-hidden="true" />
                    </a>
                  </div>

                  {/* Primary Check Now button */}
                  <button
                    type="button"
                    disabled={checkingId === w.watch_id}
                    onClick={() => void handleCheckNowClick(w.watch_id)}
                    className="inline-flex min-h-[44px] sm:min-h-[36px] shrink-0 items-center gap-1.5 rounded-[10px] border border-[var(--color-primary)]/45 bg-[var(--color-primary-soft)] px-3.5 py-1.5 text-xs font-semibold text-[var(--color-primary)] hover:opacity-90 disabled:opacity-50 cursor-pointer"
                  >
                    {checkingId === w.watch_id ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                    ) : (
                      <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                    )}
                    <span>{checkingId === w.watch_id ? t.watch.checking : t.watch.checkNow}</span>
                  </button>
                </div>

                {/* Structured Metric Grid: Last checked, Change count, Channels & Politeness */}
                <div className="mt-3 grid grid-cols-1 gap-2.5 rounded-[12px] border border-[var(--border-sand)] bg-[var(--bg-subtle)]/70 p-3 text-xs sm:grid-cols-3">
                  <div>
                    <p className="text-[11px] text-[var(--text-muted)]">{t.watch.lastChecked}</p>
                    <p className="mt-0.5 font-mono-code font-semibold text-[var(--text-primary)]">
                      {w.last_checked_at ? (
                        <bdi>{formatAtharDate(w.last_checked_at, lang, calendar, numerals)}</bdi>
                      ) : (
                        t.watch.pendingCheck
                      )}
                    </p>
                    {w.next_check_at && w.status !== "deleted" && w.status !== "paused" && (
                      <p className="mt-0.5 font-mono-code text-[10px] text-[var(--text-muted)]">
                        {t.watch.nextCheck}:{" "}
                        <bdi>{formatAtharDate(w.next_check_at, lang, calendar, numerals)}</bdi>
                      </p>
                    )}
                  </div>

                  <div>
                    <p className="text-[11px] text-[var(--text-muted)]">{t.watch.changeCountLabel}</p>
                    <p className="mt-0.5 font-mono-code text-sm font-bold text-[var(--color-primary)]">
                      {formatDigits(w.change_count, numerals)}{" "}
                      <span className="font-sans text-xs font-medium text-[var(--text-secondary)]">
                        ({formatDigits(w.version_count, numerals)} {t.hero.copiesWord})
                      </span>
                    </p>
                    {(w.cosmetic_change_count > 0 || w.cosmetic_noise_filtered_count > 0) && (
                      <p className="mt-0.5 text-[10px] text-[var(--text-muted)]">
                        {t.watch.cosmeticFilteredLabel}:{" "}
                        <span className="font-mono-code">
                          {formatDigits(w.cosmetic_noise_filtered_count, numerals)}
                        </span>{" "}
                        · {t.watch.cosmeticEditsLabel}:{" "}
                        <span className="font-mono-code">
                          {formatDigits(w.cosmetic_change_count, numerals)}
                        </span>
                      </p>
                    )}
                  </div>

                  <div>
                    <p className="text-[11px] text-[var(--text-muted)]">{t.watch.intervalLabel}</p>
                    <p className="mt-0.5 font-semibold text-[var(--text-primary)]">
                      {t.watch.intervalEvery} {formatDigits(w.interval_minutes, numerals)}{" "}
                      {t.watch.minutesUnit}
                    </p>
                    <div className="mt-1 flex flex-wrap items-center gap-1.5 text-[10px] text-[var(--text-secondary)]">
                      {w.notify_email && (
                        <span className="inline-flex items-center gap-1 rounded bg-[var(--bg-surface)] px-1.5 py-0.5 border border-[var(--border-sand)]">
                          <Mail className="h-2.5 w-2.5 text-[var(--color-primary)]" aria-hidden="true" />
                          {t.watch.notifyEmail}
                        </span>
                      )}
                      {w.notify_whatsapp && (
                        <span className="inline-flex items-center gap-1 rounded bg-[var(--bg-surface)] px-1.5 py-0.5 border border-[var(--border-sand)]">
                          <MessageCircle className="h-2.5 w-2.5 text-[var(--color-primary)]" aria-hidden="true" />
                          {t.watch.notifyWhatsapp}
                        </span>
                      )}
                      {w.last_etag && (
                        <span className="rounded bg-[var(--bg-surface)] px-1.5 py-0.5 font-mono-code border border-[var(--border-sand)]">
                          ETag
                        </span>
                      )}
                    </div>
                  </div>
                </div>

                {/* Error / Deletion / Backoff detail */}
                {w.last_error && (
                  <p className="mt-2 rounded-[10px] border border-[var(--color-alert)]/35 bg-[var(--color-alert-soft)] px-3 py-1.5 text-xs text-[var(--color-alert)]" dir="auto">
                    {w.last_error}
                  </p>
                )}

                {/* Immediate Check Outcome Feedback */}
                {feedback && (
                  <div
                    role="status"
                    className="mt-2 flex items-start gap-2 rounded-[10px] border border-[var(--color-gold)]/50 bg-[var(--color-gold-soft)] px-3 py-2 text-xs text-[var(--text-primary)]"
                  >
                    <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[var(--color-primary)]" aria-hidden="true" />
                    <div>
                      <p className="font-semibold">{formatOutcomeFeedback(feedback.outcome)}</p>
                      {feedback.notes[0] && (
                        <p className="mt-0.5 text-[11px] text-[var(--text-secondary)]" dir="auto">
                          {feedback.notes[0]}
                        </p>
                      )}
                    </div>
                  </div>
                )}

                {/* Actions Row */}
                <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-[var(--border-sand)] pt-2.5 text-xs">
                  <div className="flex flex-wrap items-center gap-2">
                    {w.investigation_id && (
                      <button
                        type="button"
                        onClick={() =>
                          void onOpenInvestigation(
                            w.investigation_id as string,
                            w.change_count > 0 || w.cosmetic_change_count > 0 ? "comparison" : "results"
                          )
                        }
                        className="inline-flex min-h-[44px] sm:min-h-[34px] items-center gap-1.5 rounded-[9px] bg-[var(--color-primary)] px-3 py-1.5 font-semibold text-[var(--color-primary-contrast)] hover:opacity-90 cursor-pointer"
                      >
                        <span>
                          {w.change_count > 0 ? t.watch.openComparison : t.watch.openTrace}
                        </span>
                      </button>
                    )}

                    <button
                      type="button"
                      onClick={() => void handleToggleAlerts(w.watch_id)}
                      aria-expanded={Boolean(notifDrawer)}
                      className="inline-flex min-h-[44px] sm:min-h-[34px] items-center gap-1.5 rounded-[9px] border border-[var(--border-sand)] bg-[var(--bg-surface)] px-3 py-1.5 font-semibold text-[var(--text-primary)] hover:border-[var(--color-gold)] cursor-pointer"
                    >
                      <Bell className="h-3.5 w-3.5 text-[var(--color-gold-text)]" aria-hidden="true" />
                      <span>{notifDrawer ? t.watch.hideAlerts : t.watch.alertsLog}</span>
                    </button>

                    <button
                      type="button"
                      disabled={w.status === "deleted"}
                      onClick={() => void onTogglePause(w)}
                      className="inline-flex min-h-[44px] sm:min-h-[34px] items-center gap-1.5 rounded-[9px] border border-[var(--border-sand)] bg-[var(--bg-surface)] px-3 py-1.5 font-medium text-[var(--text-secondary)] hover:text-[var(--text-primary)] disabled:opacity-40 cursor-pointer"
                    >
                      {w.status === "paused" ? (
                        <>
                          <PlayCircle className="h-3.5 w-3.5" aria-hidden="true" />
                          <span>{t.watch.resume}</span>
                        </>
                      ) : (
                        <>
                          <PauseCircle className="h-3.5 w-3.5" aria-hidden="true" />
                          <span>{t.watch.pause}</span>
                        </>
                      )}
                    </button>
                  </div>

                  <button
                    type="button"
                    disabled={unwatchingId === w.watch_id}
                    onClick={async () => {
                      setUnwatchingId(w.watch_id);
                      try {
                        await onUnwatch(w.watch_id);
                      } finally {
                        setUnwatchingId(null);
                      }
                    }}
                    className="inline-flex min-h-[44px] sm:min-h-[34px] items-center gap-1.5 rounded-[9px] px-3 py-1.5 font-semibold text-[var(--color-alert)] hover:bg-[var(--color-alert-soft)] cursor-pointer"
                  >
                    <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>{t.watch.unwatch}</span>
                  </button>
                </div>

                {/* Expandable Notification Dispatch Log Drawer */}
                {notifDrawer && (
                  <div className="mt-3 rounded-[12px] border border-[var(--border-sand)] bg-[var(--bg-elevated)] p-3 text-xs space-y-2.5">
                    {notifDrawer === "loading" ? (
                      <div className="flex items-center gap-2 text-[var(--text-secondary)]">
                        <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                        <span>{isAr ? "جارٍ تحميل التنبيهات..." : "Loading alerts..."}</span>
                      </div>
                    ) : notifDrawer.length === 0 ? (
                      <p className="text-[var(--text-secondary)]">{t.watch.noAlertsYet}</p>
                    ) : (
                      notifDrawer.map((n) => (
                        <div
                          key={n.notification_id}
                          className="rounded-[10px] border border-[var(--border-sand)] bg-[var(--bg-surface)] p-3 space-y-2"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="inline-flex items-center gap-1.5 font-bold text-[var(--text-primary)]">
                              {n.channel === "email" ? (
                                <Mail className="h-3.5 w-3.5 text-[var(--color-primary)]" aria-hidden="true" />
                              ) : (
                                <MessageCircle className="h-3.5 w-3.5 text-[var(--color-primary)]" aria-hidden="true" />
                              )}
                              <span className="uppercase">{n.channel}</span>
                              <span className="font-mono-code text-[11px] font-normal text-[var(--text-muted)]">
                                → <bdi dir="ltr">{n.recipient}</bdi>
                              </span>
                            </span>
                            <span className="rounded-full bg-[var(--bg-subtle)] px-2 py-0.5 text-[10px] font-semibold text-[var(--text-secondary)]">
                              {n.delivery_status === "sent"
                                ? t.watch.deliverySent
                                : n.delivery_status === "failed"
                                  ? t.watch.deliveryFailed
                                  : t.watch.deliveryRecorded}
                            </span>
                          </div>
                          {n.subject && (
                            <p className="font-semibold text-[var(--text-primary)]" dir="auto">
                              {n.subject}
                            </p>
                          )}
                          <pre
                            dir="auto"
                            className="whitespace-pre-wrap break-words rounded-[8px] border border-[var(--border-sand)] bg-[var(--bg-subtle)]/70 p-2.5 font-sans text-[11px] leading-relaxed text-[var(--text-primary)]"
                          >
                            {n.message_text}
                          </pre>
                          <div className="flex flex-wrap items-center gap-3 text-[11px]">
                            <a
                              href={n.comparison_url}
                              className="inline-flex min-h-[44px] sm:min-h-[32px] items-center gap-1 font-semibold text-[var(--color-primary)] hover:underline"
                            >
                              <span>{t.watch.openComparison}</span>
                              <ExternalLink className="h-3 w-3" aria-hidden="true" />
                            </a>
                            <a
                              href={n.unwatch_url}
                              className="inline-flex min-h-[44px] sm:min-h-[32px] items-center gap-1 font-semibold text-[var(--color-alert)] hover:underline"
                            >
                              <span>{t.watch.oneClickUnwatch}</span>
                            </a>
                          </div>
                        </div>
                      ))
                    )}
                  </div>
                )}
              </article>
            );
          })}
        </div>
      )}
    </section>
  );
}
