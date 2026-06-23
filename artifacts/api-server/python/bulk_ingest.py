"""Bulk discovery + ingestion of trending and popular models from HuggingFace.

Discovers candidate text-generation models across multiple HF sort orders
(downloads = popular, trending_score = trending, likes), filters them down to
SLM/edge-appropriate base models, and ingests the ones not already in the DB.

AI enrichment is intentionally NOT run here — it is expensive (one Claude call
per model) and stays on-demand via the per-model enrich endpoint.
"""
import argparse
import asyncio
import logging
import re
from datetime import datetime
from typing import Optional

from huggingface_hub import HfApi

from .hf_extractor import extract_model, HF_TOKEN
from .db import SessionLocal
from .models_db import Model

logger = logging.getLogger(__name__)

# Sort orders blended round-robin so the catalog gets BOTH popular and trending.
SORT_ORDERS = ["downloads", "trending_score", "likes"]

# Derivative / non-base repos we don't want polluting the catalog (these are
# re-uploads of other people's weights, not primary model releases).
_DERIVATIVE_RE = re.compile(
    r"(gguf|awq|gptq|-bnb|bnb-|\bint4\b|\bint8\b|\bfp8\b|\bfp4\b|mlx|onnx|exl2|"
    r"\bw4a16\b|\bw8a8\b|smashed|quantized|-4bit|-8bit)",
    re.IGNORECASE,
)

# Obvious giants well beyond the catalog's size ceiling — skip by name before
# spending HTTP calls extracting. The precise cut is enforced by `max_params_b`
# in `_qualifies`; this pre-filter only drops the clearly-too-big (80B+).
_HUGE_RE = re.compile(
    r"(?<![\d.])(8[0-9]|9[0-9]|1\d\d|2\d\d|3\d\d|4\d\d|5\d\d|6\d\d)b(?![\w])",
    re.IGNORECASE,
)


def list_candidate_model_ids(per_sort_limit: int = 300) -> list[str]:
    """Return a deduplicated, round-robin-merged list of candidate model ids.

    Round-robin interleaving ensures the first N candidates contain a blend of
    the most-downloaded, most-trending, and most-liked models rather than
    exhausting one ranking before touching the next.
    """
    api = HfApi(token=HF_TOKEN)
    ranked: list[list[str]] = []
    for sort in SORT_ORDERS:
        try:
            ids = [
                m.id
                for m in api.list_models(
                    pipeline_tag="text-generation",
                    sort=sort,
                    limit=per_sort_limit,
                    full=False,
                )
            ]
            ranked.append(ids)
            logger.info("Discovered %d candidates via sort=%s", len(ids), sort)
        except Exception as e:  # pragma: no cover - network dependent
            logger.warning("list_models sort=%s failed: %s", sort, e)

    merged: list[str] = []
    seen: set[str] = set()
    depth = max((len(r) for r in ranked), default=0)
    for i in range(depth):
        for r in ranked:
            if i < len(r) and r[i] not in seen:
                seen.add(r[i])
                merged.append(r[i])
    return merged


def _is_quality_candidate(model_id: str) -> bool:
    """Cheap name-based pre-filter applied before any network call."""
    if _DERIVATIVE_RE.search(model_id):
        return False
    if _HUGE_RE.search(model_id):
        return False
    return True


def _qualifies(data: dict, max_params_b: float) -> bool:
    """SLM/edge suitability check applied to fully extracted model data."""
    if data.get("ingest_status") in ("failed", "gated_partial"):
        return False
    # Gated repos ARE allowed: HF exposes params/architecture via the API
    # without a token, so they qualify if they meet the size/param checks below.
    # Repos that are fully locked yield no params and get filtered by the
    # param/weight requirement further down.
    # Adapters/LoRAs are not standalone models.
    if data.get("is_lora_adapter"):
        return False
    # Must be a text model.
    if "text" not in (data.get("modalities") or []):
        return False
    # Must look like a real, usable model: known param count or local weights.
    total_params_b = data.get("total_params_b")
    if total_params_b is None and not data.get("has_safetensors"):
        return False
    # Enforce the SLM size ceiling when the param count is known.
    if total_params_b is not None and total_params_b > max_params_b:
        return False
    # Guard against giant models whose params couldn't be computed: on-disk
    # fp16 weights are ~2 GB per billion params, so cap disk size accordingly.
    size_gb = data.get("total_size_gb")
    if size_gb is not None and size_gb > max_params_b * 2.3:
        return False
    return True


async def _extract_safe(model_id: str) -> tuple[str, Optional[dict]]:
    """Run the (blocking) extractor in a worker thread; never raise."""
    try:
        data = await asyncio.to_thread(lambda: asyncio.run(extract_model(model_id)))
        return model_id, data
    except Exception as e:  # pragma: no cover - network dependent
        logger.warning("extract failed for %s: %s", model_id, e)
        return model_id, None


async def bulk_ingest(
    target: int = 100,
    max_params_b: float = 72.0,
    per_sort_limit: int = 300,
    concurrency: int = 8,
) -> dict:
    """Discover and ingest up to `target` new qualifying models.

    Returns a summary dict: {inserted, scanned, skipped, already, target}.
    """
    db = SessionLocal()
    inserted = scanned = skipped = 0
    try:
        existing = {row[0] for row in db.query(Model.hf_model_id).all()}
        candidates = [
            mid
            for mid in list_candidate_model_ids(per_sort_limit)
            if mid not in existing and _is_quality_candidate(mid)
        ]
        logger.info(
            "Bulk ingest: %d candidates after pre-filter, target=%d (have %d existing)",
            len(candidates), target, len(existing),
        )

        i = 0
        while i < len(candidates) and inserted < target:
            batch = candidates[i:i + concurrency]
            i += concurrency
            results = await asyncio.gather(*[_extract_safe(m) for m in batch])
            for model_id, data in results:
                scanned += 1
                if inserted >= target:
                    break
                if not data or not _qualifies(data, max_params_b):
                    skipped += 1
                    continue
                if model_id in existing:  # defensive: skip dup within run
                    continue
                m = Model()
                m.hf_model_id = model_id
                for key, val in data.items():
                    if key != "hf_model_id" and hasattr(m, key):
                        setattr(m, key, val)
                m.ingested_at = datetime.utcnow()
                db.add(m)
                db.commit()
                existing.add(model_id)
                inserted += 1
                logger.info(
                    "[bulk %d/%d] + %s (params=%s)",
                    inserted, target, model_id, data.get("total_params_b"),
                )

        summary = {
            "inserted": inserted,
            "scanned": scanned,
            "skipped": skipped,
            "already": len(existing) - inserted,
            "target": target,
        }
        logger.info("Bulk ingest complete: %s", summary)
        return summary
    finally:
        db.close()


def _main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Bulk-ingest trending/popular HF models")
    parser.add_argument("--target", type=int, default=100, help="Number of NEW models to ingest")
    parser.add_argument("--max-params-b", type=float, default=72.0, help="Max total params (billions)")
    parser.add_argument("--per-sort-limit", type=int, default=300, help="Candidates fetched per sort order")
    parser.add_argument("--concurrency", type=int, default=8, help="Concurrent extractions")
    args = parser.parse_args()
    summary = asyncio.run(
        bulk_ingest(
            target=args.target,
            max_params_b=args.max_params_b,
            per_sort_limit=args.per_sort_limit,
            concurrency=args.concurrency,
        )
    )
    print(summary)


if __name__ == "__main__":
    _main()
