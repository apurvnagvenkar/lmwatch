from datetime import datetime
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import or_, and_, func, desc, asc

from ..db import get_db
from ..models_db import Model

router = APIRouter()


def model_to_summary(m: Model) -> dict:
    return {
        "id": m.id,
        "hf_model_id": m.hf_model_id,
        "author": m.author,
        "pipeline_tag": m.pipeline_tag,
        "architecture_type": m.architecture_type,
        "model_type": m.model_type,
        "total_params_b": m.total_params_b,
        "active_params_b": m.active_params_b,
        "memory_fp16_gb": m.memory_fp16_gb,
        "memory_int8_gb": m.memory_int8_gb,
        "memory_int4_gb": m.memory_int4_gb,
        "max_context_length": m.max_position_embeddings,
        "license": m.license,
        "commercial_use_allowed": m.commercial_use_allowed,
        "is_instruct": m.is_instruct,
        "available_formats": m.available_formats or [],
        "modalities": m.modalities or [],
        "downloads": m.downloads or 0,
        "likes": m.likes or 0,
        "gated": bool(m.gated),
        "ingested_at": m.ingested_at.isoformat() + "Z" if m.ingested_at else None,
        "last_modified": m.last_modified.isoformat() + "Z" if m.last_modified else None,
    }


def model_to_profile(m: Model) -> dict:
    def pstr(val, src="database", verified=True):
        return {"value": str(val) if val is not None else None, "source": src, "verified": verified}
    def pint(val, src="database", verified=True):
        return {"value": int(val) if val is not None else None, "source": src, "verified": verified}
    def pflt(val, src="database", verified=True):
        return {"value": float(val) if val is not None else None, "source": src, "verified": verified}
    def pbool(val, src="database", verified=True):
        return {"value": bool(val) if val is not None else None, "source": src, "verified": verified}

    # Count provenance
    core_fields = [
        m.model_type, m.hidden_size, m.num_hidden_layers, m.num_attention_heads,
        m.num_key_value_heads, m.vocab_size, m.max_position_embeddings, m.has_chat_template,
        m.license, m.pipeline_tag, m.total_params_b, m.memory_fp16_gb,
    ]
    verified_count = sum(1 for f in core_fields if f is not None)
    unverified_count = sum(1 for f in [m.training_tokens_b, m.knowledge_cutoff] if f is not None)
    unavailable_count = sum(1 for f in core_fields if f is None)

    return {
        "id": m.id,
        "hf_model_id": m.hf_model_id,
        "ingested_at": m.ingested_at.isoformat() + "Z" if m.ingested_at else None,
        "ingest_status": m.ingest_status or "complete",
        "gated_message": m.gated_message,

        "identity": {
            "author": pstr(m.author, "model_info"),
            "created_at": pstr(m.created_at_hf.isoformat() if m.created_at_hf else None, "model_info"),
            "last_modified": pstr(m.last_modified.isoformat() if m.last_modified else None, "model_info"),
            "downloads": pint(m.downloads, "model_info"),
            "likes": pint(m.likes, "model_info"),
            "gated": pbool(m.gated, "model_info"),
            "private": pbool(m.private, "model_info"),
            "library_name": pstr(m.library_name, "model_info"),
            "pipeline_tag": pstr(m.pipeline_tag, "model_info"),
            "tags": m.tags or [],
            "license": pstr(m.license, "model_info"),
            "commercial_use_allowed": pbool(m.commercial_use_allowed, "derived"),
            "base_model": pstr(m.base_model, "card_data"),
            "base_model_relation": m.base_model_relation,
            "arxiv_id": pstr(m.arxiv_id, "tags"),
            "training_tokens_b": pflt(m.training_tokens_b, "readme", False),
            "knowledge_cutoff": pstr(m.knowledge_cutoff, "readme", False),
        },

        "architecture": {
            "model_type": pstr(m.model_type, "config.json"),
            "architectures": pstr(m.architectures, "config.json"),
            "architecture_type": m.architecture_type,
            "hidden_size": pint(m.hidden_size, "config.json"),
            "intermediate_size": pint(m.intermediate_size, "config.json"),
            "num_hidden_layers": pint(m.num_hidden_layers, "config.json"),
            "num_attention_heads": pint(m.num_attention_heads, "config.json"),
            "num_key_value_heads": pint(m.num_key_value_heads, "config.json"),
            "head_dim": pint(m.head_dim, "config.json"),
            "vocab_size": pint(m.vocab_size, "config.json"),
            "max_position_embeddings": pint(m.max_position_embeddings, "config.json"),
            "native_context_length": pint(m.native_context_length, "config.json"),
            "extended_context_length": pint(m.extended_context_length, "config.json"),
            "rope_scaling_type": pstr(m.rope_scaling_type, "config.json"),
            "hidden_act": pstr(m.hidden_act, "config.json"),
            "torch_dtype": pstr(m.torch_dtype, "config.json"),
            "sliding_window": pint(m.sliding_window, "config.json"),
            "tie_word_embeddings": pbool(m.tie_word_embeddings, "config.json"),
        },

        "moe": {
            "num_local_experts": pint(m.num_local_experts, "config.json"),
            "num_experts_per_tok": pint(m.num_experts_per_tok, "config.json"),
            "shared_experts": pint(m.shared_experts, "config.json"),
        } if m.architecture_type == "moe" else None,

        "quantization_config": {
            "method": pstr(m.quant_method, "config.json"),
            "bits": pint(m.quant_bits, "config.json"),
            "group_size": pint(m.quant_group_size, "config.json"),
        } if m.quant_method else None,

        "tokenizer": {
            "tokenizer_type": pstr(m.tokenizer_type, "tokenizer_config.json"),
            "has_chat_template": pbool(m.has_chat_template, "tokenizer_config.json"),
            "is_instruct": pbool(m.is_instruct, "derived"),
            "vocab_size": pint(m.tokenizer_vocab_size, "tokenizer_config.json"),
            "bos_token": pstr(m.bos_token, "tokenizer_config.json"),
            "eos_token": pstr(m.eos_token, "tokenizer_config.json"),
        },

        "deployability": {
            "available_formats": m.available_formats or [],
            "has_safetensors": bool(m.has_safetensors),
            "has_gguf": bool(m.has_gguf),
            "has_onnx": bool(m.has_onnx),
            "has_mlx": bool(m.has_mlx),
            "has_executorch": bool(m.has_executorch),
            "has_openvino": bool(m.has_openvino),
            "is_lora_adapter": bool(m.is_lora_adapter),
            "is_sharded": bool(m.is_sharded),
            "total_size_gb": m.total_size_gb,
            "modalities": m.modalities or [],
        },

        "computed": {
            "total_params_b": m.total_params_b,
            "active_params_b": m.active_params_b,
            "memory_fp16_gb": m.memory_fp16_gb,
            "memory_int8_gb": m.memory_int8_gb,
            "memory_int4_gb": m.memory_int4_gb,
            "kv_cache_bytes_per_token": m.kv_cache_bytes_per_token,
            "kv_cache_gb_at_max_ctx": m.kv_cache_gb_at_max_ctx,
            "gqa_ratio": m.gqa_ratio,
            "params_computation_method": m.params_computation_method,
        },

        "provenance_summary": {
            "verified_count": verified_count,
            "unverified_count": unverified_count,
            "unavailable_count": unavailable_count,
        },

        "ai_insights": {
            "summary": m.ai_summary,
            "highlights": m.ai_highlights or [],
            "use_cases": m.ai_use_cases or [],
            "benchmarks": m.ai_benchmarks or [],
            "edge_notes": m.ai_edge_notes,
            "sources": m.ai_sources or [],
            "enriched_at": m.ai_enriched_at.isoformat() + "Z" if m.ai_enriched_at else None,
            "model_used": m.ai_model_used,
        } if m.ai_enriched_at else None,
    }


