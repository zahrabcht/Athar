# ATHAR AI Frontend Iteration Log

Following the strict loop in [QUALITY.md](QUALITY.md):
**Measure → Score → Pick (top 3) → Change → Test → Log & Commit**

---
## Iteration 1
- **Scores (Before → After):**
  1. Saudi identity: `8.0 → 9.5` (`06_1440_home_ar_dark.png`, `07_390_home_ar_dark.png`)
  2. Signature interaction (`WeaveTimeline`): `9.0 → 9.5` (`02_1440_results_en_light.png`, `05_1440_results_ar_dark.png`)
  3. Arabic/RTL correctness: `6.0 → 9.5` (`04_1440_compare_ar_dark.png`, `08_390_results_ar_dark.png`)
  4. Trust UX: `9.0 → 9.5`
  5. Clarity: `8.5 → 9.5`
  6. Motion polish: `9.0 → 9.0`
  7. Accessibility: `8.5 → 9.0` (Lighthouse `100/100`, `missingLabelsCount: 0`)
  8. Mobile (`390px`): `7.0 → 8.5` (header reduced `186px → 125px`, `overflowX: 0`, 4 links still `36–38px` high)
  9. Performance: `9.5 → 9.5` (Lighthouse `98`, `CLS: 0.001`, `FCP: 1.1s`)
  10. Robustness: `9.5 → 9.5` (`console_errors: []`, `failed_requests: []`)
- **What Changed:**
  - Replaced `Reem Kufi` with `Noto Kufi Arabic` + `IBM Plex Sans Arabic` and fixed `[dir="rtl"] .font-display` letter-spacing (`0`).
  - Added script-aware `detectScriptDir` (`dir="ltr"`/`"rtl"`) on `HighlightedWording` in `DiffSlider.tsx` so English `inline-block` diff tokens render LTR inside Arabic RTL dark mode.
  - Streamlined mobile `<header>` into 2 compact rows (`186px → 125px`) and raised header/card touch heights (`min-h-[42px] sm:min-h-[38px]`).
- **What Failed / Remaining Gap:** Mobile footer `Eval`/`Diagnostics` links (`w: 22px, h: 38px`) and `DiffSlider` archive links (`h: 36px`) still fall below `40px`/`44px` thumb target height (`sub40MobileCount: 2–4`).
- **Next Target (Iteration 2):** Elevate remaining mobile link tap targets to `>= 44px` (`sub40MobileCount: 0`), polish mobile `DiffSlider` archive buttons, and verify Lighthouse Mobile + `390px` matrix hits `>= 9` across all 10 criteria.

---
## Iteration 2
- **Scores (Before → After):**
  1. Saudi identity: `9.5 → 9.5` (`11_360_home_en_light.png`, `05_1440_results_ar_dark.png`)
  2. Signature interaction (`WeaveTimeline`): `9.5 → 9.5` (`05_1440_results_ar_dark.png`)
  3. Arabic/RTL correctness: `9.5 → 9.0` (tightened after spotting `.Wikimedia Foundation, Inc` period shifted left in RTL `05_1440_results_ar_dark.png`)
  4. Trust UX: `9.5 → 9.5` (`04_1440_compare_ar_dark.png`, `12_360_results_ar_dark.png`)
  5. Clarity: `9.5 → 9.5` (`11_360_home_en_light.png`, `13_360_compare_ar_dark.png`)
  6. Motion polish: `9.0 → 9.0`
  7. Accessibility: `9.0 → 9.5` (Lighthouse Accessibility `100/100` Desktop & Mobile, `missingLabelsCount: 0`)
  8. Mobile (`360px` & `390px`): `8.5 → 8.8` (`sub40MobileCount: 2–4 → 0`, `overflowX: 0` at `360px` & `390px`, but strict `< 44px` check shows `sub44MobileCount: 13–19` at `40–42px`)
  9. Performance: `9.5 → 9.0` (Lighthouse Perf `98` Desktop / `100` Mobile, Mobile `CLS: 0.001`, but Desktop `CLS: 0.099` near `0.1` threshold due to async `Saved Traces` mount adding vertical scrollbar + webfont swap on `<main>`)
  10. Robustness: `9.5 → 9.5` (`console_errors: []`, `console_warnings: []`, `page_errors: []`, `failed_requests: []`)
- **What Changed:**
  - Elevated mobile tap targets to `min-h-[44px] sm:min-h-[36px..40px]` on footer `Eval`/`Diagnostics` links (`frontend/src/app/page.tsx`), `viewSnapshotA`/`viewSnapshotB` archive links (`frontend/src/components/DiffSlider.tsx`), and Copy/Markdown/PDF export buttons (`frontend/src/components/MemoCard.tsx`).
  - Expanded CDP audit to test `360px` mobile width (`11–13`) and track strict `< 44px` targets (`sub44MobileCount`) alongside `< 40px` (`sub40MobileCount`) plus both Desktop and Mobile Lighthouse runs.
- **What Failed / Remaining Gap:**
  1. `sub44MobileCount: 13–19` at `360px`/`390px` (header controls `42px`, saved delete icon `40x40px`, `VersionNode` buttons `42px`, `DiffSlider` back button & `<select>` dropdowns `40px`).
  2. `VersionNode` publisher (`Wikimedia Foundation, Inc.`) renders with trailing period on the left in RTL (`05_1440_results_ar_dark.png`).
  3. Desktop Lighthouse `CLS: 0.099` caused by `main.mx-auto` horizontal scrollbar shift (`0.0818`) when async `Saved Traces` mounts + webfont swap (`0.0169`).
- **Next Target (Iteration 3 Plan — top 3 impact fixes):**
  1. Make all mobile controls `>= 44px` (`sub44MobileCount: 0` across `360px` and `390px`).
  2. Isolate `VersionNode` publisher & headline BiDi with `dir="auto"`.
  3. Eliminate Desktop `CLS: 0.099` via `scrollbar-gutter: stable` + `Saved Traces` initial skeleton reservation.

