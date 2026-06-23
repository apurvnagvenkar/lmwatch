"""HuggingFace Hub extraction logic with provenance tracking."""
import os
import re
import logging
from typing import Any, Optional
from datetime import datetime

import httpx
from huggingface_hub import HfApi, ModelInfo
from huggingface_hub.utils import RepositoryNotFoundError, GatedRepoError

logger = logging.getLogger(__name__)

HF_TOKEN = os.environ.get("HF_TOKEN")

# Licenses that allow commercial use
COMMERCIAL_LICENSES = {
    "apache-2.0", "mit", "bsd-2-clause", "bsd-3-clause", "cc0-1.0",
    "openrail", "openrail++", "bigscience-openrail-m", "creativeml-openrail-m",
    "llama3", "llama3.1", "llama3.2", "llama3.3",
    "gemma", "phi", "qwen",
}

NON_COMMERCIAL_LICENSES = {
    "cc-by-nc-4.0", "cc-by-nc-sa-4.0", "cc-by-nc-nd-4.0",
    "llama2", "falcon-180b", "bigscience-bloom-rail-1.0",
    "gpl-3.0", "agpl-3.0",
}


def provenance_str(value, source: str, verified: bool = True) -> dict:
    return {"value": str(value) if value is not None else None, "source": source, "verified": verified}


def provenance_int(value, source: str, verified: bool = True) -> dict:
    return {"value": int(value) if value is not None else None, "source": source, "verified": verified}


def provenance_float(value, source: str, verified: bool = True) -> dict:
    return {"value": float(value) if value is not None else None, "source": source, "verified": verified}


def provenance_bool(value, source: str, verified: bool = True) -> dict:
    return {"value": bool(value) if value is not None else None, "source": source, "verified": verified}


def is_commercial_allowed(license_str: Optional[str]) -> Optional[bool]:
    if not license_str:
        return None
    lic = license_str.lower().strip()
    if lic in COMMERCIAL_LICENSES:
        return True
    if lic in NON_COMMERCIAL_LICENSES:
        return False
    # Llama models generally allow commercial use now (Llama 3+)
    if lic.startswith("llama3"):
        return True
    return None


def detect_modalities(pipeline_tag: Optional[str], tags: list) -> list:
    modalities = set()
    all_tags = [pipeline_tag or ""] + (tags or [])
    tag_str = " ".join(all_tags).lower()
    if any(t in tag_str for t in ["text", "language", "nlp", "generation", "translation", "summarization"]):
        modalities.add("text")
    if any(t in tag_str for t in ["vision", "image", "visual", "vqa", "captioning", "ocr"]):
        modalities.add("vision")
    if any(t in tag_str for t in ["audio", "speech", "asr", "tts", "sound"]):
        modalities.add("audio")
    if not modalities:
        modalities.add("text")
    return sorted(modalities)


def detect_formats(filenames: list) -> dict:
    fnames = [f.lower() for f in filenames]
    formats = []
    has_safetensors = any(".safetensors" in f for f in fnames)
    has_gguf = any(".gguf" in f for f in fnames)
    has_onnx = any(".onnx" in f for f in fnames)
    has_mlx = any("mlx" in f for f in fnames)
    has_executorch = any(".pte" in f for f in fnames)
    has_openvino = any("openvino" in f or ".xml" in f for f in fnames)
    is_lora = any("adapter_config" in f for f in fnames)
    is_sharded = sum(1 for f in fnames if ".safetensors" in f or "pytorch_model" in f) > 1

    if has_safetensors:
        formats.append("safetensors")
    if has_gguf:
        formats.append("GGUF")
    if has_onnx:
        formats.append("ONNX")
    if has_mlx:
        formats.append("MLX")
    if has_executorch:
        formats.append("ExecuTorch")
    if has_openvino:
        formats.append("OpenVINO")
    if any("pytorch_model" in f for f in fnames):
        formats.append("pytorch_bin")
    if any("awq" in f for f in fnames):
        formats.append("AWQ")
    if any("gptq" in f for f in fnames):
        formats.append("GPTQ")

    return {
        "formats": formats,
        "has_safetensors": has_safetensors,
        "has_gguf": has_gguf,
        "has_onnx": has_onnx,
        "has_mlx": has_mlx,
        "has_executorch": has_executorch,
        "has_openvino": has_openvino,
        "is_lora_adapter": is_lora,
        "is_sharded": is_sharded,
    }


