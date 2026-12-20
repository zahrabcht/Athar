"""Centralized configuration and Groq model registry for ATHAR AI."""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv

# Resolve project root (.env may sit in repo root or backend/)
_APP_DIR = Path(__file__).resolve().parent
_BACKEND_DIR = _APP_DIR.parent
_PROJECT_ROOT = _BACKEND_DIR.parent

for _env_candidate in (_PROJECT_ROOT / ".env", _BACKEND_DIR / ".env"):
    if _env_candidate.exists():
        load_dotenv(_env_candidate, override=False)


StructuredOutputSupport = Literal["json_schema_strict", "json_schema_best_effort", "json_object"]


@dataclass(frozen=True)
class GroqModelCapabilities:
    """Declared capabilities for Groq models verified against Groq docs."""

    model_id: str
    tier: Literal["fast", "balanced", "reasoning"]
    structured_output: StructuredOutputSupport
    context_window: int
    notes: str


# Known production & supported model capability profiles.
# Unknown/custom model IDs supplied via env default conservatively to json_object
# unless explicitly listed as strict-schema capable.
KNOWN_GROQ_MODELS: dict[str, GroqModelCapabilities] = {
    "openai/gpt-oss-20b": GroqModelCapabilities(
        model_id="openai/gpt-oss-20b",
        tier="fast",
        structured_output="json_schema_strict",
        context_window=131072,
        notes="Production fast reasoning model with token-level strict JSON Schema.",
    ),
    "openai/gpt-oss-120b": GroqModelCapabilities(
        model_id="openai/gpt-oss-120b",
        tier="reasoning",
        structured_output="json_schema_strict",
        context_window=131072,
        notes="Production flagship open-weight model with strict JSON Schema.",
    ),
    "llama-3.1-8b-instant": GroqModelCapabilities(
        model_id="llama-3.1-8b-instant",
        tier="fast",
        structured_output="json_object",
        context_window=131072,
        notes="Production ultra-fast Llama 3.1 8B model (JSON Object mode).",
    ),
    "llama-3.3-70b-versatile": GroqModelCapabilities(
        model_id="llama-3.3-70b-versatile",
        tier="balanced",
        structured_output="json_object",
        context_window=131072,
        notes="Production Llama 3.3 70B multilingual model (JSON Object mode).",
    ),
}


def get_model_capabilities(model_id: str) -> GroqModelCapabilities:
    """Return capability profile for a configured Groq model ID."""
    if model_id in KNOWN_GROQ_MODELS:
        return KNOWN_GROQ_MODELS[model_id]
    return GroqModelCapabilities(
        model_id=model_id,
        tier="balanced",
        structured_output="json_object",
        context_window=32768,
        notes="Custom configured Groq model (defaulting to json_object compatibility).",
    )


@dataclass(frozen=True)
class Settings:
    """Validated runtime configuration loaded strictly from environment variables."""

    groq_api_key: str
    groq_primary_model: str
    groq_secondary_model: str
    groq_classifier_model: str
    groq_fallback_model: str
    groq_max_retries: int

    tavily_api_key: str
    brave_search_api_key: str

    athar_env: str
    db_path: Path
    cors_origins: tuple[str, ...]
    rate_limit_per_min: int
    enable_semantic_embeddings: bool

    # Watch scheduler & politeness settings
    watch_default_interval_minutes: int = 30
    watch_max_per_user: int = 25
    watch_domain_min_interval_seconds: int = 30
    watch_domain_max_per_hour: int = 20
    watch_scheduler_enabled: bool = True
    watch_scheduler_poll_seconds: int = 30
    allow_local_watch_targets: bool = False
    public_base_url: str = "http://127.0.0.1:3000"
    official_sources_path: Path = _PROJECT_ROOT / "cases" / "official_sources.json"

    # Optional Email (SMTP) delivery settings
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_use_tls: bool = True

    # Optional WhatsApp delivery settings (twilio | meta_cloud)
    whatsapp_provider: str = ""
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_whatsapp_from: str = ""
    whatsapp_access_token: str = ""
    whatsapp_phone_number_id: str = ""

    @property
    def email_configured(self) -> bool:
        return bool(self.smtp_host.strip() and (self.smtp_from.strip() or self.smtp_username.strip()))

    @property
    def whatsapp_configured(self) -> bool:
        prov = self.whatsapp_provider.strip().lower()
        if prov == "twilio":
            return bool(self.twilio_account_sid and self.twilio_auth_token and self.twilio_whatsapp_from)
        if prov == "meta_cloud":
            return bool(self.whatsapp_access_token and self.whatsapp_phone_number_id)
        return False

    @property
    def groq_configured(self) -> bool:
        key = self.groq_api_key.strip()
        return bool(key) and not key.lower().startswith("your_")

    @property
    def search_providers_configured(self) -> list[str]:
        providers: list[str] = []
        if self.tavily_api_key.strip():
            providers.append("tavily")
        if self.brave_search_api_key.strip():
            providers.append("brave")
        return providers


def _parse_bool(raw: str | None, default: bool = False) -> bool:
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _parse_int(raw: str | None, default: int, minimum: int = 0, maximum: int = 1000) -> int:
    if raw is None or not raw.strip():
        return default
    try:
        value = int(raw.strip())
    except ValueError:
        return default
    return max(minimum, min(maximum, value))


