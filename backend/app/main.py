"""FastAPI application entrypoint for ATHAR AI."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.config import KNOWN_GROQ_MODELS, get_model_capabilities, get_settings
from app.schemas import (
    ArchiveAvailabilityProbe,
    ArchiveProbeRequest,
    EvalReport,
    InvestigateRequest,
    InvestigationResult,
    InvestigationSummary,
)
from app.security import FetchError, SSRFError, SlidingWindowRateLimiter, redact_secrets
from app.services.archive_discovery import ArchiveDiscoveryService
from app.services.evaluation import compare_model_configs, run_golden_set_evaluation
from app.services.groq_client import GroqInferenceError, GroqNotConfiguredError, GroqService
from app.services.memo_generator import render_memo_markdown, render_memo_pdf_bytes
from app.services.pipeline import run_investigation_pipeline
from app.storage import InvestigationStorage

settings = get_settings()
storage = InvestigationStorage(settings=settings)
rate_limiter = SlidingWindowRateLimiter(max_requests_per_min=settings.rate_limit_per_min)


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
    yield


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
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Accept"],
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
        "recent_verification_drops": recent_failures,
    }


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
    except SSRFError as exc:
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
