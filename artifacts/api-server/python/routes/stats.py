from datetime import datetime
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func, cast, String

from ..db import get_db
from ..models_db import Model

router = APIRouter()


@router.get("/api/stats")
def get_stats(db: Session = Depends(get_db)):
    total = db.query(func.count(Model.id)).scalar() or 0
    dense = db.query(func.count(Model.id)).filter(Model.architecture_type == "dense").scalar() or 0
    moe = db.query(func.count(Model.id)).filter(Model.architecture_type == "moe").scalar() or 0
    instruct = db.query(func.count(Model.id)).filter(Model.is_instruct == True).scalar() or 0
    base = db.query(func.count(Model.id)).filter(Model.is_instruct == False).scalar() or 0

    # Param size buckets
    buckets = [
        ("< 1B", 0, 1),
        ("1-3B", 1, 3),
        ("3-7B", 3, 7),
        ("7-14B", 7, 14),
        ("14-30B", 14, 30),
        ("30-70B", 30, 70),
        ("> 70B", 70, 10000),
    ]
    param_counts = []
    for label, lo, hi in buckets:
        count = db.query(func.count(Model.id)).filter(
            Model.total_params_b >= lo, Model.total_params_b < hi
        ).scalar() or 0
        param_counts.append({"label": label, "count": count})

    # Modalities (stored as JSON array — cast to text for LIKE filtering)
    modalities_text = cast(Model.modalities, String)
    text_c = db.query(func.count(Model.id)).filter(
        modalities_text.like('%text%')
    ).scalar() or 0
    vision_c = db.query(func.count(Model.id)).filter(
        modalities_text.like('%vision%')
    ).scalar() or 0
    audio_c = db.query(func.count(Model.id)).filter(
        modalities_text.like('%audio%')
    ).scalar() or 0
    modality_counts = [
        {"label": "text", "count": text_c},
        {"label": "vision", "count": vision_c},
        {"label": "audio", "count": audio_c},
    ]

    # Format counts
    fmt_map = {
        "GGUF": "has_gguf", "ONNX": "has_onnx",
        "MLX": "has_mlx", "ExecuTorch": "has_executorch",
        "safetensors": "has_safetensors",
    }
    format_counts = []
    for label, col in fmt_map.items():
        count = db.query(func.count(Model.id)).filter(
            getattr(Model, col) == True
        ).scalar() or 0
        format_counts.append({"label": label, "count": count})

    return {
        "total_models": total,
        "dense_models": dense,
        "moe_models": moe,
        "instruct_models": instruct,
        "base_models": base,
        "by_param_bucket": param_counts,
        "by_modality": modality_counts,
        "by_format": format_counts,
        "last_updated": datetime.utcnow().isoformat() + "Z",
    }
