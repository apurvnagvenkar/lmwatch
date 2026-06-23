# LM Watch: LMs To look out for

A model discovery and edge-deployment comparison site for Small Language Models (SLMs). The flagship feature: "Will it fit?" — a hardware calculator that tells you exactly whether a model fits on your Jetson, Raspberry Pi, phone, or laptop in any quantization.

## Run & Operate

- `pnpm --filter @workspace/web run dev` — run the React frontend (port 22333)
- API server runs via Python uvicorn (port 8080), managed by workflow
- `pnpm --filter @workspace/api-spec run codegen` — regenerate API hooks and Zod schemas from the OpenAPI spec
- `cd artifacts/api-server && python -m python.bulk_ingest --target 110` — bulk-fetch trending/popular HF models into the catalog (re-runnable; skips models already present)
- Required env: `DATABASE_URL` — Postgres connection string (auto-provisioned)
- Optional env: `HF_TOKEN` — HuggingFace token. NOT required to ingest gated models (Gemma, Llama): HF exposes params/architecture/chat_template via the model_info API without a token, so the catalog and the "Will it fit?" weight-memory estimate work without one. A token only unlocks the gated `config.json`/`tokenizer_config.json` files for fine-grained fields (layer counts, native context length, KV-cache). Without it the fit check is weights-only and explicitly notes that KV cache is excluded.
- Admin secret: `FEEDBACK_ADMIN_TOKEN` — password gating the admin feedback inbox (GET `/api/feedback` + `/admin/feedback` page) AND the discovery review queue (`/api/discoveries*` + `/admin/discoveries` page). If unset, the admin endpoints return 503 (safe-by-default).
- Daily discovery job: an in-process APScheduler runs `discover_latest` every day at 06:00 UTC to stage the newest HuggingFace uploads for admin review (no live-catalog writes). Trigger on demand via POST `/api/discoveries/run` or the "Run discovery now" button. On Replit Autoscale / multi-instance deployments this in-process scheduler would run per instance — prefer a Replit Scheduled Deployment there.
- AI enrichment: requires the Anthropic Replit AI Integration (`AI_INTEGRATIONS_ANTHROPIC_BASE_URL` / `_API_KEY`); calls use claude-sonnet-4-6 and are billed to Replit credits
- AI enrichment cost controls: the public per-model "Generate AI insights" path (force=false) is idempotent (already-enriched models skip with no Claude call) AND capped to `AI_ENRICH_DAILY_LIMIT` ATTEMPTS per UTC day (default 25; 429 once exceeded). The cap counts attempts (not just successes) in a durable `enrich_usage` ledger reserved before the Claude call, so failed/erroring calls still consume quota and can't be hammered. Force-regenerate (single, `force=true`) and the bulk `POST /api/enrich/all` both require the admin token (`X-Admin-Token`) and bypass the daily cap. Admins (valid token) are not subject to the cap. The public `POST /api/ingest` endpoint does NOT call Claude at any point — it only stages models into `pending_models` for admin review.
- Public ingest (`POST /api/ingest`): routes submissions into the `pending_models` staging area (same queue as the daily discovery job) rather than writing directly to the live `models` table. An admin must approve via the `/admin/discoveries` UI before the model appears in the catalog. Per-IP rate limit: 3 submissions per 5 minutes (tune with `INGEST_RATE_LIMIT` / `INGEST_RATE_WINDOW` env vars). The endpoint returns 409 for models already in the live catalog or already awaiting review.

## Stack

- pnpm workspaces, Node.js 24, TypeScript 5.9
- Frontend: React + Vite + Tailwind v4 + Wouter routing + TanStack Query
- API: Python FastAPI + SQLAlchemy + psycopg2
- DB: PostgreSQL (tables created via SQLAlchemy `Base.metadata.create_all`)
- Data source: HuggingFace Hub API (live ingestion at startup)
- API codegen: Orval (from OpenAPI spec at `lib/api-spec/openapi.yaml`)
- UI components: shadcn/ui (dark theme)

## Where things live

