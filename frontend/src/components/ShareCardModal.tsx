"use client";

import { useEffect, useState } from "react";
import { Check, Copy, Download, Image as ImageIcon, Loader2, Share2, X } from "lucide-react";
import { SaduEdgeTrim } from "@/components/SaduPatterns";
import { dictionaries } from "@/i18n";
import { atharApi } from "@/lib/atharApi";
import { ShareCardMeta, UILanguage } from "@/lib/types";

interface ShareCardModalProps {
  investigationId: string;
  uiLang: UILanguage;
  open: boolean;
  onClose: () => void;
}

/**
 * Accessible Share Card modal previewing server-rendered 1080x1350 & 1200x630 PNG cards
 * in Arabic or English, with WCAG alt text, deep link copy, and PNG download.
 */
export function ShareCardModal({
  investigationId,
  uiLang,
  open,
  onClose,
}: ShareCardModalProps) {
  const t = dictionaries[uiLang];
  const [cardLang, setCardLang] = useState<UILanguage>(uiLang);
  const [activeFmt, setActiveFmt] = useState<"card" | "og">("card");
  const [meta, setMeta] = useState<ShareCardMeta | null>(null);
  const [loading, setLoading] = useState(false);
  const [imgLoaded, setImgLoaded] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const [copiedLink, setCopiedLink] = useState(false);
  const [copiedAlt, setCopiedAlt] = useState(false);

  useEffect(() => {
    setCardLang(uiLang);
  }, [uiLang]);

  useEffect(() => {
    if (!open || !investigationId) return;
    let cancelled = false;
    const controller = new AbortController();
    setLoading(true);
    setErrorMsg("");

    atharApi
      .getShareCardMeta(investigationId, cardLang, controller.signal)
      .then((res) => {
        if (!cancelled) setMeta(res);
      })
      .catch((err) => {
        if (!cancelled && !(err instanceof DOMException && err.name === "AbortError")) {
          setErrorMsg(err instanceof Error ? err.message : t.share.error);
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
      controller.abort();
    };
  }, [open, investigationId, cardLang, t.share.error]);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, onClose]);

  useEffect(() => {
    setImgLoaded(false);
  }, [activeFmt, cardLang, investigationId, open]);

  if (!open) return null;

  const previewUrl = atharApi.getShareCardPngUrl(investigationId, activeFmt, cardLang, false);
  const downloadCardUrl = atharApi.getShareCardPngUrl(investigationId, "card", cardLang, true);
  const downloadOgUrl = atharApi.getShareCardPngUrl(investigationId, "og", cardLang, true);

  const fallbackShareUrl =
    typeof window !== "undefined"
      ? `${window.location.origin}/?id=${encodeURIComponent(investigationId)}&screen=results`
      : `/?id=${encodeURIComponent(investigationId)}&screen=results`;
  const shareUrl = meta?.share_url || fallbackShareUrl;
  const altText =
    meta?.alt_text ||
    (cardLang === "ar"
      ? "بطاقة سجل النسخ من منصة أثر مع النسيج الزمني ورمز QR"
      : "ATHAR AI Version history card with woven timeline and deep-link QR");

  const copyText = async (val: string, kind: "link" | "alt") => {
    try {
      await navigator.clipboard.writeText(val);
      if (kind === "link") {
        setCopiedLink(true);
        setTimeout(() => setCopiedLink(false), 2000);
      } else {
        setCopiedAlt(true);
        setTimeout(() => setCopiedAlt(false), 2000);
      }
    } catch {
      // ignore clipboard restrictions
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-[#14213D]/65 p-3 sm:p-5 backdrop-blur-xs"
      role="dialog"
      aria-modal="true"
      aria-labelledby="athar-share-modal-title"
    >
      <div className="athar-card relative flex max-h-[92vh] w-full max-w-2xl flex-col overflow-hidden bg-[var(--bg-canvas)] shadow-xl">
        <SaduEdgeTrim />

        {/* Header */}
        <div className="flex items-start justify-between gap-3 border-b border-[var(--border-sand)] px-4 pt-5 pb-3 sm:px-6">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <Share2 className="h-4 w-4 text-[var(--color-primary)] shrink-0" aria-hidden="true" />
              <h3
                id="athar-share-modal-title"
                className="font-display text-lg font-bold text-[var(--text-primary)]"
              >
                {t.share.modalTitle}
              </h3>
              <span className="rounded-full border border-[var(--color-primary)]/40 bg-[var(--color-primary-soft)] px-2.5 py-0.5 text-[11px] font-semibold text-[var(--color-primary)]">
                {t.share.versionHistoryLabel}
              </span>
            </div>
            <p className="mt-1 text-xs text-[var(--text-secondary)]">{t.share.modalSubtitle}</p>
          </div>

          <button
            type="button"
            onClick={onClose}
            aria-label={t.share.close}
            className="inline-flex min-h-[44px] min-w-[44px] shrink-0 items-center justify-center rounded-[10px] border border-[var(--border-sand)] bg-[var(--bg-surface)] text-[var(--text-secondary)] hover:text-[var(--text-primary)] cursor-pointer"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>

        {/* Scrollable Body */}
        <div className="flex-1 overflow-y-auto px-4 py-4 sm:px-6 space-y-4">
          {/* Card Language + Format Switchers */}
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
            <div
              role="group"
              aria-label="Card language"
              className="inline-flex rounded-[10px] border border-[var(--border-sand)] bg-[var(--bg-surface)] p-1 font-semibold"
            >
              {(
                [
                  ["en", t.share.langEn],
                  ["ar", t.share.langAr],
                ] as const
              ).map(([code, label]) => (
                <button
                  key={code}
                  type="button"
                  onClick={() => setCardLang(code)}
                  aria-pressed={cardLang === code}
                  className={`min-h-[44px] sm:min-h-[34px] rounded-[8px] px-3 py-1 transition cursor-pointer ${
                    cardLang === code
                      ? "bg-[var(--color-primary)] text-[var(--color-primary-contrast)]"
                      : "text-[var(--text-secondary)]"
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>

            <div
              role="group"
              aria-label="Card size"
              className="inline-flex rounded-[10px] border border-[var(--border-sand)] bg-[var(--bg-surface)] p-1 font-semibold"
            >
              {(
                [
                  ["card", t.share.cardTab],
                  ["og", t.share.ogTab],
                ] as const
              ).map(([fmtKey, label]) => (
                <button
                  key={fmtKey}
                  type="button"
                  onClick={() => setActiveFmt(fmtKey)}
                  aria-pressed={activeFmt === fmtKey}
                  className={`min-h-[44px] sm:min-h-[34px] rounded-[8px] px-3 py-1 transition cursor-pointer ${
                    activeFmt === fmtKey
                      ? "bg-[var(--text-primary)] text-[var(--bg-canvas)]"
                      : "text-[var(--text-secondary)]"
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>

          {errorMsg && (
            <p
              role="alert"
              className="rounded-[10px] border border-[var(--color-alert)]/40 bg-[var(--color-alert-soft)] px-3 py-2 text-xs text-[var(--color-alert)]"
            >
              {errorMsg}
            </p>
          )}

          {/* Live Server-Rendered PNG Preview */}
          <div className="relative flex min-h-[260px] items-center justify-center rounded-[14px] border border-[var(--border-sand)] bg-[var(--bg-surface)] p-3">
            {(!imgLoaded || loading) && (
              <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 text-xs text-[var(--text-secondary)]">
                <Loader2 className="h-5 w-5 animate-spin text-[var(--color-primary)]" aria-hidden="true" />
                <span>{t.share.loading}</span>
              </div>
            )}
            <img
              src={previewUrl}
              alt={altText}
              onLoad={() => setImgLoaded(true)}
              className={`max-h-[440px] w-auto rounded-[10px] border border-[var(--border-sand)] object-contain transition-opacity ${
                imgLoaded ? "opacity-100" : "opacity-0"
              }`}
            />
          </div>

          {/* Alt Text Display + Copy Controls */}
          <div className="rounded-[12px] border border-[var(--border-sand)] bg-[var(--bg-surface)] p-3 text-xs space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="inline-flex items-center gap-1.5 font-semibold text-[var(--text-primary)]">
                <ImageIcon className="h-3.5 w-3.5 text-[var(--color-gold-text)]" aria-hidden="true" />
                <span>{t.share.altTextHeading}</span>
              </span>
              <button
                type="button"
                onClick={() => void copyText(altText, "alt")}
                className="inline-flex min-h-[44px] sm:min-h-[32px] items-center gap-1.5 rounded-[8px] border border-[var(--border-sand)] bg-[var(--bg-subtle)] px-2.5 py-1 font-semibold text-[var(--text-primary)] hover:border-[var(--color-primary)] cursor-pointer"
              >
                {copiedAlt ? <Check className="h-3.5 w-3.5 text-[var(--color-primary)]" /> : <Copy className="h-3.5 w-3.5" />}
                <span>{copiedAlt ? t.share.copied : t.share.copyAlt}</span>
              </button>
            </div>
            <p className="text-[11px] leading-relaxed text-[var(--text-secondary)]" dir="auto">
              {altText}
            </p>
          </div>
        </div>

        {/* Download & Copy Footer Actions */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[var(--border-sand)] bg-[var(--bg-surface)] px-4 py-3 text-xs sm:px-6">
          <button
            type="button"
            onClick={() => void copyText(shareUrl, "link")}
            className="inline-flex min-h-[44px] sm:min-h-[38px] items-center gap-1.5 rounded-[10px] border border-[var(--border-sand)] bg-[var(--bg-elevated)] px-3.5 py-1.5 font-semibold text-[var(--text-primary)] hover:border-[var(--color-primary)] cursor-pointer"
          >
            {copiedLink ? <Check className="h-3.5 w-3.5 text-[var(--color-primary)]" /> : <Copy className="h-3.5 w-3.5" />}
            <span>{copiedLink ? t.share.copied : t.share.copyLink}</span>
          </button>

          <div className="flex flex-wrap items-center gap-2">
            <a
              href={downloadOgUrl}
              download={`athar-preview-1200x630-${investigationId}-${cardLang}.png`}
              className="inline-flex min-h-[44px] sm:min-h-[38px] items-center gap-1.5 rounded-[10px] border border-[var(--color-gold)]/75 bg-[var(--color-gold-soft)] px-3.5 py-1.5 font-semibold text-[var(--text-primary)] hover:border-[var(--color-gold)]"
            >
              <Download className="h-3.5 w-3.5 text-[var(--color-gold-text)]" aria-hidden="true" />
              <span>{t.share.downloadOg}</span>
            </a>

            <a
              href={downloadCardUrl}
              download={`athar-card-1080x1350-${investigationId}-${cardLang}.png`}
              className="inline-flex min-h-[44px] sm:min-h-[38px] items-center gap-1.5 rounded-[10px] bg-[var(--color-primary)] px-4 py-1.5 font-semibold text-[var(--color-primary-contrast)] hover:opacity-90"
            >
              <Download className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{t.share.downloadCard}</span>
            </a>
          </div>
        </div>
      </div>
    </div>
  );
}
