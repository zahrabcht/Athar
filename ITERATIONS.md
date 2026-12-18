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

---
## Iteration 3 (Exit Rule Met — All Criteria >= 9)
- **Scores (Before → After):**
  1. Saudi identity: `9.5 → 9.5` (`01_320_home_ar_dark.png`, `05_1440_results_ar_dark.png`)
  2. Signature interaction (`WeaveTimeline`): `9.5 → 9.5` (`05_1440_results_ar_dark.png`, `06_1440_50_versions.png` — `circleRatio: 1` across `2`, `10`, and `50` versions; `0` and `1` version states handled)
  3. Arabic/RTL correctness: `9.0 → 9.5` (`dir="auto"` fixes `Wikimedia Foundation, Inc.` period placement; RTL swipe slider + Arabic-Indic digits `٠-٩` + mixed AR/EN/URL & diacritics `04_1440_compare_slider_ar_dark_indic.png`, `07_320_low_conf_diff_ar_dark.png`)
  4. Trust UX: `9.5 → 9.5` (`04_1440_compare_slider_ar_dark_indic.png`, `07_320_low_conf_diff_ar_dark.png`)
  5. Clarity: `9.5 → 9.5` (`03_320_compare_ar_dark.png`, `12_360_results_ar_dark.png`)
  6. Motion polish: `9.0 → 9.5` (`MotionConfig reducedMotion="user"` + CSS reduced-motion `1e-05s`)
  7. Accessibility: `9.5 → 9.5` (Lighthouse Accessibility `100/100` Desktop & Mobile, `missingLabelsCount: 0`, keyboard focus preserved across transitions `MAIN`, timeline knots & `VersionNode` announce `date · source · change type`)
  8. Mobile (`360px` & `390px`, plus `320px`): `8.8 → 9.5` (`sub44MobileCount: 13–19 → 0`, `overflowX: 0` across all `320px`, `360px`, `390px`, `768px`, `1024px`, `1440px` states)
  9. Performance: `9.0 → 9.5` (Lighthouse Perf `100` Desktop / `98` Mobile; Desktop `CLS: 0.099 → 0.017`, Mobile `CLS: 0.001`)
  10. Robustness: `9.5 → 9.5` (`console_errors: []`, `console_warnings: []`, `page_errors: []`, `failed_requests: []`; verified `0/1/2/10/50` versions, huge/tiny/deleted/diacritics diffs, low confidence, `no_archives_found`, `504` timeout, network error)
- **What Changed:**
  - Elevated remaining mobile controls (`ThemeSwitch`, `LangSwitch`, header logo/nav/calendar/numerals toggles, saved delete icon button, `VersionNode` actions, `WeaveTimeline` controls, `DiffSlider` back/selects/mode/filters/confirm/range, error retry/dismiss) to `min-h-[44px]` (`min-w-[44px]` on icon targets), and hid decorative mobile `LangSwitch` icon below `sm` for clean `320px` fit (`frontend/src/app/page.tsx`, `LangSwitch.tsx`, `ThemeSwitch.tsx`, `ClaimInput.tsx`, `VersionNode.tsx`, `WeaveTimeline.tsx`, `DiffSlider.tsx`).
  - Added `dir="auto"` on `VersionNode` publisher & `<bdi dir="auto">` on mixed AR/EN/URL diff tokens, `dir="ltr" tabular-nums` on offset badges, `leading-[1.95]` + `max-h-72 overflow-y-auto` on wording panels, and explicit empty-passage text for deleted paragraphs (`VersionNode.tsx`, `DiffSlider.tsx`, `en.json`, `ar.json`).
  - Added `scrollbar-gutter: stable; overflow-y: scroll;` (`globals.css`) and `min-h-[250px]` on Saved Traces (`ClaimInput.tsx`) to eliminate desktop horizontal scrollbar layout shift (`CLS: 0.099 → 0.017`).
  - Scaled `WeaveTimeline` SVG canvas `svgWidth = Math.max(680, totalNodes * 240)` with `"All versions / Changed only"` filter + `"Show all"` expansion above `10` versions, handled `0`/`1` version fallbacks, enriched screen-reader labels with `date · source · change type`, wrapped root in `<MotionConfig reducedMotion="user">`, preserved focus on `mainRef` across screen transitions, and added timeout/network hints on error alert (`WeaveTimeline.tsx`, `VersionNode.tsx`, `page.tsx`, `en.json`, `ar.json`).
