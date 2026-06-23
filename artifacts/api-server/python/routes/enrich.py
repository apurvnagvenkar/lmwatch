"""AI enrichment endpoints — generate Claude-backed insights for models."""
import logging
import os
import threading
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Header, Query, BackgroundTasks
from pydantic import BaseModel
from sqlalchemy import or_, text
from sqlalchemy.orm import Session

from ..db import get_db, SessionLocal
from ..models_db import Model
from ..llm_enrich import enrich_and_store, is_configured
from ..admin_auth import require_admin, verify_admin_token

logger = logging.getLogger(__name__)
router = APIRouter()

# Guards against overlapping batch runs so a repeated /api/enrich/all call cannot
# stack duplicate Claude requests (each enrichment spends Replit AI credits).
_enrich_all_lock = threading.Lock()
_enrich_all_running = False

# Default ceiling on NEW public AI-insight generations per UTC day. Each
# generation is a billed Claude call, so this caps daily spend from anonymous
# visitors. Override with the AI_ENRICH_DAILY_LIMIT env var.
DEFAULT_DAILY_LIMIT = 25


def _daily_limit() -> int:
    try:
        return max(0, int(os.environ.get("AI_ENRICH_DAILY_LIMIT", str(DEFAULT_DAILY_LIMIT))))
    except (TypeError, ValueError):
        return DEFAULT_DAILY_LIMIT


def _reserve_daily_slot(limit: int) -> bool:
    """Atomically reserve one public enrichment slot for today (UTC).

    Records an ATTEMPT (not just a success) in the durable `enrich_usage` ledger
    BEFORE the Claude call, so repeated provider failures can't be hammered to
    bypass the cap. The single-statement upsert (increment only while below the
    limit) makes the check-and-increment atomic, closing the concurrency race.
    Returns False once the cap is reached. Uses its own short-lived session so the
    commit never disturbs the request session / loaded Model.
    """
    if limit <= 0:
        return False
    today = datetime.utcnow().date()
    s = SessionLocal()
    try:
        row = s.execute(
            text(
                "INSERT INTO enrich_usage (day, count) VALUES (:day, 1) "
                "ON CONFLICT (day) DO UPDATE SET count = enrich_usage.count + 1 "
                "WHERE enrich_usage.count < :limit "
                "RETURNING count"
            ),
            {"day": today, "limit": limit},
        ).fetchone()
        s.commit()
        return row is not None
    finally:
        s.close()


class EnrichModelBody(BaseModel):
    force: bool = False


@router.post("/api/models/{model_id}/enrich")
def enrich_single(
    model_id: str,
    body: Optional[EnrichModelBody] = None,
    x_admin_token: Optional[str] = Header(None),
    db: Session = Depends(get_db),
):
    if not is_configured():
        raise HTTPException(status_code=503, detail="AI enrichment is not configured.")

    force = body.force if body else False
    is_admin = verify_admin_token(x_admin_token)

    # Re-generating (force) bypasses idempotency and re-spends credits on a model
    # that already has insights, so it's an admin-only action. Public visitors can
    # only generate insights for models that don't have them yet.
    if force and not is_admin:
        raise HTTPException(status_code=401, detail="Re-generating insights requires admin access.")

    m = db.query(Model).filter(
        or_(Model.id == model_id, Model.hf_model_id == model_id)
    ).first()
    if not m:
        raise HTTPException(status_code=404, detail="Model not found")

    if m.ai_enriched_at and not force:
        return {
            "status": "skipped",
            "reason": "already enriched",
            "model_id": m.id,
            "enriched_at": m.ai_enriched_at.isoformat() + "Z",
        }

    # Daily spend cap on the public generate path. Admins bypass it (they're the
    # account owner deliberately spending). Idempotent skips and 404s above never
    # reserve a slot. The slot is reserved (attempt counted) BEFORE the Claude call
    # so failed attempts still consume quota and can't be hammered.
    if not is_admin:
        limit = _daily_limit()
        if not _reserve_daily_slot(limit):
            raise HTTPException(
                status_code=429,
                detail=f"Daily AI-insight limit reached ({limit}/day). Please try again tomorrow.",
            )

    try:
        enrich_and_store(db, m)
    except Exception as e:
        db.rollback()
        logger.error("Enrich failed for %s: %s", m.hf_model_id, e)
        raise HTTPException(status_code=502, detail=f"Enrichment failed: {e}")

    return {
        "status": "enriched",
        "model_id": m.id,
        "reason": None,
        "enriched_at": m.ai_enriched_at.isoformat() + "Z",
    }


def _run_enrich_all(force: bool):
    global _enrich_all_running
    db: Session = SessionLocal()
    try:
        query = db.query(Model)
        if not force:
            query = query.filter(Model.ai_enriched_at.is_(None))
        models = query.all()
        logger.info("Enrich-all: processing %d model(s)", len(models))
        for m in models:
            try:
                enrich_and_store(db, m)
                logger.info("Enriched %s", m.hf_model_id)
            except Exception as e:
                db.rollback()
                logger.warning("Enrich-all failed for %s: %s", m.hf_model_id, e)
    finally:
        db.close()
        with _enrich_all_lock:
            _enrich_all_running = False


@router.post("/api/enrich/all", status_code=202)
def enrich_all(
    background_tasks: BackgroundTasks,
    force: bool = Query(False),
    db: Session = Depends(get_db),
    _admin: None = Depends(require_admin),
):
    global _enrich_all_running
    if not is_configured():
        raise HTTPException(status_code=503, detail="AI enrichment is not configured.")

    with _enrich_all_lock:
        if _enrich_all_running:
            return {"status": "already_running", "total_models": db.query(Model).count(), "to_enrich": 0}
        _enrich_all_running = True

    total = db.query(Model).count()
    to_enrich = total if force else db.query(Model).filter(Model.ai_enriched_at.is_(None)).count()

    background_tasks.add_task(_run_enrich_all, force)
    return {"status": "started", "total_models": total, "to_enrich": to_enrich}
