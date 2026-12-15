# Hirerly

A hiring marketplace for India that connects college students with companies hiring for tech and AI roles. Students apply for free. Companies pay for job postings and AI screening interviews.

The full spec is in [ARCHITECTURE.md](ARCHITECTURE.md).

**Status:** Phase 0 (project setup) is complete. No features yet.

## Project layout

```
apps/web/            Next.js frontend (TypeScript, Tailwind, shadcn/ui)
apps/api/            FastAPI backend (Python 3.12, SQLAlchemy, Alembic)
packages/            Shared code (empty for now)
docker-compose.yml   Local Postgres with pgvector
.env.example         Every environment variable, with notes
```

## Prerequisites

Install these once:

| Tool | Version | Install (Windows) |
|---|---|---|
| Node.js | 20 or newer | `winget install OpenJS.NodeJS.LTS` |
| pnpm | 12 | `npm install -g pnpm` |
| uv (Python manager) | latest | `winget install astral-sh.uv` |
| Docker Desktop | latest | docker.com |

You do not need to install Python yourself: uv downloads Python 3.12 for the project.

## First-time setup

From the repo root:

```bash
# 1. Environment variables
cp .env.example .env
#    Then copy the "Web app" block at the bottom of .env into apps/web/.env.local

# 2. Install dependencies
pnpm install
cd apps/api && uv sync && cd ../..

# 3. Start the local database (Docker Desktop must be running) and create the schema
pnpm db:up
pnpm db:migrate
```

## Running locally

Open two terminals in the repo root:

```bash
pnpm dev:api    # API on http://localhost:8000   (interactive docs: /docs, health: /health)
pnpm dev:web    # Website on http://localhost:3000
```

`GET /health` returns `{"status": "ok", "database": "ok"}` when the API can reach the database. It returns HTTP 503 if the database is down.

## Tests and checks

```bash
pnpm test                                  # API tests (pytest)
pnpm lint                                  # ESLint + ruff
pnpm format                                # Prettier + ruff format
pnpm --filter @hirerly/web typecheck       # TypeScript
pnpm build:web                             # Production build of the website
```

Tests marked `db` need the local database running. They are skipped automatically if it isn't.

CI (GitHub Actions, `.github/workflows/ci.yml`) runs all of these on every push to `main` and on pull requests. The API job uses its own throwaway Postgres.

## Database

- Local Postgres runs in Docker on port **5433**, so it won't clash with any other Postgres on 5432.
- `pnpm db:down` stops it and keeps the data. `docker compose down -v` deletes the data.
- Add a migration: `cd apps/api && uv run alembic revision -m "describe change"`, then `pnpm db:migrate`.
- Production will use Supabase Postgres (from Phase 1).

## Deployment

Not set up yet. Deployment guides arrive in Phase 6.

## Manual steps for the owner

Done:
- [x] GitHub repo created and connected
- [x] Node.js, pnpm, uv and Docker installed

Still to do:
- [ ] **Phase 1:** create a Supabase project and provide the keys (the list is in `.env.example`)
- [ ] Decide the platform name (currently "Hirerly"), logo and colours, support email, company legal name and pricing (before Phase 6)
