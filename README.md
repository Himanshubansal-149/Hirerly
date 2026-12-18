# Hirerly

A hiring marketplace for India that connects college students with companies hiring for tech and AI roles. Students apply for free. Companies pay for job postings and AI screening interviews.

The full spec is in [ARCHITECTURE.md](ARCHITECTURE.md). Approved changes to it are listed in its Section 15.

**Status:** Phase 3 (AI screening) is complete. AI runs on free services (Groq free tier + a local embeddings model).

## What works so far

- **Sign up and sign in** with email and password (Supabase Auth). Email confirmation links land on `/auth/callback`.
- **Onboarding:** choose "student" or "hiring", accept the Terms and Privacy Policy (versioned and stored with time and IP).
- **Students:** create and edit a profile (education, skills, projects, links, preferences), see a completeness score, upload a PDF resume (max 5 MB) to a private bucket and view it via a 5-minute link. Signing up with an academic email (.ac.in, .edu.in, .edu) gives a "Verified student" badge.
- **Companies:** register a company. It stays **pending** and cannot use company features until an admin approves it. A rejected company sees the reason and can edit and resubmit.
- **Admin:** the account whose confirmed email equals `ADMIN_EMAIL` becomes admin and can approve or reject companies at `/admin`. Every admin action is written to `audit_log`.
- **Jobs (approved companies):** create a job as a draft, publish it (free while `BILLING_ENABLED=false`), pause/resume, close, edit. Jobs close automatically 30 days after publishing unless a date is set. Admins can take a job down with a reason (`POST /api/v1/admin/jobs/{id}/remove`).
- **Public job board:** `/jobs` with search and filters (role/skill/company text, city, type, work mode, experience, skills) and pagination; `/jobs/{id}` detail pages are server-rendered with page titles and Google JobPosting structured data.
- **Applying:** students with a profile and resume apply in one click (once per job) and track status at `/student/applications`; they can withdraw.
- **Applicants (companies):** `/company/jobs/{id}/applicants` lists applicants (best match first once Phase 3 adds scores), with skills, projects, links and a 5-minute resume link. Shortlist, reject, mark contacted. **Email and phone appear only after shortlisting.**

## AI screening (Phase 3)

- **Resume reading:** on upload, the API extracts the PDF text and computes an embedding locally; a background job asks the LLM for structured data (skills, education, projects). Found skills are offered to the student as suggestions.
- **Matching (no LLM):** score 0-100 = 40% skills (with synonyms) + 30% resume/job similarity (embeddings) + 15% experience/graduation fit + 15% location fit. The breakdown is stored with the application.
- **Interview:** applicants at or above the job's threshold get an invitation (valid 7 days). One attempt, 30 minutes, 3-10 text questions (one intro, technical ones of increasing difficulty, one scenario), max 1,500 characters per answer, at most one follow-up per question and 3 in total. Progress survives refreshes.
- **Scoring:** after the interview, a background job scores the anonymised transcript (name, college and contacts removed) on 4 dimensions with quoted evidence. Invalid output is retried once, then marked for manual review. Companies see the scorecard with a clear "AI recommends, you decide" notice.
- **Integrity signals:** paste events, tab switches, implausibly fast long answers and near-duplicate answers across candidates are shown as signals, never used to reject.
- **Cost and limits:** every LLM call is logged in `ai_usage` with tokens and estimated cost. New interviews pause for the day after `MAX_INTERVIEWS_PER_DAY` (default 50) or `DAILY_AI_SPEND_CAP_INR`; the admin sees today's usage on `/admin`.

Try it from the terminal (no database or website needed):

```bash
cd apps/api
uv run python -m app.cli.mock_interview --auto          # real LLM from .env, canned answers
uv run python -m app.cli.mock_interview                 # you type the answers
uv run python -m app.cli.mock_interview --fake --auto   # fully offline
```

Free-tier limits (Groq, observed Dec 2026): about 100 requests per day per model and 8,000 tokens per minute. Each interview uses about 2 calls; each resume 1. Background jobs retry automatically when rate-limited.

## Project layout

