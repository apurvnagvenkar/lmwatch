"""SQLAlchemy ORM models for LMs to Look Out For."""
import uuid
from datetime import datetime
from sqlalchemy import (
    Column, String, Integer, Float, Boolean, Text,
    DateTime, Date, JSON, Enum as SAEnum
)
from sqlalchemy.dialects.postgresql import UUID
from .db import Base


def new_uuid():
    return str(uuid.uuid4())


class Model(Base):
    __tablename__ = "models"

    id = Column(String, primary_key=True, default=new_uuid)
    hf_model_id = Column(String, unique=True, nullable=False, index=True)
    ingested_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    last_modified = Column(DateTime, nullable=True)
    ingest_status = Column(String, default="complete")  # complete | gated_partial | failed
    gated_message = Column(Text, nullable=True)

    # Identity (raw from HF API)
    author = Column(String, nullable=True)
    created_at_hf = Column(DateTime, nullable=True)
    downloads = Column(Integer, default=0)
    likes = Column(Integer, default=0)
    gated = Column(Boolean, default=False)
    private = Column(Boolean, default=False)
    library_name = Column(String, nullable=True)
    pipeline_tag = Column(String, nullable=True)
    tags = Column(JSON, default=list)
    license = Column(String, nullable=True)
    commercial_use_allowed = Column(Boolean, nullable=True)
    base_model = Column(String, nullable=True)
    base_model_relation = Column(String, nullable=True)  # finetune/quantized/merge/adapter
    arxiv_id = Column(String, nullable=True)
    # Self-reported (unverified)
    training_tokens_b = Column(Float, nullable=True)
    knowledge_cutoff = Column(String, nullable=True)

    # Architecture (from config.json - verified)
    model_type = Column(String, nullable=True)
    architectures = Column(String, nullable=True)
    architecture_type = Column(String, nullable=True)  # dense | moe
    hidden_size = Column(Integer, nullable=True)
    intermediate_size = Column(Integer, nullable=True)
    num_hidden_layers = Column(Integer, nullable=True)
    num_attention_heads = Column(Integer, nullable=True)
    num_key_value_heads = Column(Integer, nullable=True)
    head_dim = Column(Integer, nullable=True)
    vocab_size = Column(Integer, nullable=True)
    max_position_embeddings = Column(Integer, nullable=True)
    native_context_length = Column(Integer, nullable=True)
    extended_context_length = Column(Integer, nullable=True)
    rope_scaling_type = Column(String, nullable=True)
    hidden_act = Column(String, nullable=True)
    torch_dtype = Column(String, nullable=True)
    sliding_window = Column(Integer, nullable=True)
    tie_word_embeddings = Column(Boolean, nullable=True)

    # MoE specifics
    num_local_experts = Column(Integer, nullable=True)
    num_experts_per_tok = Column(Integer, nullable=True)
    shared_experts = Column(Integer, nullable=True)

    # Quantization (from quantization_config in config.json)
    quant_method = Column(String, nullable=True)
    quant_bits = Column(Integer, nullable=True)
    quant_group_size = Column(Integer, nullable=True)

    # Tokenizer info
    tokenizer_type = Column(String, nullable=True)
    has_chat_template = Column(Boolean, nullable=True)
    is_instruct = Column(Boolean, nullable=True)
    tokenizer_vocab_size = Column(Integer, nullable=True)
    bos_token = Column(String, nullable=True)
    eos_token = Column(String, nullable=True)

    # Deployability / files
    available_formats = Column(JSON, default=list)
    has_safetensors = Column(Boolean, default=False)
    has_gguf = Column(Boolean, default=False)
    has_onnx = Column(Boolean, default=False)
    has_mlx = Column(Boolean, default=False)
    has_executorch = Column(Boolean, default=False)
    has_openvino = Column(Boolean, default=False)
    is_lora_adapter = Column(Boolean, default=False)
    is_sharded = Column(Boolean, default=False)
    total_size_gb = Column(Float, nullable=True)
    modalities = Column(JSON, default=list)

    # Computed / derived
    total_params_b = Column(Float, nullable=True)
    active_params_b = Column(Float, nullable=True)
    memory_fp16_gb = Column(Float, nullable=True)
    memory_int8_gb = Column(Float, nullable=True)
    memory_int4_gb = Column(Float, nullable=True)
    kv_cache_bytes_per_token = Column(Integer, nullable=True)
    kv_cache_gb_at_max_ctx = Column(Float, nullable=True)
    gqa_ratio = Column(Float, nullable=True)
    params_computation_method = Column(String, nullable=True)

    # AI enrichment (Claude via Replit AI Integrations) — augments, never overrides specs
    ai_summary = Column(Text, nullable=True)
    ai_highlights = Column(JSON, nullable=True)   # list[{text, source}]
    ai_use_cases = Column(JSON, nullable=True)    # list[str]
    ai_benchmarks = Column(JSON, nullable=True)   # list[{name, value, source}]
    ai_edge_notes = Column(Text, nullable=True)
    ai_sources = Column(JSON, nullable=True)      # list[{label, url}]
    ai_enriched_at = Column(DateTime, nullable=True)
    ai_model_used = Column(String, nullable=True)


