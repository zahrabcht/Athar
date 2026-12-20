import { getOrCreateAtharUserId } from "./prefs";
import {
  ArchiveAvailabilityProbe,
  DiagnosticsResponse,
  EvalReport,
  InvestigationResult,
  InvestigationSummary,
  OfficialSourcesResponse,
  ShareCardMeta,
  SourceType,
  UILanguage,
  WatchCheckReport,
  WatchCreateParams,
  WatchListResponse,
  WatchNotificationRecord,
  WatchRecord,
  WatchUpdateParams,
} from "./types";

async function parseErrorDetail(res: Response): Promise<string> {
  try {
    const data = await res.json();
    if (typeof data?.detail === "string" && data.detail.trim()) return data.detail;
    if (Array.isArray(data?.detail) && data.detail.length > 0) {
      const msgs = data.detail
        .map((item: { msg?: string; loc?: unknown[] }) => item?.msg || "")
        .filter(Boolean);
      if (msgs.length > 0) return msgs.join(" · ");
    }
  } catch {
    // ignore non-JSON upstream errors
  }
  return `HTTP ${res.status} (${res.statusText})`;
}

export async function probeArchiveAvailability(
  url: string,
  signal?: AbortSignal
): Promise<ArchiveAvailabilityProbe> {
  const res = await fetch("/api/archive/probe", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ url }),
    signal,
  });
  if (!res.ok) throw new Error(await parseErrorDetail(res));
  return res.json();
}

export async function fetchOfficialSources(
  signal?: AbortSignal
): Promise<OfficialSourcesResponse> {
  const res = await fetch("/api/official-sources", { cache: "no-store", signal });
  if (!res.ok) throw new Error(await parseErrorDetail(res));
  return res.json();
}

export async function runInvestigation(
  params: {
    input_text: string;
    ui_language: UILanguage;
    source_type?: SourceType;
    max_snapshots?: number;
    candidate_urls?: string[];
  },
  signal?: AbortSignal
): Promise<InvestigationResult> {
  const res = await fetch("/api/investigate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      input_text: params.input_text,
      ui_language: params.ui_language,
      source_type: params.source_type ?? "news_article",
      max_snapshots: params.max_snapshots ?? 6,
      candidate_urls: params.candidate_urls ?? [],
    }),
    signal,
  });
  if (!res.ok) throw new Error(await parseErrorDetail(res));
  return res.json();
}

export async function fetchInvestigations(signal?: AbortSignal): Promise<InvestigationSummary[]> {
  const res = await fetch("/api/investigations?limit=25", { cache: "no-store", signal });
  if (!res.ok) throw new Error(await parseErrorDetail(res));
  return res.json();
}

export async function fetchInvestigationById(
  id: string,
  signal?: AbortSignal
): Promise<InvestigationResult> {
  const res = await fetch(`/api/investigations/${encodeURIComponent(id)}`, {
    cache: "no-store",
    signal,
  });
  if (!res.ok) throw new Error(await parseErrorDetail(res));
  return res.json();
}

export async function deleteInvestigationById(id: string): Promise<void> {
  const res = await fetch(`/api/investigations/${encodeURIComponent(id)}`, { method: "DELETE" });
  if (!res.ok) throw new Error(await parseErrorDetail(res));
}

export async function fetchDiagnostics(): Promise<DiagnosticsResponse> {
  const res = await fetch("/api/diagnostics", { cache: "no-store" });
  if (!res.ok) throw new Error(await parseErrorDetail(res));
  return res.json();
}

export async function fetchOrRunEval(useLiveGroq = false, limit = 36): Promise<EvalReport> {
  const res = await fetch("/api/eval/run", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ use_live_groq: useLiveGroq, limit }),
  });
  if (!res.ok) throw new Error(await parseErrorDetail(res));
  return res.json();
}

export async function fetchModelComparison(
  modelA: string,
  modelB: string,
  limit = 10
): Promise<{
  compared_at: string;
  limit: number;
  model_a: { model_id: string; report: EvalReport };
  model_b: { model_id: string; report: EvalReport };
}> {
  const res = await fetch("/api/eval/compare", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ model_a: modelA, model_b: modelB, limit }),
  });
  if (!res.ok) throw new Error(await parseErrorDetail(res));
  return res.json();
}

function watchHeaders(extra?: Record<string, string>): Record<string, string> {
  return {
    "X-Athar-User-Id": getOrCreateAtharUserId(),
    ...(extra ?? {}),
  };
}

export async function fetchWatches(signal?: AbortSignal): Promise<WatchListResponse> {
  const res = await fetch("/api/watches", {
    cache: "no-store",
    headers: watchHeaders(),
    signal,
  });
  if (!res.ok) throw new Error(await parseErrorDetail(res));
  return res.json();
}

export async function createWatch(params: WatchCreateParams): Promise<WatchRecord> {
  const res = await fetch("/api/watches", {
    method: "POST",
    headers: watchHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify(params),
  });
  if (!res.ok) throw new Error(await parseErrorDetail(res));
  return res.json();
}

export async function updateWatch(
  watchId: string,
  params: WatchUpdateParams
): Promise<WatchRecord> {
  const res = await fetch(`/api/watches/${encodeURIComponent(watchId)}`, {
    method: "PATCH",
    headers: watchHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify(params),
  });
  if (!res.ok) throw new Error(await parseErrorDetail(res));
  return res.json();
}

export async function checkWatchNow(watchId: string): Promise<WatchCheckReport> {
  const res = await fetch(`/api/watches/${encodeURIComponent(watchId)}/check`, {
    method: "POST",
    headers: watchHeaders(),
  });
  if (!res.ok) throw new Error(await parseErrorDetail(res));
  return res.json();
}

export async function unwatchStory(watchId: string): Promise<void> {
  const res = await fetch(`/api/watches/${encodeURIComponent(watchId)}`, {
    method: "DELETE",
    headers: watchHeaders(),
  });
  if (!res.ok) throw new Error(await parseErrorDetail(res));
}

export async function fetchWatchNotifications(
  watchId: string,
  signal?: AbortSignal
): Promise<WatchNotificationRecord[]> {
  const res = await fetch(`/api/watches/${encodeURIComponent(watchId)}/notifications`, {
    cache: "no-store",
    headers: watchHeaders(),
    signal,
  });
  if (!res.ok) throw new Error(await parseErrorDetail(res));
  return res.json();
}

export async function fetchShareCardMeta(
  investigationId: string,
  lang: UILanguage,
  signal?: AbortSignal
): Promise<ShareCardMeta> {
  const res = await fetch(
    `/api/investigations/${encodeURIComponent(investigationId)}/share-meta?lang=${lang}`,
    { cache: "no-store", signal }
  );
  if (!res.ok) throw new Error(await parseErrorDetail(res));
  return res.json();
}
