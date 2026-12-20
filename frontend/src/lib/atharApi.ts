/**
 * Single swappable API interface for ATHAR AI (أثر).
 *
 * Swap `atharApi` between `realAtharApi` (live FastAPI + Groq + Wayback backend)
 * and `mockAtharApi` (explicitly labeled DEMO / تجريبي fixture) in one line.
 */

import {
  checkWatchNow,
  createWatch,
  deleteInvestigationById,
  fetchDiagnostics,
  fetchInvestigationById,
  fetchInvestigations,
  fetchModelComparison,
  fetchOrRunEval,
  fetchWatches,
  fetchWatchNotifications,
  fetchOfficialSources,
  fetchShareCardMeta,
  probeArchiveAvailability,
  runInvestigation,
  unwatchStory,
  updateWatch,
} from "./api";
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

export interface InvestigateParams {
  input_text: string;
  ui_language: UILanguage;
  source_type?: SourceType;
  max_snapshots?: number;
  candidate_urls?: string[];
}

export interface AtharApiClient {
  readonly isMock: boolean;
  getOfficialSources(signal?: AbortSignal): Promise<OfficialSourcesResponse>;
  probeAvailability(url: string, signal?: AbortSignal): Promise<ArchiveAvailabilityProbe>;
  investigate(params: InvestigateParams, signal?: AbortSignal): Promise<InvestigationResult>;
  listInvestigations(signal?: AbortSignal): Promise<InvestigationSummary[]>;
  getInvestigation(id: string, signal?: AbortSignal): Promise<InvestigationResult>;
  deleteInvestigation(id: string): Promise<void>;
  getDiagnostics(): Promise<DiagnosticsResponse>;
  runEval(useLiveGroq?: boolean, limit?: number): Promise<EvalReport>;
  compareModels(
    modelA: string,
    modelB: string,
    limit?: number
  ): Promise<{
    compared_at: string;
    limit: number;
    model_a: { model_id: string; report: EvalReport };
    model_b: { model_id: string; report: EvalReport };
  }>;
  getExportMarkdownUrl(id: string, lang: UILanguage): string;
  getExportPdfUrl(id: string, lang: UILanguage): string;
  listWatches(signal?: AbortSignal): Promise<WatchListResponse>;
  createWatch(params: WatchCreateParams): Promise<WatchRecord>;
  updateWatch(watchId: string, params: WatchUpdateParams): Promise<WatchRecord>;
  checkWatchNow(watchId: string): Promise<WatchCheckReport>;
  unwatchStory(watchId: string): Promise<void>;
  listWatchNotifications(watchId: string, signal?: AbortSignal): Promise<WatchNotificationRecord[]>;
  getShareCardMeta(investigationId: string, lang: UILanguage, signal?: AbortSignal): Promise<ShareCardMeta>;
  getShareCardPngUrl(
    investigationId: string,
    format: "card" | "og",
    lang: UILanguage,
    download?: boolean
  ): string;
}

export const realAtharApi: AtharApiClient = {
  isMock: false,
  getOfficialSources: fetchOfficialSources,
  probeAvailability: probeArchiveAvailability,
  investigate: runInvestigation,
  listInvestigations: fetchInvestigations,
  getInvestigation: fetchInvestigationById,
  deleteInvestigation: deleteInvestigationById,
  getDiagnostics: fetchDiagnostics,
  runEval: fetchOrRunEval,
  compareModels: fetchModelComparison,
  getExportMarkdownUrl: (id, lang) =>
    `/api/investigations/${encodeURIComponent(id)}/export/markdown?lang=${lang}`,
  getExportPdfUrl: (id, lang) =>
    `/api/investigations/${encodeURIComponent(id)}/export/pdf?lang=${lang}`,
  listWatches: fetchWatches,
  createWatch,
  updateWatch,
  checkWatchNow,
  unwatchStory,
  listWatchNotifications: fetchWatchNotifications,
  getShareCardMeta: fetchShareCardMeta,
  getShareCardPngUrl: (id, format, lang, download = false) =>
    `/api/investigations/${encodeURIComponent(id)}/share-card.png?format=${format}&lang=${lang}${download ? "&download=true" : ""}`,
};

/**
 * Sample DEMO / تجريبي payload matching Slide 6 of the ATHAR AI pitch deck.
 * Strictly tagged `is_demo: true` so the UI always renders a visible DEMO / تجريبي badge.
 */