def fetch_json_file(repo_id: str, filename: str, token: Optional[str]) -> Optional[dict]:
    """Fetch a JSON file directly from HF Hub."""
    try:
        url = f"https://huggingface.co/{repo_id}/resolve/main/{filename}"
        headers = {}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        resp = httpx.get(url, headers=headers, timeout=15, follow_redirects=True)
        if resp.status_code == 200:
            return resp.json()
        return None
    except Exception as e:
        logger.warning("Failed to fetch %s from %s: %s", filename, repo_id, e)
        return None


def extract_config_fields(config: dict) -> dict:
    """Extract architecture fields from config.json, handling multimodal nesting."""
    # Try top-level first, then text_config (for VLMs like LLaVA, InternVL)
    text_cfg = config.get("text_config", config)

    def get_field(key: str, fallback=None):
        v = config.get(key) or text_cfg.get(key)
        return v if v is not None else fallback

    # RoPE scaling
    rope_scaling = get_field("rope_scaling") or {}
    rope_type = None
    native_ctx = None
    extended_ctx = None
    if rope_scaling:
        rope_type = rope_scaling.get("rope_type") or rope_scaling.get("type")
        native_ctx = rope_scaling.get("original_max_position_embeddings")
        factor = rope_scaling.get("factor")
        max_pos = get_field("max_position_embeddings")
        if factor and max_pos:
            extended_ctx = int(max_pos)
            if native_ctx is None:
                native_ctx = int(max_pos / factor) if factor else max_pos

    # MoE detection
    num_local_experts = get_field("num_local_experts") or get_field("num_experts")
    num_experts_per_tok = (
        get_field("num_experts_per_tok")
        or get_field("num_selected_experts")
        or get_field("top_k_experts")  # gemma4 / some MoE configs
    )
    shared_experts = get_field("n_shared_experts")
    moe_model_types = ("mixtral", "qwen2_moe", "qwen3_moe", "deepseek")
    is_moe = bool(
        num_local_experts
        or get_field("enable_moe_block")
        or config.get("model_type", "").lower() in moe_model_types
    )

    # head_dim: explicit or derived
    head_dim = get_field("head_dim")
    if not head_dim:
        n_heads = get_field("num_attention_heads")
        h_size = get_field("hidden_size")
        if n_heads and h_size:
            head_dim = h_size // n_heads

    # quantization_config
    qc = config.get("quantization_config") or {}

    return {
        "model_type": get_field("model_type"),
        "architectures": str(get_field("architectures", [])[0]) if get_field("architectures") else None,
        "architecture_type": "moe" if is_moe else "dense",
        "hidden_size": get_field("hidden_size"),
        "intermediate_size": get_field("intermediate_size"),
        "num_hidden_layers": get_field("num_hidden_layers"),
        "num_attention_heads": get_field("num_attention_heads"),
        "num_key_value_heads": get_field("num_key_value_heads"),
        "head_dim": head_dim,
        "vocab_size": get_field("vocab_size"),
        "max_position_embeddings": get_field("max_position_embeddings"),
        "native_context_length": native_ctx,
        "extended_context_length": extended_ctx if rope_type else None,
        "rope_scaling_type": rope_type,
        "hidden_act": get_field("hidden_act"),
        "torch_dtype": get_field("torch_dtype"),
        "sliding_window": get_field("sliding_window"),
        "tie_word_embeddings": get_field("tie_word_embeddings"),
        "num_local_experts": num_local_experts,
        "num_experts_per_tok": num_experts_per_tok,
        "shared_experts": shared_experts,
        "quant_method": qc.get("quant_type") or qc.get("quant_method"),
        "quant_bits": qc.get("bits"),
        "quant_group_size": qc.get("group_size"),
    }


def compute_params_from_safetensors_metadata(model_info: ModelInfo) -> Optional[float]:
    """Extract total parameter count from safetensors metadata (fastest path)."""
    try:
        for sibling in (model_info.safetensors or {}).get("parameters", {}).items():
            pass
        # safetensors metadata is on model_info.safetensors.total
        st = getattr(model_info, "safetensors", None)
        if st and hasattr(st, "total"):
            return st.total / 1e9
        if st and isinstance(st, dict) and "total" in st:
            return st["total"] / 1e9
    except Exception:
        pass
    return None


