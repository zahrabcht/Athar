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