export function buildDemoInvestigation(lang: UILanguage): InvestigationResult {
  return {
    is_demo: true,
    investigation_id: "demo_saudi_non_oil_exports",
    created_at: "2024-05-02T11:30:00+00:00",
    status: "completed",
    input_text: "Saudi non-oil exports rose 15% in Q1 2024",
    input_type: "claim",
    ui_language: lang,
    normalized_input: {
      input_type: "claim",
      input_language: "en",
      atomic_claim: "Saudi non-oil exports rose 15% in Q1 2024.",
      named_entities: ["General Authority for Statistics (GASTAT)", "Saudi Arabia"],
      dates: ["Q1 2024"],
      numbers: ["15%"],
      arabic_search_queries: ["الصادرات غير النفطية السعودية الربع الأول 2024"],
      english_search_queries: ["Saudi non-oil exports Q1 2024 15%"],
      ambiguities: ["Whether figure includes re-exports or covers direct national exports only."],
    },
    captures: [
      {
        capture_id: "demo_cap_1",
        original_url: "https://www.stats.gov.sa/demo-gastat-q1-2024",
        archive_url: "https://web.archive.org/web/20240418093000/https://www.stats.gov.sa/",
        capture_timestamp: "20240418093000",
        capture_iso: "2024-04-18T09:30:00+00:00",
        status_code: "200",
        mime_type: "text/html",
        digest: "DEMO_DIGEST_1",
        source_provider: "wayback_cdx",
      },
      {
        capture_id: "demo_cap_2",
        original_url: "https://www.aleqt.com/demo-exports-q1",
        archive_url: "https://web.archive.org/web/20240421131500/https://www.aleqt.com/",
        capture_timestamp: "20240421131500",
        capture_iso: "2024-04-21T13:15:00+00:00",
        status_code: "200",
        mime_type: "text/html",
        digest: "DEMO_DIGEST_2",
        source_provider: "wayback_cdx",
      },
      {
        capture_id: "demo_cap_3",
        original_url: "https://www.asharqbusiness.com/demo-exports-clarified",
        archive_url: "https://web.archive.org/web/20240502110000/https://www.asharqbusiness.com/",
        capture_timestamp: "20240502110000",
        capture_iso: "2024-05-02T11:00:00+00:00",
        status_code: "200",
        mime_type: "text/html",
        digest: "DEMO_DIGEST_3",
        source_provider: "wayback_cdx",
      },
    ],
    snapshots: [
      {
        snapshot_id: "demo_snap_1",
        capture_id: "demo_cap_1",
        archive_url: "https://web.archive.org/web/20240418093000/https://www.stats.gov.sa/",
        original_url: "https://www.stats.gov.sa/demo-gastat-q1-2024",
        canonical_url: "https://www.stats.gov.sa/demo-gastat-q1-2024",
        capture_timestamp: "20240418093000",
        capture_iso: "2024-04-18T09:30:00+00:00",
        publication_date: "2024-04-18T09:30:00+03:00",
        modification_date: null,
        publisher: "General Authority for Statistics (GASTAT) — DEMO",
        author: "GASTAT Statistical Bulletin",
        title: "Q1 2024 International Trade Bulletin (DEMO)",
        body_text:
          "Preliminary estimates show total non-oil exports (including re-exports) rose 15% in Q1 2024 versus the same period of 2023.",
        normalized_body_for_matching: "",
        language: "en",
        simhash: "demo0001aabbccdd",
        word_count: 20,
        extraction_method: "demo_sample",
        extraction_warnings: [],
      },
      {
        snapshot_id: "demo_snap_2",
        capture_id: "demo_cap_2",
        archive_url: "https://web.archive.org/web/20240421131500/https://www.aleqt.com/",
        original_url: "https://www.aleqt.com/demo-exports-q1",
        canonical_url: "https://www.aleqt.com/demo-exports-q1",
        capture_timestamp: "20240421131500",
        capture_iso: "2024-04-21T13:15:00+00:00",
        publication_date: "2024-04-21T13:15:00+03:00",
        modification_date: null,
        publisher: "Al Eqtisadiah — DEMO",
        author: "Economic Desk",
        title: "Non-oil exports jump nearly 15% (DEMO)",
        body_text:
          "Non-oil exports jumped by nearly 15% in Q1, supported by better logistics flows and re-exports.",
        normalized_body_for_matching: "",
        language: "en",
        simhash: "demo0002aabbccdd",
        word_count: 16,
        extraction_method: "demo_sample",
        extraction_warnings: [],
      },
      {
        snapshot_id: "demo_snap_3",
        capture_id: "demo_cap_3",
        archive_url: "https://web.archive.org/web/20240502110000/https://www.asharqbusiness.com/",
        original_url: "https://www.asharqbusiness.com/demo-exports-clarified",
        canonical_url: "https://www.asharqbusiness.com/demo-exports-clarified",
        capture_timestamp: "20240502110000",
        capture_iso: "2024-05-02T11:00:00+00:00",
        publication_date: "2024-05-02T11:00:00+03:00",
        modification_date: null,
        publisher: "Asharq Business — DEMO",
        author: "Markets Desk",
        title: "National non-oil exports grow 11.4% (DEMO)",
        body_text:
          "National non-oil exports (excluding re-exports) grew 11.4%, reaching 15% once re-exported goods are included.",
        normalized_body_for_matching: "",
        language: "en",
        simhash: "demo0003aabbccdd",
        word_count: 15,
        extraction_method: "demo_sample",
        extraction_warnings: [],
      },
    ],
    version_graph: {
      nodes: ["demo_snap_1", "demo_snap_2", "demo_snap_3"],
      edges: [
        {
          from_snapshot_id: "demo_snap_1",
          to_snapshot_id: "demo_snap_2",
          from_timestamp: "20240418093000",
          to_timestamp: "20240421131500",
          similarity_score: 0.72,
          same_story: true,
          alignment_method: "demo_fixture",
          notes: "Framing broadened",
        },
        {
          from_snapshot_id: "demo_snap_2",
          to_snapshot_id: "demo_snap_3",
          from_timestamp: "20240421131500",
          to_timestamp: "20240502110000",
          similarity_score: 0.68,
          same_story: true,
          alignment_method: "demo_fixture",
          notes: "Definition clarified",
        },
      ],
      rejected_unrelated_ids: [],
      matching_notes: ["DEMO / تجريبي fixture — illustrative pitch scenario only."],
    },
    verified_changes: [
      {
        change_id: "demo_chg_1",
        before_text:
          "Preliminary estimates show total non-oil exports (including re-exports) rose 15% in Q1 2024 versus the same period of 2023.",
        after_text:
          "Non-oil exports jumped by nearly 15% in Q1, supported by better logistics flows and re-exports.",
        source_snapshot_a: "demo_snap_1",
        source_snapshot_b: "demo_snap_2",
        before_field: "body",
        after_field: "body",
        before_offset_start: 0,
        before_offset_end: 125,
        after_offset_start: 0,
        after_offset_end: 95,
        archive_url_a: "https://web.archive.org/web/20240418093000/https://www.stats.gov.sa/",
        archive_url_b: "https://web.archive.org/web/20240421131500/https://www.aleqt.com/",
        capture_timestamp_a: "20240418093000",
        capture_timestamp_b: "20240421131500",
        change_type: "softened",
        explanation_en:
          "Headline phrasing broadened from 'total non-oil exports (including re-exports) rose 15%' to 'nearly 15%'.",
        explanation_ar:
          "تغيّرت الصياغة من «إجمالي الصادرات غير النفطية (شاملة إعادة التصدير) 15%» إلى «بنحو 15%».",
        significance: "medium",
        verification_status: "VERIFIED CHANGE",
        evidence_quality: {
          exact_match_a: true,
          exact_match_b: true,
          offsets_valid: true,
          provenance_valid: true,
          deterministic_consistent: true,
          llm_audit_passed: true,
          computed_score: 1.0,
        },
        word_diff_tokens: [
          { op: "delete", text: "Preliminary" },
          { op: "delete", text: "estimates" },
          { op: "delete", text: "show" },
          { op: "delete", text: "total" },
          { op: "equal", text: "non-oil" },
          { op: "equal", text: "exports" },
          { op: "insert", text: "jumped" },
          { op: "insert", text: "by" },
          { op: "insert", text: "nearly" },
          { op: "equal", text: "15%" },
          { op: "equal", text: "in" },
          { op: "equal", text: "Q1" },
        ],
        deterministic_signals: ["DEMO fixture", "scope_qualifier"],
      },
      {
        change_id: "demo_chg_2",
        before_text:
          "Non-oil exports jumped by nearly 15% in Q1, supported by better logistics flows and re-exports.",
        after_text:
          "National non-oil exports (excluding re-exports) grew 11.4%, reaching 15% once re-exported goods are included.",
        source_snapshot_a: "demo_snap_2",
        source_snapshot_b: "demo_snap_3",
        before_field: "body",
        after_field: "body",
        before_offset_start: 0,
        before_offset_end: 95,
        after_offset_start: 0,
        after_offset_end: 109,
        archive_url_a: "https://web.archive.org/web/20240421131500/https://www.aleqt.com/",
        archive_url_b: "https://web.archive.org/web/20240502110000/https://www.asharqbusiness.com/",
        capture_timestamp_a: "20240421131500",
        capture_timestamp_b: "20240502110000",
        change_type: "numeric_change",
        explanation_en:
          "Both figures are accurate under different definitions: 15% includes re-exports, whereas 11.4% measures direct national non-oil exports.",
        explanation_ar:
          "الرقمان صحيحان مع اختلاف التعريف: 15% تشمل إعادة التصدير، بينما 11.4% تخص الصادرات الوطنية المباشرة.",
        significance: "high",
        verification_status: "VERIFIED CHANGE",
        evidence_quality: {
          exact_match_a: true,
          exact_match_b: true,
          offsets_valid: true,
          provenance_valid: true,
          deterministic_consistent: true,
          llm_audit_passed: true,
          computed_score: 1.0,
        },
        word_diff_tokens: [
          { op: "insert", text: "National" },
          { op: "equal", text: "non-oil" },
          { op: "equal", text: "exports" },
          { op: "insert", text: "(excluding" },
          { op: "insert", text: "re-exports)" },
          { op: "delete", text: "jumped" },
          { op: "delete", text: "by" },
          { op: "delete", text: "nearly" },
          { op: "delete", text: "15%" },
          { op: "insert", text: "grew" },
          { op: "insert", text: "11.4%," },
          { op: "insert", text: "reaching" },
          { op: "insert", text: "15%" },
        ],
        deterministic_signals: ["DEMO fixture", "Numbers changed: 15% -> 11.4% / 15%"],
      },
    ],
    possible_changes: [],
    memo: {
      origin_en:
        "Earliest demo source (GASTAT bulletin, 18 Apr 2024): 15% refers to total non-oil exports with re-exports included.",
      origin_ar:
        "أقدم مصدر في النموذج التجريبي (نشرة الهيئة العامة للإحصاء، ١٨ أبريل ٢٠٢٤): نسبة ١٥٪ تشمل إعادة التصدير.",
      timeline_en:
        "Three versions traced across 18 Apr, 21 Apr, and 2 May 2024 as coverage condensed and later separated re-exports.",
      timeline_ar:
        "تم تتبّع ثلاث نسخ بين ١٨ أبريل و٢ مايو ٢٠٢٤ حيث اختُصر التعريف ثم وُضّح الفرق لاحقاً.",
      key_findings_en:
        "Both 15% (total with re-exports) and 11.4% (direct national exports) are statistically consistent; confusion arose when the re-export qualifier was omitted.",
      key_findings_ar:
        "النسبتان ١٥٪ و١١.٤٪ صحيحتان إحصائياً، غير أن الالتباس نشأ عند حذف عبارة «شاملة إعادة التصدير».",
      why_it_matters_en:
        "Preserving statistical definitions prevents readers from treating two distinct trade measures as contradictory.",
      why_it_matters_ar:
        "الحفاظ على التعريف الإحصائي الدقيق يمنع التباس القراء بين مقياسين مختلفين للتجارة.",
      limitations_en:
        "DEMO / تجريبي fixture matching the Saudi Media Innovation Bootcamp presentation; not retrieved from live search.",
      limitations_ar:
        "نموذج DEMO / تجريبي توضيحي مطابق للعرض التقديمي، وليس نتيجة بحث حي في الأرشيف.",
      full_memo_en:
        "Origin: Earliest demo source (GASTAT, 18 Apr 2024) reports 15% including re-exports. What changed: Later coverage omitted the re-export qualifier before clarifying 11.4% for direct national exports. Limits: DEMO sample.",
      full_memo_ar:
        "الأصل: نشرة الإحصاء (١٨ أبريل ٢٠٢٤) أوردت ١٥٪ شاملة إعادة التصدير. ما تغيّر: بعض التغطيات حذفت التوضيح قبل التفريق بين ١١.٤٪ للصادرات المباشرة و١٥٪ بالإجمالي. الحدود: بيانات تجريبية.",
      word_count_en: 33,
      word_count_ar: 32,
      earliest_found_caveat: "DEMO / تجريبي sample data.",
    },
    diagnostics: {
      configured_primary_model: "DEMO",
      configured_secondary_model: "DEMO",
      configured_classifier_model: "DEMO",
      groq_calls: [],
      total_latency_ms: 0,
      total_tokens: 0,
      total_candidates_detected: 2,
      verified_change_count: 2,
      possible_change_count: 0,
      dropped_unverified_count: 0,
      dropped_failures: [],
      discovery_notes: ["DEMO / تجريبي — Sample data only."],
    },
    empty_state_message_en: "",
    empty_state_message_ar: "",
  };
}

