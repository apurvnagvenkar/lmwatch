# Threat Model

## Project Overview

LM Watch is a public model-discovery and comparison site for small language models. The production application is a FastAPI backend with a React frontend, backed by PostgreSQL and integrated with the Hugging Face Hub and Replit AI Integrations. The deployment is public on Replit Autoscale, so all unauthenticated API routes should be treated as internet-reachable production surfaces.

## Assets

- **Admin-only review and feedback data** — the feedback inbox and discovery review queue contain unpublished moderation decisions and private submitter email addresses. Exposure would leak operational data and user contact details.
- **Catalog integrity** — the live `models` table drives public model listings, fit-check results, and AI insight generation. Unauthorized writes or poisoning would change public content and trust in the catalog.
- **Replit AI credits and external API budgets** — Claude-backed enrichment and repeated Hugging Face fetches have direct cost and availability impact. Public endpoints that trigger them must be tightly bounded.
- **Application secrets** — `FEEDBACK_ADMIN_TOKEN`, `DATABASE_URL`, `HF_TOKEN`, and AI integration credentials would grant privileged access or paid API usage if exposed.
- **Service availability** — the app depends on background ingestion, enrichment, and discovery tasks. Untrusted users must not be able to create unbounded background work.

## Trust Boundaries

- **Browser to FastAPI API** — all client input is untrusted, including query parameters, JSON bodies, and headers.
- **Public to admin boundary** — admin routes rely entirely on `X-Admin-Token` / `FEEDBACK_ADMIN_TOKEN`; public endpoints must not provide equivalent write or spend power.
- **API to PostgreSQL** — the backend can create and modify live catalog rows, pending-review rows, feedback, and enrichment ledgers.
- **API to external services** — the server fetches Hugging Face metadata/files and can spend Replit AI credits through Anthropic integration.
- **Single-instance assumptions vs Autoscale deployment** — in-memory locks and rate limits are local to one process. On Autoscale, protections that are not backed by shared storage are weaker and should not be treated as global enforcement.

## Scan Anchors

- Primary production backend: `artifacts/api-server/python/main.py` and `artifacts/api-server/python/routes/`.
- Highest-risk public mutation surfaces: `routes/ingest.py`, `routes/enrich.py`, and `routes/feedback.py`.
- Admin-only surfaces: `routes/feedback.py` (GET), `routes/discoveries.py`, and `routes/enrich.py` bulk/admin-force paths.
- External-spend and background-work code paths: `python/llm_enrich.py`, `python/hf_extractor.py`, `python/discovery.py`.
- Usually out of scope unless production reachability is proven: `artifacts/mockup-sandbox/` and the legacy Express sidecar in `artifacts/api-server/src/` (health-only, not the primary deployed app logic).

## Threat Categories

### Spoofing

Admin actions are protected by a single shared secret in the `X-Admin-Token` header. The application must reject missing or incorrect tokens on every admin route and must never let public endpoints unlock equivalent moderation or spend-heavy behavior.

### Tampering

The live model catalog is public-facing content backed by direct database writes. Only deliberately authorized flows should be able to add or change catalog records; unauthenticated visitors must not be able to create persistent model entries, background jobs, or approval-equivalent state changes.

### Information Disclosure

Feedback submissions and admin discovery data must remain private to admins. Error handling and logging must avoid exposing secrets, internal stack traces, or private feedback content to public clients. Admin responses should remain non-cacheable.

### Denial of Service

Public endpoints that trigger background jobs, external fetches, or paid AI calls are the main availability risk in this project. They must have durable, production-scope controls such as authentication, shared-store rate limits, or hard quotas so an internet user cannot create unbounded work or exhaust global daily budgets.

### Elevation of Privilege

The core privilege boundary is between public browsing/submission features and admin-only moderation or cost-bearing operations. The backend must enforce this boundary server-side; frontend hiding alone is not a control, and any public route that grants write access to the live catalog or paid integrations is a privilege-escalation risk.
