"""Real Groq async inference client with strict Structured Outputs, exponential backoff, and telemetry."""

from __future__ import annotations

import asyncio
import json
import random
import time
from typing import Any, TypeVar

import groq
from groq import AsyncGroq
from pydantic import BaseModel, ValidationError

from app.config import Settings, get_model_capabilities, get_settings
from app.schemas import GroqCallTelemetry
from app.security import redact_secrets

T = TypeVar("T", bound=BaseModel)


class GroqNotConfiguredError(RuntimeError):
    """Raised when GROQ_API_KEY is missing or unconfigured."""


class GroqInferenceError(RuntimeError):
    """Raised when Groq inference fails after retries or returns invalid output."""

    def __init__(self, message: str, telemetry: GroqCallTelemetry | None = None) -> None:
        super().__init__(message)
        self.telemetry = telemetry


def _dereference_and_strictify(node: Any, defs: dict[str, Any]) -> Any:
    """Inline $defs/$ref and enforce Groq strict JSON Schema rules recursively."""
    if isinstance(node, list):
        return [_dereference_and_strictify(item, defs) for item in node]
    if not isinstance(node, dict):
        return node

    if "$ref" in node:
        ref_path = node["$ref"]
        ref_name = ref_path.split("/")[-1]
        if ref_name in defs:
            resolved = _dereference_and_strictify(dict(defs[ref_name]), defs)
            return resolved

    cleaned: dict[str, Any] = {}
    for key, val in node.items():
        if key in {"$defs", "title", "default", "description"}:
            # Keep concise description if scalar, drop title/default/$defs
            if key == "description" and isinstance(val, str):
                cleaned[key] = val
            continue
        cleaned[key] = _dereference_and_strictify(val, defs)

    if cleaned.get("type") == "object" or "properties" in cleaned:
        props = cleaned.get("properties", {})
        cleaned["type"] = "object"
        cleaned["properties"] = {
            prop_name: _dereference_and_strictify(prop_schema, defs)
            for prop_name, prop_schema in props.items()
        }
        cleaned["required"] = list(cleaned["properties"].keys())
        cleaned["additionalProperties"] = False

    if cleaned.get("type") == "array" and "items" in cleaned:
        cleaned["items"] = _dereference_and_strictify(cleaned["items"], defs)

    return cleaned


def build_strict_json_schema(model_cls: type[BaseModel]) -> dict[str, Any]:
    """Convert a Pydantic model into a Groq strict-compatible JSON Schema."""
    raw = model_cls.model_json_schema()
    defs = raw.get("$defs", {})
    return _dereference_and_strictify(raw, defs)


def _extract_retry_after_seconds(exc: Exception) -> float | None:
    response = getattr(exc, "response", None)
    if response is not None:
        headers = getattr(response, "headers", None)
        if headers:
            raw = headers.get("retry-after") or headers.get("Retry-After")
            if raw:
                try:
                    return max(0.5, min(28.0, float(raw) + 0.4))
                except ValueError:
                    pass

    # Fallback: parse "Please try again in 6s" or "try again in 650ms" from Groq 429 body
    import re

    msg = str(exc)
    m_ms = re.search(r"try again in\s+(\d+(?:\.\d+)?)\s*ms", msg, re.IGNORECASE)
    if m_ms:
        return max(0.5, min(28.0, (float(m_ms.group(1)) / 1000.0) + 0.4))
    m_s = re.search(r"try again in\s+(\d+(?:\.\d+)?)\s*s", msg, re.IGNORECASE)
    if m_s:
        return max(1.0, min(28.0, float(m_s.group(1)) + 0.6))
    return None


