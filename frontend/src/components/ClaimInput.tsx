"use client";

import { useEffect, useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import {
  Archive,
  ChevronDown,
  ChevronUp,
  Clock,
  Link2,
  Search,
  Sparkles,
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
import { DesertFootprintsTrail, SaduBackdrop, SaduDivider } from "./SaduPatterns";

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
}: ClaimInputProps) {
  const t = dictionaries[lang];
  const [showCandidates, setShowCandidates] = useState(false);
  const [probe, setProbe] = useState<ArchiveAvailabilityProbe | null>(null);
  const [probing, setProbing] = useState(false);

  const trimmed = inputText.trim();
  const isUrl = /^https?:\/\/.+/i.test(trimmed);

  // Live archive availability check when user pastes a URL
  useEffect(() => {
    if (!isUrl || trimmed.length < 12) {
      setProbe(null);
      return;
    }
    const timer = setTimeout(async () => {
      setProbing(true);
      try {
        const res = await atharApi.probeAvailability(trimmed);
        setProbe(res);
      } catch {
        setProbe(null);
      } finally {
        setProbing(false);
      }
    }, 650);
    return () => clearTimeout(timer);
  }, [trimmed, isUrl]);

  return (
    <div className="space-y-8">
      {/* Hero Card with Sadu Weave & Desert Footprints */}
      <section className="athar-card relative overflow-hidden px-5 py-8 sm:px-10 sm:py-12">
        <SaduBackdrop />
        <DesertFootprintsTrail accelerating={accelerating || isSubmitting} />

        <div className="relative z-10 mx-auto max-w-3xl">
          <div className="mb-3 inline-flex items-center gap-2 rounded-full border border-[var(--color-gold)]/45 bg-[var(--color-gold-soft)] px-3 py-1 text-[11px] font-semibold tracking-wider text-[var(--text-primary)]">
            <span className="h-2 w-2 rotate-45 bg-[var(--color-gold)]" aria-hidden="true" />
            <span>{t.hero.eyebrow}</span>
          </div>

          <h1
            className={`font-display text-2xl font-bold text-[var(--text-primary)] sm:text-4xl ${
              lang === "ar" ? "tracking-normal leading-[1.55]" : "tracking-tight leading-tight"
            }`}
          >
            {t.hero.title}
          </h1>

          <p className="mt-3 max-w-2xl text-sm text-[var(--text-secondary)] sm:text-base">
            {t.hero.subtitle}
          </p>

          {/* Main Command Input */}
          <div className="mt-6 rounded-[16px] border border-[var(--border-strong)] bg-[var(--bg-elevated)] p-3 sm:p-4">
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
                if ((e.metaKey || e.ctrlKey) && e.key === "Enter" && !isSubmitting && trimmed.length >= 3) {
                  onSubmit();
                }
              }}
              placeholder={t.hero.placeholder}
              className="w-full resize-none bg-transparent px-2 py-1 text-base text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:outline-none sm:text-lg"
            />

            <div className="mt-3 flex flex-wrap items-center justify-between gap-3 border-t border-[var(--border-sand)] pt-3">
              <div className="flex flex-wrap items-center gap-2">
                {!isUrl && (
                  <button
                    type="button"
                    onClick={() => setShowCandidates((v) => !v)}
                    className="inline-flex min-h-[44px] sm:min-h-[40px] items-center gap-1.5 rounded-[12px] border border-[var(--border-sand)] bg-[var(--bg-surface)] px-3 py-2 text-xs font-medium text-[var(--text-secondary)] hover:border-[var(--color-gold)] hover:text-[var(--text-primary)] transition cursor-pointer"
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

                <span className="font-mono-code text-[11px] text-[var(--text-muted)]">
                  {formatDigits(inputText.length, numerals)}
                </span>
              </div>

              <button
                type="button"
                disabled={isSubmitting || trimmed.length < 3}
                onClick={onSubmit}
                className="inline-flex min-h-[44px] items-center gap-2 rounded-[12px] bg-[var(--color-primary)] px-6 py-2.5 text-sm font-semibold text-[var(--color-primary-contrast)] hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-45 transition cursor-pointer"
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
                        {formatAtharDate(probe.earliest_capture_iso, lang, calendar, numerals)} →{" "}
                        {formatAtharDate(probe.latest_capture_iso, lang, calendar, numerals)}
                      </span>
                    )}
                  </span>
                ) : (
                  <span className="text-[var(--color-alert)]">
                    {probe?.message || t.hero.probeUnavailable}
                  </span>
                )}
              </div>
              <span className="font-mono-code text-[10px] text-[var(--text-muted)]">
                WAYBACK + MEMENTO
              </span>
            </div>
          )}

          {/* Live real archived presets + Explicit DEMO / تجريبي preview */}
          <div className="mt-5 flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <span className="text-[var(--text-secondary)]">{t.hero.livePresets}:</span>
              {[
                {
                  label: "Saudi Vision 2030 (EN)",
                  url: "https://en.wikipedia.org/wiki/Saudi_Vision_2030",
                },
                {
                  label: "رؤية السعودية 2030 (AR)",
                  url: "https://ar.wikipedia.org/wiki/%D8%B1%D8%A4%D9%8A%D8%A9_%D8%A7%D9%84%D8%B3%D8%B9%D9%88%D8%AF%D9%8A%D8%A9_2030",
                },
              ].map((preset) => (
                <button
                  key={preset.url}
                  type="button"
                  onClick={() => setInputText(preset.url)}
                  className="min-h-[44px] sm:min-h-[38px] rounded-full border border-[var(--border-sand)] bg-[var(--bg-surface)] px-3.5 py-1.5 text-xs font-medium text-[var(--text-primary)] hover:border-[var(--color-primary)] transition cursor-pointer"
                >
                  {preset.label}
                </button>
              ))}
            </div>

            <button
              type="button"
              onClick={onLaunchDemo}
              className="inline-flex min-h-[44px] sm:min-h-[38px] items-center gap-1.5 rounded-full border border-[var(--color-gold)]/65 bg-[var(--color-gold-soft)] px-3.5 py-1.5 text-xs font-semibold text-[var(--text-primary)] hover:border-[var(--color-gold)] transition cursor-pointer"
            >
              <Sparkles className="h-3 w-3 text-[var(--color-gold)]" aria-hidden="true" />
              <span>{t.hero.demoButton}</span>
            </button>
          </div>
        </div>
      </section>

      <SaduDivider />

      {/* Recent Genuine Saved Traces */}
      <section className="mx-auto min-h-[250px] max-w-4xl">
        <div className="mb-3 flex items-center justify-between">
          <h2 className="font-display text-lg font-bold text-[var(--text-primary)]">
            {t.hero.recentTitle}
          </h2>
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
            {history.slice(0, 6).map((item) => (
              <div
                key={item.investigation_id}
                role="button"
                tabIndex={0}
                onClick={() => onSelectSaved(item.investigation_id)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault();
                    onSelectSaved(item.investigation_id);
                  }
                }}
                className="athar-card group flex flex-col justify-between p-4 text-start hover:border-[var(--color-primary)] transition cursor-pointer"
              >
                <div className="flex items-start justify-between gap-2">
                  <p className="line-clamp-2 text-sm font-semibold text-[var(--text-primary)]" dir="auto">
                    {item.title_preview || item.input_text}
                  </p>
                  <button
                    type="button"
                    aria-label="Delete saved investigation"
                    onClick={(e) => {
                      e.stopPropagation();
                      onDeleteSaved(item.investigation_id);
                    }}
                    className="inline-flex min-h-[44px] min-w-[44px] sm:min-h-[36px] sm:min-w-[36px] items-center justify-center rounded p-1 text-[var(--text-muted)] opacity-75 hover:text-[var(--color-alert)] hover:opacity-100 transition cursor-pointer"
                  >
                    <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                  </button>
                </div>

                <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-[var(--border-sand)] pt-2 text-[11px] text-[var(--text-secondary)]">
                  <span className="inline-flex items-center gap-1 font-mono-code">
                    <Clock className="h-3 w-3" aria-hidden="true" />
                    {formatAtharDate(item.created_at, lang, calendar, numerals)}
                  </span>
                  <span>
                    <strong className="text-[var(--color-primary)]">
                      {formatDigits(item.verified_change_count, numerals)}
                    </strong>{" "}
                    / {formatDigits(item.snapshot_count, numerals)}
                  </span>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