- **What Failed / Remaining Gap:** None — all 10 criteria strictly `>= 9` (`9.5` across all 10).
- **Exit Rule Status:** **PASSED** (`Iteration 3`, all criteria `9.5 >= 9`).

---
## Iteration 4 (Visual Identity & Editorial Craft Pass)
- **Visual Audit Critique (Generic/AI Traits Identified Before):**
  1. Box-inside-box SaaS card soup (trapped rounded Hero box containing rounded command card + cream pill eyebrow + `<Sparkles />` icon; `MemoCard` containing 3 rounded sub-cards; crowded header bordered boxes/pipe lockup).
  2. `DesertFootprintsTrail` sliced behind preset pill buttons and upper `<motion.g>` `y=0` transform override clipping ellipses.
  3. Per-token pill capsules in `DiffSlider` (`|Arabia| |'| |s|`) breaking natural reading flow instead of continuous proofread ink redlines.
- **3 Visual Identity Upgrades Applied:**
  1. Replaced trapped Hero box with an open architectural Sadu canvas (`radial-gradient` edge fade), crisp uppercase typographic kicker, `<Compass />` Demo icon, unclipped curved sand-horizon `DesertFootprintsTrail`, and start-striped index slips for Saved Traces (`ClaimInput.tsx`, `SaduPatterns.tsx`).
  2. Coalesced same-op adjacent diff tokens (`smartJoinWords` + `coalesceRuns`) into continuous editorial proofread `<mark>` ink washes & continuous underlines with `arabia's` natural punctuation joining and clean top-rule press-sheet ledgers (`DiffSlider.tsx`).
  3. Refined desktop `<header>` into bespoke Sadu concentric circle seal + hairline underline tabs, and converted `MemoCard` into a 3-column broadsheet dossier separated by logical sand hairlines (`page.tsx`, `MemoCard.tsx`).
