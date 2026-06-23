from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel

from ..db import get_db
from ..models_db import Model
from .models import model_to_summary

router = APIRouter()


class CompareRequest(BaseModel):
    model_ids: list[str]


COMPARE_ROWS = [
    # (attribute_label, category, field_name, formatter)
    ("Model ID", "identity", "hf_model_id", None),
    ("Author", "identity", "author", None),
    ("Pipeline Tag", "identity", "pipeline_tag", None),
    ("License", "identity", "license", None),
    ("Commercial Use", "identity", "commercial_use_allowed", "bool"),
    ("Downloads", "identity", "downloads", "number"),
    ("Likes", "identity", "likes", "number"),
    ("Architecture Type", "architecture", "architecture_type", None),
    ("Model Type", "architecture", "model_type", None),
    ("Hidden Size", "architecture", "hidden_size", "number"),
    ("Layers", "architecture", "num_hidden_layers", "number"),
    ("Attention Heads", "architecture", "num_attention_heads", "number"),
    ("KV Heads", "architecture", "num_key_value_heads", "number"),
    ("Head Dim", "architecture", "head_dim", "number"),
    ("Vocab Size", "architecture", "vocab_size", "number"),
    ("Max Context", "architecture", "max_position_embeddings", "number"),
    ("Native Context", "architecture", "native_context_length", "number"),
    ("Extended Context", "architecture", "extended_context_length", "number"),
    ("RoPE Scaling", "architecture", "rope_scaling_type", None),
    ("Sliding Window", "architecture", "sliding_window", "number"),
    ("Activation", "architecture", "hidden_act", None),
    ("Torch DType", "architecture", "torch_dtype", None),
    ("Total Params (B)", "computed", "total_params_b", "float2"),
    ("Active Params (B)", "computed", "active_params_b", "float2"),
    ("Memory FP16 (GB)", "memory", "memory_fp16_gb", "float2"),
    ("Memory INT8 (GB)", "memory", "memory_int8_gb", "float2"),
    ("Memory INT4 (GB)", "memory", "memory_int4_gb", "float2"),
    ("KV Cache / Token (B)", "memory", "kv_cache_bytes_per_token", "number"),
    ("KV Cache at Max Ctx (GB)", "memory", "kv_cache_gb_at_max_ctx", "float2"),
    ("GQA Ratio", "computed", "gqa_ratio", "float2"),
    ("Num Experts (MoE)", "moe", "num_local_experts", "number"),
    ("Active Experts (MoE)", "moe", "num_experts_per_tok", "number"),
    ("Instruct/Chat", "tokenizer", "is_instruct", "bool"),
    ("Chat Template", "tokenizer", "has_chat_template", "bool"),
    ("Tokenizer Type", "tokenizer", "tokenizer_type", None),
    ("Available Formats", "deployability", "available_formats", "list"),
    ("GGUF", "deployability", "has_gguf", "bool"),
    ("ONNX", "deployability", "has_onnx", "bool"),
    ("MLX", "deployability", "has_mlx", "bool"),
    ("ExecuTorch", "deployability", "has_executorch", "bool"),
    ("Is LoRA Adapter", "deployability", "is_lora_adapter", "bool"),
    ("Total Size (GB)", "deployability", "total_size_gb", "float2"),
]


def format_value(value, fmt: Optional[str]) -> str:
    if value is None:
        return None
    if fmt == "bool":
        return "Yes" if value else "No"
    if fmt == "number":
        return f"{value:,}"
    if fmt == "float2":
        return f"{float(value):.2f}"
    if fmt == "list":
        if isinstance(value, list):
            return ", ".join(str(v) for v in value)
        return str(value)
    return str(value)


@router.post("/api/compare")
def compare_models(body: CompareRequest, db: Session = Depends(get_db)):
    if not (2 <= len(body.model_ids) <= 4):
        raise HTTPException(status_code=400, detail="Must compare 2–4 models")

    models = []
    for mid in body.model_ids:
        m = db.query(Model).filter(Model.id == mid).first()
        if not m:
            raise HTTPException(status_code=400, detail=f"Model {mid} not found")
        models.append(m)

    summaries = [model_to_summary(m) for m in models]

    rows = []
    for attr_label, category, field_name, fmt in COMPARE_ROWS:
        cells = []
        for m in models:
            raw = getattr(m, field_name, None)
            display = format_value(raw, fmt)
            cells.append({
                "model_id": m.id,
                "display_value": display,
                "raw_value": raw,
                "verified": True,
                "source": "database",
                "unavailable": raw is None,
            })
        rows.append({
            "attribute": attr_label,
            "category": category,
            "values": cells,
        })

    return {"models": summaries, "rows": rows}
