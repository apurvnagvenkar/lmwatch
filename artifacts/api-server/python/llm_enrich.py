"""AI enrichment via Claude (Anthropic) through the Replit AI Integrations proxy.

This AUGMENTS the structured HuggingFace extraction — it never overwrites verified
specs. It reads the model card (README.md) and produces a plain-language summary,
highlights (each grounded in a provided source URL), recommended use cases,
benchmark scores stated in the sources, and edge-deployment notes.

No API key is required from the user: requests are routed through Replit AI
Integrations and billed to the user's Replit credits.
"""
import os
import time
import logging
from typing import Optional

import httpx

logger = logging.getLogger(__name__)

ANTHROPIC_BASE_URL = os.environ.get("AI_INTEGRATIONS_ANTHROPIC_BASE_URL")
ANTHROPIC_API_KEY = os.environ.get("AI_INTEGRATIONS_ANTHROPIC_API_KEY")
ENRICH_MODEL = "claude-sonnet-4-6"
HF_TOKEN = os.environ.get("HF_TOKEN")

MAX_CARD_CHARS = 14000
MAX_TOKENS = 8192
MAX_RETRIES = 4


def is_configured() -> bool:
    """True when the Anthropic AI integration env vars are present."""
    return bool(ANTHROPIC_BASE_URL and ANTHROPIC_API_KEY)


def _get_client():
    if not is_configured():
        raise RuntimeError(
            "Anthropic AI integration is not configured "
            "(AI_INTEGRATIONS_ANTHROPIC_BASE_URL / _API_KEY missing)."
        )
    from anthropic import Anthropic
    return Anthropic(base_url=ANTHROPIC_BASE_URL, api_key=ANTHROPIC_API_KEY)


def fetch_model_card(hf_model_id: str) -> Optional[str]:
    """Fetch the README.md (model card) markdown directly from HF Hub."""
    url = f"https://huggingface.co/{hf_model_id}/resolve/main/README.md"
    headers = {}
    if HF_TOKEN:
        headers["Authorization"] = f"Bearer {HF_TOKEN}"
    try:
        resp = httpx.get(url, headers=headers, timeout=20, follow_redirects=True)
        if resp.status_code == 200:
            return resp.text
        logger.info("No README for %s (status %s)", hf_model_id, resp.status_code)
        return None
    except Exception as e:
        logger.warning("Failed to fetch README for %s: %s", hf_model_id, e)
        return None


def _strip_frontmatter(md: str) -> str:
    """Drop the YAML frontmatter block (--- ... ---) at the top of a model card."""
    if md.startswith("---"):
        end = md.find("\n---", 3)
        if end != -1:
            return md[end + 4:].lstrip()
    return md


ENRICH_TOOL = {
    "name": "record_model_insights",
    "description": (
        "Record concise, factual insights about the language model, grounded ONLY in "
        "the provided model card and verified facts."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "summary": {
                "type": "string",
                "description": (
                    "2-4 sentence plain-language overview of what this model is and what "
                    "makes it notable for edge / on-device use. Empty string if the sources "
                    "are insufficient."
                ),
            },
            "highlights": {
                "type": "array",
                "description": (
                    "3-6 standout bullet points (capabilities, training, design choices). "
                    "Each MUST cite one URL copied verbatim from the ALLOWED SOURCES list."
                ),
                "items": {
                    "type": "object",
                    "properties": {
                        "text": {"type": "string", "description": "One concise highlight (max ~25 words)."},
                        "source": {"type": "string", "description": "A URL copied verbatim from ALLOWED SOURCES."},
                    },
                    "required": ["text", "source"],
                },
            },
            "use_cases": {
                "type": "array",
                "description": "3-6 recommended real-world use cases as short phrases.",
                "items": {"type": "string"},
            },
            "benchmarks": {
                "type": "array",
                "description": (
                    "Benchmark scores EXPLICITLY stated in the sources. Empty array if none "
                    "are stated. Never invent or estimate numbers."
                ),
                "items": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string", "description": "Benchmark name, e.g. MMLU, GSM8K, HumanEval."},
                        "value": {"type": "string", "description": "Reported score as written, e.g. '68.1' or '68.1%'."},
                        "source": {"type": "string", "description": "A URL copied verbatim from ALLOWED SOURCES."},
                    },
                    "required": ["name", "value", "source"],
                },
            },
            "edge_notes": {
                "type": "string",
                "description": (
                    "Notes on edge / on-device deployability: available formats (GGUF, ONNX, "
                    "MLX, ExecuTorch), quantization, and suitability for constrained hardware. "
                    "Empty string if not discussed."
                ),
            },
        },
        "required": ["summary", "highlights", "use_cases", "benchmarks", "edge_notes"],
    },
}

SYSTEM_PROMPT = (
    "You are a precise technical writer for an SLM (small language model) discovery "
    "site. You enrich a model using ONLY the provided model card and verified facts. "
    "Never invent benchmark numbers, capabilities, or URLs. Every 'source' field MUST "
    "be a URL copied verbatim from the ALLOWED SOURCES list. If the card is empty or "
    "insufficient, return empty strings/arrays rather than guessing. Keep it concise "
    "and factual; do not contradict the verified facts."
)