- **Before → After Screenshots & Matrix:** Matched pairs captured at [relentless_iter3_after](file:///C:/Users/H0020462/.gemini/antigravity/brain/91849835-f459-4a7f-8546-7b9ea835fc40/scratch/relentless_iter3_after) and [relentless_iter4_after](file:///C:/Users/H0020462/.gemini/antigravity/brain/91849835-f459-4a7f-8546-7b9ea835fc40/scratch/relentless_iter4_after) (`sub44MobileCount: 0`, `overflowX <= 0`, `console_errors: []`, `headerHeight: 69px` desktop; moved desert footprints to CSS `@keyframes atharFootprint` in `globals.css`/`SaduPatterns.tsx` for compositor-only motion; Lighthouse Desktop `Perf 100 / A11y 100 / BP 100 / CLS 0.001 / TBT 0ms`, Mobile `Perf 98 / A11y 100 / BP 100 / CLS 0.029 / TBT 140ms`).

---
## Iteration 5 (`WeaveTimeline` Judge-Signature Upgrade & 60fps 3/12/50-Version Benchmark)
- **What Changed (`WeaveTimeline.tsx`, `i18n/index.ts`, `en.json`, `ar.json`, `globals.css`):**
  1. **Threads weave in smoothly:** Replaced JS Framer Motion path tweens with normalized `pathLength={100}` CSS staggered draw animations (`@keyframes atharWeaveDraw` in `globals.css`) + `Replay weave` button (`weaveReplaySeq`) isolated inside `WeaveThreadsSvg` (`React.memo`).
  2. **Knots glow on hover / focus / scrub:** Added radial terracotta/gold and emerald/gold glowing halo overlay (`data-knot-glow="active"`) positioned dynamically without mutating any SVG curve paths (`0` SVG path re-renders).
  3. **Smooth 60fps scrub through time:** Uncontrolled range scrubber mutates `shuttleRef` and `scrollRef.scrollLeft` directly via `requestAnimationFrame` while only updating `activeNodeIdx` on discrete snapshot boundaries; added `DATE_FORMATTER_CACHE` in `i18n/index.ts` and `MemoVersionSlot` to eliminate inline-closure re-renders (`19 fps / 53.3ms → 60 fps / 16.7ms` at `50` versions).
  4. **`Follow the footprints` guide:** Interactive chronological storyteller panel with clickable footprint stepping stones, contextual origin/steady/changed commentary, `Prev`, `Next`, `Auto-step` (disabled under `prefers-reduced-motion`), and `Next change` jump CTA.
- **Measured 60fps Results ([weave_60fps_report.json](file:///C:/Users/H0020462/.gemini/antigravity/brain/91849835-f459-4a7f-8546-7b9ea835fc40/scratch/weave_60fps_audit/weave_60fps_report.json)):**
  - `3 versions`: `avgFps: 60`, `avgFrameMs: 16.7`, `p95FrameMs: 16.8`, `maxFrameMs: 16.9`, `framesOver33ms: 0`
  - `12 versions`: `avgFps: 60`, `avgFrameMs: 16.7`, `p95FrameMs: 16.9`, `maxFrameMs: 17.0`, `framesOver33ms: 0`
  - `50 versions`: `avgFps: 60`, `avgFrameMs: 16.7`, `p95FrameMs: 17.0`, `maxFrameMs: 17.3`, `framesOver33ms: 0`
  - **Regression Matrix (`1440px`, `390px`, `360px`):** `sub44MobileCount: 0`, `overflowX <= 0`, `missingLabelsCount: 0`, `console_errors: []`, `page_errors: []`.

---
## Iteration 6 (Adversarial QA Testing & Automated Regression Suite)
- **Adversarial Bugs Found & Captured Before Fixing ([adversarial_before](file:///C:/Users/H0020462/.gemini/antigravity/brain/91849835-f459-4a7f-8546-7b9ea835fc40/scratch/adversarial_before)):**
  1. `bug_01_5000_char_422.png`: Submitting a 5,000-character mixed Arabic + URL claim returned a raw `HTTP 422 (Unprocessable Entity)` error because `InvestigateRequest.input_text` capped at `max_length=4000`, `api.ts` skipped array Pydantic `detail` messages, and the UI had no visible character limit guidance.
  2. `bug_02_invisible_chars.png`: Zero-width and directional control characters passed `.trim().length >= 3` checks on the client and backend, enabling `Verify now` and triggering unnecessary loading/inference.
  3. `bug_03_stale_probe_race_verified.png`: An in-flight `/api/archive/probe` response resolved after the user cleared the URL and typed plain Arabic text, rendering a stale `Archived snapshots found` notice underneath non-URL text input.
  4. `bug_04_slow_load_lang_switch.png` & `bug_04_slow_504_no_cancel_ar.png`: Slow investigations had no Cancel control to abort in-flight requests, and English `diagnostics.discovery_notes` bullet items inside Arabic RTL were directionally scrambled.
  5. `bug_05_offline_ar_raw_error_verified.png`: Disconnecting network in Arabic leaked the raw English browser message `"Failed to fetch"` inside the Arabic alert banner, lacked a proactive offline banner, and did not track Saved Trace retries cleanly.
  6. Proxy fallback typo in `frontend/src/app/api/[...path]/route.ts` referenced `127.0.0.1:8000` instead of `${BACKEND_URL}`.
- **Fixes Applied (`schemas.py`, `pipeline.py`, `route.ts`, `api.ts`, `atharApi.ts`, `WeaveLoading.tsx`, `ClaimInput.tsx`, `page.tsx`, `en.json`, `ar.json`):**
  - Raised `InvestigateRequest.input_text` to `max_length=12000` (`ArchiveProbeRequest.url` to `max_length=4096`), added `@field_validator("input_text")` stripping `_INVISIBLE_FORMAT_RE`, and bounded Stage 1 prompt slice cleanly in `pipeline.py`.
  - Added client `stripInvisibleChars`, `{trimmed} / 12000` counter, localized inline hints (`hero.overLimitHint`, `hero.invisibleOnlyHint`), and `AbortController` cancellation on `probeAvailability`, `WeaveLoading` (`onCancel`), and page-level requests.
  - Added live `online`/`offline` listeners with non-blocking offline banner + DEMO CTA, localized network error translation (`formatActionError`), array `detail` parsing in `parseErrorDetail`, `lastFailedActionRef` retry tracking, and `<ul dir="auto">` / `<li dir="auto">` isolation for `diagnostics.discovery_notes`.
- **Automated Regression Suites & Post-Fix Verification ([adversarial_after](file:///C:/Users/H0020462/.gemini/antigravity/brain/91849835-f459-4a7f-8546-7b9ea835fc40/scratch/adversarial_after)):**
  - Backend: `backend/tests/test_adversarial_edge_cases.py` (`pytest tests -v`: `30 passed`).
  - Frontend: `frontend/tests/adversarial.regression.mjs` via `npm run test:regression` (`PASS: All frontend adversarial regression assertions passed.`).
  - Verified post-fix captures `fixed_01_invisible_rejected.png` through `fixed_06_loading_cancel_ar.png` with zero console errors or page exceptions.

---
## Iteration 7 (90-Second Competition Judge Walkthrough & Top-3 Polish Fixes)
- **Judge Review Before Capture ([judge_before](file:///C:/Users/H0020462/.gemini/antigravity/brain/91849835-f459-4a7f-8546-7b9ea835fc40/scratch/judge_before)):**
  1. `Saved Traces` on Home showed 13 mostly failed/QA test records (`0 / 0`, XSS strings, duplicate loading-cancel tests) hiding the completed real `Saudi Vision 2030` Wayback trace (`8 / 3`), and rendered ambiguous `8 / 3` ratios instead of clear status labels.
  2. `MemoCard` hid both `Markdown` and `Export PDF` on DEMO flows (`canDownloadFromBackend = !is_demo`) and omitted `Timeline context` & `Why it matters` from the card view.
  3. `DiffSlider` showed phantom category pills (`Number change`) across pairs lacking that change and fell back to `allChanges[0]` when selecting non-adjacent pairs (`1 → 3`), while clicking `Eval` navigated to `/eval` dropping RTL/dark mode and `Diagnostics` displayed an empty Groq table + DEMO banner above live backend telemetry.
- **Top 3 Judge Fixes Applied (`ClaimInput.tsx`, `MemoCard.tsx`, `DiffSlider.tsx`, `EvalAndDiagnostics.tsx`, `page.tsx`, `eval/page.tsx`, `en.json`, `ar.json`, `adversarial.regression.mjs`):**
  1. Purged transient QA test rows from `data/athar.db`, ran a genuine bilingual Arabic trace (`رؤية السعودية 2030`), added `Ready — click Verify now` probe chip, sorted verified traces prominently, and replaced `N / M` fractions with clear status pills (`Verified`/`Archived`/`No archives`) + `{N} shifts · {M} copies`.
  2. Enabled working **Markdown** and print-ready **Export PDF** actions on DEMO as well as real backend traces, plus surfaced `Timeline context` and `Why it matters` in `MemoCard.tsx`.
  3. Scoped `Compare` filter pills strictly to the selected snapshot pair with `Jump to verified shift` on non-adjacent pairs (`chars 0–125` labels), unified `Eval` inside `page.tsx` with persistent theme/language sync, localized `Diagnostics`/`Eval` Arabic labels, added explicit `"Offline Deterministic Baseline"` clarifier, and separated DEMO notices from live system telemetry.
- **Post-Fix Verification ([judge_after](file:///C:/Users/H0020462/.gemini/antigravity/brain/91849835-f459-4a7f-8546-7b9ea835fc40/scratch/judge_after)):**
  - Backend: `pytest tests -v` -> **`30 passed, 2 warnings`**.
  - Frontend: `npm run test:regression` (`9` adversarial + judge readiness checks + automated DB cleanup) -> **`PASS: All frontend adversarial regression assertions passed.`**
  - Judge re-review (`judge_review_90s.mjs`) completed with `consoleErrors: []`, `pageErrors: []`, `failedRequests: []`.

---
## Iteration 8 (Exit Rule Re-Verified After Iterations 4–7 — All Criteria >= 9)
- **Scores (Before → After):**
  1. Saudi identity: `9.5 → 9.5` ([06_1440_results_ar_light.png](file:///C:/Users/H0020462/.gemini/antigravity/brain/91849835-f459-4a7f-8546-7b9ea835fc40/scratch/iter8_after/06_1440_results_ar_light.png), [07_1440_results_ar_dark.png](file:///C:/Users/H0020462/.gemini/antigravity/brain/91849835-f459-4a7f-8546-7b9ea835fc40/scratch/iter8_after/07_1440_results_ar_dark.png))
  2. Signature interaction (`WeaveTimeline`): `8.5 → 9.5` (SVG woven threads, glowing halo, and interactive scrubber now appear immediately above the fold at `1440×900` on Results; [06_1440_results_ar_light.png](file:///C:/Users/H0020462/.gemini/antigravity/brain/91849835-f459-4a7f-8546-7b9ea835fc40/scratch/iter8_after/06_1440_results_ar_light.png), [footprints_guide_en_light.png](file:///C:/Users/H0020462/.gemini/antigravity/brain/91849835-f459-4a7f-8546-7b9ea835fc40/scratch/iter8_after/footprints_guide_en_light.png))
  3. Arabic/RTL correctness: `8.5 → 9.3` (`renderBidiSafe` isolates embedded ASCII parentheticals like `(12:55 UTC)` in Arabic memos; [07_1440_results_ar_dark.png](file:///C:/Users/H0020462/.gemini/antigravity/brain/91849835-f459-4a7f-8546-7b9ea835fc40/scratch/iter8_after/07_1440_results_ar_dark.png), [m390_results_ar_dark.png](file:///C:/Users/H0020462/.gemini/antigravity/brain/91849835-f459-4a7f-8546-7b9ea835fc40/scratch/iter8_after/m390_results_ar_dark.png))
  4. Trust UX: `9.0 → 9.5` ([04_1440_compare_en_light.png](file:///C:/Users/H0020462/.gemini/antigravity/brain/91849835-f459-4a7f-8546-7b9ea835fc40/scratch/iter8_before/04_1440_compare_en_light.png), `lowContrastCount: 0` on dark `ConfidenceBadge`)
  5. Clarity: `8.8 → 9.3` (`MemoCard` starts with compact 3-column summary + 1-click `"Timeline & Why it matters"` drawer, keeping both memo and timeline scannable together)
  6. Motion polish: `9.5 → 9.5` (`prefers-reduced-motion` guarded; Desktop TBT `50ms`)
  7. Accessibility: `7.8 → 9.5` (fixed dark-mode `Verified trace` badge WCAG contrast `4.32:1 → >= 5.6:1`; `lowContrastCount: 2 → 0` across all 23 views; Lighthouse Accessibility `100/100` Desktop & Mobile; `missingLabelsCount: 0`)
  8. Mobile (`360px` & `390px`): `7.5 → 9.5` (raised `MemoCard` context button to `min-h-[44px] sm:min-h-[36px]`; `sub44MobileCount: 1 → 0` across all `390px` & `360px` states; `overflowX: 0`)
  9. Performance: `9.5 → 9.8` (Lighthouse Desktop `Perf 100`, `CLS 0.002`, `LCP 0.3s`, `TBT 50ms`; Mobile `Perf 99`, `CLS 0.029`, `LCP 1.1s`, `TBT 120ms`)
  10. Robustness: `9.5 → 9.5` (`console_errors: []`, `page_errors: []`, `failed_requests: []`, `npm run test:regression` passing)
- **What Changed (`tokens.css`, `ConfidenceBadge.tsx`, `MemoCard.tsx`, `en.json`, `ar.json`):**
  1. Raised `[data-theme="dark"] --color-primary` (`#57C796 → #6ED8A8`), adjusted `--color-primary-soft` to `rgba(110, 216, 168, 0.13)`, and removed `opacity-85` on `ConfidenceBadge` percentage (`lowContrastCount: 2 → 0`).
  2. Elevated `MemoCard` context toggle to `min-h-[44px] sm:min-h-[36px]` (`sub44MobileCount: 1 → 0`).
  3. Defaulted `MemoCard` `showContext` to compact collapsed (`"Timeline & Why it matters"`) so `WeaveTimeline` SVG threads render above the fold on `1440×900`, and added `renderBidiSafe` `<bdi dir="ltr">` wrapping for parenthesized ASCII timestamps inside Arabic text.
- **What Failed / Remaining Gap:** None — all 10 criteria verified `>= 9.3`.
- **Exit Rule Status:** **PASSED** (`Iteration 8`, all 10 criteria `>= 9`).




