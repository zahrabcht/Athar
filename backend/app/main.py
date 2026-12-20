"""FastAPI application entrypoint for ATHAR AI."""

from __future__ import annotations

import html as html_lib
import re
from contextlib import asynccontextmanager
from dataclasses import asdict
from typing import Literal
from urllib.parse import quote

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, Field

from app.config import KNOWN_GROQ_MODELS, get_model_capabilities, get_settings
from app.schemas import (
    ArchiveAvailabilityProbe,
    ArchiveProbeRequest,
    EvalReport,
    InvestigateRequest,
    InvestigationResult,
    InvestigationSummary,
    OfficialSourcesResponse,
    ShareMetaResponse,
    WatchCheckReport,
    WatchCreateRequest,
    WatchListResponse,
    WatchNotificationRecord,
    WatchRecord,
    WatchUpdateRequest,
)
from app.security import FetchError, SSRFError, SlidingWindowRateLimiter, redact_secrets
from app.services.archive_discovery import ArchiveDiscoveryService
from app.services.evaluation import compare_model_configs, run_golden_set_evaluation
from app.services.groq_client import GroqInferenceError, GroqNotConfiguredError, GroqService
from app.services.memo_generator import render_memo_markdown, render_memo_pdf_bytes
from app.services.official_sources import OfficialSourceNotListedError, load_official_sources
from app.services.pipeline import run_investigation_pipeline
from app.services.share_card import (
    build_backend_demo_investigation,
    extract_share_card_metadata,
    render_share_card_png,
)
from app.services.watch_service import WatchLimitExceededError, WatchScheduler, WatchService
from app.storage import InvestigationStorage

settings = get_settings()
storage = InvestigationStorage(settings=settings)
watch_service = WatchService(settings=settings, storage=storage)
watch_scheduler = WatchScheduler(watch_service=watch_service, settings=settings)
rate_limiter = SlidingWindowRateLimiter(max_requests_per_min=settings.rate_limit_per_min)
_SAFE_USER_ID_RE = re.compile(r"[^A-Za-z0-9_\-.@]")


def _resolve_watch_user_id(request: Request, explicit_user_id: str = "") -> str:
    raw = (
        explicit_user_id
        or request.headers.get("x-athar-user-id", "")
        or request.cookies.get("athar_user_id", "")
        or "default_user"
    ).strip()
    cleaned = _SAFE_USER_ID_RE.sub("_", raw)[:64]
    return cleaned or "default_user"


class EvalRunRequest(BaseModel):
    use_live_groq: bool = False
    limit: int = Field(default=36, ge=1, le=50)


class EvalCompareRequest(BaseModel):
    model_a: str = Field(..., min_length=2, max_length=120)
    model_b: str = Field(..., min_length=2, max_length=120)
    limit: int = Field(default=10, ge=1, le=36)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    await storage.initialize()
    watch_scheduler.start()
    try:
        yield
    finally:
        await watch_scheduler.stop()


app = FastAPI(
    title="ATHAR AI Investigative Journalism API",
    version="1.0.0",
    description="Bilingual archival change detection, deterministic diffing, and verifiable newsroom memo API.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Accept", "X-Athar-User-Id"],
)


@app.middleware("http")
async def apply_rate_limit(request: Request, call_next):
    # Exempt lightweight static/health checks from strict rate limit
    if request.url.path in {"/api/health", "/docs", "/openapi.json"}:
        return await call_next(request)

    client_ip = request.client.host if request.client else "unknown"
    allowed, retry_after = rate_limiter.allow(client_ip)
    if not allowed:
        return JSONResponse(
            status_code=429,
            headers={"Retry-After": str(retry_after)},
            content={
                "detail": f"Rate limit exceeded. Retry after {retry_after} second(s)."
            },
        )
    return await call_next(request)


@app.get("/api/health")
async def health_check() -> dict[str, object]:
    cfg = get_settings()
    return {
        "status": "ok",
        "service": "athar-ai-backend",
        "groq_configured": cfg.groq_configured,
        "configured_models": {
            "primary": cfg.groq_primary_model,
            "secondary": cfg.groq_secondary_model,
            "classifier": cfg.groq_classifier_model,
        },
        "search_providers": cfg.search_providers_configured,
    }


