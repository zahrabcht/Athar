"use client";

import { useState } from "react";
import {
  Bell,
  BellRing,
  CheckCircle2,
  Eye,
  Loader2,
  Mail,
  MessageCircle,
  ShieldCheck,
  X,
} from "lucide-react";
import { dictionaries, formatDigits, NumeralMode } from "@/i18n";
import {
  UILanguage,
  WatchCreateParams,
  WatchRecord,
} from "@/lib/types";

export interface WatchSetupFormProps {
  lang: UILanguage;
  numerals: NumeralMode;
  initialUrl?: string;
  initialTitle?: string;
  investigationId?: string | null;
  lockUrl?: boolean;
  existingWatch?: WatchRecord | null;
  activeCount: number;
  maxPerUser: number;
  onSubmit: (params: WatchCreateParams) => Promise<WatchRecord>;
  onCancel?: () => void;
  onSuccess?: (watch: WatchRecord) => void;
}

const INTERVAL_OPTIONS = [15, 30, 60, 360, 1440];

export function WatchSetupForm({
  lang,
  numerals,
  initialUrl = "",
  initialTitle = "",
  investigationId = null,
  lockUrl = false,
  existingWatch = null,
  activeCount,
  maxPerUser,
  onSubmit,
  onCancel,
  onSuccess,
}: WatchSetupFormProps) {
  const t = dictionaries[lang];
  const isAr = lang === "ar";
  const [url, setUrl] = useState(existingWatch?.url || initialUrl);
  const [intervalMinutes, setIntervalMinutes] = useState<number>(
    existingWatch?.interval_minutes ?? 30
  );
  const [notifyEmail, setNotifyEmail] = useState<boolean>(existingWatch?.notify_email ?? false);
  const [emailAddress, setEmailAddress] = useState<string>(existingWatch?.email_address ?? "");
  const [notifyWhatsapp, setNotifyWhatsapp] = useState<boolean>(
    existingWatch?.notify_whatsapp ?? false
  );
  const [whatsappNumber, setWhatsappNumber] = useState<string>(
    existingWatch?.whatsapp_number ?? ""
  );
  const [includeCosmetic, setIncludeCosmetic] = useState<boolean>(
    existingWatch?.include_cosmetic ?? false
  );
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");

  const formatIntervalLabel = (mins: number): string => {
    if (mins < 60) {
      return `${t.watch.intervalEvery} ${formatDigits(mins, numerals)} ${t.watch.minutesUnit}`;
    }
    const hrs = Math.round(mins / 60);
    return `${t.watch.intervalEvery} ${formatDigits(hrs, numerals)} ${t.watch.hoursUnit}`;
  };

  const handleFormSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg("");
    const trimmedUrl = url.trim();
    if (!/^https?:\/\/.+/i.test(trimmedUrl)) {
      setErrorMsg(
        isAr
          ? "يرجى إدخال رابط يبدأ بـ http:// أو https://."
          : "Enter a valid article URL starting with http:// or https://."
      );
      return;
    }
    if (notifyEmail && (!emailAddress.includes("@") || !emailAddress.split("@")[1]?.includes("."))) {
      setErrorMsg(
        isAr
          ? "يرجى إدخال بريد إلكتروني صحيح لتفعيل تنبيهات البريد."
          : "Enter a valid email address for email alerts."
      );
      return;
    }
    if (notifyWhatsapp && whatsappNumber.replace(/\D/g, "").length < 8) {
      setErrorMsg(
        isAr
          ? "يرجى إدخال رقم واتساب دولي صحيح (مثل ‎+9665...)."
          : "Enter a valid international WhatsApp number (e.g. +9665...)."
      );
      return;
    }

    setSubmitting(true);
    try {
      const saved = await onSubmit({
        url: trimmedUrl,
        title: initialTitle,
        investigation_id: investigationId,
        interval_minutes: intervalMinutes,
        ui_language: lang,
        notify_email: notifyEmail,
        email_address: emailAddress.trim(),
        notify_whatsapp: notifyWhatsapp,
        whatsapp_number: whatsappNumber.trim(),
        include_cosmetic: includeCosmetic,
      });
      onSuccess?.(saved);
    } catch (err) {
      setErrorMsg(
        err instanceof Error
          ? err.message
          : isAr
            ? "تعذّر حفظ مراقبة القصة."
            : "Could not save story watch."
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <form
      onSubmit={handleFormSubmit}
      className="space-y-3.5 rounded-[14px] border border-[var(--border-strong)] bg-[var(--bg-surface)] p-4 text-xs shadow-sm"
    >
      <div className="flex items-start justify-between gap-2">
        <div className="flex items-center gap-2">
          <BellRing className="h-4 w-4 text-[var(--color-primary)] shrink-0" aria-hidden="true" />
          <div>
            <p className="font-display text-sm font-bold text-[var(--text-primary)]">
              {existingWatch ? t.watch.savePreferences : t.watch.watchStory}
            </p>
            <p className="text-[11px] text-[var(--text-secondary)]">
              {t.watch.slotsLabel}:{" "}
              <span className="font-mono-code font-semibold text-[var(--text-primary)]">
                {formatDigits(activeCount, numerals)} / {formatDigits(maxPerUser, numerals)}
              </span>
            </p>
          </div>
        </div>
        {onCancel && (
          <button
            type="button"
            onClick={onCancel}
            aria-label={t.watch.cancel}
            className="inline-flex min-h-[44px] min-w-[44px] sm:min-h-[34px] sm:min-w-[34px] items-center justify-center rounded-[10px] border border-[var(--border-sand)] bg-[var(--bg-subtle)] text-[var(--text-secondary)] hover:text-[var(--text-primary)] cursor-pointer"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        )}
      </div>

      {/* Article URL */}
      <div>
        <label
          htmlFor="athar-watch-url"
          className="mb-1 block font-semibold text-[var(--text-primary)]"
        >
          {t.watch.urlLabel}
        </label>
        <input
          id="athar-watch-url"
          type="url"
          dir="ltr"
          readOnly={lockUrl}
          value={url}
          onChange={(e) => setUrl(e.target.value)}
          placeholder={t.watch.urlPlaceholder}
          className={`w-full min-h-[44px] sm:min-h-[38px] rounded-[10px] border border-[var(--border-sand)] px-3 py-2 font-mono-code text-xs text-[var(--text-primary)] ${
            lockUrl ? "bg-[var(--bg-subtle)] opacity-90" : "bg-[var(--bg-elevated)]"
          }`}
        />
      </div>

      {/* Check Interval + Email + WhatsApp grid */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <div>
          <label
            htmlFor="athar-watch-interval"
            className="mb-1 block font-semibold text-[var(--text-primary)]"
          >
            {t.watch.intervalLabel}
          </label>
          <select
            id="athar-watch-interval"
            value={intervalMinutes}
            onChange={(e) => setIntervalMinutes(Number(e.target.value))}
            className="w-full min-h-[44px] sm:min-h-[38px] rounded-[10px] border border-[var(--border-sand)] bg-[var(--bg-elevated)] px-2.5 py-1.5 text-xs font-medium text-[var(--text-primary)]"
          >
            {INTERVAL_OPTIONS.map((m) => (
              <option key={m} value={m}>
                {formatIntervalLabel(m)}
              </option>
            ))}
          </select>
        </div>

        {/* Email opt-in */}
        <div className="space-y-1.5">
          <label className="inline-flex min-h-[44px] sm:min-h-[24px] items-center gap-2 font-semibold text-[var(--text-primary)] cursor-pointer">
            <input
              type="checkbox"
              checked={notifyEmail}
              onChange={(e) => setNotifyEmail(e.target.checked)}
              className="h-4 w-4 accent-[var(--color-primary)]"
            />
            <Mail className="h-3.5 w-3.5 text-[var(--color-primary)]" aria-hidden="true" />
            <span>{t.watch.notifyEmail}</span>
          </label>
          {notifyEmail && (
            <input
              type="email"
              dir="ltr"
              value={emailAddress}
              onChange={(e) => setEmailAddress(e.target.value)}
              placeholder={t.watch.emailPlaceholder}
              aria-label={t.watch.notifyEmail}
              className="w-full min-h-[44px] sm:min-h-[38px] rounded-[10px] border border-[var(--border-sand)] bg-[var(--bg-elevated)] px-3 py-1.5 font-mono-code text-xs text-[var(--text-primary)]"
            />
          )}
        </div>

        {/* WhatsApp opt-in */}
        <div className="space-y-1.5">
          <label className="inline-flex min-h-[44px] sm:min-h-[24px] items-center gap-2 font-semibold text-[var(--text-primary)] cursor-pointer">
            <input
              type="checkbox"
              checked={notifyWhatsapp}
              onChange={(e) => setNotifyWhatsapp(e.target.checked)}
              className="h-4 w-4 accent-[var(--color-primary)]"
            />
            <MessageCircle className="h-3.5 w-3.5 text-[var(--color-primary)]" aria-hidden="true" />
            <span>{t.watch.notifyWhatsapp}</span>
          </label>
          {notifyWhatsapp && (
            <input
              type="tel"
              dir="ltr"
              value={whatsappNumber}
              onChange={(e) => setWhatsappNumber(e.target.value)}
              placeholder={t.watch.whatsappPlaceholder}
              aria-label={t.watch.notifyWhatsapp}
              className="w-full min-h-[44px] sm:min-h-[38px] rounded-[10px] border border-[var(--border-sand)] bg-[var(--bg-elevated)] px-3 py-1.5 font-mono-code text-xs text-[var(--text-primary)]"
            />
          )}
        </div>
      </div>

      {/* Cosmetic / typo opt-in */}
      <label className="flex min-h-[44px] sm:min-h-[30px] items-start gap-2 rounded-[10px] border border-[var(--border-sand)] bg-[var(--bg-subtle)]/75 px-3 py-2 text-[var(--text-secondary)] cursor-pointer">
        <input
          type="checkbox"
          checked={includeCosmetic}
          onChange={(e) => setIncludeCosmetic(e.target.checked)}
          className="mt-0.5 h-4 w-4 shrink-0 accent-[var(--color-primary)]"
        />
        <span>{t.watch.includeCosmetic}</span>
      </label>

      {errorMsg && (
        <p
          role="alert"
          className="rounded-[10px] border border-[var(--color-alert)]/40 bg-[var(--color-alert-soft)] px-3 py-2 font-medium text-[var(--color-alert)]"
        >
          {errorMsg}
        </p>
      )}

      <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
        <span className="inline-flex items-center gap-1.5 text-[11px] text-[var(--text-muted)]">
          <ShieldCheck className="h-3.5 w-3.5 text-[var(--color-primary)] shrink-0" aria-hidden="true" />
          <span>{t.watch.limitNote}</span>
        </span>

        <button
          type="submit"
          disabled={submitting}
          className="inline-flex min-h-[44px] sm:min-h-[38px] items-center gap-1.5 rounded-[10px] bg-[var(--color-primary)] px-4 py-2 text-xs font-semibold text-[var(--color-primary-contrast)] hover:opacity-90 disabled:opacity-50 cursor-pointer"
        >
          {submitting ? (
            <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
          ) : (
            <Bell className="h-3.5 w-3.5" aria-hidden="true" />
          )}
          <span>{existingWatch ? t.watch.savePreferences : t.watch.startWatching}</span>
        </button>
      </div>
    </form>
  );
}

interface WatchStoryControlProps {
  lang: UILanguage;
  numerals: NumeralMode;
  targetUrl: string | null;
  title?: string;
  investigationId?: string | null;
  isDemo?: boolean;
  existingWatch?: WatchRecord | null;
  activeCount: number;
  maxPerUser: number;
  onSaveWatch: (params: WatchCreateParams) => Promise<WatchRecord>;
  onOpenWatching: () => void;
}

/**
 * Compact "Watch this story" button + inline configuration drawer embedded in Results & Comparison.
 */
export function WatchStoryControl({
  lang,
  numerals,
  targetUrl,
  title = "",
  investigationId = null,
  isDemo = false,
  existingWatch = null,
  activeCount,
  maxPerUser,
  onSaveWatch,
  onOpenWatching,
}: WatchStoryControlProps) {
  const t = dictionaries[lang];
  const [open, setOpen] = useState(false);
  const [justSaved, setJustSaved] = useState(false);

  if (!targetUrl || !/^https?:\/\//i.test(targetUrl)) {
    return null;
  }

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-[12px] border border-[var(--border-sand)] bg-[var(--bg-subtle)]/75 px-3.5 py-2 text-xs">
        <div className="flex flex-wrap items-center gap-2 min-w-0">
          {existingWatch ? (
            <span className="inline-flex items-center gap-1.5 font-semibold text-[var(--color-primary)]">
              <Eye className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              <span>
                {t.watch.watchingStory} ·{" "}
                {formatDigits(existingWatch.change_count, numerals)} {t.hero.shiftsWord}
              </span>
            </span>
          ) : (
            <span className="inline-flex items-center gap-1.5 text-[var(--text-secondary)]">
              <Bell className="h-3.5 w-3.5 text-[var(--color-gold-text)] shrink-0" aria-hidden="true" />
              <span>
                {isDemo ? t.watch.demoDisabledNote : t.watch.limitNote}
              </span>
            </span>
          )}
          {justSaved && (
            <span className="inline-flex items-center gap-1 rounded-full bg-[var(--color-primary-soft)] px-2.5 py-0.5 text-[11px] font-semibold text-[var(--color-primary)]">
              <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
              {t.watch.watchingStory}
            </span>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {existingWatch && (
            <button
              type="button"
              onClick={onOpenWatching}
              className="inline-flex min-h-[44px] sm:min-h-[34px] items-center gap-1.5 rounded-[10px] border border-[var(--border-sand)] bg-[var(--bg-surface)] px-3 py-1.5 font-semibold text-[var(--text-primary)] hover:border-[var(--color-primary)] cursor-pointer"
            >
              <span>{t.nav.watching}</span>
            </button>
          )}
          <button
            type="button"
            disabled={isDemo}
            aria-expanded={open}
            onClick={() => {
              setJustSaved(false);
              setOpen((v) => !v);
            }}
            className={`inline-flex min-h-[44px] sm:min-h-[34px] items-center gap-1.5 rounded-[10px] px-3.5 py-1.5 font-semibold transition cursor-pointer disabled:opacity-45 disabled:cursor-not-allowed ${
              existingWatch
                ? "border border-[var(--color-primary)]/50 bg-[var(--color-primary-soft)] text-[var(--color-primary)]"
                : "bg-[var(--color-primary)] text-[var(--color-primary-contrast)] hover:opacity-90"
            }`}
          >
            <Bell className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span>{existingWatch ? t.watch.savePreferences : t.watch.watchStory}</span>
          </button>
        </div>
      </div>

      {open && !isDemo && (
        <WatchSetupForm
          lang={lang}
          numerals={numerals}
          initialUrl={targetUrl}
          initialTitle={title}
          investigationId={investigationId}
          lockUrl
          existingWatch={existingWatch}
          activeCount={activeCount}
          maxPerUser={maxPerUser}
          onSubmit={onSaveWatch}
          onCancel={() => setOpen(false)}
          onSuccess={() => {
            setJustSaved(true);
            setOpen(false);
          }}
        />
      )}
    </div>
  );
}
