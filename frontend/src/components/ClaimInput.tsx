"use client";

import { useEffect, useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import {
  Archive,
  ChevronDown,
  ChevronUp,
  Clock,
  Compass,
  Link2,
  Search,
  Trash2,
} from "lucide-react";
import {
  CalendarSystem,
  dictionaries,
  formatAtharDate,
  formatDigits,
  NumeralMode,
} from "@/i18n";
import { atharApi } from "@/lib/atharApi";
import {
  ArchiveAvailabilityProbe,
  InvestigationSummary,
  UILanguage,
} from "@/lib/types";
import { DesertFootprintsTrail, SaduBackdrop } from "./SaduPatterns";

interface ClaimInputProps {
  lang: UILanguage;
  calendar: CalendarSystem;
  numerals: NumeralMode;
  inputText: string;
  setInputText: (val: string) => void;
  candidateUrlsText: string;
  setCandidateUrlsText: (val: string) => void;
  isSubmitting: boolean;
  accelerating: boolean;
  history: InvestigationSummary[];
  onSubmit: () => void;
  onSelectSaved: (id: string) => void;
  onDeleteSaved: (id: string) => void;
  onLaunchDemo: () => void;
  isOffline?: boolean;
}

const INVISIBLE_FORMAT_RE = /[\u200B-\u200F\u202A-\u202E\u2066-\u2069\uFEFF]/g;
const MAX_INPUT_CHARS = 12000;

function stripInvisibleChars(val: string): string {
  return val.replace(INVISIBLE_FORMAT_RE, "").trim();
}

/**
 * Hero input screen: Sadu weave & footprints across desert sand leading into verification.
 */
export function ClaimInput({
  lang,
  calendar,
  numerals,
  inputText,
  setInputText,
  candidateUrlsText,
  setCandidateUrlsText,
  isSubmitting,
  accelerating,
  history,
  onSubmit,
  onSelectSaved,
  onDeleteSaved,
  onLaunchDemo,
  isOffline = false,
}: ClaimInputProps) {
  const t = dictionaries[lang];
  const [showCandidates, setShowCandidates] = useState(false);
  const [probe, setProbe] = useState<ArchiveAvailabilityProbe | null>(null);
  const [probing, setProbing] = useState(false);

  const trimmed = stripInvisibleChars(inputText);
  const hasInvisibleOnly = inputText.trim().length > 0 && trimmed.length < 3;
  const isOverLimit = trimmed.length > MAX_INPUT_CHARS;
  const isValidInput = trimmed.length >= 3 && !isOverLimit;
  const isUrl = /^https?:\/\/.+/i.test(trimmed);

  // Abort-safe live archive availability check when user pastes a URL
  useEffect(() => {
    if (!isUrl || trimmed.length < 12 || trimmed.length > 4096 || isOffline) {
      setProbe(null);
      setProbing(false);
      return;
    }
    let cancelled = false;
    const controller = new AbortController();
    const timer = setTimeout(async () => {
      setProbing(true);
      try {
        const res = await atharApi.probeAvailability(trimmed, controller.signal);
        if (!cancelled) setProbe(res);
      } catch {
        if (!cancelled) setProbe(null);
      } finally {
        if (!cancelled) setProbing(false);
      }
    }, 650);
    return () => {
      cancelled = true;
      clearTimeout(timer);
      controller.abort();
    };
  }, [trimmed, isUrl, isOffline]);

  return (
    <div className="space-y-9">
      {/* Open Architectural Editorial Hero (uncluttered canvas with Najdi Sadu ambient weave) */}
      <section className="relative overflow-hidden border-b border-[var(--border-sand)] pb-8 pt-4 sm:pb-10 sm:pt-8">
        <SaduBackdrop />

        <div className="relative z-10 mx-auto max-w-3xl">
          <div className="mb-4 inline-flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.14em] text-[var(--color-gold-text)]">
            <span className="h-2 w-2 rotate-45 bg-[var(--color-gold)]" aria-hidden="true" />
            <span>{t.hero.eyebrow}</span>
          </div>

          <h1
            className={`font-display text-3xl font-bold text-[var(--text-primary)] sm:text-[2.65rem] ${
              lang === "ar" ? "tracking-normal leading-[1.45]" : "tracking-[-0.02em] leading-[1.12]"
            }`}
          >
            {t.hero.title}
          </h1>

          <p className="mt-3.5 max-w-2xl text-sm text-[var(--text-secondary)] sm:text-[17px] sm:leading-[1.65]">
            {t.hero.subtitle}
          </p>

          {/* Elevated Paper Command Bar */}
          <div className="mt-7 rounded-[14px] border border-[var(--border-strong)] bg-[var(--bg-surface)] p-3.5 sm:p-5 transition-colors focus-within:border-[var(--color-gold)]">
            <label htmlFor="athar-claim-input" className="sr-only">
              {t.hero.inputLabel}
            </label>
            <textarea
              id="athar-claim-input"
              rows={3}
              dir="auto"
              value={inputText}
              onChange={(e) => setInputText(e.target.value)}
              onKeyDown={(e) => {
                if ((e.metaKey || e.ctrlKey) && e.key === "Enter" && !isSubmitting && isValidInput) {
                  onSubmit();
                }
              }}
              placeholder={t.hero.placeholder}
              className="w-full resize-none bg-transparent px-1.5 py-1 text-base text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:outline-none sm:text-lg"
            />

            {(isOverLimit || hasInvisibleOnly) && (
              <p className="mt-1.5 px-1.5 text-xs font-medium text-[var(--color-alert)]" role="status">
                {isOverLimit ? t.hero.overLimitHint : t.hero.invisibleOnlyHint}
              </p>
            )}

            <div className="mt-3 flex flex-wrap items-center justify-between gap-3 border-t border-[var(--border-sand)] pt-3.5">
              <div className="flex flex-wrap items-center gap-2">
                {!isUrl && (
                  <button
                    type="button"
                    onClick={() => setShowCandidates((v) => !v)}
                    className="inline-flex min-h-[44px] sm:min-h-[38px] items-center gap-1.5 rounded-[10px] border border-[var(--border-sand)] bg-[var(--bg-subtle)] px-3 py-1.5 text-xs font-medium text-[var(--text-secondary)] hover:border-[var(--color-gold)] hover:text-[var(--text-primary)] transition cursor-pointer"
                  >
                    <Link2 className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>{t.hero.attachUrls}</span>
                    {showCandidates ? (
                      <ChevronUp className="h-3.5 w-3.5" aria-hidden="true" />
                    ) : (
                      <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
                    )}
                  </button>
                )}

                <span
                  className={`font-mono-code tabular-nums text-[11px] ${
                    isOverLimit ? "font-semibold text-[var(--color-alert)]" : "text-[var(--text-muted)]"
                  }`}
                >
                  {formatDigits(trimmed.length, numerals)} / {formatDigits(MAX_INPUT_CHARS, numerals)}
                </span>
              </div>

              <button
                type="button"
                disabled={isSubmitting || !isValidInput}
                onClick={onSubmit}
                className="inline-flex min-h-[44px] items-center gap-2 rounded-[10px] bg-[var(--color-primary)] px-6 py-2.5 text-sm font-semibold text-[var(--color-primary-contrast)] hover:opacity-92 disabled:cursor-not-allowed disabled:opacity-45 transition cursor-pointer"
              >
                <Search className="h-4 w-4" aria-hidden="true" />
                <span>{t.hero.verifyNow}</span>
              </button>
            </div>
          </div>

          {/* Optional candidate URLs drawer for claims */}
          <AnimatePresence>
            {!isUrl && showCandidates && (
              <motion.div
                initial={{ opacity: 0, height: 0 }}
                animate={{ opacity: 1, height: "auto" }}
                exit={{ opacity: 0, height: 0 }}
                className="overflow-hidden"
              >
                <div className="mt-3 rounded-[14px] border border-[var(--border-sand)] bg-[var(--bg-surface)] p-3">
                  <label
                    htmlFor="athar-candidate-urls"
                    className="mb-1.5 block text-xs font-medium text-[var(--text-secondary)]"
                  >
                    {t.hero.candidateLabel}
                  </label>
                  <textarea
                    id="athar-candidate-urls"
                    rows={2}
                    dir="ltr"
                    value={candidateUrlsText}
                    onChange={(e) => setCandidateUrlsText(e.target.value)}
                    placeholder="https://en.wikipedia.org/wiki/Saudi_Vision_2030"
                    className="w-full rounded-[10px] border border-[var(--border-sand)] bg-[var(--bg-elevated)] px-3 py-2 font-mono-code text-xs text-[var(--text-primary)] placeholder:text-[var(--text-muted)]"
                  />
                </div>
              </motion.div>
            )}
          </AnimatePresence>

          {/* Live Archive Probe Status */}
          {(probing || probe) && (
            <div className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-[12px] border border-[var(--border-sand)] bg-[var(--bg-surface)] px-3.5 py-2 text-xs">
              <div className="flex items-center gap-2">
                <Archive
                  className={`h-3.5 w-3.5 ${
                    probe?.available ? "text-[var(--color-primary)]" : "text-[var(--color-gold)]"
                  }`}
                  aria-hidden="true"
                />
                {probing ? (
                  <span className="text-[var(--text-secondary)]">{t.hero.probeChecking}</span>
                ) : probe?.available ? (
                  <span className="font-medium text-[var(--color-primary)]">
                    {t.hero.probeAvailable} ({formatDigits(probe.capture_count, numerals)})
                    {probe.earliest_capture_iso && (
                      <span className="ms-2 font-mono-code text-[11px] text-[var(--text-secondary)]">
                        <bdi>{formatAtharDate(probe.earliest_capture_iso, lang, calendar, numerals)}</bdi>{" "}
                        <span className="inline-block rtl:-scale-x-100" aria-hidden="true">→</span>{" "}
                        <bdi>{formatAtharDate(probe.latest_capture_iso, lang, calendar, numerals)}</bdi>
                      </span>
                    )}
                  </span>
                ) : (
                  <span className="text-[var(--color-alert)]">
                    {probe?.message || t.hero.probeUnavailable}
                  </span>
                )}
              </div>
              <span className="inline-flex items-center gap-1.5 font-mono-code text-[10px] text-[var(--text-muted)]">
                {probe?.available && (
                  <span className="rounded-full bg-[var(--color-primary-soft)] px-2 py-0.5 font-sans text-[11px] font-semibold text-[var(--color-primary)]">
                    {t.hero.probeReady}
                  </span>
                )}
                <span>{t.hero.archiveSources}</span>
              </span>
            </div>
          )}

          {/* Live real archived presets + Explicit DEMO / تجريبي preview */}
          <div className="mt-5 flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <span className="text-[var(--text-secondary)]">{t.hero.livePresets}:</span>
              {[
                {
                  label:
                    lang === "ar"
                      ? "رؤية السعودية 2030 (إنجليزي)"
                      : "Saudi Vision 2030 (EN)",
                  url: "https://en.wikipedia.org/wiki/Saudi_Vision_2030",
                },
                {
                  label:
                    lang === "ar"
                      ? "رؤية السعودية 2030 (عربي)"
                      : "رؤية السعودية 2030 (AR)",
                  url: "https://ar.wikipedia.org/wiki/%D8%B1%D8%A4%D9%8A%D8%A9_%D8%A7%D9%84%D8%B3%D8%B9%D9%88%D8%AF%D9%8A%D8%A9_2030",
                },
              ].map((preset) => (
                <button
                  key={preset.url}
                  type="button"
                  onClick={() => setInputText(preset.url)}
                  className="min-h-[44px] sm:min-h-[36px] rounded-[10px] border border-[var(--border-sand)] bg-[var(--bg-surface)] px-3 py-1.5 text-xs font-medium text-[var(--text-primary)] hover:border-[var(--color-primary)] transition cursor-pointer"
                >
                  {preset.label}
                </button>
              ))}
            </div>

            <button
              type="button"
              onClick={onLaunchDemo}
              className="inline-flex min-h-[44px] sm:min-h-[36px] items-center gap-1.5 rounded-[10px] border border-[var(--color-gold)]/70 bg-[var(--color-gold-soft)] px-3.5 py-1.5 text-xs font-semibold text-[var(--text-primary)] hover:border-[var(--color-gold)] transition cursor-pointer"
            >
              <Compass className="h-3.5 w-3.5 text-[var(--color-gold-text)]" aria-hidden="true" />
              <span>{t.hero.demoButton}</span>
            </button>
          </div>

          <DesertFootprintsTrail accelerating={accelerating || isSubmitting} />
        </div>
      </section>

      {/* Recent Genuine Saved Traces */}
      <section className="mx-auto min-h-[250px] max-w-4xl">
        <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
          <div>
            <h2 className="font-display text-lg font-bold text-[var(--text-primary)]">
              {t.hero.recentTitle}
            </h2>
            <p className="text-xs text-[var(--text-secondary)]">
              {t.hero.recentSubtitle}
            </p>
          </div>
          <span className="font-mono-code text-xs text-[var(--text-muted)]">
            {formatDigits(history.length, numerals)}
          </span>
        </div>

        {history.length === 0 ? (
          <div className="athar-card-subtle px-5 py-6 text-center text-sm text-[var(--text-secondary)]">
            {t.hero.emptyRecent}
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            {[...history]
              .sort((a, b) => {
                const scoreA = a.verified_change_count * 10 + a.snapshot_count;
                const scoreB = b.verified_change_count * 10 + b.snapshot_count;
                if (scoreB !== scoreA) return scoreB - scoreA;
                return b.created_at.localeCompare(a.created_at);
              })
              .slice(0, 6)
              .map((item) => {
                const hasChanges = item.verified_change_count > 0;
                const hasSnaps = item.snapshot_count > 0;
                const statusLabel = hasChanges
                  ? t.hero.statusVerified
                  : hasSnaps
                    ? t.hero.statusArchived
                    : t.hero.statusNoArchives;
                return (
                  <article
                    key={item.investigation_id}
                    className={`athar-card relative group flex flex-col justify-between border-s-2 p-4 text-start hover:border-[var(--color-primary)] focus-within:border-[var(--color-primary)] transition ${
                      hasChanges
                        ? "border-s-[var(--color-gold)]"
                        : hasSnaps
                          ? "border-s-[var(--color-primary)]/45"
                          : "border-s-[var(--border-strong)]"
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <button
                        type="button"
                        data-saved-trace-open=""
                        onClick={() => onSelectSaved(item.investigation_id)}
                        className="min-w-0 flex-1 min-h-[44px] text-start cursor-pointer after:absolute after:inset-0 after:content-[''] focus-visible:outline-none"
                      >
                        <div className="space-y-1.5">
                          <span
                            className={`inline-flex items-center rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                              hasChanges
                                ? "bg-[var(--color-primary-soft)] text-[var(--color-primary)]"
                                : hasSnaps
                                  ? "bg-[var(--color-gold-soft)] text-[var(--color-gold-text)]"
                                  : "bg-[var(--bg-subtle)] text-[var(--text-muted)]"
                            }`}
                          >
                            {statusLabel}
                          </span>
                          <p className="line-clamp-2 text-sm font-semibold text-[var(--text-primary)]" dir="auto">
                            {item.title_preview || item.input_text}
                          </p>
                        </div>
                      </button>
                      <button
                        type="button"
                        aria-label={t.hero.deleteSaved}
                        onClick={() => onDeleteSaved(item.investigation_id)}
                        className="relative z-10 inline-flex min-h-[44px] min-w-[44px] sm:min-h-[36px] sm:min-w-[36px] shrink-0 items-center justify-center rounded p-1 text-[var(--text-muted)] opacity-75 hover:text-[var(--color-alert)] hover:opacity-100 transition cursor-pointer"
                      >
                        <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                      </button>
                    </div>

                    <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-[var(--border-sand)] pt-2 text-[11px] text-[var(--text-secondary)]">
                      <span className="inline-flex items-center gap-1 font-mono-code">
                        <Clock className="h-3 w-3" aria-hidden="true" />
                        {formatAtharDate(item.created_at, lang, calendar, numerals)}
                      </span>
                      <span className="font-medium">
                        <strong className="text-[var(--color-primary)]">
                          {formatDigits(item.verified_change_count, numerals)}
                        </strong>{" "}
                        {t.hero.shiftsWord} · {formatDigits(item.snapshot_count, numerals)} {t.hero.copiesWord}
                      </span>
                    </div>
                  </article>
                );
              })}
          </div>
        )}
      </section>
    </div>
  );
}
