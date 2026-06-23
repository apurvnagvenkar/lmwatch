from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..db import get_db
from ..models_db import Model
from ..devices import DEVICE_MAP

router = APIRouter()

BYTES_PER_PARAM = {
    "fp16": 2.0,
    "int8": 1.0,
    "int4": 0.5,
    "gguf_q4_k_m": 0.5625,   # ~4.5 bits
    "gguf_q5_k_m": 0.6875,   # ~5.5 bits
    "gguf_q8_0": 1.0625,     # ~8.5 bits
}


@router.get("/api/fit-check")
def check_model_fit(
    model_id: str = Query(...),
    device_id: str = Query(...),
    quantization: str = Query(...),
    context_length: Optional[int] = Query(None),
    db: Session = Depends(get_db),
):
    model = db.query(Model).filter(Model.id == model_id).first()
    if not model:
        raise HTTPException(status_code=404, detail="Model not found")

    device = DEVICE_MAP.get(device_id)
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")

    bpp = BYTES_PER_PARAM.get(quantization, 2.0)

    # Model weight memory
    total_params = model.total_params_b or 0
    model_memory_gb = (total_params * 1e9 * bpp) / 1e9

    # KV cache memory
    ctx_len = context_length or model.max_position_embeddings or 2048
    kv_bytes_per_token = model.kv_cache_bytes_per_token or 0
    kv_cache_gb = (kv_bytes_per_token * ctx_len) / 1e9

    total_gb = model_memory_gb + kv_cache_gb
    device_memory_gb = device["memory_gb"]
    fits = total_gb <= device_memory_gb
    headroom_gb = device_memory_gb - total_gb

    notes_parts = []
    if not model.total_params_b:
        notes_parts.append("Parameter count unavailable — memory estimate may be inaccurate.")
    if model.total_params_b and model.kv_cache_bytes_per_token is None:
        notes_parts.append(
            "Weights-only estimate: KV-cache memory could not be computed for this "
            "model (its full config is gated/unavailable), so real usage grows with "
            "context length beyond the figure shown."
        )
    if device["category"] in ("phone", "raspberry_pi", "jetson"):
        notes_parts.append(
            f"Edge device: OS and system services consume additional RAM. Practical "
            f"usable memory may be 20-30% less than {device_memory_gb} GB."
        )
    notes = " ".join(notes_parts) if notes_parts else None

    return {
        "model_id": model_id,
        "device_id": device_id,
        "quantization": quantization,
        "context_length": ctx_len,
        "fits": fits,
        "model_memory_gb": round(model_memory_gb, 3),
        "kv_cache_gb": round(kv_cache_gb, 3),
        "total_gb": round(total_gb, 3),
        "device_memory_gb": device_memory_gb,
        "headroom_gb": round(headroom_gb, 3),
        "notes": notes,
    }