class GroqService:
    """Centralized async Groq client wrapper with retry, rate-limit handling, and telemetry."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def _build_client(self) -> AsyncGroq:
        if not self.settings.groq_configured:
            raise GroqNotConfiguredError(
                "GROQ_API_KEY is not configured. Set GROQ_API_KEY in .env on the backend."
            )
        return AsyncGroq(
            api_key=self.settings.groq_api_key,
            timeout=45.0,
            max_retries=0,  # Managed explicitly below with telemetry and Retry-After support
        )

    async def verify_models_online(self) -> dict[str, Any]:
        """Query Groq /models endpoint to confirm real API auth and configured model availability."""
        if not self.settings.groq_configured:
            return {
                "api_key_configured": False,
                "reachable": False,
                "available_models_count": 0,
                "configured_models_present": {},
                "error": "GROQ_API_KEY is not set.",
            }

        client = self._build_client()
        try:
            resp = await client.models.list()
            available_ids = {m.id for m in getattr(resp, "data", []) if getattr(m, "id", None)}
            configured = {
                "primary": self.settings.groq_primary_model,
                "secondary": self.settings.groq_secondary_model,
                "classifier": self.settings.groq_classifier_model,
            }
            present = {role: (mid in available_ids) for role, mid in configured.items()}
            return {
                "api_key_configured": True,
                "reachable": True,
                "available_models_count": len(available_ids),
                "configured_models_present": present,
                "error": "",
            }
        except Exception as exc:
            return {
                "api_key_configured": True,
                "reachable": False,
                "available_models_count": 0,
                "configured_models_present": {},
                "error": redact_secrets(str(exc), [self.settings.groq_api_key]),
            }
        finally:
            await client.close()

    async def complete_structured(
        self,
        *,
        stage: str,
        model_id: str,
        schema_cls: type[T],
        schema_name: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.1,
        max_completion_tokens: int = 1800,
        allow_fallback: bool = False,
    ) -> tuple[T, GroqCallTelemetry]:
        """Execute a real Groq structured output call with retries and explicit telemetry."""
        models_to_try = [model_id]
        if (
            allow_fallback
            and self.settings.groq_fallback_model
            and self.settings.groq_fallback_model != model_id
        ):
            models_to_try.append(self.settings.groq_fallback_model)

        last_error = ""
        last_telemetry: GroqCallTelemetry | None = None

        for active_model in models_to_try:
            caps = get_model_capabilities(active_model)
            strict_schema = build_strict_json_schema(schema_cls)

            if caps.structured_output == "json_schema_strict":
                response_format: dict[str, Any] = {
                    "type": "json_schema",
                    "json_schema": {
                        "name": schema_name,
                        "strict": True,
                        "schema": strict_schema,
                    },
                }
                effective_system = system_prompt
                mode_label = "json_schema_strict"
            elif caps.structured_output == "json_schema_best_effort":
                response_format = {
                    "type": "json_schema",
                    "json_schema": {
                        "name": schema_name,
                        "strict": False,
                        "schema": strict_schema,
                    },
                }
                effective_system = system_prompt
                mode_label = "json_schema_best_effort"
            else:
                response_format = {"type": "json_object"}
                effective_system = (
                    f"{system_prompt}\n\nReturn ONLY valid JSON matching this JSON schema:\n"
                    f"{json.dumps(strict_schema, ensure_ascii=False)}"
                )
                mode_label = "json_object"

            result, telemetry = await self._call_with_retries(
                stage=stage,
                model_id=active_model,
                mode_label=mode_label,
                schema_cls=schema_cls,
                system_prompt=effective_system,
                user_prompt=user_prompt,
                response_format=response_format,
                temperature=temperature,
                max_completion_tokens=max_completion_tokens,
            )
            last_telemetry = telemetry
            if result is not None:
                return result, telemetry
            last_error = telemetry.error_message

        raise GroqInferenceError(
            f"Groq structured inference failed at stage '{stage}' on model '{model_id}': {last_error}",
            telemetry=last_telemetry,
        )

    async def _call_with_retries(
        self,
        *,
        stage: str,
        model_id: str,
        mode_label: str,
        schema_cls: type[T],
        system_prompt: str,
        user_prompt: str,
        response_format: dict[str, Any],
        temperature: float,
        max_completion_tokens: int,
    ) -> tuple[T | None, GroqCallTelemetry]:
        client = self._build_client()
        max_attempts = max(1, self.settings.groq_max_retries)
        retries_used = 0
        total_start = time.perf_counter()
        last_err_msg = ""

        try:
            is_reasoning_model = "gpt-oss" in model_id or "qwen" in model_id
            effective_max_tokens = max(max_completion_tokens, 3072) if is_reasoning_model else max_completion_tokens

            for attempt in range(max_attempts):
                try:
                    kwargs: dict[str, Any] = {
                        "model": model_id,
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                        "response_format": response_format,
                        "temperature": temperature,
                        "max_completion_tokens": effective_max_tokens,
                    }
                    if "gpt-oss" in model_id:
                        kwargs["reasoning_effort"] = "low"

                    completion = await client.chat.completions.create(**kwargs)

                    latency_ms = round((time.perf_counter() - total_start) * 1000.0, 2)
                    usage = getattr(completion, "usage", None)
                    prompt_tokens = int(getattr(usage, "prompt_tokens", 0) or 0)
                    completion_tokens = int(getattr(usage, "completion_tokens", 0) or 0)
                    total_tokens = int(getattr(usage, "total_tokens", 0) or (prompt_tokens + completion_tokens))

                    content = completion.choices[0].message.content or ""
                    parsed_dict = json.loads(content)
                    validated = schema_cls.model_validate(parsed_dict)

                    return validated, GroqCallTelemetry(
                        stage=stage,
                        model=model_id,
                        structured_mode=mode_label,
                        latency_ms=latency_ms,
                        prompt_tokens=prompt_tokens,
                        completion_tokens=completion_tokens,
                        total_tokens=total_tokens,
                        retries=retries_used,
                        success=True,
                    )

                except (groq.RateLimitError, groq.APITimeoutError, groq.APIConnectionError) as exc:
                    retries_used += 1
                    last_err_msg = redact_secrets(
                        f"{type(exc).__name__}: {exc}", [self.settings.groq_api_key]
                    )
                    if attempt + 1 >= max_attempts:
                        break
                    retry_after = _extract_retry_after_seconds(exc)
                    backoff = retry_after if retry_after is not None else min(12.0, (2 ** attempt) + random.uniform(0.1, 0.6))
                    await asyncio.sleep(backoff)

                except groq.APIStatusError as exc:
                    status_code = getattr(exc, "status_code", 500)
                    last_err_msg = redact_secrets(
                        f"HTTP {status_code}: {exc}", [self.settings.groq_api_key]
                    )
                    if status_code in {429, 500, 502, 503, 504} and attempt + 1 < max_attempts:
                        retries_used += 1
                        retry_after = _extract_retry_after_seconds(exc)
                        backoff = retry_after if retry_after is not None else min(12.0, (2 ** attempt) + random.uniform(0.1, 0.6))
                        await asyncio.sleep(backoff)
                        continue
                    # If 400 json_validate_failed happened (e.g. reasoning consumed token budget), raise token cap
                    if status_code == 400 and attempt + 1 < max_attempts:
                        retries_used += 1
                        if "json_validate_failed" in last_err_msg and effective_max_tokens < 8192:
                            effective_max_tokens = min(8192, effective_max_tokens * 2)
                            await asyncio.sleep(0.3)
                            continue
                        if response_format.get("type") == "json_schema":
                            response_format = {"type": "json_object"}
                            mode_label = "json_object_fallback"
                            system_prompt = (
                                f"{system_prompt}\n\nRespond with a valid JSON object strictly matching the requested fields."
                            )
                            continue
                    break

                except (json.JSONDecodeError, ValidationError) as exc:
                    retries_used += 1
                    last_err_msg = f"Structured validation failed: {type(exc).__name__}"
                    if attempt + 1 >= max_attempts:
                        break
                    if isinstance(exc, json.JSONDecodeError) and effective_max_tokens < 8192:
                        effective_max_tokens = min(8192, effective_max_tokens * 2)
                    await asyncio.sleep(0.35)

            latency_ms = round((time.perf_counter() - total_start) * 1000.0, 2)
            return None, GroqCallTelemetry(
                stage=stage,
                model=model_id,
                structured_mode=mode_label,
                latency_ms=latency_ms,
                prompt_tokens=0,
                completion_tokens=0,
                total_tokens=0,
                retries=retries_used,
                success=False,
                error_message=last_err_msg,
            )
        finally:
            await client.close()