def _resolve_db_path(raw: str | None) -> Path:
    default_path = _BACKEND_DIR / "data" / "athar.db"
    if not raw or not raw.strip():
        return default_path
    p = Path(raw.strip())
    if not p.is_absolute():
        p = (_PROJECT_ROOT / p).resolve()
    return p


def _resolve_official_sources_path(raw: str | None) -> Path:
    default_path = _PROJECT_ROOT / "cases" / "official_sources.json"
    if not raw or not raw.strip():
        return default_path
    p = Path(raw.strip())
    if not p.is_absolute():
        p = (_PROJECT_ROOT / p).resolve()
    return p


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Load and cache runtime settings from environment variables."""
    # Re-load .env if present in case it was created after import
    for candidate in (_PROJECT_ROOT / ".env", _BACKEND_DIR / ".env"):
        if candidate.exists():
            load_dotenv(candidate, override=False)

    cors_raw = os.getenv("ATHAR_CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000")
    cors_origins = tuple(o.strip() for o in cors_raw.split(",") if o.strip())

    return Settings(
        groq_api_key=os.getenv("GROQ_API_KEY", "").strip(),
        groq_primary_model=os.getenv("GROQ_PRIMARY_MODEL", "openai/gpt-oss-20b").strip()
        or "openai/gpt-oss-20b",
        groq_secondary_model=os.getenv("GROQ_SECONDARY_MODEL", "openai/gpt-oss-120b").strip()
        or "openai/gpt-oss-120b",
        groq_classifier_model=os.getenv("GROQ_CLASSIFIER_MODEL", "openai/gpt-oss-20b").strip()
        or "openai/gpt-oss-20b",
        groq_fallback_model=os.getenv("GROQ_FALLBACK_MODEL", "").strip(),
        groq_max_retries=_parse_int(os.getenv("GROQ_MAX_RETRIES"), default=3, minimum=1, maximum=8),
        tavily_api_key=os.getenv("TAVILY_API_KEY", "").strip(),
        brave_search_api_key=os.getenv("BRAVE_SEARCH_API_KEY", "").strip(),
        athar_env=os.getenv("ATHAR_ENV", "development").strip() or "development",
        db_path=_resolve_db_path(os.getenv("ATHAR_DB_PATH")),
        cors_origins=cors_origins or ("http://localhost:3000",),
        rate_limit_per_min=_parse_int(
            os.getenv("ATHAR_RATE_LIMIT_PER_MIN"), default=30, minimum=1, maximum=600
        ),
        enable_semantic_embeddings=_parse_bool(
            os.getenv("ATHAR_ENABLE_SEMANTIC_EMBEDDINGS"), default=False
        ),
        watch_default_interval_minutes=_parse_int(
            os.getenv("ATHAR_WATCH_DEFAULT_INTERVAL_MINUTES"), default=30, minimum=1, maximum=10080
        ),
        watch_max_per_user=_parse_int(
            os.getenv("ATHAR_WATCH_MAX_PER_USER"), default=25, minimum=1, maximum=100
        ),
        watch_domain_min_interval_seconds=_parse_int(
            os.getenv("ATHAR_WATCH_DOMAIN_MIN_INTERVAL_SECONDS"), default=30, minimum=0, maximum=3600
        ),
        watch_domain_max_per_hour=_parse_int(
            os.getenv("ATHAR_WATCH_DOMAIN_MAX_PER_HOUR"), default=20, minimum=1, maximum=500
        ),
        watch_scheduler_enabled=_parse_bool(
            os.getenv("ATHAR_WATCH_SCHEDULER_ENABLED"), default=True
        ),
        watch_scheduler_poll_seconds=_parse_int(
            os.getenv("ATHAR_WATCH_SCHEDULER_POLL_SECONDS"), default=30, minimum=2, maximum=3600
        ),
        allow_local_watch_targets=False,
        public_base_url=(os.getenv("ATHAR_PUBLIC_BASE_URL", "http://127.0.0.1:3000").strip() or "http://127.0.0.1:3000").rstrip("/"),
        official_sources_path=_resolve_official_sources_path(os.getenv("ATHAR_OFFICIAL_SOURCES_PATH")),
        smtp_host=os.getenv("SMTP_HOST", "").strip(),
        smtp_port=_parse_int(os.getenv("SMTP_PORT"), default=587, minimum=1, maximum=65535),
        smtp_username=os.getenv("SMTP_USERNAME", "").strip(),
        smtp_password=os.getenv("SMTP_PASSWORD", "").strip(),
        smtp_from=os.getenv("SMTP_FROM", "").strip(),
        smtp_use_tls=_parse_bool(os.getenv("SMTP_USE_TLS"), default=True),
        whatsapp_provider=os.getenv("WHATSAPP_PROVIDER", "").strip().lower(),
        twilio_account_sid=os.getenv("TWILIO_ACCOUNT_SID", "").strip(),
        twilio_auth_token=os.getenv("TWILIO_AUTH_TOKEN", "").strip(),
        twilio_whatsapp_from=os.getenv("TWILIO_WHATSAPP_FROM", "").strip(),
        whatsapp_access_token=os.getenv("WHATSAPP_ACCESS_TOKEN", "").strip(),
        whatsapp_phone_number_id=os.getenv("WHATSAPP_PHONE_NUMBER_ID", "").strip(),
    )


def reload_settings() -> Settings:
    """Clear cached settings and reload from environment/.env."""
    get_settings.cache_clear()
    return get_settings()
