import { cookies } from "next/headers";
import type { Metadata } from "next";
import { parseAtharLang, parseAtharTheme } from "@/lib/prefs";
import "./globals.css";

export const metadata: Metadata = {
  title: "ATHAR AI | أثر — Every story leaves a trace",
  description:
    "Bilingual Arabic & English fact-checking intelligence platform tracing how news stories changed over time.",
  icons: {
    icon: "/icon.svg",
  },
};

export default async function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  const cookieStore = await cookies();
  const initialLang = parseAtharLang(cookieStore.get("athar_lang")?.value);
  const initialTheme = parseAtharTheme(cookieStore.get("athar_theme")?.value);

  return (
    <html
      lang={initialLang}
      dir={initialLang === "ar" ? "rtl" : "ltr"}
      data-theme={initialTheme}
      suppressHydrationWarning
    >
      <head>
        <link rel="icon" href="/icon.svg" type="image/svg+xml" />
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="anonymous" />
        <script
          dangerouslySetInnerHTML={{
            __html: `(function(){try{var d=document.documentElement;var cLang=document.cookie.match(/(?:^|; )athar_lang=([^;]+)/);var cTheme=document.cookie.match(/(?:^|; )athar_theme=([^;]+)/);if(!cLang){var lsL=localStorage.getItem('athar_lang');if(lsL==='ar'||lsL==='en'){d.lang=lsL;d.dir=lsL==='ar'?'rtl':'ltr';document.cookie='athar_lang='+lsL+'; path=/; max-age=31536000; SameSite=Lax';}}if(!cTheme){var lsT=localStorage.getItem('athar_theme');if(lsT==='dark'||lsT==='light'){d.setAttribute('data-theme',lsT);document.cookie='athar_theme='+lsT+'; path=/; max-age=31536000; SameSite=Lax';}}}catch(e){}var l=document.createElement('link');l.rel='stylesheet';l.href='https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600&family=IBM+Plex+Sans+Arabic:wght@400;500;600;700&family=IBM+Plex+Sans:wght@400;500;600;700&family=Noto+Kufi+Arabic:wght@500;600;700&display=swap';document.head.appendChild(l);})();`,
          }}
        />
      </head>
      <body
        className={`athar-paper-bg ${initialLang === "ar" ? "font-arabic" : "font-latin"} selection:bg-[#C9A24B]/30`}
      >
        {children}
      </body>
    </html>
  );
}