SORT_COLUMN_MAP = {
    "downloads": Model.downloads,
    "likes": Model.likes,
    "created_at": Model.created_at_hf,
    "last_modified": Model.last_modified,
    "total_params": Model.total_params_b,
    "memory_fp16": Model.memory_fp16_gb,
}


@router.get("/api/models")
def list_models(
    q: Optional[str] = Query(None),
    param_size_min: Optional[float] = Query(None),
    param_size_max: Optional[float] = Query(None),
    architecture_type: Optional[str] = Query(None),
    modality: Optional[list[str]] = Query(None),
    commercial_use_allowed: Optional[bool] = Query(None),
    context_length_min: Optional[int] = Query(None),
    fits_gb: Optional[float] = Query(None),
    quantization_format: Optional[list[str]] = Query(None),
    pipeline_tag: Optional[str] = Query(None),
    is_instruct: Optional[bool] = Query(None),
    major_labs: Optional[bool] = Query(None),
    edge: Optional[bool] = Query(None),
    sort: str = Query("downloads"),
    sort_dir: str = Query("desc"),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=1000),
    db: Session = Depends(get_db),
):
    query = db.query(Model)

    if q:
        pattern = f"%{q}%"
        query = query.filter(
            or_(
                Model.hf_model_id.ilike(pattern),
                Model.author.ilike(pattern),
                Model.model_type.ilike(pattern),
                Model.pipeline_tag.ilike(pattern),
            )
        )

    if param_size_min is not None:
        query = query.filter(Model.total_params_b >= param_size_min)
    if param_size_max is not None:
        query = query.filter(Model.total_params_b <= param_size_max)

    if architecture_type:
        query = query.filter(Model.architecture_type == architecture_type)

    if commercial_use_allowed is not None:
        query = query.filter(Model.commercial_use_allowed == commercial_use_allowed)

    if context_length_min is not None:
        query = query.filter(Model.max_position_embeddings >= context_length_min)

    if pipeline_tag:
        query = query.filter(Model.pipeline_tag == pipeline_tag)

    if is_instruct is not None:
        query = query.filter(Model.is_instruct == is_instruct)

    if major_labs:
        query = query.filter(Model.author.in_(MAJOR_LAB_AUTHORS))

    # edge: only models that genuinely deploy on edge hardware — small AND fitting
    # the representative INT4 budget. Mirrors the /edge-picks logic. NULL int4 is
    # excluded by the <= comparison (unknown fit is not "deployable").
    if edge:
        query = query.filter(
            Model.total_params_b <= 8.0,
            Model.memory_int4_gb <= EDGE_FIT_GB,
        )

    # fits_gb: model_memory_int4 <= fits_gb (conservative — INT4 is smallest standard)
    if fits_gb is not None:
        query = query.filter(
            or_(
                Model.memory_int4_gb <= fits_gb,
                and_(Model.memory_int4_gb == None, Model.total_params_b <= fits_gb * 2)
            )
        )

    # Quantization format filters
    if quantization_format:
        fmt_lower = [f.lower() for f in quantization_format]
        conditions = []
        for fmt in fmt_lower:
            if "gguf" in fmt:
                conditions.append(Model.has_gguf == True)
            elif "onnx" in fmt:
                conditions.append(Model.has_onnx == True)
            elif "mlx" in fmt:
                conditions.append(Model.has_mlx == True)
            elif "executorch" in fmt or "pte" in fmt:
                conditions.append(Model.has_executorch == True)
            elif "safetensor" in fmt:
                conditions.append(Model.has_safetensors == True)
        if conditions:
            query = query.filter(or_(*conditions))

    total = query.count()

    sort_col = SORT_COLUMN_MAP.get(sort, Model.downloads)
    if sort_dir == "asc":
        query = query.order_by(asc(sort_col).nullslast())
    else:
        query = query.order_by(desc(sort_col).nullslast())

    items = query.offset((page - 1) * limit).limit(limit).all()

    return {
        "items": [model_to_summary(m) for m in items],
        "total": total,
        "page": page,
        "limit": limit,
    }