export const mockAtharApi: AtharApiClient = {
  isMock: true,
  async getOfficialSources() {
    return {
      sources: [],
      registry_path: "cases/official_sources.json",
      exists: true,
      count: 0,
      warnings: [],
    };
  },
  async probeAvailability(url) {
    return {
      url,
      available: true,
      capture_count: 3,
      earliest_capture_iso: "2024-04-18T09:30:00+00:00",
      latest_capture_iso: "2024-05-02T11:00:00+00:00",
      message: "DEMO / تجريبي probe response",
    };
  },
  async investigate(params) {
    return buildDemoInvestigation(params.ui_language);
  },
  async listInvestigations() {
    return [];
  },
  async getInvestigation() {
    return buildDemoInvestigation("en");
  },
  async deleteInvestigation() {},
  async getDiagnostics() {
    return {
      environment: "demo",
      groq_api_key_configured: false,
      groq_max_retries: 3,
      configured_models: {},
      groq_live_check: {
        api_key_configured: false,
        reachable: false,
        available_models_count: 0,
        configured_models_present: {},
        error: "Mock client active",
      },
      search_providers_configured: [],
      semantic_embeddings_enabled: false,
      recent_verification_drops: [],
    };
  },
  async runEval() {
    throw new Error("Eval requires real backend API.");
  },
  compareModels: _compareModelsFallback,
  getExportMarkdownUrl: (id, lang) =>
    `/api/investigations/${encodeURIComponent(id)}/export/markdown?lang=${lang}`,
  getExportPdfUrl: (id, lang) =>
    `/api/investigations/${encodeURIComponent(id)}/export/pdf?lang=${lang}`,
  async listWatches() {
    return {
      watches: [],
      active_count: 0,
      max_per_user: 25,
      default_interval_minutes: 30,
      scheduler_enabled: false,
      email_provider_configured: false,
      whatsapp_provider_configured: false,
    };
  },
  async createWatch() {
    throw new Error("Watchlist requires real backend API.");
  },
  async updateWatch() {
    throw new Error("Watchlist requires real backend API.");
  },
  async checkWatchNow() {
    throw new Error("Watchlist requires real backend API.");
  },
  async unwatchStory() {},
  async listWatchNotifications() {
    return [];
  },
  async getShareCardMeta(id, lang) {
    return {
      investigation_id: id,
      lang,
      version_history_label: lang === "ar" ? "سجل النسخ" : "Version history",
      title: "DEMO / تجريبي",
      source: "ATHAR",
      changed_count: 1,
      changed_label: lang === "ar" ? "تغيّر مرة واحدة" : "Changed 1 time",
      date_range: "2024",
      before_excerpt: "Before",
      after_excerpt: "After",
      share_url: `/?id=${encodeURIComponent(id)}&screen=results`,
      card_url: `/api/investigations/${encodeURIComponent(id)}/share-card.png?format=card&lang=${lang}`,
      og_url: `/api/investigations/${encodeURIComponent(id)}/share-card.png?format=og&lang=${lang}`,
      alt_text: "ATHAR AI Version history card",
      is_demo: true,
    };
  },
  getShareCardPngUrl: (id, format, lang, download = false) =>
    `/api/investigations/${encodeURIComponent(id)}/share-card.png?format=${format}&lang=${lang}${download ? "&download=true" : ""}`,
};

async function _compareModelsFallback(): Promise<never> {
  throw new Error("Model comparison requires real backend API.");
}

// Active API client used across the entire UI.
// Swap `realAtharApi` -> `mockAtharApi` here for offline UI-only prototyping.
export const atharApi: AtharApiClient = realAtharApi;
