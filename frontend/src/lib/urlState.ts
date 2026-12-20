import { ScreenId } from "./types";

export interface AtharRouteState {
  screen: ScreenId;
  id?: string;
  a?: string;
  b?: string;
  chg?: string;
}

const VALID_SCREENS = new Set<ScreenId>([
  "home",
  "results",
  "comparison",
  "watching",
  "diagnostics",
  "eval",
]);

function pickParam(
  raw: Record<string, string | string[] | undefined> | URLSearchParams,
  key: string
): string | undefined {
  const val = raw instanceof URLSearchParams ? (raw.get(key) ?? undefined) : raw[key];
  const s = Array.isArray(val) ? val[0] : val;
  const trimmed = typeof s === "string" ? s.trim() : "";
  return trimmed || undefined;
}

/**
 * Parses URL query parameters into a valid ATHAR UI route state.
 * Shared by Server Components (app/page.tsx) and Client navigation (AtharApp.tsx).
 */
export function parseAtharUrlParams(
  params: Record<string, string | string[] | undefined> | URLSearchParams
): AtharRouteState {
  const rawScreen = pickParam(params, "screen") as ScreenId | undefined;
  const id = pickParam(params, "id");
  const a = pickParam(params, "a");
  const b = pickParam(params, "b");
  const chg = pickParam(params, "chg");

  let screen: ScreenId =
    rawScreen && VALID_SCREENS.has(rawScreen) ? rawScreen : id ? "results" : "home";

  if (!id && (screen === "results" || screen === "comparison")) {
    screen = "home";
  }

  return { screen, id, a, b, chg };
}

/**
 * Serializes route state into a canonical app URL (clean `/` when landing on Home).
 */
export function buildAtharHref(state: AtharRouteState): string {
  const qs = new URLSearchParams();
  if (state.id && state.screen !== "home") {
    qs.set("id", state.id);
  }
  if (state.screen !== "home") {
    qs.set("screen", state.screen);
  }
  if (state.screen === "comparison") {
    if (state.a) qs.set("a", state.a);
    if (state.b) qs.set("b", state.b);
    if (state.chg) qs.set("chg", state.chg);
  }
  const str = qs.toString();
  return str ? `/?${str}` : "/";
}
