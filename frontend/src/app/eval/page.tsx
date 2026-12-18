"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import { EvalPanel } from "@/components/EvalAndDiagnostics";
import { LangSwitch } from "@/components/LangSwitch";
import { ThemeSwitch } from "@/components/ThemeSwitch";
import { dictionaries, NumeralMode, ThemeMode } from "@/i18n";
import { UILanguage } from "@/lib/types";

export default function EvalRoutePage() {
  const [lang, setLang] = useState<UILanguage>("en");
  const [theme, setTheme] = useState<ThemeMode>("light");
  const [numerals, setNumerals] = useState<NumeralMode>("western");
  const t = dictionaries[lang];

  useEffect(() => {
    try {
      const savedLang = window.localStorage.getItem("athar_lang");
      const savedTheme = window.localStorage.getItem("athar_theme");
      const savedNum = window.localStorage.getItem("athar_numerals");
      if (savedLang === "ar" || savedLang === "en") setLang(savedLang);
      if (savedTheme === "dark" || savedTheme === "light") setTheme(savedTheme);
      if (savedNum === "western" || savedNum === "arabic-indic") setNumerals(savedNum);
    } catch {
      // ignore storage errors
    }
  }, []);

  useEffect(() => {
    document.documentElement.dir = lang === "ar" ? "rtl" : "ltr";
    document.documentElement.lang = lang;
    document.cookie = `athar_lang=${lang}; path=/; max-age=31536000; SameSite=Lax`;
    try {
      window.localStorage.setItem("athar_lang", lang);
    } catch {
      // ignore
    }
  }, [lang]);

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    document.cookie = `athar_theme=${theme}; path=/; max-age=31536000; SameSite=Lax`;
    try {
      window.localStorage.setItem("athar_theme", theme);
    } catch {
      // ignore
    }
  }, [theme]);

  return (
    <div className={`min-h-screen ${lang === "ar" ? "font-arabic" : "font-latin"}`}>
      <header className="border-b border-[var(--border-sand)] bg-[var(--bg-canvas)]/90 backdrop-blur-md">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-4 py-3 sm:px-6">
          <div className="flex items-center gap-3">
            <Link
              href="/"
              className="inline-flex min-h-[40px] items-center gap-1.5 rounded-[10px] border border-[var(--border-sand)] bg-[var(--bg-surface)] px-3.5 py-2 text-xs font-semibold text-[var(--text-primary)] hover:border-[var(--color-primary)]"
            >
              <ArrowLeft className="h-3.5 w-3.5 rtl:-scale-x-100" />
              <span>{t.nav.backHome}</span>
            </Link>
            <span className="font-display text-base font-bold text-[var(--text-primary)]">
              {t.brand.name} · {t.brand.arabicName}
            </span>
          </div>
          <div className="flex items-center gap-2">
            <ThemeSwitch
              theme={theme}
              lang={lang}
              onToggle={() => setTheme((prev) => (prev === "light" ? "dark" : "light"))}
            />
            <LangSwitch lang={lang} onChange={setLang} />
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-4 py-6 sm:px-6">
        <EvalPanel lang={lang} numerals={numerals} />
      </main>
    </div>
  );
}
