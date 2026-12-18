export type UILanguage = "en" | "ar";
export type ScreenId = "home" | "results" | "comparison" | "eval" | "diagnostics";
export type WorkspaceTab = "check" | "trace" | "compare" | "eval" | "diagnostics";

export type ChangeType =
  | "numeric_change"
  | "attribution_change"
  | "quote_altered"
  | "softened"
  | "escalated"
  | "deleted_passage"
  | "added_passage"
  | "headline_change"
  | "typo_or_cosmetic"
  | "correction_with_notice"
  | "stealth_edit"
  | "uncertain";

export type VerificationStatus =
  | "VERIFIED CHANGE"
  | "POSSIBLE CHANGE"
  | "UNVERIFIED"
  | "NO EVIDENCE FOUND";

export interface NormalizedInput {
  input_type: "url" | "claim";
  input_language: "ar" | "en" | "mixed" | "unknown";
  atomic_claim: string;
  named_entities: string[];
  dates: string[];
  numbers: string[];
  arabic_search_queries: string[];
  english_search_queries: string[];
  ambiguities: string[];
}

export interface CaptureRecord {
  capture_id: string;
  original_url: string;
  archive_url: string;
  capture_timestamp: string;
  capture_iso: string;
  status_code: string;
  mime_type: string;
  digest: string;
  source_provider: "wayback_cdx" | "memento" | "live_url" | "configured_search";
}

export interface ExtractedSnapshot {
  snapshot_id: string;
  capture_id: string;
  archive_url: string;
  original_url: string;
  canonical_url: string;
  capture_timestamp: string;
  capture_iso: string;
  publication_date: string | null;
  modification_date: string | null;
  publisher: string;
  author: string;
  title: string;
  body_text: string;
  normalized_body_for_matching: string;
  language: "ar" | "en" | "mixed" | "unknown";
  simhash: string;
  word_count: number;
  extraction_method: string;
  extraction_warnings: string[];
}

export interface VersionGraphEdge {
  from_snapshot_id: string;
  to_snapshot_id: string;
  from_timestamp: string;
  to_timestamp: string;
  similarity_score: number;
  same_story: boolean;
  alignment_method: string;
  notes: string;
}

export interface VersionGraph {
  nodes: string[];
  edges: VersionGraphEdge[];
  rejected_unrelated_ids: string[];
  matching_notes: string[];
}

export interface EvidenceQualityBreakdown {
  exact_match_a: boolean;
  exact_match_b: boolean;
  offsets_valid: boolean;
  provenance_valid: boolean;
  deterministic_consistent: boolean;
  llm_audit_passed: boolean;
  computed_score: number;
}

export interface WordDiffToken {
  op: "equal" | "delete" | "insert";
  text: string;
}

export interface VerifiedChange {
  change_id: string;
  before_text: string;
  after_text: string;
  source_snapshot_a: string;
  source_snapshot_b: string;
  before_field: "title" | "body";
  after_field: "title" | "body";
  before_offset_start: number;
  before_offset_end: number;
  after_offset_start: number;
  after_offset_end: number;
  archive_url_a: string;
  archive_url_b: string;
  capture_timestamp_a: string;
  capture_timestamp_b: string;
  change_type: ChangeType;
  explanation_en: string;
  explanation_ar: string;
  significance: "high" | "medium" | "low";
  verification_status: VerificationStatus;
  evidence_quality: EvidenceQualityBreakdown;
  word_diff_tokens: WordDiffToken[];
  deterministic_signals: string[];
}

export interface EditorMemo {
  origin_en: string;
  origin_ar: string;
  timeline_en: string;
  timeline_ar: string;
  key_findings_en: string;
  key_findings_ar: string;
  why_it_matters_en: string;
  why_it_matters_ar: string;
  limitations_en: string;
  limitations_ar: string;
  full_memo_en: string;
  full_memo_ar: string;
  word_count_en: number;
  word_count_ar: number;
  earliest_found_caveat: string;
}

export interface GroqCallTelemetry {
  stage: string;
  model: string;
  structured_mode: string;
  latency_ms: number;
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  retries: number;
  success: boolean;
  error_message: string;
}

export interface VerificationFailureLog {
  candidate_id: string;
  reason: string;
  snapshot_a_id: string;
  snapshot_b_id: string;
  dropped_at: string;
}

export interface InvestigationDiagnostics {
  configured_primary_model: string;
  configured_secondary_model: string;
  configured_classifier_model: string;
  groq_calls: GroqCallTelemetry[];
  total_latency_ms: number;
  total_tokens: number;
  total_candidates_detected: number;
  verified_change_count: number;
  possible_change_count: number;
  dropped_unverified_count: number;
  dropped_failures: VerificationFailureLog[];
  discovery_notes: string[];
}

export interface InvestigationResult {
  investigation_id: string;
  created_at: string;
  status: "completed" | "no_archives_found" | "partial_evidence" | "failed";
  input_text: string;
  input_type: "url" | "claim";
  ui_language: UILanguage;
  normalized_input: NormalizedInput;
  captures: CaptureRecord[];
  snapshots: ExtractedSnapshot[];
  version_graph: VersionGraph | null;
  verified_changes: VerifiedChange[];
  possible_changes: VerifiedChange[];
  memo: EditorMemo | null;
  diagnostics: InvestigationDiagnostics;
  empty_state_message_en: string;
  empty_state_message_ar: string;
  is_demo?: boolean;
}

export interface InvestigationSummary {
  investigation_id: string;
  created_at: string;
  status: string;
  input_text: string;
  input_type: "url" | "claim";
  input_language: string;
  snapshot_count: number;
  verified_change_count: number;
  title_preview: string;
}

export interface ArchiveAvailabilityProbe {
  url: string;
  available: boolean;
  capture_count: number;
  earliest_capture_iso: string | null;
  latest_capture_iso: string | null;
  message: string;
}

export interface DiagnosticsResponse {
  environment: string;
  groq_api_key_configured: boolean;
  groq_max_retries: number;
  configured_models: Record<
    string,
    {
      id: string;
      capabilities: {
        model_id: string;
        tier: string;
        structured_output: string;
        context_window: number;
        notes: string;
      };
    }
  >;
  groq_live_check: {
    api_key_configured: boolean;
    reachable: boolean;
    available_models_count: number;
    configured_models_present: Record<string, boolean>;
    error: string;
  };
  search_providers_configured: string[];
  semantic_embeddings_enabled: boolean;
  recent_verification_drops: VerificationFailureLog[];
}

export interface EvalCaseResult {
  case_id: string;
  category: string;
  language: "ar" | "en";
  passed: boolean;
  quote_exact_accuracy: number;
  expected_change_types: string[];
  predicted_change_types: string[];
  precision: number;
  recall: number;
  false_positive_rate: number;
  arabic_match_score: number | null;
  memo_faithful: boolean;
  latency_ms: number;
  notes: string;
}

export interface EvalReport {
  eval_id: string;
  created_at: string;
  total_cases: number;
  model_configuration: Record<string, string>;
  use_live_groq: boolean;
  snapshot_discovery_recall: number;
  version_matching_precision: number;
  change_detection_precision: number;
  change_detection_recall: number;
  quote_accuracy: number;
  false_positive_rate: number;
  arabic_matching_performance: number;
  memo_faithfulness: number;
  avg_latency_ms: number;
  groq_api_success_rate: number;
  case_results: EvalCaseResult[];
  markdown_report: string;
}