@app.get("/api/diagnostics")
async def get_diagnostics() -> dict[str, object]:
    cfg = get_settings()
    groq_svc = GroqService(cfg)
    online_status = await groq_svc.verify_models_online()
    recent_failures = await storage.get_recent_verification_logs(limit=25)

    return {
        "environment": cfg.athar_env,
        "groq_api_key_configured": cfg.groq_configured,
        "groq_max_retries": cfg.groq_max_retries,
        "configured_models": {
            "primary": {
                "id": cfg.groq_primary_model,
                "capabilities": get_model_capabilities(cfg.groq_primary_model).__dict__,
            },
            "secondary": {
                "id": cfg.groq_secondary_model,
                "capabilities": get_model_capabilities(cfg.groq_secondary_model).__dict__,
            },
            "classifier": {
                "id": cfg.groq_classifier_model,
                "capabilities": get_model_capabilities(cfg.groq_classifier_model).__dict__,
            },
        },
        "known_groq_models": {k: v.__dict__ for k, v in KNOWN_GROQ_MODELS.items()},
        "groq_live_check": online_status,
        "search_providers_configured": cfg.search_providers_configured,
        "semantic_embeddings_enabled": cfg.enable_semantic_embeddings,
        "watch_scheduler_enabled": cfg.watch_scheduler_enabled,
        "watch_default_interval_minutes": cfg.watch_default_interval_minutes,
        "watch_max_per_user": cfg.watch_max_per_user,
        "email_notifications_configured": cfg.email_configured,
        "whatsapp_notifications_configured": cfg.whatsapp_configured,
        "recent_verification_drops": recent_failures,
    }


@app.get("/api/official-sources", response_model=OfficialSourcesResponse)
async def get_official_sources() -> OfficialSourcesResponse:
    """Return strictly the pages listed in cases/official_sources.json (no hardcoded examples)."""
    return load_official_sources(settings=get_settings())


@app.post("/api/archive/probe", response_model=ArchiveAvailabilityProbe)
async def probe_archive_availability(req: ArchiveProbeRequest) -> ArchiveAvailabilityProbe:
    svc = ArchiveDiscoveryService(get_settings())
    return await svc.probe_url_availability(req.url)


