"""Daily discovery of the latest HuggingFace model uploads, staged for admin review.

Fetches the NEWEST text-generation models from HuggingFace (sort='created_at',
which returns newest-first), filters them down to SLM/edge-appropriate base
models using the same rules as bulk_ingest, and stages new ones in the
`pending_models` table for an admin to approve or reject.

This module never writes to the live `models` table — approval does that, via
the admin endpoint, by re-extracting fresh metadata at approval time.

AI enrichment is intentionally NOT run here (kept on-demand per model, like
bulk ingest, to control cost).
"""
import asyncio
import logging
import threading
from datetime import datetime

from huggingface_hub import HfApi
from sqlalchemy.exc import IntegrityError

from .hf_extractor import extract_model, HF_TOKEN
from .db import SessionLocal
from .models_db import Model, PendingModel, DiscoveryRun
from .bulk_ingest import _is_quality_candidate, _qualifies, _extract_safe

logger = logging.getLogger(__name__)

# Serialize discovery runs across BOTH execution contexts: the APScheduler
# event loop (scheduled) and the asyncio.run-in-threadpool loop (manual). An
# asyncio.Lock cannot be shared across two event loops, so we use a loop-
# agnostic threading.Lock acquired non-blockingly (skip rather than wait).
_run_lock = threading.Lock()

# Summary columns mirrored onto PendingModel for the dashboard preview.
_SUMMARY_FIELDS = (
    "author", "created_at_hf", "downloads", "likes", "gated", "pipeline_tag",
    "license", "architecture_type", "total_params_b", "active_params_b",
    "memory_int4_gb", "has_safetensors", "has_gguf", "ingest_status",
)


def list_latest_model_ids(limit: int = 300) -> list[str]:
    """Return the newest text-generation model ids from HuggingFace (newest first).

    Raises on listing failure (network/rate-limit) so the caller marks the run
    "failed" instead of silently recording a zero-result "complete" run.
    """
    api = HfApi(token=HF_TOKEN)
    return [
        m.id
        for m in api.list_models(
            pipeline_tag="text-generation",
            sort="created_at",  # newest-first; no 'direction' kwarg in this hf_hub version
            limit=limit,
            full=False,
        )
    ]


def _summary_from_extract(data: dict) -> dict:
    return {f: data.get(f) for f in _SUMMARY_FIELDS}


async def discover_latest(
    limit: int = 30,
    max_params_b: float = 72.0,
    scan_limit: int = 300,
    concurrency: int = 8,
    trigger: str = "scheduled",
) -> dict:
    """Discover up to `limit` new latest-uploaded models and stage them for review.

    Returns a summary dict. Skips silently (does not raise) if another run holds
    the lock.
    """
    if not _run_lock.acquire(blocking=False):
        logger.info("Discovery already running; skipping %s trigger", trigger)
        return {"discovered": 0, "scanned": 0, "skipped": 0, "trigger": trigger,
                "skipped_reason": "already_running"}

    db = SessionLocal()
    run = DiscoveryRun(trigger=trigger, status="running")
    db.add(run)
    db.commit()

    discovered = scanned = skipped = 0
    try:
        seen = {row[0] for row in db.query(Model.hf_model_id).all()}
        seen |= {row[0] for row in db.query(PendingModel.hf_model_id).all()}

        candidates = [
            mid
            for mid in list_latest_model_ids(scan_limit)
            if mid not in seen and _is_quality_candidate(mid)
        ]
        logger.info(
            "Discovery (%s): %d latest candidates after pre-filter, limit=%d",
            trigger, len(candidates), limit,
        )

        i = 0
        while i < len(candidates) and discovered < limit:
            batch = candidates[i:i + concurrency]
            i += concurrency
            results = await asyncio.gather(*[_extract_safe(m) for m in batch])
            for model_id, data in results:
                scanned += 1
                if discovered >= limit:
                    break
                if not data or not _qualifies(data, max_params_b):
                    skipped += 1
                    continue
                if model_id in seen:
                    continue
                pending = PendingModel(hf_model_id=model_id, status="pending")
                for key, val in _summary_from_extract(data).items():
                    setattr(pending, key, val)
                db.add(pending)
                try:
                    db.commit()
                except IntegrityError:
                    db.rollback()  # raced with another insert of the same repo
                    continue
                seen.add(model_id)
                discovered += 1
                logger.info("[discovery] staged %s (params=%s)", model_id, data.get("total_params_b"))

        run.discovered = discovered
        run.scanned = scanned
        run.status = "complete"
        run.finished_at = datetime.utcnow()
        db.commit()

        summary = {"discovered": discovered, "scanned": scanned, "skipped": skipped, "trigger": trigger}
        logger.info("Discovery complete: %s", summary)
        return summary
    except Exception as e:
        logger.error("Discovery run failed: %s", e)
        try:
            run.status = "failed"
            run.error = str(e)
            run.finished_at = datetime.utcnow()
            db.commit()
        except Exception:
            db.rollback()
        raise
    finally:
        db.close()
        _run_lock.release()
