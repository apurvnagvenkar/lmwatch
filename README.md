# LM Watch: LMs To look out for

A model discovery and edge-deployment comparison site for Small Language Models (SLMs). The flagship feature — **"Will it fit?"** — is a hardware calculator that tells you whether a given model fits on your Jetson, Raspberry Pi, phone, or laptop in any quantization.

This is a pnpm monorepo with a React + Vite frontend and a Python FastAPI backend backed by PostgreSQL. For the full architecture, design decisions, and operational details, see [`replit.md`](./replit.md).

> **Note:** This project was vibe-coded — built iteratively with AI assistance rather than hand-written from a fixed spec.

This README focuses on getting the project running **locally**.

## Prerequisites

Install these before you start:

| Tool | Version | Notes |
| --- | --- | --- |
| Node.js | 24.x | Required for the frontend and codegen tooling |
| pnpm | 10+ | The repo is pnpm-only (npm/yarn are blocked by a `preinstall` guard) |
| Python | 3.11 | Required for the FastAPI backend |
| PostgreSQL | 16 | The backend creates its tables automatically on first run |

## Install

```bash
# 1. Install JavaScript/TypeScript workspace dependencies
pnpm install

# 2. Install Python backend dependencies
pip install -r artifacts/api-server/requirements.txt

# 3. Create a local PostgreSQL database (one-time)
createdb lmwatch
```

## Configure

The app is configured entirely through environment variables — there are no secrets committed to the repo. Set at least `DATABASE_URL` before running. See the [Environment variables](#environment-variables) table below for the full list.

```bash
export DATABASE_URL="postgresql://localhost:5432/lmwatch"
```

> On Replit, `DATABASE_URL` is provisioned automatically. For a local run you must set it yourself to point at your local PostgreSQL.

## Run locally

The project has two long-running services. Start each in its own terminal.

### Backend (FastAPI / uvicorn) — port 8080

```bash
python -m uvicorn python.main:app --reload --host 0.0.0.0 --port 8080 \
  --app-dir artifacts/api-server
```

The API is served under the `/api` path prefix (e.g. `http://localhost:8080/api/healthz`). On first start it creates its tables and seeds an initial set of models.

### Frontend (React / Vite) — port 22333

The Vite dev server **requires** the `PORT` and `BASE_PATH` environment variables (it throws on startup if either is missing):

```bash
PORT=22333 BASE_PATH=/ pnpm --filter @workspace/web run dev
```

Then open `http://localhost:22333`.

### Replit vs. local routing

On Replit these two services run as **workflows** behind a shared reverse proxy that routes the `/api` path to the backend and everything else to the frontend (and sets `PORT`/`BASE_PATH` for you). In a plain local run there is no proxy: you start the two servers directly and they listen on their own ports (8080 and 22333). To let the frontend reach the backend locally, run both behind a reverse proxy that forwards `/api` to port 8080 (mirroring how Replit's proxy routes requests).

## Feedback and discoveries

The app has a public feedback form and two **hidden admin pages**. They aren't linked anywhere in the navigation — you reach them by typing the URL directly.

| Page | URL | Access |
| --- | --- | --- |
| Feedback form | `/feedback` | Public — anyone can submit a feature request, model request, bug report, or general note (optional email). Rate-limited to 5 submissions per 5 minutes per IP. |
| Feedback inbox | `/admin/feedback` | Admin only — lists every submission, newest first. |
| Discovery review queue | `/admin/discoveries` | Admin only — review models auto-discovered from HuggingFace and **approve** (add to the catalog) or **reject** them. You can also trigger a discovery run on demand. |

### Enabling and viewing the admin pages

The admin pages are gated by the `FEEDBACK_ADMIN_TOKEN` secret (safe-by-default — if it isn't set, the pages return **503** and no data is exposed):

1. Set the token before starting the backend:
   ```bash
   export FEEDBACK_ADMIN_TOKEN="choose-a-strong-password"
   ```
2. Open `/admin/feedback` or `/admin/discoveries` in the browser.
3. Enter the token in the "Admin access" prompt. It's kept in the browser's `sessionStorage` and sent as the `X-Admin-Token` header on each request (never in the URL or server logs), so it clears when you close the tab or click **Lock**.

## Regenerate the API client

The API contract lives in `lib/api-spec/openapi.yaml` and is the source of truth for all endpoints. After editing the spec, regenerate the typed React Query hooks and Zod schemas:

```bash
pnpm --filter @workspace/api-spec run codegen
```

## Useful commands

```bash
# Type-check the whole workspace
pnpm run typecheck

# Bulk-fetch trending/popular HuggingFace models into the catalog (re-runnable)
cd artifacts/api-server && python -m python.bulk_ingest --target 110
```

## Environment variables

The table lists variable **names** and their purpose only — never put real values in this file or commit them. Provide them through your shell environment (e.g. `export VAR=...`) or Replit Secrets. If you keep them in a local `.env` file, load it into your shell first — the backend does not auto-load `.env`:

```bash
set -a; source .env; set +a
```

| Variable | Required | Purpose |
| --- | --- | --- |
| `DATABASE_URL` | **Yes** | PostgreSQL connection string. Auto-provisioned on Replit; set manually for local runs. |
| `PORT` | Yes (web, local) | Port the Vite dev server binds to. Set automatically by the Replit workflow. |
| `BASE_PATH` | Yes (web, local) | Base path the frontend is served under (use `/` locally). Set automatically by the Replit workflow. |
| `HF_TOKEN` | No | HuggingFace token. Not needed for the catalog or weight-memory fit estimate (public metadata works tokenless); only unlocks gated `config.json`/`tokenizer_config.json` for fine-grained fields (layer counts, native context, KV-cache). |
| `FEEDBACK_ADMIN_TOKEN` | No | Password gating the hidden admin pages (feedback inbox + discovery review queue). If unset, those admin endpoints return 503 (safe-by-default). |
| `AI_INTEGRATIONS_ANTHROPIC_BASE_URL` | No | Base URL for Claude-backed AI enrichment via the Replit Anthropic AI Integration. Without it, AI insights are disabled (503). |
| `AI_INTEGRATIONS_ANTHROPIC_API_KEY` | No | API key counterpart for the Anthropic AI Integration above. |
| `AI_ENRICH_DAILY_LIMIT` | No | Caps public AI-insight generations per UTC day (default 25) to bound credit spend. |

## License

MIT — see [`package.json`](./package.json).
