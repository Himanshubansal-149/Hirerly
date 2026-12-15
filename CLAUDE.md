# CLAUDE.md

**[ARCHITECTURE.md](ARCHITECTURE.md) is the single source of truth.** Read it before changing anything.

## Working rules

- Build phase by phase (ARCHITECTURE.md Section 12). Finish and test one phase before starting the next. Do not start a new phase until the owner confirms.
- Never hardcode secrets. Every secret comes from an env var and is listed in `.env.example` with a comment. Never commit `.env` or `apps/web/.env.local`.
- When a phase needs an API key or account (Section 9), stop and ask for it by exact variable name and say where to get it. Never invent realistic-looking placeholder keys.
- Prefer simple, boring, well-documented tools. Ask before adding anything that costs money.
- Write tests for all business logic (auth rules, matching, interview state machine, payments, webhooks).
- After each phase, update README.md (run, test, deploy, manual steps).
- If something is ambiguous or a better option exists, ask before deviating.
- Keep external services behind interfaces in `apps/api/app/providers/`.
- Never log secrets, resume contents or interview transcripts.

## Layout

- `apps/web`: Next.js 16 (App Router), TypeScript, Tailwind v4, shadcn/ui. Package `@hirerly/web`. This Next.js version differs from older ones: check `node_modules/next/dist/docs/` (see `apps/web/AGENTS.md`).
- `apps/api`: FastAPI, Python 3.12, SQLAlchemy 2 (async, psycopg 3), Alembic migrations in `app/db/migrations`.
- `docker-compose.yml`: local Postgres 17 + pgvector on port 5433.

## Commands (repo root)

| Task | Command |
|---|---|
| Start local DB | `pnpm db:up` |
| Run migrations | `pnpm db:migrate` |
| API dev server | `pnpm dev:api` (http://localhost:8000, docs at /docs) |
| Web dev server | `pnpm dev:web` (http://localhost:3000) |
| Lint everything | `pnpm lint` |
| Format everything | `pnpm format` |
| API tests | `pnpm test` |
| Web build | `pnpm build:web` |

Web-only checks: `pnpm --filter @hirerly/web typecheck`.

## Conventions

- API routes live under `/api/v1`; `/health` is unversioned.
- Every table: UUID primary key, `created_at`, `updated_at` (use `TimestampedUUIDMixin` in `app/db/base.py`).
- New migration: `cd apps/api && uv run alembic revision -m "..."`. Migrations must be reversible.
- Python: ruff for lint and format (line length 100). Web: ESLint + Prettier.
- Git: this repo commits as the owner's personal identity and pushes as `Himanshubansal-149` (both set in the repo's local git config). Do not change them.

## Status

- Phase 0 (setup): done.
- Next: Phase 1 (auth and profiles). Needs Supabase keys first.
