import asyncio
import logging
import math
import os
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks, Request, Response
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from pydantic import BaseModel

from ..db import get_db
from ..models_db import IngestJob, PendingModel
from ..hf_extractor import extract_model
from ..rate_limit import SlidingWindowRateLimiter, client_ip
from ..admin_auth import require_admin

logger = logging.getLogger(__name__)
router = APIRouter()


def _int_env(name: str, default: int) -> int:
    try:
        return max(1, int(os.environ.get(name, str(default))))
    except (TypeError, ValueError):
        return default


# Per-IP sliding-window rate limit for the public ingest endpoint.
# Tighter than the feedback limiter because each submission creates background
# work (HF API fetch + DB write). Default: 3 submissions per 5 minutes per IP.
# Tune with INGEST_RATE_LIMIT and INGEST_RATE_WINDOW env vars.
_ingest_limiter = SlidingWindowRateLimiter(
    max_requests=_int_env("INGEST_RATE_LIMIT", 3),
    window_seconds=_int_env("INGEST_RATE_WINDOW", 300),
)

# Summary columns mirrored from extracted data onto PendingModel for the
# admin review dashboard preview.
_SUMMARY_FIELDS = (
    "author", "created_at_hf", "downloads", "likes", "gated", "pipeline_tag",
    "license", "architecture_type", "total_params_b", "active_params_b",
    "memory_int4_gb", "has_safetensors", "has_gguf", "ingest_status",
)


class IngestRequest(BaseModel):
    hf_model_id: str


async def run_ingest(job_id: str, hf_model_id: str, db_factory):
    """Background task: fetch HF metadata and stage the model for admin review.

    Public ingest no longer writes directly to the live `models` table.
    Instead, it creates a `pending_models` row so an admin can approve or
    reject it through the existing discovery review UI. This prevents
    unauthenticated visitors from publishing arbitrary models to the catalog
    and from triggering paid AI enrichment.
    """
    db: Session = db_factory()
    try:
        job = db.query(IngestJob).filter(IngestJob.job_id == job_id).first()
        if not job:
            return
        job.status = "running"
        db.commit()

        data = await extract_model(hf_model_id)

        # Write to the staging area, not the live catalog.  Admin approval
        # (POST /api/discoveries/{id}/approve) re-extracts fresh metadata and
        # creates the live Model row.
        pending = PendingModel()
        pending.hf_model_id = hf_model_id
        for field in _SUMMARY_FIELDS:
            if field in data and hasattr(pending, field):
                setattr(pending, field, data[field])
        pending.discovered_at = datetime.utcnow()

        db.add(pending)
        try:
            db.commit()
        except IntegrityError:
            # Already staged (concurrent submission or a re-submission after
            # the previous pending row still exists).
            db.rollback()
            logger.info("Staged duplicate skipped for %s", hf_model_id)

        ingest_status = data.get("ingest_status", "complete")
        job.status = "staged"
        job.gated = data.get("gated", False)
        job.completed_at = datetime.utcnow()
        # model_id remains None — no live Model row created by public ingest.
        db.commit()
        logger.info("Staged %s for admin review (ingest_status=%s)", hf_model_id, ingest_status)

    except Exception as e:
        logger.error("Ingest failed for %s: %s", hf_model_id, e)
        try:
            job = db.query(IngestJob).filter(IngestJob.job_id == job_id).first()
            if job:
                job.status = "failed"
                job.error = str(e)
                job.completed_at = datetime.utcnow()
                db.commit()
        except Exception:
            pass
    finally:
        db.close()


