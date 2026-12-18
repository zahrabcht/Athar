"""Strict Pydantic v2 schemas for ATHAR AI investigation pipeline, evidence, memo, and eval."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Literal
from pydantic import BaseModel, Field, field_validator, model_validator


_INVISIBLE_FORMAT_RE = re.compile(r"[\u200B-\u200F\u202A-\u202E\u2066-\u2069\uFEFF]+")


LanguageCode = Literal["ar", "en", "mixed", "unknown"]
InputType = Literal["url", "claim"]

ChangeType = Literal[
    "numeric_change",
    "attribution_change",
    "quote_altered",
    "softened",
    "escalated",
    "deleted_passage",
    "added_passage",
    "headline_change",
    "typo_or_cosmetic",
    "correction_with_notice",
    "stealth_edit",
    "uncertain",
]

VerificationStatus = Literal[
    "VERIFIED CHANGE",
    "POSSIBLE CHANGE",
    "UNVERIFIED",
    "NO EVIDENCE FOUND",
]

SignificanceLevel = Literal["high", "medium", "low"]


class InvestigateRequest(BaseModel):
    """User submission to ATHAR AI (article URL, Arabic claim, or English claim)."""

    input_text: str = Field(..., min_length=3, max_length=12000)
    ui_language: Literal["en", "ar"] = "en"
    max_snapshots: int = Field(default=6, ge=2, le=10)
    candidate_urls: list[str] = Field(default_factory=list, max_length=5)

    @field_validator("input_text")
    @classmethod
    def validate_visible_input_text(cls, value: str) -> str:
        stripped = _INVISIBLE_FORMAT_RE.sub("", value).strip()
        if len(stripped) < 3:
            raise ValueError("Input must contain at least 3 visible non-whitespace characters.")
        return stripped


class ArchiveProbeRequest(BaseModel):
    """Request to probe live Wayback CDX availability for a URL without running full diff."""

    url: str = Field(..., min_length=4, max_length=4096)


class NormalizedInput(BaseModel):
    """Stage 1 output from Groq input understanding (strictly grounded in user input)."""

    input_type: InputType
    input_language: LanguageCode
    atomic_claim: str
    named_entities: list[str]
    dates: list[str]
    numbers: list[str]
    arabic_search_queries: list[str]
    english_search_queries: list[str]
    ambiguities: list[str]


class GroqInputUnderstandingSchema(BaseModel):
    """Strict schema returned by Groq for Stage 1 input normalization."""

    input_language: Literal["ar", "en", "mixed"]
    atomic_claim: str
    named_entities: list[str]
    dates: list[str]
    numbers: list[str]
    arabic_search_queries: list[str]
    english_search_queries: list[str]
    ambiguities: list[str]


class CaptureRecord(BaseModel):
    """Metadata for a single real archive capture discovered via CDX or Memento."""

    capture_id: str
    original_url: str
    archive_url: str
    capture_timestamp: str  # YYYYMMDDhhmmss
    capture_iso: str        # ISO-8601 UTC
    status_code: str = "200"
    mime_type: str = "text/html"
    digest: str = ""
    source_provider: Literal["wayback_cdx", "memento", "live_url", "configured_search"] = "wayback_cdx"


class ExtractedSnapshot(BaseModel):
    """Stage 3 output: Extracted article content and metadata for one capture."""

    snapshot_id: str
    capture_id: str
    archive_url: str
    original_url: str
    canonical_url: str = ""
    capture_timestamp: str
    capture_iso: str
    publication_date: str | None = None
    modification_date: str | None = None
    publisher: str = ""
    author: str = ""
    title: str = ""
    body_text: str = ""
    normalized_body_for_matching: str = ""
    language: LanguageCode = "unknown"
    simhash: str = ""
    word_count: int = 0
    extraction_method: str = ""
    extraction_warnings: list[str] = Field(default_factory=list)


class VersionGraphEdge(BaseModel):
    """Chronological similarity edge between two extracted snapshots."""

    from_snapshot_id: str
    to_snapshot_id: str
    from_timestamp: str
    to_timestamp: str
    similarity_score: float = Field(ge=0.0, le=1.0)
    same_story: bool
    alignment_method: str
    notes: str = ""


class VersionGraph(BaseModel):
    """Stage 4 output: Chronological graph and matching diagnostics."""

    nodes: list[str]
    edges: list[VersionGraphEdge]
    rejected_unrelated_ids: list[str] = Field(default_factory=list)
    matching_notes: list[str] = Field(default_factory=list)


class DeterministicChangeCandidate(BaseModel):
    """Raw candidate change detected deterministically before LLM classification."""

    candidate_id: str
    snapshot_a_id: str
    snapshot_b_id: str
    deterministic_kind: str  # e.g. numeric, attribution, quote, headline, sentence_replace, deletion, addition
    before_text: str
    after_text: str
    before_start: int
    before_end: int
    after_start: int
    after_end: int
    before_field: Literal["title", "body"] = "body"
    after_field: Literal["title", "body"] = "body"
    numeric_details: str = ""
    attribution_details: str = ""
    entity_details: str = ""
    word_diff_tokens: list[dict[str, str]] = Field(default_factory=list)


class GroqChangeClassificationSchema(BaseModel):
    """Strict schema returned by Groq when classifying a deterministic change candidate."""

    change_type: ChangeType
    significance: SignificanceLevel
    neutral_explanation_en: str
    neutral_explanation_ar: str
    editorial_caution: str


class GroqSecondaryAuditSchema(BaseModel):
    """Strict schema for Stage 5 secondary LLM audit of verified quotes."""

    quotes_accurately_represent_context: bool
    explanation_matches_evidence: bool
    unsupported_claims_detected: bool
    audit_note: str


class EvidenceQualityBreakdown(BaseModel):
    """Explicit deterministic confidence components (never arbitrary LLM numbers)."""

    exact_match_a: bool
    exact_match_b: bool
    offsets_valid: bool
    provenance_valid: bool
    deterministic_consistent: bool
    llm_audit_passed: bool
    computed_score: float = Field(ge=0.0, le=1.0)


class VerifiedChange(BaseModel):
    """Stage 5 output: Fully traceable and verified change record."""

    change_id: str
    before_text: str
    after_text: str
    source_snapshot_a: str
    source_snapshot_b: str
    before_field: Literal["title", "body"] = "body"
    after_field: Literal["title", "body"] = "body"
    before_offset_start: int
    before_offset_end: int
    after_offset_start: int
    after_offset_end: int
    archive_url_a: str
    archive_url_b: str
    capture_timestamp_a: str
    capture_timestamp_b: str
    change_type: ChangeType
    explanation_en: str
    explanation_ar: str
    significance: SignificanceLevel
    verification_status: VerificationStatus
    evidence_quality: EvidenceQualityBreakdown
    word_diff_tokens: list[dict[str, str]] = Field(default_factory=list)
    deterministic_signals: list[str] = Field(default_factory=list)


class VerificationFailureLog(BaseModel):
    """Recorded failure when an evidence candidate fails verification and is dropped."""

    candidate_id: str
    reason: str
    snapshot_a_id: str
    snapshot_b_id: str
    dropped_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class EditorMemo(BaseModel):
    """Stage 6 bilingual newsroom memo strictly grounded in verified changes."""

    origin_en: str
    origin_ar: str
    timeline_en: str
    timeline_ar: str
    key_findings_en: str
    key_findings_ar: str
    why_it_matters_en: str
    why_it_matters_ar: str
    limitations_en: str
    limitations_ar: str
    full_memo_en: str
    full_memo_ar: str
    word_count_en: int
    word_count_ar: int
    earliest_found_caveat: str


class GroqMemoSchema(BaseModel):
    """Strict schema returned by Groq for generating the newsroom memo."""

    origin_en: str
    origin_ar: str
    timeline_en: str
    timeline_ar: str
    key_findings_en: str
    key_findings_ar: str
    why_it_matters_en: str
    why_it_matters_ar: str
    limitations_en: str
    limitations_ar: str


class GroqCallTelemetry(BaseModel):
    """Telemetry recorded per Groq API call."""

    stage: str
    model: str
    structured_mode: str
    latency_ms: float
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    retries: int
    success: bool
    error_message: str = ""


class ArchiveAvailabilityProbe(BaseModel):
    """Live archive availability response for UI command-center indicator."""

    url: str
    available: bool
    capture_count: int
    earliest_capture_iso: str | None = None
    latest_capture_iso: str | None = None
    message: str


class InvestigationDiagnostics(BaseModel):
    """Full diagnostics for transparency, reproducibility, and judging."""

    configured_primary_model: str
    configured_secondary_model: str
    configured_classifier_model: str
    groq_calls: list[GroqCallTelemetry] = Field(default_factory=list)
    total_latency_ms: float = 0.0
    total_tokens: int = 0
    total_candidates_detected: int = 0
    verified_change_count: int = 0
    possible_change_count: int = 0
    dropped_unverified_count: int = 0
    dropped_failures: list[VerificationFailureLog] = Field(default_factory=list)
    discovery_notes: list[str] = Field(default_factory=list)


class InvestigationResult(BaseModel):
    """Complete end-to-end investigation record persisted and rendered in UI."""

    investigation_id: str
    created_at: str
    status: Literal["completed", "no_archives_found", "partial_evidence", "failed"]
    input_text: str
    input_type: InputType
    ui_language: Literal["en", "ar"] = "en"
    normalized_input: NormalizedInput
    captures: list[CaptureRecord] = Field(default_factory=list)
    snapshots: list[ExtractedSnapshot] = Field(default_factory=list)
    version_graph: VersionGraph | None = None
    verified_changes: list[VerifiedChange] = Field(default_factory=list)
    possible_changes: list[VerifiedChange] = Field(default_factory=list)
    memo: EditorMemo | None = None
    diagnostics: InvestigationDiagnostics
    empty_state_message_en: str = ""
    empty_state_message_ar: str = ""

    @model_validator(mode="after")
    def _ensure_sorted_snapshots(self) -> "InvestigationResult":
        self.snapshots.sort(key=lambda s: s.capture_timestamp)
        return self


class InvestigationSummary(BaseModel):
    """Lightweight summary for sidebar history and recent investigations list."""

    investigation_id: str
    created_at: str
    status: str
    input_text: str
    input_type: InputType
    input_language: LanguageCode
    snapshot_count: int
    verified_change_count: int
    title_preview: str = ""


class EvalCaseResult(BaseModel):
    """Single Golden Set evaluation outcome."""

    case_id: str
    category: str
    language: Literal["ar", "en"]
    passed: bool
    quote_exact_accuracy: float
    expected_change_types: list[str]
    predicted_change_types: list[str]
    precision: float
    recall: float
    false_positive_rate: float
    arabic_match_score: float | None = None
    memo_faithful: bool
    latency_ms: float
    notes: str = ""


class EvalReport(BaseModel):
    """Aggregated Golden Set evaluation report returned by /eval."""

    eval_id: str
    created_at: str
    total_cases: int
    model_configuration: dict[str, str]
    use_live_groq: bool
    snapshot_discovery_recall: float
    version_matching_precision: float
    change_detection_precision: float
    change_detection_recall: float
    quote_accuracy: float
    false_positive_rate: float
    arabic_matching_performance: float
    memo_faithfulness: float
    avg_latency_ms: float
    groq_api_success_rate: float
    case_results: list[EvalCaseResult]
    markdown_report: str
