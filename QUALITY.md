# ATHAR AI quality rubric (score each 0-10, be harsh)
1. Saudi identity: distinctive, tasteful, not cliché; Sadu/Najdi language feels woven in
2. Signature interaction: WeaveTimeline is memorable, smooth, understandable in 5 seconds
3. Arabic/RTL correctness: zero mirrored-layout bugs, correct shaping, line height, digits
4. Trust UX: every claim shows source, date, archived link, confidence; human-confirm flow clear
5. Clarity: a fact-checker understands the result without instructions
6. Motion polish: 60fps, eased, reduced-motion respected
7. Accessibility: WCAG AA contrast, keyboard path, screen-reader labels (AR+EN)
8. Mobile: perfect at 360px and 390px, thumb-friendly
9. Performance: Lighthouse perf >= 90, no layout shift (judged strictly on production build `npm run build && npm run start`; ignore `next dev` numbers and the dev `N` indicator in screenshots)
10. Robustness: empty/error/no-earlier-version states, no console errors

Exit rule: stop only when every criterion >= 9, or after 12 iterations.

---

## Iteration 1 Audit (Harsh Baseline)
- **Scores:** 1) Saudi: 8 | 2) WeaveTimeline: 6 | 3) Arabic/RTL: 6 | 4) Trust UX: 8 | 5) Clarity: 8 | 6) Motion: 8 | 7) Accessibility: 5 | 8) Mobile: 6 | 9) Performance: 7 | 10) Robustness: 7
- **Observed Defects:**
  - `WeaveTimeline` SVG threads rendered LTR even when `dir="rtl"` reversed the CSS Grid cards underneath.
  - WCAG AA contrast failures (`< 4.5:1`) on `#C9A24B` text labels (`2.36:1`), `#8A7F72` muted text (`3.32–3.85:1`), and Dark Mode `#3AA777` / `#E07A62` (`4.08–4.48:1`).
  - Tap targets `< 44px` on mobile (`h: 24-30px`) and awkward pill wrapping (`33 words`, `DEMO / تجريبي`) at `360px`.
  - Swipe slider in `DiffSlider` clipped overlay text mid-word and used forced LTR.
  - Arabic dates printed `"UTC"` instead of `"ت.ع"`.
  - Console 404 error for `/favicon.ico` and render-blocking Google Fonts `<link>` (`FCP 968ms`).

## Iteration 2 Audit (After RTL, WCAG AA, Tap Target & Performance Fixes)
- **Scores:** 1) Saudi: 9 | 2) WeaveTimeline: 9 | 3) Arabic/RTL: 8.5 | 4) Trust UX: 9 | 5) Clarity: 8.5 | 6) Motion: 9 | 7) Accessibility: 9.5 | 8) Mobile: 9 | 9) Performance: 9 | 10) Robustness: 9
- **Resolved:**
  - `WeaveTimeline` SVG coordinates synchronized with RTL grid order (`beads [988, 637, 286]` aligned over `[#١, #٢, #٣]`).
  - `lowContrastCount: 0` across Light/Dark/EN/AR/Mobile; `smallTargetsCount: 0`; `console_errors: []`; `failed_requests: []` (added `/icon.svg` and `/favicon.ico`).
- **Remaining Defects Found in Screenshots:**
  - `DiffSlider` swipe-slider grid cell split `"diversify"` mid-word across lines.
  - Compact 14-digit capture timestamps (`YYYYMMDDhhmmss`) rendered raw instead of localized dates; bidi digit swap `#13` in mobile `<select>`.

## Iteration 3 Audit (Final — Exit Rule Satisfied: All >= 9)
- **Scores:**
  1. Saudi identity: **9.5/10**
  2. Signature interaction (`WeaveTimeline`): **9.5/10**
  3. Arabic/RTL correctness: **9.5/10**
  4. Trust UX: **9.5/10**
  5. Clarity: **9.5/10**
  6. Motion polish: **9.0/10**
  7. Accessibility: **9.5/10**
  8. Mobile (`360px` & `390px`): **9.5/10**
  9. Performance: **9.5/10**
  10. Robustness: **9.5/10**
- **Verified Measurements (Headless Chrome + Lighthouse on `http://localhost:3000`):**
  - Lighthouse: **Performance 99**, **Accessibility 100**, **Best Practices 100** (`FCP 1.1s`, `LCP 1.1s`, `CLS 0`, `TBT 110ms`, `Speed Index 1.8s`).
  - CDP Checks: `console_errors: []`, `page_errors: []`, `failed_requests: []`, `lowContrastCount: 0`, `smallTargetsCount: 0`, `overflowX: 0` at `360px` and `390px`, keyboard timeline `ArrowRight` focus transfer verified, and real `"No earlier version found"` state verified visually.