def compute_params_from_config(config: dict) -> tuple[Optional[float], Optional[float], str]:
    """
    Compute total and active parameter counts from config.json fields.
    Returns (total_params_b, active_params_b, method).
    For MoE: active_params = embedding + attention + (num_experts_per_tok / num_local_experts) * FFN.
    """
    text_cfg = config.get("text_config", config)

    def get_f(key):
        v = config.get(key) or text_cfg.get(key)
        return v

    L = get_f("num_hidden_layers")
    H = get_f("hidden_size")
    A = get_f("num_attention_heads")
    KV = get_f("num_key_value_heads") or A
    V = get_f("vocab_size")
    I = get_f("intermediate_size")
    # Experts use moe_intermediate_size, which is much smaller than the dense
    # intermediate_size. Falling back to I keeps dense models unchanged.
    I_expert = get_f("moe_intermediate_size") or I
    E_total = get_f("num_local_experts") or get_f("num_experts")
    E_active = (
        get_f("num_experts_per_tok")
        or get_f("num_selected_experts")
        or get_f("top_k_experts")  # gemma4 / some MoE configs
    )
    tie = get_f("tie_word_embeddings")

    if not all([L, H, V]):
        return None, None, "insufficient_config"

    # Embedding params
    embed_params = V * H
    if not tie:
        embed_params *= 2  # input + output embeddings
    else:
        embed_params = V * H  # shared

    # Attention params per layer (Q, K, V, O projections)
    # Q: H*H, K: (KV/A)*H*H/A * A = KV*H, V: KV*H, O: H*H  => roughly
    head_dim = get_f("head_dim") or (H // A if A else H)
    q_params = A * head_dim * H  # Q proj
    k_params = KV * head_dim * H  # K proj
    v_params = KV * head_dim * H  # V proj
    o_params = A * head_dim * H  # O proj
    attn_per_layer = q_params + k_params + v_params + o_params

    total_attn = L * attn_per_layer

    if I_expert:
        if E_total and E_active:
            # MoE: experts use moe_intermediate_size (I_expert), not the dense
            # intermediate_size. Total counts all experts; active only the
            # experts routed per token.
            ffn_per_expert = 3 * H * I_expert
            total_ffn = L * E_total * ffn_per_expert
            active_ffn = L * E_active * ffn_per_expert
            # Router params: small (H per expert) — include in total but negligible
            router_params = L * E_total * H

            total_params = embed_params + total_attn + total_ffn + router_params
            active_params = embed_params + total_attn + active_ffn

            return total_params / 1e9, active_params / 1e9, "config_computed_moe"
        else:
            # Dense: FFN gate_proj + up_proj + down_proj for SwiGLU
            ffn_per_layer = 3 * H * I
            total_ffn = L * ffn_per_layer
            total_params = embed_params + total_attn + total_ffn
            return total_params / 1e9, total_params / 1e9, "config_computed_dense"

    return None, None, "insufficient_config"


def compute_derived_fields(cfg: dict, arch: dict) -> dict:
    """Compute memory, KV cache, and GQA fields from architecture."""
    L = arch.get("num_hidden_layers")
    KV = arch.get("num_key_value_heads")
    A = arch.get("num_attention_heads")
    hd = arch.get("head_dim")
    max_ctx = arch.get("max_position_embeddings")

    total_params_b = arch.get("_total_params_b")
    active_params_b = arch.get("_active_params_b")

    if total_params_b is None:
        return {
            "memory_fp16_gb": None, "memory_int8_gb": None, "memory_int4_gb": None,
            "kv_cache_bytes_per_token": None, "kv_cache_gb_at_max_ctx": None, "gqa_ratio": None,
        }

    # Memory: total_params * bytes_per_param
    total_params = total_params_b * 1e9
    memory_fp16_gb = (total_params * 2) / 1e9
    memory_int8_gb = (total_params * 1) / 1e9
    memory_int4_gb = (total_params * 0.5) / 1e9

    # KV cache: 2 * L * KV_heads * head_dim * dtype_bytes (fp16 = 2 bytes)
    kv_bytes_per_token = None
    kv_gb_at_max = None
    if L and KV and hd:
        kv_bytes_per_token = 2 * L * KV * hd * 2  # fp16
        if max_ctx:
            kv_gb_at_max = (kv_bytes_per_token * max_ctx) / 1e9

    # GQA ratio
    gqa_ratio = None
    if A and KV and KV > 0:
        gqa_ratio = A / KV

    return {
        "memory_fp16_gb": round(memory_fp16_gb, 3),
        "memory_int8_gb": round(memory_int8_gb, 3),
        "memory_int4_gb": round(memory_int4_gb, 3),
        "kv_cache_bytes_per_token": kv_bytes_per_token,
        "kv_cache_gb_at_max_ctx": round(kv_gb_at_max, 3) if kv_gb_at_max else None,
        "gqa_ratio": round(gqa_ratio, 2) if gqa_ratio else None,
    }


def _arch_from_api_config(api_config: dict) -> dict:
    """Architecture fields derivable from the HF API config summary (info.config).

    Gated repos block the raw config.json file, but HF still exposes a small
    summary (model_type, architectures, tokenizer_config) via the model_info
    API without a token. Detailed fields (layer counts, hidden size, context
    length) are NOT available this way and stay unknown.
    """
    model_type = (api_config.get("model_type") or "").lower()
    archs = api_config.get("architectures") or []
    moe_model_types = ("mixtral", "qwen2_moe", "qwen3_moe", "deepseek")
    if not model_type:
        # No positive architecture signal — leave it unknown rather than
        # guessing "dense" (which would wrongly equate active == total params).
        arch_type = None
    elif model_type in moe_model_types or "moe" in model_type:
        arch_type = "moe"
    else:
        arch_type = "dense"
    return {
        "model_type": api_config.get("model_type"),
        "architectures": str(archs[0]) if archs else None,
        "architecture_type": arch_type,
    }


async def extract_model(hf_model_id: str) -> dict:
    """
    Full extraction pipeline for a HuggingFace model.
    Returns a dict ready to be stored in the DB.
    """
    api = HfApi(token=HF_TOKEN)
    result = {
        "hf_model_id": hf_model_id,
        "ingest_status": "complete",
        "gated_message": None,
    }

    # 1. Fetch model info from HF API
    try:
        info: ModelInfo = api.model_info(hf_model_id, files_metadata=True, timeout=20)
    except GatedRepoError:
        result["ingest_status"] = "gated_partial"
        result["gated"] = True
        result["gated_message"] = (
            "This model is gated. Provide a HF_TOKEN with accepted terms to see full metadata."
        )
        # Try to get basic info without files
        try:
            info = api.model_info(hf_model_id, files_metadata=False, timeout=20)
        except Exception:
            return result
    except RepositoryNotFoundError:
        result["ingest_status"] = "failed"
        return result
    except Exception as e:
        result["ingest_status"] = "failed"
        logger.error("HF API error for %s: %s", hf_model_id, e)
        return result

    # 2. Identity fields
    result.update({
        "author": info.author,
        "created_at_hf": info.created_at,
        "last_modified": info.last_modified,
        "downloads": getattr(info, "downloads", 0) or 0,
        "likes": getattr(info, "likes", 0) or 0,
        "gated": bool(info.gated),
        "private": bool(info.private),
        "library_name": info.library_name,
        "pipeline_tag": info.pipeline_tag,
        "tags": list(info.tags or []),
    })

    # License
    license_tag = None
    for tag in (info.tags or []):
        if tag.startswith("license:"):
            license_tag = tag[len("license:"):].strip()
            break
    # Also check card_data
    if not license_tag and info.card_data:
        license_tag = getattr(info.card_data, "license", None)
    result["license"] = license_tag
    result["commercial_use_allowed"] = is_commercial_allowed(license_tag)

    # Base model relation
    base_model = None
    relation = None
    if info.card_data:
        bm = getattr(info.card_data, "base_model", None)
        if bm:
            base_model = bm[0] if isinstance(bm, list) else str(bm)
    # Detect relation from tags
    tags_lower = [t.lower() for t in (info.tags or [])]
    if "quantized" in tags_lower or any("gguf" in t or "awq" in t or "gptq" in t for t in tags_lower):
        relation = "quantized"
    elif "lora" in tags_lower or "adapter" in tags_lower:
        relation = "adapter"
    elif "merge" in tags_lower or "merged" in tags_lower:
        relation = "merge"
    elif base_model:
        relation = "finetune"
    result["base_model"] = base_model
    result["base_model_relation"] = relation

    # ArXiv id from tags
    arxiv_id = None
    for tag in (info.tags or []):
        if tag.startswith("arxiv:"):
            arxiv_id = tag[6:]
            break
    result["arxiv_id"] = arxiv_id

    # 3. File metadata
    file_names = [f.rfilename for f in (info.siblings or [])]
    fmt = detect_formats(file_names)
    result.update({
        "available_formats": fmt["formats"],
        "has_safetensors": fmt["has_safetensors"],
        "has_gguf": fmt["has_gguf"],
        "has_onnx": fmt["has_onnx"],
        "has_mlx": fmt["has_mlx"],
        "has_executorch": fmt["has_executorch"],
        "has_openvino": fmt["has_openvino"],
        "is_lora_adapter": fmt["is_lora_adapter"],
        "is_sharded": fmt["is_sharded"],
    })

    # Total size
    total_bytes = sum(f.size or 0 for f in (info.siblings or []))
    result["total_size_gb"] = round(total_bytes / 1e9, 3) if total_bytes > 0 else None

    # Modalities
    result["modalities"] = detect_modalities(info.pipeline_tag, list(info.tags or []))

    # 4. config.json — gated repos block this file, so we fall back to the API
    # config summary (info.config) + safetensors param total, both of which HF
    # exposes without a token. The param total is computed regardless.
    config = fetch_json_file(hf_model_id, "config.json", HF_TOKEN)
    api_config = getattr(info, "config", None) or {}
    total_b = compute_params_from_safetensors_metadata(info)

    if config:
        arch = extract_config_fields(config)
        result.update(arch)

        # Param count
        method = "safetensors_metadata"
        if total_b is None:
            total_b, active_b, method = compute_params_from_config(config)
        else:
            # Total from safetensors metadata (accurate). For MoE, derive the
            # sparse active count from config; dense models activate ALL params,
            # so active == total (avoids the config formula under-counting
            # embeddings and mislabeling dense models as sparsely activated).
            _, active_from_cfg, cfg_method = compute_params_from_config(config)
            if cfg_method == "config_computed_moe":
                active_b = active_from_cfg
            elif arch.get("architecture_type") == "moe":
                # Detected as MoE but the sparse active count could not be
                # computed (missing experts-per-token). Don't claim all params
                # are active — leave it unknown rather than misleading.
                active_b = None
            else:
                active_b = total_b

        result["total_params_b"] = round(total_b, 3) if total_b else None
        result["active_params_b"] = round(active_b, 3) if active_b else None
        result["params_computation_method"] = method

        # Derived
        arch["_total_params_b"] = total_b
        arch["_active_params_b"] = active_b
        derived = compute_derived_fields(config, arch)
        result.update(derived)
    elif total_b is not None or api_config:
        # Gated / config-less repo: enrich from the API metadata summary and
        # derive weight-memory straight from the param total. Layer-level fields
        # (KV cache, context length) remain unknown without the full config.
        result.update(_arch_from_api_config(api_config))
        if total_b is not None:
            result["total_params_b"] = round(total_b, 3)
            # Only equate active == total when the model is positively dense.
            # MoE or unknown architectures leave active params unavailable.
            is_dense = result.get("architecture_type") == "dense"
            result["active_params_b"] = round(total_b, 3) if is_dense else None
            result["params_computation_method"] = "safetensors_metadata"
            total_params = total_b * 1e9
            result["memory_fp16_gb"] = round(total_params * 2 / 1e9, 3)
            result["memory_int8_gb"] = round(total_params * 1 / 1e9, 3)
            result["memory_int4_gb"] = round(total_params * 0.5 / 1e9, 3)
        else:
            result["params_computation_method"] = None
    else:
        result["params_computation_method"] = None

    # 5. tokenizer_config.json
    tok_config = fetch_json_file(hf_model_id, "tokenizer_config.json", HF_TOKEN)
    if tok_config:
        has_chat = bool(tok_config.get("chat_template"))
        tok_class = tok_config.get("tokenizer_class")
        result.update({
            "tokenizer_type": tok_class,
            "has_chat_template": has_chat,
            "is_instruct": has_chat,
            "bos_token": tok_config.get("bos_token") if isinstance(tok_config.get("bos_token"), str) else None,
            "eos_token": tok_config.get("eos_token") if isinstance(tok_config.get("eos_token"), str) else None,
        })
    else:
        # Gated repos block tokenizer_config.json too, but the API config
        # summary often carries the chat_template — use it before guessing.
        api_tok = api_config.get("tokenizer_config") or {}
        if api_tok:
            has_chat = bool(api_tok.get("chat_template"))
            result.update({
                "has_chat_template": has_chat,
                "is_instruct": has_chat,
                "bos_token": api_tok.get("bos_token") if isinstance(api_tok.get("bos_token"), str) else None,
                "eos_token": api_tok.get("eos_token") if isinstance(api_tok.get("eos_token"), str) else None,
            })
        else:
            # Infer instruct from name/tags
            name_lower = hf_model_id.lower()
            is_instruct = any(k in name_lower for k in ("instruct", "chat", "it", "-conv", "assistant"))
            result["is_instruct"] = is_instruct

    # 6. tokenizer_vocab_size from tokenizer.json if available
    if not result.get("tokenizer_vocab_size") and config:
        result["tokenizer_vocab_size"] = config.get("vocab_size")

    return result