@router.get("/api/models/recent")
def list_recent_models(
    limit: int = Query(10, le=50),
    db: Session = Depends(get_db),
):
    items = db.query(Model).order_by(desc(Model.ingested_at)).limit(limit).all()
    return [model_to_summary(m) for m in items]


@router.get("/api/models/trending")
def list_trending_models(
    limit: int = Query(10, le=50),
    db: Session = Depends(get_db),
):
    items = db.query(Model).order_by(desc(Model.downloads)).limit(limit).all()
    return [model_to_summary(m) for m in items]


# Representative edge memory budget (e.g. Jetson Orin Nano 8GB, high-RAM phones).
# Edge picks must actually fit this at INT4 — not merely be "small" by param count.
EDGE_FIT_GB = 8.0


@router.get("/api/models/edge-picks")
def list_edge_picks(
    fits_gb: Optional[float] = Query(None),
    limit: int = Query(10, le=50),
    db: Session = Depends(get_db),
):
    ceiling = fits_gb if fits_gb is not None else EDGE_FIT_GB
    # Only models that genuinely deploy on edge: small AND fitting the memory
    # budget at INT4. memory_int4_gb NULLs are excluded by the <= comparison.
    query = db.query(Model).filter(
        Model.total_params_b <= 8.0,
        Model.memory_int4_gb <= ceiling,
    )
    items = query.order_by(desc(Model.downloads)).limit(limit).all()
    return [model_to_summary(m) for m in items]