def _extract_tool_input(msg) -> Optional[dict]:
    for block in msg.content:
        if getattr(block, "type", None) == "tool_use":
            return block.input
    return None


def _normalize(data: dict, allowed_urls: list, sources: list) -> dict:
    """Validate/clean output, DROPPING any claim not grounded in an allowed source.

    A highlight or benchmark whose 'source' is not one of the provided URLs is
    discarded rather than re-cited to a different page — an ungrounded claim must
    never appear with a (wrong) citation attached.
    """
    allowed = set(allowed_urls)

    highlights = []
    for h in (data.get("highlights") or []):
        if not isinstance(h, dict):
            continue
        text = (h.get("text") or "").strip()
        src = h.get("source")
        if text and isinstance(src, str) and src in allowed:
            highlights.append({"text": text, "source": src})

    benchmarks = []
    for b in (data.get("benchmarks") or []):
        if not isinstance(b, dict):
            continue
        name = (b.get("name") or "").strip()
        value = str(b.get("value", "")).strip()
        src = b.get("source")
        if name and value and isinstance(src, str) and src in allowed:
            benchmarks.append({"name": name, "value": value, "source": src})

    use_cases = [u.strip() for u in (data.get("use_cases") or []) if isinstance(u, str) and u.strip()]

    return {
        "ai_summary": (data.get("summary") or "").strip() or None,
        "ai_highlights": highlights or None,
        "ai_use_cases": use_cases or None,
        "ai_benchmarks": benchmarks or None,
        "ai_edge_notes": (data.get("edge_notes") or "").strip() or None,
        "ai_sources": sources,
        "ai_model_used": ENRICH_MODEL,
    }


def enrich_model(
    hf_model_id: str,
    known_facts: dict,
    arxiv_id: Optional[str] = None,
    base_model: Optional[str] = None,
    card_text: Optional[str] = None,
) -> dict:
    """Call Claude to produce grounded enrichment for a model. Raises on failure."""
    if card_text is None:
        card_text = fetch_model_card(hf_model_id)

    sources = [{"label": "HuggingFace model card", "url": f"https://huggingface.co/{hf_model_id}"}]
    if arxiv_id:
        sources.append({"label": "arXiv paper", "url": f"https://arxiv.org/abs/{arxiv_id}"})
    if base_model and "/" in str(base_model):
        sources.append({"label": f"Base model ({base_model})", "url": f"https://huggingface.co/{base_model}"})
    allowed_urls = [s["url"] for s in sources]

    card_excerpt = _strip_frontmatter(card_text)[:MAX_CARD_CHARS] if card_text else ""
    facts_lines = "\n".join(f"- {k}: {v}" for k, v in known_facts.items() if v not in (None, "", []))
    sources_lines = "\n".join(f"- {s['label']}: {s['url']}" for s in sources)

    user = f"""Model: {hf_model_id}

VERIFIED FACTS (already extracted from structured data — treat as ground truth, never contradict):
{facts_lines or "(none)"}

ALLOWED SOURCES (use these exact URLs for every 'source' field):
{sources_lines}

MODEL CARD (README.md, may be truncated):
\"\"\"
{card_excerpt or "(no model card available)"}
\"\"\"

Call the record_model_insights tool with grounded, concise insights."""

    client = _get_client()
    last_err = None
    for attempt in range(MAX_RETRIES):
        try:
            msg = client.messages.create(
                model=ENRICH_MODEL,
                max_tokens=MAX_TOKENS,
                system=SYSTEM_PROMPT,
                tools=[ENRICH_TOOL],
                tool_choice={"type": "tool", "name": "record_model_insights"},
                messages=[{"role": "user", "content": user}],
            )
            data = _extract_tool_input(msg)
            if data is None:
                raise ValueError("no tool_use block in response")
            return _normalize(data, allowed_urls, sources)
        except Exception as e:
            last_err = e
            wait = 2 ** attempt
            logger.warning(
                "enrich attempt %d/%d failed for %s: %s (retrying in %ss)",
                attempt + 1, MAX_RETRIES, hf_model_id, e, wait,
            )
            if attempt < MAX_RETRIES - 1:
                time.sleep(wait)
    raise RuntimeError(f"Enrichment failed for {hf_model_id}: {last_err}")


def enrich_and_store(db, model) -> bool:
    """Enrich a Model row in place and persist it. Raises on failure."""
    from datetime import datetime

    known = {
        "total_params_b": model.total_params_b,
        "active_params_b": model.active_params_b,
        "architecture_type": model.architecture_type,
        "model_type": model.model_type,
        "native_context_length": model.native_context_length or model.max_position_embeddings,
        "license": model.license,
        "available_formats": ", ".join(model.available_formats or []),
        "is_instruct": model.is_instruct,
        "pipeline_tag": model.pipeline_tag,
    }
    result = enrich_model(
        model.hf_model_id,
        known,
        arxiv_id=model.arxiv_id,
        base_model=model.base_model,
    )
    for key, val in result.items():
        setattr(model, key, val)
    model.ai_enriched_at = datetime.utcnow()
    db.commit()
    return True
