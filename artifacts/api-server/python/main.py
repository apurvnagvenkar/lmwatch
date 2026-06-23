"""FastAPI application — LMs to Look Out For backend."""
import os
import logging
from typing import Optional

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from .db import engine, Base
from .models_db import Model, IngestJob, Feedback, PendingModel, DiscoveryRun, EnrichUsage
from .routes.health import router as health_router
from .routes.models import router as models_router
from .routes.ingest import router as ingest_router
from .routes.devices import router as devices_router
from .routes.stats import router as stats_router
from .routes.fit_check import router as fit_check_router
from .routes.compare import router as compare_router
from .routes.enrich import router as enrich_router
from .routes.feedback import router as feedback_router
from .routes.discoveries import router as discoveries_router

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Create tables on startup
Base.metadata.create_all(bind=engine)


def _run_migrations():
    """Idempotent column additions — create_all does not ALTER existing tables."""
    from sqlalchemy import text
    statements = [
        "ALTER TABLE models ADD COLUMN IF NOT EXISTS ai_summary TEXT",
        "ALTER TABLE models ADD COLUMN IF NOT EXISTS ai_highlights JSONB",
        "ALTER TABLE models ADD COLUMN IF NOT EXISTS ai_use_cases JSONB",
        "ALTER TABLE models ADD COLUMN IF NOT EXISTS ai_benchmarks JSONB",
        "ALTER TABLE models ADD COLUMN IF NOT EXISTS ai_edge_notes TEXT",
        "ALTER TABLE models ADD COLUMN IF NOT EXISTS ai_sources JSONB",
        "ALTER TABLE models ADD COLUMN IF NOT EXISTS ai_enriched_at TIMESTAMP",
        "ALTER TABLE models ADD COLUMN IF NOT EXISTS ai_model_used VARCHAR",
    ]
    with engine.begin() as conn:
        for stmt in statements:
            conn.execute(text(stmt))


_run_migrations()

app = FastAPI(title="LMs to Look Out For API", version="0.1.0")


def _build_allowed_origins() -> list[str]:
    """Restrict CORS to this app's own origin(s). Fails closed — never wildcard.

    Sources (all optional, deduped):
      - REPLIT_DEV_DOMAIN — the workspace dev preview domain
      - REPLIT_DOMAINS — comma-separated published deployment domains
      - CORS_ALLOW_ORIGINS — comma-separated extra origins (e.g. http://localhost
        ports) for local development

    Replit domains are bare hostnames served over HTTPS, so we prefix https://.
    CORS_ALLOW_ORIGINS entries are taken verbatim (must include scheme).

    If nothing resolves (bare local run with no env), we fall back to a narrow
    set of localhost dev origins — NOT a wildcard — so the policy is always an
    explicit allowlist of first-party origins.
    """
    origins: list[str] = []

    dev_domain = os.environ.get("REPLIT_DEV_DOMAIN", "").strip()
    if dev_domain:
        origins.append(f"https://{dev_domain}")

    for domain in os.environ.get("REPLIT_DOMAINS", "").split(","):
        domain = domain.strip()
        if domain:
            origins.append(f"https://{domain}")

    for origin in os.environ.get("CORS_ALLOW_ORIGINS", "").split(","):
        origin = origin.strip()
        if origin:
            origins.append(origin)

    if not origins:
        # No Replit/env origins configured — default to narrowly-scoped localhost
        # dev origins (the Vite dev server port) instead of a wildcard.
        logger.warning(
            "No CORS origins resolved from REPLIT_DEV_DOMAIN/REPLIT_DOMAINS/"
            "CORS_ALLOW_ORIGINS; defaulting to localhost dev origins only. "
            "Set CORS_ALLOW_ORIGINS to override."
        )
        origins = [
            "http://localhost:22333",
            "http://127.0.0.1:22333",
        ]

    # Dedupe while preserving order.
    seen: set[str] = set()
    deduped = [o for o in origins if not (o in seen or seen.add(o))]
    return deduped


_allowed_origins = _build_allowed_origins()
logger.info("CORS restricted to: %s", ", ".join(_allowed_origins))
app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health_router)
app.include_router(models_router)
app.include_router(ingest_router)
app.include_router(devices_router)
app.include_router(stats_router)
app.include_router(fit_check_router)
app.include_router(compare_router)
app.include_router(enrich_router)
app.include_router(feedback_router)
app.include_router(discoveries_router)

scheduler: Optional[AsyncIOScheduler] = None


@app.on_event("startup")
async def start_discovery_scheduler():
    """Start the daily background job that stages the latest HF uploads for review.

    In-process APScheduler (one worker → one scheduler). For Replit Autoscale or
    multi-instance deployments, prefer a Replit Scheduled Deployment instead.
    """
    global scheduler
    if scheduler is not None:
        return
    try:
        from .discovery import discover_latest
        scheduler = AsyncIOScheduler(timezone="UTC")
        scheduler.add_job(
            discover_latest,
            trigger=CronTrigger(hour=6, minute=0),
            id="daily_discovery",
            max_instances=1,
            coalesce=True,
            replace_existing=True,
        )
        scheduler.start()
        logger.info("Discovery scheduler started (daily at 06:00 UTC)")
    except Exception as e:
        logger.error("Failed to start discovery scheduler: %s", e)


@app.on_event("startup")
async def seed_if_empty():
    """Seed a handful of notable SLMs on first startup."""
    from sqlalchemy.orm import Session
    from .db import SessionLocal
    import asyncio
    from .hf_extractor import extract_model
    from .models_db import Model
    from datetime import datetime

    db: Session = SessionLocal()
    try:
        count = db.query(Model).count()
        if count > 0:
            return

        seed_models = [
            "microsoft/Phi-3-mini-4k-instruct",
            "microsoft/Phi-3.5-mini-instruct",
            "Qwen/Qwen2.5-1.5B-Instruct",
            "Qwen/Qwen2.5-7B-Instruct",
            "google/gemma-3-1b-it",
            "meta-llama/Llama-3.2-3B-Instruct",
            "mistralai/Mistral-7B-Instruct-v0.3",
            "TinyLlama/TinyLlama-1.1B-Chat-v1.0",
            "HuggingFaceTB/SmolLM2-1.7B-Instruct",
            # Qwen3 (public)
            "Qwen/Qwen3-0.6B",
            "Qwen/Qwen3-1.7B",
            "Qwen/Qwen3-4B",
            "Qwen/Qwen3-8B",
            "Qwen/Qwen3-30B-A3B",
            # Gemma 4 (gated; partial metadata without HF_TOKEN)
            "google/gemma-4-E2B-it",
            "google/gemma-4-E4B-it",
            "google/gemma-4-26B-A4B-it",
        ]

        logger.info("Seeding %d initial models...", len(seed_models))
        for hf_id in seed_models:
            try:
                data = await extract_model(hf_id)
                m = Model()
                m.hf_model_id = hf_id
                for key, val in data.items():
                    if key != "hf_model_id" and hasattr(m, key):
                        setattr(m, key, val)
                m.ingested_at = datetime.utcnow()
                db.add(m)
                db.commit()
                logger.info("Seeded %s", hf_id)
            except Exception as e:
                logger.warning("Failed to seed %s: %s", hf_id, e)
                db.rollback()
    finally:
        db.close()
