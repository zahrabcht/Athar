# ATHAR AI (أثر) Frontend

Bilingual Arabic / English investigative journalism UI crafted around the concept: **"Every story leaves a trace."**

## Design Tokens
All theme colors, dark/light surfaces, typography stacks, and border radii live in one file:
- `src/styles/tokens.css` (imported by `src/app/globals.css`)
  - **Light (Desert Sand):** `#F4EBDD` canvas, `#0F5132` palm green, `#B5533C` Najdi terracotta, `#C9A24B` muted gold, `#14213D` night indigo text.
  - **Dark (Night Indigo):** `#14213D` canvas, `#F4EBDD` sand text, `#DFBA63` gold accents.

## Internationalization (i18n) & Localization
- `src/i18n/en.json` and `src/i18n/ar.json` hold all UI copy.
- `src/i18n/index.ts` handles Umm al-Qura Hijri + Gregorian formatting and Arabic-Indic (`٠-٩`) vs Western (`0-9`) numerals.

## Screens & Key Components
1. **Home (`src/components/ClaimInput.tsx`)** — Hero input with subtle Najdi/Sadu geometry and animated desert footprints, live Wayback availability probe, and saved traces.
2. **Loading (`src/components/WeaveLoading.tsx`)** — SVG Sadu textile weaving row-by-row with live status lines.
3. **Results (`src/components/WeaveTimeline.tsx`, `src/components/VersionNode.tsx`, `src/components/MemoCard.tsx`)** — Horizontal (desktop) / vertical (mobile) SVG woven timeline shifting palm-green threads to terracotta knots at changes, plus shareable Origin · What changed · Limits memo.
4. **Comparison (`src/components/DiffSlider.tsx`, `src/components/ChangeChip.tsx`, `src/components/ConfidenceBadge.tsx`)** — Side-by-side and draggable swipe slider diffing with word-level terracotta/green underlines, exact offsets, archive links, and `"Confirm this match"` human review.

## Swapping Real vs Mock API
All network calls go through the single `AtharApiClient` interface in `src/lib/atharApi.ts`:

```ts
// Live FastAPI + Groq + Wayback backend (default):
export const atharApi: AtharApiClient = realAtharApi;

// To swap to the offline mock client (explicitly labeled DEMO / تجريبي):
export const atharApi: AtharApiClient = mockAtharApi;
```

## Run Locally
```cmd
cd frontend
set PATH=C:\Program Files\nodejs;%PATH%
npm run dev
```
Ensure the FastAPI backend is running on `http://127.0.0.1:8008` (or set `BACKEND_INTERNAL_URL`).
