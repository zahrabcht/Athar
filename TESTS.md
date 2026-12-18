# ATHAR AI Test & Verification Checklist (`TESTS.md`)

Frontend UI/UX iteration verification matrix and regression suite checklist. All items below must pass before marking an iteration complete.

---

## Pre-Loop Checklist (Checks 1–10)

1. **Layout & Responsive Widths**
   - Verify zero horizontal scroll (`overflowX <= 0`) at **`320px`**, **`360px`**, **`390px`**, **`768px`**, **`1024px`**, and **`1440px`**.
   - Ensure all interactive mobile targets measure **`>= 44px × 44px`** at `360px` and `390px`.

2. **Arabic & RTL Parity**
   - Icons (`ArrowLeft`, `ExternalLink`), swipe slider handle direction, `WeaveTimeline` SVG node coordinates, and number/date alignment mirror accurately when switching between `EN` (`dir="ltr"`) and `عربي` (`dir="rtl"`).
   - No untranslated English headings, badges, or raw error text leak inside Arabic views.

3. **Arabic Text, BiDi & Numeral Formatting**
   - Verify long Arabic paragraphs with tashkeel/diacritics, mixed Arabic + English brand names + URLs + numbers, `<bdi>` isolation on parenthetical timestamps/URLs, and switching between Western (`0-9`) and Arabic-Indic (`٠-٩`) digits plus Gregorian and Hijri calendars.

4. **WeaveTimeline Density Matrix**
   - Verify timeline geometry, curve continuity, label truncation, scrubber sync, and scroll/wrap behavior with **`0`**, **`1`**, **`2`**, **`10`**, and **`50` versions** at **60fps** (`framesOver33ms: 0`).

5. **Comparison & Diff Edge Cases**
   - Verify huge multi-paragraph edits, tiny single-character/number edits, deleted passages, added passages, Arabic with diacritics, pair-scoped filter chips, and honest messaging on non-adjacent snapshot pairs without direct diffs.

6. **Application States & Adversarial Recovery**
   - Verify loading (`WeaveLoading` + in-flight `Cancel check`), network/offline banner + localized error, `504` archive timeout + retry, `no_archives_found` ("No earlier version found"), low confidence (`Needs human check`), invisible-only character rejection, and 5,000-character claim handling.

7. **Keyboard Navigation & Focus Management**
   - Complete Home → Results (`WeaveTimeline` knots via `ArrowLeft`/`ArrowRight`) → Comparison (`Confirm match`, slider) without a mouse; verify `:focus-visible` remains clear on buttons/controls without phantom full-viewport `<main>` outlines.

8. **Screen Reader & Accessibility (`axe-core` + ARIA)**
   - Verify timeline nodes and knots announce date, publisher/source, and change type (`aria-label`).
   - Run `axe-core` (`wcag2a`, `wcag2aa`, `wcag21a`, `wcag21aa`) with **zero** violations across `Home`, `Results`, and `Comparison` (`390px` & `1440px`, `EN` & `AR`, `light` & `dark`), alongside Lighthouse Accessibility `100`.

9. **Dark Mode, Reduced Motion & Production Performance**
   - Verify Night Indigo (`data-theme="dark"`) contrast (`>= 4.5:1` WCAG AA) across every card and badge, subtle `4–6%` Sadu pattern opacity, and `@media (prefers-reduced-motion: reduce)` halting animation loops with equivalent information.
   - Verify Lighthouse **Performance >= 90** and **CLS < 0.1** measured strictly against the **production build** (`npm run build && npm run start`). Ignore `next dev` numbers and the dev `"N"` indicator in screenshots.

10. **Iteration 1 Mandatory Pre-Loop Fixes (Must Be Resolved First Before Anything Else)**
    - Fix **`nested-interactive` in `ClaimInput`** (`axe-core`, `serious`): replace Saved Trace `<div role="button">` wrapping a Delete `<button>` with sibling interactive controls inside a non-interactive container.
    - Fix **post-hydration language flip causing CLS** (`CLS: 0.1415` on `<nav>` when `localStorage` flips `EN → AR`): initialize `lang`, `dir`, and `theme` before first paint via cookie / blocking pre-hydration inline script with zero flash.
    - Fix **missing `<h2>` heading on Comparison**: add a proper visible section `<h2>` landmark to `DiffSlider`.

---

## Automated Frontend Regression Command

Run against the live frontend (`http://localhost:3000`) and backend (`http://127.0.0.1:8008`):

```bash
cd frontend
npm run test:regression
```

(`node tests/adversarial.regression.mjs` — checks invisible inputs, `12,000`-char UI limit & `5,000`-char Arabic claim, aborted stale archive probes, rapid AR↔EN toggling & in-flight cancellation, Arabic offline localization, DEMO Memo exports & context, Compare pair filtering, stateful Eval/Diagnostics persistence, and `0` console/page errors.)

---

## Backend Suite (NOT part of the loop)

> **NOT part of the loop:** The FastAPI/Python backend suite is independent of frontend UI/UX iterations and does not run inside the frontend loop unless an API contract changes.

```bash
cd backend
pytest tests -v
```
