"""Admin-gated endpoints for the daily model-discovery review queue."""
import asyncio
import logging
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Response
from sqlalchemy import desc, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..db import get_db
from ..models_db import Model, PendingModel, DiscoveryRun
from ..admin_auth import require_admin
from ..hf_extractor import extract_model
from ..discovery import discover_latest

logger = logging.getLogger(__name__)
router = APIRouter()

ALLOWED_STATUSES = {"pending", "approved", "rejected"}


def _pending_to_dict(p: PendingModel) -> dict:
    return {
        "id": p.id,
        "hf_model_id": p.hf_model_id,
        "status": p.status,
        "discovered_at": p.discovered_at.isoformat() + "Z" if p.discovered_at else None,
        "reviewed_at": p.reviewed_at.isoformat() + "Z" if p.reviewed_at else None,
        "model_id": p.model_id,
        "author": p.author,
        "created_at_hf": p.created_at_hf.isoformat() + "Z" if p.created_at_hf else None,
        "downloads": p.downloads or 0,
        "likes": p.likes or 0,
        "gated": bool(p.gated),
        "pipeline_tag": p.pipeline_tag,
        "license": p.license,
        "architecture_type": p.architecture_type,
        "total_params_b": p.total_params_b,
        "active_params_b": p.active_params_b,
        "memory_int4_gb": p.memory_int4_gb,
        "has_safetensors": bool(p.has_safetensors),
        "has_gguf": bool(p.has_gguf),
        "ingest_status": p.ingest_status,
    }


def _run_to_dict(r: DiscoveryRun) -> dict:
    return {
        "id": r.id,
        "started_at": r.started_at.isoformat() + "Z" if r.started_at else None,
        "finished_at": r.finished_at.isoformat() + "Z" if r.finished_at else None,
        "status": r.status,
        "trigger": r.trigger,
        "discovered": r.discovered or 0,
        "scanned": r.scanned or 0,
        "error": r.error,
    }


@router.get("/api/discoveries")
def list_discoveries(
    response: Response,
    status: str = Query("pending"),
    limit: int = Query(100, le=500),
    db: Session = Depends(get_db),
    _: None = Depends(require_admin),
):
    # Private admin data — never cache in the browser or intermediaries.
    response.headers["Cache-Control"] = "no-store"
    if status not in ALLOWED_STATUSES:
        status = "pending"

    items = (
        db.query(PendingModel)
        .filter(PendingModel.status == status)
        .order_by(desc(PendingModel.discovered_at))
        .limit(limit)
        .all()
    )
    raw_counts = dict(
        db.query(PendingModel.status, func.count(PendingModel.id))
        .group_by(PendingModel.status)
        .all()
    )
    last_run = db.query(DiscoveryRun).order_by(desc(DiscoveryRun.started_at)).first()

    return {
        "status": status,
        "total": raw_counts.get(status, 0),
        "counts": {
            "pending": raw_counts.get("pending", 0),
            "approved": raw_counts.get("approved", 0),
            "rejected": raw_counts.get("rejected", 0),
        },
        "last_run": _run_to_dict(last_run) if last_run else None,
        "items": [_pending_to_dict(p) for p in items],
    }


@router.post("/api/discoveries/{pending_id}/approve")
def approve_discovery(
    pending_id: str,
    response: Response,
    db: Session = Depends(get_db),
    _: None = Depends(require_admin),
):
    response.headers["Cache-Control"] = "no-store"
    # Row-lock the pending row so two concurrent approvals serialize: the loser
    # sees status="approved" and returns idempotently rather than double-inserting.
    pending = (
        db.query(PendingModel)
        .filter(PendingModel.id == pending_id)
        .with_for_update()
        .first()
    )
    if not pending:
        raise HTTPException(status_code=404, detail="Pending model not found")

    hf_id = pending.hf_model_id

    # Idempotent: already approved — return the resolved model.
    if pending.status == "approved":
        return {"id": pending.id, "status": "approved", "model_id": pending.model_id, "hf_model_id": hf_id}
    # A rejected row must be re-opened deliberately, not silently resurrected.
    if pending.status == "rejected":
        raise HTTPException(status_code=409, detail="Model was rejected; cannot approve")

    def _resolve(model_id: str) -> dict:
        pending.status = "approved"
        pending.reviewed_at = datetime.utcnow()
        pending.model_id = model_id
        db.commit()
        return {"id": pending.id, "status": "approved", "model_id": model_id, "hf_model_id": hf_id}

    existing = db.query(Model).filter(Model.hf_model_id == hf_id).first()
    if existing:
        # Already in the live catalog (e.g. via direct ingest) — just resolve.
        return _resolve(existing.id)

    # Re-extract fresh metadata at approval time, then create the live Model row.
    data = asyncio.run(extract_model(hf_id))
    if data.get("ingest_status") == "failed":
        raise HTTPException(status_code=502, detail=f"Could not fetch metadata for {hf_id}")

    m = Model()
    m.hf_model_id = hf_id
    for key, val in data.items():
        if key != "hf_model_id" and hasattr(m, key):
            setattr(m, key, val)
    m.ingested_at = datetime.utcnow()
    db.add(m)
    try:
        db.commit()
    except IntegrityError:
        # Raced with another approval/ingest of the same repo — adopt the winner.
        db.rollback()
        winner = db.query(Model).filter(Model.hf_model_id == hf_id).first()
        if not winner:
            raise HTTPException(status_code=502, detail=f"Could not create model for {hf_id}")
        # Rollback expired the pending row; re-load before resolving.
        pending = db.query(PendingModel).filter(PendingModel.id == pending_id).first()
        return _resolve(winner.id)

    db.refresh(m)
    logger.info("Approved discovery %s -> model %s", hf_id, m.id)
    return _resolve(m.id)


@router.post("/api/discoveries/{pending_id}/reject")
def reject_discovery(
    pending_id: str,
    response: Response,
    db: Session = Depends(get_db),
    _: None = Depends(require_admin),
):
    response.headers["Cache-Control"] = "no-store"
    pending = (
        db.query(PendingModel)
        .filter(PendingModel.id == pending_id)
        .with_for_update()
        .first()
    )
    if not pending:
        raise HTTPException(status_code=404, detail="Pending model not found")
    # Idempotent re-reject.
    if pending.status == "rejected":
        return {"id": pending.id, "status": "rejected", "hf_model_id": pending.hf_model_id}
    # Already live in the catalog — rejecting here would not remove the model.
    if pending.status == "approved":
        raise HTTPException(status_code=409, detail="Model already approved into the catalog; cannot reject")
    pending.status = "rejected"
    pending.reviewed_at = datetime.utcnow()
    db.commit()
    return {"id": pending.id, "status": "rejected", "hf_model_id": pending.hf_model_id}


@router.post("/api/discoveries/run", status_code=202)
def run_discovery_now(
    response: Response,
    background_tasks: BackgroundTasks,
    limit: int = Query(30, le=100),
    _: None = Depends(require_admin),
):
    response.headers["Cache-Control"] = "no-store"
    background_tasks.add_task(lambda: asyncio.run(discover_latest(limit=limit, trigger="manual")))
    return {"status": "started", "trigger": "manual", "limit": limit}
