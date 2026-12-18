import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "ATHAR AI | أثر — Every story leaves a trace",
  description:
    "Bilingual Arabic & English fact-checking intelligence platform tracing how news stories changed over time.",
  icons: {
    icon: "/icon.svg",
  },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" dir="ltr" data-theme="light">
      <head>
        <link rel="icon" href="/icon.svg" type="image/svg+xml" />
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="anonymous" />
        <script
          dangerouslySetInnerHTML={{
            __html: `(function(){var l=document.createElement('link');l.rel='stylesheet';l.href='https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600&family=IBM+Plex+Sans+Arabic:wght@400;500;600;700&family=IBM+Plex+Sans:wght@400;500;600;700&family=Noto+Kufi+Arabic:wght@500;700&family=Reem+Kufi:wght@500;700&display=swap';document.head.appendChild(l);})();`,
          }}
        />
      </head>
      <body className="athar-paper-bg font-latin selection:bg-[#C9A24B]/30">
        {children}
      </body>
    </html>
  );
}