- `lib/api-spec/openapi.yaml` — OpenAPI spec (source of truth for all endpoints)
- `lib/api-client-react/src/generated/` — generated hooks and Zod schemas
- `artifacts/api-server/python/` — FastAPI backend
  - `main.py` — entry point, startup seeding, CORS
  - `models_db.py` — SQLAlchemy model
  - `hf_extractor.py` — HuggingFace Hub data extraction
  - `devices.py` — device catalog (Jetson, Pi, phones, GPUs)
  - `llm_enrich.py` — Claude (claude-sonnet-4-6) model-card enrichment (augment-only, grounded citations)
  - `bulk_ingest.py` — bulk discovery + ingestion of trending/popular models (CLI `python -m python.bulk_ingest`); round-robins HF sort orders (downloads/trending_score/likes), filters to SLM/edge-appropriate base models, reuses `extract_model`, inserts new only
  - `discovery.py` — `discover_latest`: daily/manual fetch of the NEWEST HF uploads (`sort="created_at"`), reuses bulk_ingest filters, stages new ones into `pending_models` (never writes the live `models` table); records each run in `discovery_runs`. Serialized across the scheduled+manual paths by a non-blocking `threading.Lock` (asyncio.Lock can't cross event loops)
  - `admin_auth.py` — shared `require_admin` dependency (single-token `X-Admin-Token` gate; used by both feedback and discoveries)
  - `routes/` — endpoint handlers (models, stats, fit_check, compare, ingest, devices, enrich, feedback, discoveries)
- `artifacts/web/src/` — React frontend
  - `pages/` — home, models (browse), model-profile, compare, feedback, admin-feedback (hidden admin inbox), admin-discoveries (hidden discovery review queue)
  - `components/` — fit-calculator, model-card, ingest-form, feedback-form, layout

## Architecture decisions

- Python FastAPI chosen over Node.js Express for the backend because `huggingface_hub` Python library is the canonical HF SDK with best API access.
- SQLAlchemy + psycopg2 for DB (not Drizzle) because this is a Python-only backend.
- JSON columns for arrays (modalities, available_formats) — must cast to String for LIKE filtering in SQLAlchemy.
- API server runs with `--app-dir /home/runner/workspace/artifacts/api-server` absolute path in uvicorn to avoid CWD issues in workflows.
- Fit-check endpoint uses query params only (no body) to stay GET-safe and work with React Query's `useQuery`.
- Admin auth is a lightweight single-token gate (no full auth system): `X-Admin-Token` header checked against `FEEDBACK_ADMIN_TOKEN`. Token passed per-request via the generated hook's `request: { headers: {...} }` option (the customFetch mutator's second param) — no OpenAPI header param needed. Header (not query param) so the token never lands in uvicorn access logs. Admin GET sets `Cache-Control: no-store`; the admin query uses `gcTime: 0` and is removed from the React Query cache on logout.
- AI enrichment is augment-only: Claude writes a separate `ai_*` column block surfaced as `ai_insights`; structured specs are never overwritten. Citations are grounded — any highlight/benchmark whose source URL is not in the provided allow-list (HF page, arXiv, base model) is dropped, not re-cited. Idempotent: skip already-enriched unless `force`. New `ai_*` columns added via startup `ALTER TABLE ADD COLUMN IF NOT EXISTS` (create_all won't alter existing tables).
- AI enrichment is cost-gated against runaway public spend: the only un-authenticated Claude-spending path is the public single-model generate (force=false), which is bounded two ways — idempotency (an already-enriched model never re-calls Claude) and a per-UTC-day cap (`AI_ENRICH_DAILY_LIMIT`, default 25 → HTTP 429). The cap is a durable `enrich_usage` ledger keyed by UTC day, reserved by an atomic single-statement upsert (`INSERT … ON CONFLICT DO UPDATE SET count = count + 1 WHERE count < :limit RETURNING count`) BEFORE `enrich_and_store`. It counts ATTEMPTS, not successes: the slot is consumed before the Claude call, so failed/erroring calls still spend quota (a failing model can't be hammered) and the atomic upsert closes the check-then-act race — making it a hard daily ceiling, not a soft guard. A rejected request (cap reached, or 503/401/404/already-enriched checks that precede the reservation) costs nothing. The cost-bearing power operations — single force-regenerate and bulk `/api/enrich/all` — require the `X-Admin-Token` via the non-raising `verify_admin_token` helper (force) / `require_admin` dependency (bulk); admins bypass the cap and never touch the ledger.
- Daily discovery is staged, not auto-published: `discover_latest` only writes `pending_models` (with a summary snapshot for the dashboard) + a `discovery_runs` audit row; nothing reaches the live `models` table until an admin approves. Approval RE-EXTRACTS fresh metadata at approval time (the staged snapshot can be stale) and builds the `Model` then. No AI enrichment on approval — kept on-demand to control cost (same as bulk ingest).
- Discovery scheduling is in-process APScheduler (`AsyncIOScheduler`, daily 06:00 UTC, `max_instances=1`+`coalesce`), started in a `main.py` startup hook guarded so it inits once. Fine for a single reserved-VM worker; for Autoscale/multi-instance use a Replit Scheduled Deployment instead (otherwise every instance runs the job). Scheduler startup is wrapped in try/except so a scheduler failure never blocks app boot.
- Dedupe + idempotency for discovery: a unique constraint on `models.hf_model_id` is the source of truth. Discovery skips ids already in `models`/`pending_models` and also catches `IntegrityError` on insert (races). Approve row-locks the pending row (`with_for_update`) so concurrent approvals serialize, and catches `IntegrityError` on the `Model` insert to adopt the winner. Approve/reject enforce state transitions: only `pending` rows transition; repeating the same action is idempotent; conflicting transitions (approve a rejected row, reject an approved one) return 409.

## Product

- **Home**: Hero "WILL IT FIT?" + hardware calculator + ingest new model + live stats + "From the major labs" (flagship per lab, newest-first) + edge picks + trending. "See all" links: major labs → `/models?major_labs=true&sort=downloads&sort_dir=desc` (only major-lab models); edge picks → `/models?edge=true` (only edge-deployable); trending → `/models?sort=created_at&sort_dir=desc` (everything, newest first).
- **Browse** (`/models`): Filter by arch (dense/MoE), param buckets, memory target, "Major labs only" toggle (`major_labs=true` → `Model.author in MAJOR_LAB_AUTHORS`), and "Edge devices only" toggle (`edge=true` → params ≤8B AND `memory_int4_gb` ≤ `EDGE_FIT_GB`, mirroring `/edge-picks`); model cards with params, min memory, context, downloads. URL query params (`major_labs`, `edge`, `fits_gb`, `sort`, `sort_dir`, `architecture_type`, `q`) hydrate the filters so home "See all" links land pre-filtered. Memory slider defaults to "Any" (64) so no `fits_gb` is sent unless set — keeps "See all" unbounded.
- **Model Profile** (`/models/:id`): Full spec sheet, MoE active vs total params, verified/self-reported provenance, inline fit calculator, AI Insights (Claude summary/highlights/use-cases/benchmarks/edge-notes with clickable citations + on-demand generate/regenerate)
- **Compare** (`/compare`): Side-by-side spec table for up to 4 models
- **Feedback** (`/feedback`): Public form for visitors to suggest features/models/bugs (category + message + optional email) → POST `/api/feedback` persists to the `feedback` table. Unauthenticated by design. Anti-abuse: per-IP sliding-window rate limit (default 5 submissions / 300s, configurable via `FEEDBACK_RATE_LIMIT` + `FEEDBACK_RATE_WINDOW`) → HTTP 429 + `Retry-After` when exceeded. Limiter is in-memory (`python/rate_limit.py`), client IP resolved from `X-Forwarded-For` (behind the Replit proxy); per-instance only — move to a shared store if scaling to Autoscale/multi-instance.
- **Admin inbox** (`/admin/feedback`): Hidden (not in nav) page to review all feedback, newest first. Password gate: enter `FEEDBACK_ADMIN_TOKEN`, stored in `sessionStorage`, sent as `X-Admin-Token` header on GET `/api/feedback`. Backend compares with `secrets.compare_digest` (503 if token unconfigured, 401 if missing/wrong). "Lock" button + auth failure purge the React Query cache so private data can't flash for a later wrong password.
- **Admin discoveries** (`/admin/discoveries`): Hidden (not in nav) review queue for the daily discovery job. Same token gate as the admin inbox (shares the `feedback_admin_token` sessionStorage key + `X-Admin-Token`). Shows a last-run banner (status/timestamp/staged-vs-scanned), a "Run discovery now" button (POST `/api/discoveries/run`, 202 + BackgroundTasks), and pending/approved/rejected tabs with status counts. Each pending card shows the model's params/memory/downloads/likes/arch/formats with HF link and Approve/Reject buttons; approve adds it to the live catalog (with a "View in catalog" link), reject hides it. Mutations carry the token via `request:{headers}` and invalidate the list on success.

## Seed models

Phi-3-mini, Phi-3.5-mini, Qwen2.5-1.5B, Qwen2.5-7B, Gemma-3-1b (gated), Llama-3.2-3B (gated), Mistral-7B, TinyLlama, SmolLM2-1.7B, Qwen3-0.6B/1.7B/4B/8B, Qwen3-30B-A3B (MoE), Gemma-4-E2B-it, Gemma-4-E4B-it, Gemma-4-26B-A4B-it (MoE)

Beyond the seed set, the catalog is grown to 100+ models via `bulk_ingest.py`, which pulls the current trending + most-downloaded + most-liked text-generation models from HuggingFace (re-run any time to refresh).

## Gotchas

- JSON column LIKE filtering: always cast to `String` in SQLAlchemy (`cast(Model.modalities, String).like(...)`)
- Google Fonts `@import url(...)` must come BEFORE `@plugin` in index.css (PostCSS ordering rule)
- Uvicorn workflow must use absolute `--app-dir` path, not relative `cd`
- Orval request bodies: name the OpenAPI requestBody component `*Input` (e.g. `EnrichInput`), NOT `<OperationId>Body`. The zod plugin auto-names body schemas `<OperationId>Body`; if your component shares that name, the api-zod barrel re-exports it as both a zod const and a TS type → TS2308 duplicate export at `typecheck:libs`.
- Orval react-query hooks: when passing a `query` options object you must also pass `queryKey: getXQueryKey(...)` explicitly, or TS errors with TS2741 ("Property 'queryKey' is missing"). The generated `getXQueryKey` helper is exported alongside the hook.
- To send auth/custom headers from a generated hook, use the second `request` option (`request: { headers: {...} }`) — it maps to the customFetch mutator's `CustomFetchOptions`. Don't model per-request secrets as OpenAPI params.
- `HfApi.list_models()` in this `huggingface_hub` version does NOT accept a `direction` kwarg (TypeError if passed). Sort with `sort="downloads"` (popular), `sort="trending_score"` (trending; the `trending_score` field is only populated on this sort), or `sort="likes"` — descending is implied. Bulk ingest blends all three round-robin.
- Bulk ingest filters for SLM/edge fit: skips derivative repos (GGUF/AWQ/GPTQ/MLX/ONNX/bnb/quantized by name), giant models (name regex `_HUGE_RE` ≥80B as a cheap pre-filter + a `total_params_b` ≤72B precise ceiling via `max_params_b` + on-disk size guard `size_gb ≤ max_params_b*2.3`), adapters, and non-text models. The ceiling is 72B (not strictly "small") so the catalog can include 70B-class base models (e.g. Llama-3.1-Nemotron-70B, Qwen2.5-72B, Yi-34B); `discovery.py` shares the same 72B default. Gated repos ARE included (params/memory derived from public API metadata; only fully-locked repos that yield no params are dropped via `gated_partial`/missing-params checks). It does NOT run AI enrichment (too costly at scale — enrichment stays on-demand per model).

## User preferences

_Populate as the user provides explicit preferences._

## Pointers

- See the `pnpm-workspace` skill for workspace structure, TypeScript setup, and package details
