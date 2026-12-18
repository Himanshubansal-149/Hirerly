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
| Migrate Supabase (prod) | `pnpm db:migrate:supabase` |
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
- Windows: the system Python defaults to cp1252. Run ad-hoc Python edit scripts with `PYTHONUTF8=1` (or use `uv run python`) so non-ASCII text such as ₹ or … is not corrupted.
- Git: this repo commits as the owner's personal identity and pushes as `Himanshubansal-149` (both set in the repo's local git config). Do not change them.

## Auth and authorization (Phase 1)

- The API verifies Supabase JWTs with the project's JWKS (ES256); there is no JWT secret. See `app/core/security.py`.
- Protect routes with the dependencies in `app/core/deps.py`: `CurrentUser`, `require_student`, `require_admin`, `require_company_member`, `require_approved_company` (use this on every company feature).
- Raise `AppError(status, code, message)` for errors; responses are `{"error": {"code", "message", "details"}}`.
- Supabase tables: RLS on, no policies, no browser-role privileges. All data access goes through the API. Every new table must `ENABLE ROW LEVEL SECURITY` and get a `set_updated_at` trigger (tests enforce both).
- External services live behind interfaces in `app/providers/` (auth, storage); tests replace them with fakes in `tests/conftest.py`.
- Consent document versions: `CURRENT_CONSENT_VERSIONS` in `app/services/users.py`, mirrored on the legal pages in `apps/web/app/(public)/`.
- Web: pages under `/onboarding`, `/student`, `/company`, `/admin` are protected by `apps/web/proxy.ts`; data is fetched client-side with `api()` from `lib/api.ts`.

## Jobs and applications (Phase 2)

- Job lifecycle and public visibility rules: `app/services/jobs.py` (`public_filters`). Application state machine: `COMPANY_TRANSITIONS` in `app/services/applications.py` (mirrored for buttons in the applicants page).
- Company-owned lookups return 404 for other companies' ids. Use `get_owned_job` / `get_company_application`.
- Phase 3 hooks are marked with `# Phase 3:` comments (match score + interview invite in `apply_to_job`). Phase 5 hook: `# Phase 5:` in `publish_job` (credit deduction behind `BILLING_ENABLED`).
- Public pages `/jobs` and `/jobs/[id]` are server components; uncached data sits inside `<Suspense>` (Cache Components). Dashboard pages are client components; dynamic dashboard routes read params with `useParams()` inside a Suspense boundary.
- The uvicorn auto-reload can miss new files on OneDrive: restart `pnpm dev:api` after adding modules.

## AI (Phase 3)

- Providers: `app/providers/llm.py` (OpenAI-compatible + FakeLLM) and `app/providers/embeddings.py` (local fastembed + fake). Every LLM call goes through `ai_budget.call_llm` (usage + cost logging).
- Pure logic lives in `app/services/interview_engine.py` and `app/services/matching.py`; DB orchestration in `app/services/interviews.py`. Prompts treat resumes/answers as untrusted and never include name, college or contact details.
- Background jobs: `app/services/queue.py` (enqueue) and `app/workers/runner.py` (worker, sweep). Tests drive it with `run_jobs()` from `tests/conftest.py`.
- Tests use `LLM_PROVIDER=fake` and `EMBEDDINGS_PROVIDER=fake`; script responses via the `fake_llm` fixture (`fake_llm.script[purpose] = [...]`).
- Embedding size is fixed at 384 (`EMBEDDING_DIM`); changing the model needs a migration.
- Phase 5 hook: `# Phase 5:` in `interviews._finish` (deduct a screening credit on completion only).

## Status

- Phase 0 (setup): done.
- Phase 1 (auth and profiles): done.
- Phase 2 (jobs and applications): done.
- Phase 3 (AI): done, on Groq free tier + local embeddings.
- Next: Phase 4 (notifications/email). Needs RESEND_API_KEY and a verified domain.