class IngestJob(Base):
    __tablename__ = "ingest_jobs"

    job_id = Column(String, primary_key=True, default=new_uuid)
    hf_model_id = Column(String, nullable=False, index=True)
    status = Column(String, default="pending")  # pending|running|complete|failed|gated_partial
    model_id = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    completed_at = Column(DateTime, nullable=True)
    error = Column(Text, nullable=True)
    gated = Column(Boolean, default=False)


class Feedback(Base):
    __tablename__ = "feedback"

    id = Column(String, primary_key=True, default=new_uuid)
    category = Column(String, default="feature")  # feature|model|bug|other
    message = Column(Text, nullable=False)
    email = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class PendingModel(Base):
    """A latest-upload model discovered by the daily job, awaiting admin review.

    Stores summary metadata for the dashboard preview only. The live `models`
    row is built on approval by re-extracting fresh metadata — never from here.
    """
    __tablename__ = "pending_models"

    id = Column(String, primary_key=True, default=new_uuid)
    hf_model_id = Column(String, unique=True, nullable=False, index=True)
    status = Column(String, default="pending", index=True)  # pending|approved|rejected
    discovered_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    reviewed_at = Column(DateTime, nullable=True)
    model_id = Column(String, nullable=True)  # set to the created Model.id on approval

    # Summary metadata captured at discovery time (preview only)
    author = Column(String, nullable=True)
    created_at_hf = Column(DateTime, nullable=True)
    downloads = Column(Integer, default=0)
    likes = Column(Integer, default=0)
    gated = Column(Boolean, default=False)
    pipeline_tag = Column(String, nullable=True)
    license = Column(String, nullable=True)
    architecture_type = Column(String, nullable=True)
    total_params_b = Column(Float, nullable=True)
    active_params_b = Column(Float, nullable=True)
    memory_int4_gb = Column(Float, nullable=True)
    has_safetensors = Column(Boolean, default=False)
    has_gguf = Column(Boolean, default=False)
    ingest_status = Column(String, nullable=True)


class DiscoveryRun(Base):
    """One execution of the discovery job (scheduled or manual) for dashboard visibility."""
    __tablename__ = "discovery_runs"

    id = Column(String, primary_key=True, default=new_uuid)
    started_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    finished_at = Column(DateTime, nullable=True)
    status = Column(String, default="running")  # running|complete|failed
    trigger = Column(String, default="scheduled")  # scheduled|manual
    discovered = Column(Integer, default=0)
    scanned = Column(Integer, default=0)
    error = Column(Text, nullable=True)


class EnrichUsage(Base):
    """Durable per-UTC-day ledger of public AI-enrichment ATTEMPTS.

    Counts attempts (not just successes) so repeated Claude failures can't bypass
    the daily cap, and is incremented via a single atomic upsert so concurrent
    requests can't race past the limit. Admin-triggered enrichment does not touch
    this table (admins bypass the cap).
    """
    __tablename__ = "enrich_usage"

    day = Column(Date, primary_key=True)
    count = Column(Integer, nullable=False, default=0)