```
apps/web/            Next.js frontend (TypeScript, Tailwind, shadcn/ui)
apps/api/            FastAPI backend (Python 3.12, SQLAlchemy, Alembic)
packages/            Shared code (empty for now)
docker-compose.yml   Local Postgres with pgvector
.env.example         Every environment variable, with notes
```

## How auth and data access work

- The browser signs in directly with Supabase Auth and gets a session (a signed token).
- Every API call sends that token. The API verifies it with the Supabase project's **public** signing keys (no shared secret), then checks the user's role and ownership itself.
- The browser never reads database tables directly. Supabase tables have Row Level Security on with no policies, and the browser roles have no table privileges.
- Resumes live in the private `resumes` bucket. Only the API (with the secret key) can read or write them, and users get short-lived signed links.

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
#    Fill in the Supabase values (see comments in the file), then copy the "Web app" block at
#    the bottom of .env into apps/web/.env.local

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

In local development the API uses the local Docker database, while sign-in and resume storage use your real Supabase project.

## Tests and checks

```bash
pnpm test                                  # API tests (pytest)
pnpm lint                                  # ESLint + ruff
pnpm format                                # Prettier + ruff format
pnpm --filter @hirerly/web typecheck       # TypeScript
pnpm build:web                             # Production build of the website
```

- AI tests use a scripted fake LLM and hashed fake embeddings (no network): `tests/test_ai_units.py` (matching, turn rules, validation, redaction, integrity), `tests/test_interviews.py` (invites, limits, the whole interview, scoring, access), `tests/test_resume_ai.py`.
- `tests/test_jobs.py` and `tests/test_applications.py` cover job ownership (other companies get 404), visibility rules, search filters, the application state machine and contact-detail hiding.
- API tests use a separate `hirerly_test` database that they create and migrate themselves. For safety they only run against a Postgres on `localhost`, never Supabase. Database tests are skipped if Docker isn't running.
- Supabase Auth and Storage are replaced by fakes in tests, and tokens are signed with a throwaway key.
- CI (GitHub Actions, `.github/workflows/ci.yml`) runs all of these on every push to `main` and on pull requests.

## Database

- Local Postgres runs in Docker on port **5433**, so it won't clash with any other Postgres on 5432.
- `pnpm db:down` stops it and keeps the data. `docker compose down -v` deletes the data.
- Add a migration: `cd apps/api && uv run alembic revision --autogenerate -m "describe change"`, review it, then `pnpm db:migrate`. Every new table must enable Row Level Security (a test enforces this).
- Apply migrations to Supabase (production): `pnpm db:migrate:supabase`. It reads `SUPABASE_DATABASE_URL` from `.env`.

## Deployment

Not set up yet. Deployment guides arrive in Phase 6.

## Manual steps for the owner

Done:
- [x] GitHub repo created and connected
- [x] Node.js, pnpm, uv and Docker installed
- [x] Supabase project created: vector extension, private `resumes` bucket, keys in `.env`
- [x] Database schema applied to Supabase

To do now (Supabase dashboard):
- [ ] **Authentication → URL Configuration:** set **Site URL** to `http://localhost:3000` and add `http://localhost:3000/auth/callback` under **Redirect URLs**. Add your real domain here in Phase 6.
- [ ] **Sign up on the website with your `ADMIN_EMAIL` first**, so nobody else can claim it.
- [ ] Supabase's built-in email sender is for testing only: it delivers only to members of your Supabase team and only a few emails per hour. To test signups with other email addresses before Phase 4, temporarily switch off **Authentication → Sign In / Providers → Email → Confirm email**, and switch it back on before launch. Phase 4 connects a real email sender.

AI (free tier):
- [x] Groq API key in `.env` (`LLM_PROVIDER=groq`, `LLM_API_KEY`)
- [ ] Before launch with real students: confirm Groq's data-retention settings (console > Data Controls) or move to a paid provider with a no-training agreement.
- [ ] The first API start downloads the embeddings model (~130 MB) to the local cache; the host needs outbound internet once.

Later:
- [ ] Decide the platform name (currently "Hirerly"), logo and colours, support email, company legal name and pricing (before Phase 6)
- [ ] Have a lawyer review and replace the Terms, Privacy Policy and AI Interview Notice (placeholder text, marked as drafts)