# Major AI labs (HuggingFace namespaces). The home "From the major labs"
# section shows the flagship (most-downloaded) model from each, giving variety
# across vendors instead of one lab filling every slot. The flagships are then
# ordered newest-first (by HF creation date) so the latest releases lead.
MAJOR_LAB_AUTHORS = [
    "Qwen",            # Alibaba
    "google",          # Google DeepMind (Gemma)
    "meta-llama",      # Meta (Llama)
    "deepseek-ai",     # DeepSeek
    "microsoft",       # Microsoft (Phi)
    "mistralai",       # Mistral AI
    "nvidia",          # NVIDIA
    "openai",          # OpenAI (gpt-oss)
    "HuggingFaceTB",   # Hugging Face (SmolLM)
    "tiiuae",          # TII (Falcon)
    "moonshotai",      # Moonshot AI (Kimi)
    "zai-org",         # Z.ai (GLM)
    "CohereLabs",      # Cohere
    "ibm-research",    # IBM (Granite)
    "apple",           # Apple
    "LiquidAI",        # Liquid AI
    "openbmb",         # OpenBMB (MiniCPM)
    "baichuan-inc",    # Baichuan
    "EleutherAI",      # EleutherAI
]


@router.get("/api/models/major-labs")
def list_major_lab_models(
    limit: int = Query(8, le=50),
    db: Session = Depends(get_db),
):
    results = []
    for author in MAJOR_LAB_AUTHORS:
        m = (
            db.query(Model)
            .filter(Model.author == author)
            .order_by(desc(Model.downloads).nullslast())
            .first()
        )
        if m:
            results.append(m)

    # Newest first: surface the latest flagship releases at the top. Models with
    # no known HF creation date sort last.
    results.sort(
        key=lambda m: (m.created_at_hf is not None, m.created_at_hf or datetime.min),
        reverse=True,
    )
    return [model_to_summary(m) for m in results[:limit]]


@router.get("/api/models/{model_id}")
def get_model(model_id: str, db: Session = Depends(get_db)):
    # Support lookup by internal ID or hf_model_id (url-encoded)
    m = db.query(Model).filter(
        or_(Model.id == model_id, Model.hf_model_id == model_id)
    ).first()
    if not m:
        raise HTTPException(status_code=404, detail="Model not found")
    return model_to_profile(m)