@router.post("/api/ingest", status_code=202)
def ingest_model(
    body: IngestRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    # Per-IP rate limit: stop bots from flooding HF API fetches and the
    # staging table with arbitrary model IDs.
    ip = client_ip(request)
    allowed, retry_after = _ingest_limiter.check(ip)
    if not allowed:
        retry_secs = max(1, math.ceil(retry_after))
        logger.warning("Ingest rate limit hit for ip=%s (retry_after=%ss)", ip, retry_secs)
        raise HTTPException(
            status_code=429,
            detail="Too many submissions. Please wait a moment and try again.",
            headers={"Retry-After": str(retry_secs)},
        )

    hf_id = body.hf_model_id.strip()
    if "/" not in hf_id:
        raise HTTPException(status_code=400, detail="hf_model_id must be in 'org/model' format")

    # Reject if the model is already live in the catalog.
    from ..models_db import Model
    existing_live = db.query(Model).filter(Model.hf_model_id == hf_id).first()
    if existing_live:
        raise HTTPException(
            status_code=409,
            detail=f"{hf_id} is already in the catalog.",
        )

    # Reject if there is already a pending review row for this model.
    existing_pending = db.query(PendingModel).filter(
        PendingModel.hf_model_id == hf_id,
        PendingModel.status == "pending",
    ).first()
    if existing_pending:
        raise HTTPException(
            status_code=409,
            detail=f"{hf_id} is already awaiting review.",
        )

    job = IngestJob(hf_model_id=hf_id)
    db.add(job)
    db.commit()
    db.refresh(job)

    from ..db import SessionLocal
    background_tasks.add_task(
        lambda: asyncio.run(run_ingest(job.job_id, hf_id, SessionLocal))
    )

    return {
        "job_id": job.job_id,
        "hf_model_id": job.hf_model_id,
        "status": job.status,
        "model_id": None,
        "created_at": job.created_at.isoformat() + "Z",
        "completed_at": None,
        "error": None,
        "gated": False,
    }


@router.post("/api/ingest/bulk")
async def bulk_ingest_models(
    response: Response,
    target: int = Query(40, ge=1, le=200),
    max_params_b: float = Query(72.0, gt=0, le=200),
    _: None = Depends(require_admin),
):
    """Admin-gated: discover and ingest up to `target` NEW popular/trending SLMs.

    Unlike the public `/api/ingest` (which only stages a single model for
    review), this writes directly to the live catalog — it is the operator tool
    for growing the catalog, mirroring `python -m python.bulk_ingest`.

    Runs SYNCHRONOUSLY and BOUNDED on purpose: a long background task would be
    killed mid-run when an Autoscale instance scales down, so each call does a
    bounded amount of work within the request and returns a summary. It is
    idempotent (bulk_ingest skips models already present), so callers can invoke
    it repeatedly until the catalog reaches the desired size.
    """
    response.headers["Cache-Control"] = "no-store"
    from ..bulk_ingest import bulk_ingest
    # Run the entire bulk ingest off the event loop: it makes synchronous HF
    # list calls and SQLAlchemy commits that would otherwise briefly block the
    # FastAPI loop (and the /api/healthz probe). asyncio.run inside a worker
    # thread mirrors the proven CLI execution path.
    summary = await asyncio.to_thread(
        lambda: asyncio.run(bulk_ingest(target=target, max_params_b=max_params_b))
    )
    return summary


@router.get("/api/ingest/jobs")
def list_ingest_jobs(
    limit: int = Query(20, le=100),
    db: Session = Depends(get_db),
):
    from sqlalchemy import desc
    jobs = db.query(IngestJob).order_by(desc(IngestJob.created_at)).limit(limit).all()
    return [_job_to_dict(j) for j in jobs]


@router.get("/api/ingest/jobs/{job_id}")
def get_ingest_job(job_id: str, db: Session = Depends(get_db)):
    job = db.query(IngestJob).filter(IngestJob.job_id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return _job_to_dict(job)


def _job_to_dict(j: IngestJob) -> dict:
    return {
        "job_id": j.job_id,
        "hf_model_id": j.hf_model_id,
        "status": j.status,
        "model_id": j.model_id,
        "created_at": j.created_at.isoformat() + "Z" if j.created_at else None,
        "completed_at": j.completed_at.isoformat() + "Z" if j.completed_at else None,
        "error": j.error,
        "gated": bool(j.gated),
    }