@app.post("/api/investigate", response_model=InvestigationResult)
async def create_investigation(req: InvestigateRequest) -> InvestigationResult:
    cfg = get_settings()
    try:
        result = await run_investigation_pipeline(req, settings=cfg)
        await storage.save_investigation(result)
        return result
    except GroqNotConfiguredError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except (SSRFError, OfficialSourceNotListedError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except (GroqInferenceError, FetchError) as exc:
        safe_msg = redact_secrets(str(exc), [cfg.groq_api_key])
        raise HTTPException(status_code=502, detail=safe_msg) from exc
    except Exception as exc:
        safe_msg = redact_secrets(f"Investigation failed unexpectedly: {type(exc).__name__}", [cfg.groq_api_key])
        raise HTTPException(status_code=500, detail=safe_msg) from exc


@app.get("/api/investigations", response_model=list[InvestigationSummary])
async def list_investigations(limit: int = Query(default=25, ge=1, le=100)) -> list[InvestigationSummary]:
    return await storage.list_investigations(limit=limit)


@app.get("/api/investigations/{investigation_id}", response_model=InvestigationResult)
async def get_investigation(investigation_id: str) -> InvestigationResult:
    item = await storage.get_investigation(investigation_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Investigation not found.")
    return item


@app.delete("/api/investigations/{investigation_id}")
async def delete_investigation(investigation_id: str) -> dict[str, bool]:
    deleted = await storage.delete_investigation(investigation_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Investigation not found.")
    return {"deleted": True}


@app.get("/api/investigations/{investigation_id}/export/markdown")
async def export_investigation_markdown(
    investigation_id: str,
    lang: Literal["en", "ar"] = "en",
) -> Response:
    item = await storage.get_investigation(investigation_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Investigation not found.")
    md = render_memo_markdown(item, lang=lang)
    filename = f"athar-memo-{investigation_id}-{lang}.md"
    return Response(
        content=md.encode("utf-8"),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/investigations/{investigation_id}/export/pdf")
async def export_investigation_pdf(
    investigation_id: str,
    lang: Literal["en", "ar"] = "en",
) -> Response:
    item = await storage.get_investigation(investigation_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Investigation not found.")
    pdf_bytes = render_memo_pdf_bytes(item, lang=lang)
    filename = f"athar-memo-{investigation_id}-{lang}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


async def _resolve_share_investigation(
    investigation_id: str, lang: Literal["en", "ar"]
) -> InvestigationResult:
    if investigation_id in {"demo", "demo_saudi_non_oil_exports"}:
        return build_backend_demo_investigation(lang=lang)
    item = await storage.get_investigation(investigation_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Investigation not found.")
    return item


@app.get("/api/investigations/{investigation_id}/share-meta", response_model=ShareMetaResponse)
async def get_share_card_meta(
    investigation_id: str,
    lang: Literal["en", "ar"] = "en",
) -> ShareMetaResponse:
    item = await _resolve_share_investigation(investigation_id, lang)
    meta = extract_share_card_metadata(
        item, lang=lang, public_base_url=get_settings().public_base_url
    )
    return ShareMetaResponse(**asdict(meta))


@app.get("/api/investigations/{investigation_id}/share-card.png")
async def get_share_card_png(
    investigation_id: str,
    format: Literal["card", "og"] = "card",
    lang: Literal["en", "ar"] = "en",
    download: bool = False,
) -> Response:
    item = await _resolve_share_investigation(investigation_id, lang)
    png_bytes, meta = render_share_card_png(
        item, fmt=format, lang=lang, settings=get_settings()
    )
    filename = f"athar-version-history-{format}-{investigation_id}-{lang}.png"
    disp_kind = "attachment" if download else "inline"
    return Response(
        content=png_bytes,
        media_type="image/png",
        headers={
            "Content-Disposition": f'{disp_kind}; filename="{filename}"',
            "X-Athar-Alt-Text": quote(meta.alt_text, safe=""),
            "Cache-Control": "public, max-age=300",
        },
    )


@app.get("/eval", response_model=EvalReport)
async def get_or_run_eval(
    use_live_groq: bool = False,
    limit: int = Query(default=36, ge=1, le=50),
    format: Literal["json", "markdown"] = "json",
):
    latest = await storage.get_latest_eval_run()
    if latest is None or use_live_groq or limit != latest.total_cases:
        latest = await run_golden_set_evaluation(
            use_live_groq=use_live_groq,
            limit=limit,
            settings=get_settings(),
        )
        await storage.save_eval_run(latest)
    if format == "markdown":
        return Response(content=latest.markdown_report, media_type="text/markdown; charset=utf-8")
    return latest


@app.post("/api/eval/run", response_model=EvalReport)
async def trigger_eval_run(req: EvalRunRequest) -> EvalReport:
    cfg = get_settings()
    if req.use_live_groq and not cfg.groq_configured:
        raise HTTPException(status_code=503, detail="GROQ_API_KEY is not configured for live Groq evaluation.")
    report = await run_golden_set_evaluation(
        use_live_groq=req.use_live_groq,
        limit=req.limit,
        settings=cfg,
    )
    await storage.save_eval_run(report)
    return report


@app.post("/api/eval/compare")
async def trigger_model_comparison(req: EvalCompareRequest) -> dict[str, object]:
    cfg = get_settings()
    if not cfg.groq_configured:
        raise HTTPException(status_code=503, detail="GROQ_API_KEY is not configured for live model comparison.")
    return await compare_model_configs(
        model_a=req.model_a,
        model_b=req.model_b,
        limit=req.limit,
        settings=cfg,
    )


@app.get("/api/watches", response_model=WatchListResponse)
async def list_watches(
    request: Request,
    include_unwatched: bool = False,
    limit: int = Query(default=50, ge=1, le=100),
) -> WatchListResponse:
    cfg = get_settings()
    user_id = _resolve_watch_user_id(request)
    watches = await storage.list_watches(
        user_id=user_id, include_unwatched=include_unwatched, limit=limit
    )
    active_count = await storage.count_active_watches_for_user(user_id)
    return WatchListResponse(
        watches=watches,
        active_count=active_count,
        max_per_user=cfg.watch_max_per_user,
        default_interval_minutes=cfg.watch_default_interval_minutes,
        scheduler_enabled=cfg.watch_scheduler_enabled,
        email_provider_configured=cfg.email_configured,
        whatsapp_provider_configured=cfg.whatsapp_configured,
    )


@app.post("/api/watches", response_model=WatchRecord)
async def create_watch(req: WatchCreateRequest, request: Request) -> WatchRecord:
    user_id = _resolve_watch_user_id(request, req.user_id)
    try:
        return await watch_service.create_watch(req, user_id=user_id, run_initial_fetch=True)
    except (SSRFError, OfficialSourceNotListedError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except WatchLimitExceededError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except Exception as exc:
        safe_msg = redact_secrets(
            f"Could not start story watch: {type(exc).__name__}", [get_settings().groq_api_key]
        )
        raise HTTPException(status_code=500, detail=safe_msg) from exc


@app.get("/api/watches/unwatch/{token}")
async def one_click_unwatch(token: str, request: Request):
    watch = await watch_service.unwatch_by_token(token)
    if watch is None:
        raise HTTPException(status_code=404, detail="Invalid or expired unwatch token.")

    accept = request.headers.get("accept", "").lower()
    if "application/json" in accept:
        return {"unwatched": True, "watch": watch}

    cfg = get_settings()
    back_url = f"{cfg.public_base_url}/?screen=watching"
    title_safe = html_lib.escape(watch.title or watch.url)
    is_ar = watch.ui_language == "ar"
    html_page = (
        f"<!doctype html><html lang='{'ar' if is_ar else 'en'}' dir='{'rtl' if is_ar else 'ltr'}'>"
        "<head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
        f"<title>{'تم إلغاء المراقبة — أثر' if is_ar else 'Story Unwatched — ATHAR AI'}</title></head>"
        "<body style='margin:0;padding:32px;background:#F4EBDD;color:#14213D;font-family:Segoe UI,Tahoma,Arial,sans-serif;'>"
        "<div style='max-width:540px;margin:40px auto;background:#FCF9F4;border:1px solid #DFD4C3;border-top:4px solid #0F5132;border-radius:16px;padding:24px;'>"
        f"<h1 style='margin:0 0 10px;font-size:20px;'>{'تم إلغاء مراقبة القصة' if is_ar else 'Story Watch Removed'}</h1>"
        f"<p style='margin:0 0 16px;font-size:14px;color:#5B5248;line-height:1.6;'>"
        + (
            f"تم إيقاف التنبيهات وإلغاء مراقبة: <strong>{title_safe}</strong>."
            if is_ar
            else f"You will no longer receive alerts for <strong>{title_safe}</strong>."
        )
        + "</p>"
        f"<a href='{html_lib.escape(back_url)}' style='display:inline-block;background:#0F5132;color:#FFFDF9;text-decoration:none;padding:10px 18px;border-radius:10px;font-size:13px;font-weight:700;'>"
        + ("العودة إلى قائمة المراقبة في أثر" if is_ar else "Return to Watching List in ATHAR AI")
        + "</a></div></body></html>"
    )
    return HTMLResponse(content=html_page)


@app.post("/api/watches/run-due", response_model=list[WatchCheckReport])
async def trigger_due_watch_checks(limit: int = Query(default=25, ge=1, le=50)) -> list[WatchCheckReport]:
    return await watch_service.run_due_checks(limit=limit)


@app.get("/api/watches/{watch_id}")
async def get_watch_detail(watch_id: str) -> dict[str, object]:
    watch = await storage.get_watch(watch_id)
    if watch is None:
        raise HTTPException(status_code=404, detail="Watched story not found.")
    versions = await storage.list_watch_versions(watch_id)
    notifications = await storage.list_watch_notifications(watch_id)
    return {"watch": watch, "versions": versions, "notifications": notifications}


@app.patch("/api/watches/{watch_id}", response_model=WatchRecord)
async def update_watch(watch_id: str, req: WatchUpdateRequest) -> WatchRecord:
    updated = await watch_service.update_watch(watch_id, req)
    if updated is None:
        raise HTTPException(status_code=404, detail="Watched story not found.")
    return updated


@app.post("/api/watches/{watch_id}/check", response_model=WatchCheckReport)
async def check_watch_now(watch_id: str) -> WatchCheckReport:
    try:
        return await watch_service.check_watch(watch_id, force=True)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Watched story not found.") from exc


@app.get("/api/watches/{watch_id}/notifications", response_model=list[WatchNotificationRecord])
async def list_watch_notifications(watch_id: str) -> list[WatchNotificationRecord]:
    watch = await storage.get_watch(watch_id)
    if watch is None:
        raise HTTPException(status_code=404, detail="Watched story not found.")
    return await storage.list_watch_notifications(watch_id)


@app.get("/api/watches/{watch_id}/versions")
async def list_watch_versions(watch_id: str) -> list[dict[str, object]]:
    watch = await storage.get_watch(watch_id)
    if watch is None:
        raise HTTPException(status_code=404, detail="Watched story not found.")
    return await storage.list_watch_versions(watch_id)


@app.delete("/api/watches/{watch_id}")
async def delete_or_unwatch(watch_id: str, purge: bool = False) -> dict[str, object]:
    if purge:
        deleted = await storage.delete_watch(watch_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="Watched story not found.")
        return {"deleted": True, "unwatched": True}
    watch = await watch_service.unwatch(watch_id)
    if watch is None:
        raise HTTPException(status_code=404, detail="Watched story not found.")
    return {"unwatched": True, "watch": watch}
