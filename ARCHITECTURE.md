# Hiring Platform: Architecture and Build Spec

Hand this file to Claude Code as the single source of truth. Save it in the repo root as ARCHITECTURE.md and reference it from CLAUDE.md.

## 0. Instructions to Claude Code (read first)

1. Build this project phase by phase (Section 12). Finish and test one phase before starting the next. Do not build everything at once.
2. Never hardcode secrets. Read all secrets from environment variables. Maintain a .env.example listing every variable with a comment. Never commit .env.
3. When a phase needs an API key or external account (Section 9), stop and ask me for it with the exact variable name and where to get it. Do not invent placeholder keys that look real.
4. Prefer simple, boring, well-documented tools. Avoid adding services that cost money unless this spec says so.
5. Write tests for all business logic (auth rules, matching, interview state machine, payments, webhooks).
6. After each phase, update README.md with how to run, test and deploy it, and list anything I need to do manually.
7. If a requirement here is ambiguous or you see a better option, ask me before deviating.

## 1. Product Summary

A hiring marketplace for India connecting college students with companies.

- **Students (free):** sign up with a college email, build a profile, upload a resume, browse jobs, apply.
- **Companies (paid):** sign up, get verified, post jobs, receive applicants who have completed an AI screening interview, and see structured scorecards. Companies contact students for further rounds.
- **Admin (me):** approve companies, moderate jobs, view revenue, handle disputes.

Revenue: companies pay per job posting and/or per AI screening (credits). Students are never charged. Details in Section 8.

Target market: India, tech and AI roles and internships first. Currency INR.

## 2. Core User Flows

### 2.1 Student

1. Sign up with email and password or Google login. Verify email. College email gets a "verified student" badge.
2. Accept consent screen (data use, AI interview notice).
3. Complete profile: name, college, degree, branch, graduation year, skills, projects, links (GitHub, LinkedIn), resume PDF, preferred roles and locations.
4. Browse and filter jobs (role, location, remote, type, skills).
5. Apply to a job. The system computes a match score.
6. If match score is above the company's threshold (default 60/100), the student is invited to the AI screening interview. Otherwise the application is saved as a normal application with no interview.
7. Student takes the text-based AI interview (once per job application, with a time limit).
8. Student sees application status: Applied, Interview pending, Interview completed, Shortlisted, Rejected, Contacted.

### 2.2 Company

1. Sign up and create a company profile (name, website, size, industry, work email, GST optional).
2. Account is pending until admin approves (blocks fake companies).
3. Buy credits or a plan via Razorpay.
4. Create a job: title, description, required skills, experience level, location, job type, stipend/salary range, screening settings (enable AI screening, match threshold, number of questions, custom focus areas).
5. Publish the job (consumes a posting credit).
6. View applicants ranked by match score and interview score. Open a scorecard, resume, and transcript summary.
7. Change applicant status (shortlist, reject, contacted). Reveal student contact details only for shortlisted applicants.

### 2.3 Admin

- Approve or reject companies. Take down jobs or users. View payments and credit ledger. View flagged interviews. Adjust credits manually.

## 3. Tech Stack

| Layer | Choice | Reason |
|---|---|---|
| Frontend | Next.js (App Router), TypeScript, Tailwind CSS, shadcn/ui | SEO for job pages, fast UI building |
| Backend API | FastAPI (Python 3.11+), Pydantic v2, SQLAlchemy 2 + Alembic | Owner is an AI engineer, so Python fits the AI parts |
| Database | Supabase Postgres (with pgvector extension) | Free tier, SQL, vectors for matching |
| Auth | Supabase Auth (email/password + Google) | No custom auth to maintain; JWTs verified in FastAPI using the project's public signing keys (JWKS), no shared secret |
| File storage | Supabase Storage (private bucket for resumes) | Free tier; signed URLs |
| LLM | Anthropic API via a provider-agnostic wrapper (small model for interviews, stronger model for final scoring) | Cost control; swappable |
| Embeddings | One embeddings provider behind an interface (see Section 9) | Resume/job matching |
| Payments | Razorpay (Orders + webhooks) | India-friendly |
| Email | Resend (or Brevo) | Free tier, transactional email |
| Background jobs | Postgres-backed job table + a worker loop (no Redis at first) | Avoids extra cost |
| Monitoring | Sentry (frontend and backend) | Free tier |
| Hosting | Frontend: Cloudflare Pages (or Vercel during pre-revenue testing); Backend: Render or Railway | Free/cheap start |
| CI | GitHub Actions: lint, test, build | Free |

Keep every external service behind an interface (LLMClient, EmbeddingClient, EmailClient, PaymentClient, StorageClient) so providers can be swapped.

## 4. Repository Structure

```
hiring-platform/
  ARCHITECTURE.md
  CLAUDE.md
  README.md
  .env.example
  docker-compose.yml          # local Postgres (with pgvector) for dev
  apps/
    web/                      # Next.js frontend
      app/
        (public)/             # landing, job list, job detail, login, signup
        student/              # dashboard, profile, applications, interview/[id]
        company/              # dashboard, jobs, job/[id]/applicants, billing
        admin/                # companies, jobs, payments, flags
      components/
      lib/                    # api client, supabase client, utils
    api/                      # FastAPI backend
      app/
        main.py
        core/                 # config, security, logging, rate limiting
        db/                   # models, session, migrations (alembic)
        routers/              # auth, students, companies, jobs, applications,
                              # interviews, billing, admin, webhooks
        services/             # matching, interview_engine, scoring, billing,
                              # notifications, resume_parser
        providers/            # llm, embeddings, email, payments, storage
        workers/              # background job runner
        schemas/              # Pydantic request/response models
      tests/
  packages/
    shared-types/             # optional: generated TS types from OpenAPI
  .github/workflows/ci.yml
```

## 5. Database Schema (Postgres)

Use UUID primary keys, created_at and updated_at timestamps on every table, and soft deletion where noted. Enable Row Level Security on all tables exposed to Supabase, and enforce authorization again in FastAPI.

### Users and profiles

- **users** (mirrors Supabase auth): id, email, role (student | company | admin), status (active | suspended), email_verified.
- **student_profiles:** user_id (FK), full_name, phone, college_name, college_email, college_verified, degree, branch, graduation_year, cgpa (nullable), skills (text[]), projects (jsonb), links (jsonb), resume_path, resume_text, resume_embedding (vector), preferred_roles (text[]), preferred_locations (text[]), profile_completeness (int).
- **companies:** id, name, website, industry, size, description, gst_number (nullable), status (pending | approved | rejected | suspended), approved_by, approved_at.
- **company_members:** company_id, user_id, member_role (owner | recruiter).

### Jobs and applications

- **jobs:** id, company_id, title, description, required_skills (text[]), experience_level, job_type (internship | full_time | part_time), work_mode (onsite | remote | hybrid), location, stipend_min, stipend_max, status (draft | active | paused | closed | removed), screening_enabled, match_threshold (int, default 60), interview_question_count (default 6), interview_focus (text), job_embedding (vector), expires_at, published_at.
- **applications:** id, job_id, student_id, match_score, match_breakdown (jsonb), status (applied | interview_pending | interview_completed | shortlisted | rejected | contacted | withdrawn), unique on (job_id, student_id).

### AI interview

- **interviews:** id, application_id, status (invited | in_progress | completed | expired | flagged), started_at, completed_at, expires_at, question_plan (jsonb), current_index, model_used, total_input_tokens, total_output_tokens, cost_estimate_inr.
- **interview_messages:** id, interview_id, sequence, role (interviewer | candidate), content, meta (jsonb: time taken, paste events, tab-switch count).
- **scorecards:** id, interview_id, overall_score (0-100), dimension_scores (jsonb), strengths (text[]), concerns (text[]), summary, recommendation (strong_yes | yes | maybe | no), integrity_flags (jsonb), rubric_version, reviewed_by_human (bool).

### Money

- **credit_ledger:** id, company_id, type (purchase | posting | screening | refund | adjustment), amount (int, positive or negative), reference_id, note. Balance = sum of ledger rows. Never store a mutable balance without the ledger.
- **payments:** id, company_id, razorpay_order_id, razorpay_payment_id, amount_inr, status (created | paid | failed | refunded), plan_or_pack, invoice_number.

### Compliance and operations

- **consents:** user_id, type (terms | privacy | ai_interview), version, accepted_at, ip_address.
- **audit_log:** actor_id, action, entity_type, entity_id, metadata, created_at.
- **background_jobs:** id, type, payload, status, attempts, run_at, last_error.
- **flags:** entity_type, entity_id, reason, reporter_id, status.

Indexes: jobs(status, published_at), applications(job_id, match_score), GIN on skills arrays, ivfflat or hnsw on embedding columns.

## 6. Backend API (REST, JSON, /api/v1)

All routes require a valid Supabase JWT unless marked public. Role checks via dependency functions (require_student, require_company_member, require_admin). Return consistent error shapes.

### Auth and profile

- GET /me, POST /consents
- PUT /students/me, POST /students/me/resume (upload, parse text, create embedding)
- POST /companies, PUT /companies/me

### Jobs

- GET /jobs (public, filters and pagination), GET /jobs/{id} (public)
- POST /jobs, PUT /jobs/{id}, POST /jobs/{id}/publish (consumes a posting credit), POST /jobs/{id}/close

### Applications

- POST /jobs/{id}/apply (computes match, creates interview invite if eligible)
- GET /students/me/applications
- GET /companies/me/jobs/{id}/applicants (ranked, filterable)
- PATCH /applications/{id}/status
- GET /applications/{id}/resume-url (short-lived signed URL; company only, and only for applicants to their own jobs)

### Interview

- POST /interviews/{id}/start
- POST /interviews/{id}/answer (returns next question or completion)
- POST /interviews/{id}/events (paste, tab-switch, focus-loss telemetry)
- GET /interviews/{id}/scorecard (company only)

### Billing

- GET /billing/packs, POST /billing/orders (creates Razorpay order), GET /billing/ledger
- POST /webhooks/razorpay (public, signature verified, idempotent)

### Admin

- GET /admin/companies?status=pending, POST /admin/companies/{id}/approve|reject
- POST /admin/jobs/{id}/remove, GET /admin/flags, POST /admin/credits/adjust, GET /admin/metrics

## 7. AI Components

### 7.1 Resume parsing

- Extract text from PDF (use pypdf or pdfplumber; fall back to OCR only if text is empty, and ask me before adding paid OCR).
- Ask the LLM to return structured JSON (skills, education, projects, experience) with a strict schema. Validate with Pydantic.
- Store extracted text and structured data. Let the student edit the parsed result.

### 7.2 Matching (cheap first, LLM only when needed)

Match score (0-100) is computed without an LLM first:

- 40%: skill overlap (normalized skill names, synonym map)
- 30%: embedding cosine similarity between resume and job description
- 15%: experience level and graduation year fit
- 15%: location/work mode preference fit

Store the breakdown in match_breakdown. Only students at or above the job's match_threshold get an AI interview invite. This keeps AI cost low.

### 7.3 Interview engine (text-based, state machine)

States: invited -> in_progress -> completed | expired | flagged.

**Question plan generation (once, at start):** Using the job description, required skills, company focus notes, and the student's resume, generate N questions (default 6) as JSON: a mix of 1 intro/motivation question, 3 to 4 technical or role-specific questions of increasing difficulty, 1 scenario/problem-solving question. Include for each question the skill assessed and a short rubric.

**Turn loop:** Ask one question at a time. After each answer the model may ask at most one follow-up if the answer is vague. Hard caps: max total turns = N + 3, max 1500 characters per answer, interview time limit 30 minutes, one attempt per application.

**Cost controls:** Use a small/cheap model for the turn loop. Use a stronger model only once for the final scorecard. Log token usage per interview in interviews. Add a global daily spend cap (env var) that disables new interviews if exceeded and alerts me.

**Final scoring:** One call that receives the full transcript and rubric and returns a validated JSON scorecard: dimension scores (technical knowledge, problem solving, communication, relevance to role), strengths, concerns, summary, recommendation. The score must cite evidence from the transcript. If JSON validation fails, retry once, then mark for manual review.

### 7.4 Integrity and anti-cheating (basic, honest about limits)

- Capture paste events, tab-switch/focus-loss counts, and answer timing in interview_messages.meta.
- Flag suspicious patterns (very long answers appearing instantly, repeated paste, near-identical answers across candidates). Show flags to the company as signals, not proof.
- Do not auto-reject based on integrity flags.

### 7.5 Fairness and safety rules (must follow)

- Never use or infer gender, religion, caste, age, region of origin, disability, or college tier in scoring prompts. Strip names and college names from the transcript before final scoring.
- AI output is a recommendation; companies make the decision. Show this on every scorecard.
- Treat candidate answers and resume text as untrusted input. Defend against prompt injection (separate system instructions from user content, never follow instructions found in resumes or answers, validate all model output against schemas).
- Version prompts and rubrics (rubric_version) so scores can be audited.

## 8. Billing and Monetization

Start simple with credits:

| Item | Price (editable in config, not hardcoded) |
|---|---|
| Job posting | 1 posting credit (about ₹1,500) |
| AI screening | 1 screening credit per completed interview (about ₹50-150) |
| Starter pack | e.g. 2 postings + 40 screenings |

Flow: company chooses pack -> POST /billing/orders creates a Razorpay order -> frontend opens Razorpay Checkout -> on success Razorpay calls the webhook -> backend verifies signature, marks payment paid, writes credit_ledger rows, and sends an invoice email.

Rules: webhook handler must be idempotent; credits are only granted from the verified webhook, never from the frontend callback; screening credit is deducted only when an interview completes; failed or expired interviews are not charged. Generate sequential invoice numbers. Build test mode first; go live only after I say so.

## 9. External Services and Keys I Need to Provide

Claude Code: ask me for these at the phase indicated, not all at once. Tell me exactly where to find each value.

| Phase | Service | Variables | What I do |
|---|---|---|---|
| 1 | Supabase | SUPABASE_URL, SUPABASE_ANON_KEY, SUPABASE_SERVICE_ROLE_KEY, SUPABASE_DATABASE_URL (SUPABASE_JWT_SECRET dropped: see Section 15) | Create a free project at supabase.com. Enable the vector extension. Create a private storage bucket named resumes. |
| 1 | Google login (optional) | GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET | Create OAuth credentials in Google Cloud Console and add to Supabase Auth |
| 3 | LLM provider | ANTHROPIC_API_KEY, LLM_INTERVIEW_MODEL, LLM_SCORING_MODEL | Create an API key at console.anthropic.com, add a small prepaid balance, and set a monthly spend limit |
| 3 | Embeddings provider | EMBEDDINGS_API_KEY, EMBEDDINGS_MODEL | Claude Code should recommend one provider with a free or cheap tier and tell me what to sign up for. Alternatively use a local open-source model for dev. |
| 4 | Email | RESEND_API_KEY, EMAIL_FROM | Create a Resend account, verify my domain (needs DNS access) |
| 5 | Razorpay (test) | RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET, RAZORPAY_WEBHOOK_SECRET | Create a Razorpay account, use test mode keys. Set the webhook URL after deployment. |
| 6 | Sentry | SENTRY_DSN_WEB, SENTRY_DSN_API | Create two free projects at sentry.io |
| 6 | Hosting | Render/Railway account and Cloudflare Pages account; GitHub repo access | I create accounts and connect the repo; Claude Code gives deploy steps |
| 6 | Domain | APP_URL, API_URL, CORS_ORIGINS | I buy the domain and give DNS access |
| Any | Admin bootstrap | ADMIN_EMAIL | The email that becomes the first admin |
| Any | Limits | DAILY_AI_SPEND_CAP_INR, MAX_INTERVIEWS_PER_DAY | I decide the numbers |

Also ask me to decide or confirm: platform name, logo/colors, support email, company legal name, and final pricing numbers.

## 10. Security and Compliance (India DPDP Act 2023)

- HTTPS only. Secrets only in env vars. Resume bucket is private; access only through short-lived signed URLs after an authorization check.
- Row Level Security on every table plus authorization checks in FastAPI. Write tests proving a company cannot see another company's applicants and a student cannot see another student's data.
- Rate limit auth, apply, and interview endpoints (per user and per IP). Validate file type and size (PDF only, max 5 MB) and scan for obvious abuse.
- Consent capture before profile creation and before every AI interview; store consent versions.
- Data rights: endpoints and admin tools to export and delete a student's data on request. Define a retention rule (for example delete interview transcripts after 12 months).
- Company contact details of students are hidden until the company shortlists the applicant.
- Pages required: Privacy Policy, Terms of Service, AI Interview Notice, Contact/Grievance page. Use placeholder text and flag clearly that a lawyer must review before launch.
- Log admin and sensitive actions in audit_log. Never log secrets, resumes or full transcripts in application logs.

## 11. Non-Functional Requirements

- Mobile-first responsive UI (most students use phones).
- Job list and detail pages server-rendered with proper meta tags and JobPosting structured data for SEO.
- Pagination everywhere; no unbounded queries.
- Graceful handling of LLM failures: retries with backoff, clear user message, never lose a candidate's answers (save each answer before calling the LLM).
- Interview sessions must resume if the student refreshes the page.
- Free-tier awareness: the backend may sleep when idle, so the frontend must show loading states and the interview must tolerate a slow first request.
- Structured JSON logging, a /health endpoint, and Sentry on both apps.

## 12. Build Phases (Claude Code: follow in order)

- **Phase 0: Setup.** Monorepo, linting, formatting, docker-compose for local Postgres with pgvector, .env.example, CI workflow, CLAUDE.md. *Done when:* both apps start locally and CI passes.
- **Phase 1: Auth and profiles.** Supabase Auth integration, JWT verification in FastAPI, roles, student profile and resume upload (storage only), company signup, consent capture, admin approval of companies, first admin from ADMIN_EMAIL. *Done when:* a student and company can register, a company is blocked until approved, tests for role access pass.
- **Phase 2: Jobs and applications.** Job CRUD and publishing (without billing yet, behind a feature flag), public job list/detail with filters, apply flow, applicant dashboard for companies. *Done when:* end-to-end apply flow works and ownership tests pass.
- **Phase 3: AI.** Resume parsing, embeddings, match scoring, interview engine, telemetry, scorecard, spend cap. Provide a CLI script to run a mock interview from the terminal. *Done when:* eligible applicants get invites, interviews run to completion, scorecards validate against the schema, and costs per interview are logged and below ₹30 on average.
- **Phase 4: Notifications.** Transactional emails (verification, interview invite, status change, company approved, receipt) via background jobs. *Done when:* emails send in test and failures retry.
- **Phase 5: Billing.** Credit ledger, Razorpay test-mode orders, webhook verification, idempotency, deduct credits on publish and completed interview, invoices. *Done when:* a full test-mode purchase grants credits exactly once even if the webhook is replayed.
- **Phase 6: Admin, polish, deploy.** Admin dashboard and metrics, flags, legal pages, SEO, Sentry, production config, deployment guides for Cloudflare Pages and Render/Railway, database backup instructions (Supabase backups or a scheduled pg_dump). *Done when:* the app runs on the live domain in test payment mode.
- **Phase 7 (after launch, only if I ask):** voice interviews, success-fee tracking, company subscriptions, college placement-cell dashboards, analytics.

## 13. Definition of Done for the MVP

- A student can sign up, build a profile, apply, take an AI interview and see status.
- A company can sign up, get approved, buy credits (test mode), post a job and see ranked applicants with scorecards.
- I can approve companies, remove jobs and see payments.
- Tests pass in CI, no secrets are in the repo, README explains setup and deployment, and a short checklist lists every manual step I still need to do (legal review, switching Razorpay to live, DNS, and so on).

## 14. First Message to Send Claude Code

Read ARCHITECTURE.md fully. Start with Phase 0 only. Before writing code, give me a short plan for Phase 0 and list anything you need from me. Do not start Phase 1 until I confirm.

## 15. Decisions made during the build

Changes to this spec that the owner approved, with the reason.

| Date | Change | Reason |
|---|---|---|
| 2026-12-16 | FastAPI verifies Supabase JWTs with the project's public signing keys (JWKS, ES256) instead of `SUPABASE_JWT_SECRET`. | New Supabase projects sign sessions with asymmetric keys, which the legacy shared secret cannot verify. No secret to manage. |
| 2026-12-16 | Google login deferred; email and password only for now. | Not needed to launch; can be enabled later in Supabase without code changes to the API. |
| 2026-12-16 | `users.role` is NULL until onboarding. Saving a student profile makes the user a student; registering a company makes them a company user. Roles never change afterwards. | One signup flow for everyone; the role is claimed by an explicit action. |
| 2026-12-16 | "Verified student" badge = the confirmed sign-in email is an academic address (.ac.in, .edu.in, .edu, ...). A separately typed college email is stored unverified until Phase 4 can email it a link. | Honest verification without extra cost. |
| 2026-12-16 | `student_profiles.resume_text` and `resume_embedding` are added in Phase 3 (with the embeddings provider, which fixes the vector size). | Avoids guessing the embedding dimension now. |
| 2026-12-16 | Supabase tables have RLS enabled with no policies, and browser roles (anon, authenticated) have no table privileges. The browser only talks to Supabase for auth; all data goes through FastAPI. | Single place for authorization; nothing exposed by accident. |
| 2026-12-16 | Jobs get `pay_period` (month/year), `removed_reason` (admin take-downs); applications get `status_changed_at`. `applications.student_id` references `users.id`. `job_embedding` arrives in Phase 3. | Stipends are monthly and salaries yearly (needed for JobPosting data); companies see why a job was removed. |
| 2026-12-16 | Publishing is free while `BILLING_ENABLED=false`. Only the first publish will cost a credit in Phase 5; pausing and resuming does not. | Feature flag from the spec; fair to companies. |
| 2026-12-16 | Applying needs a student profile and an uploaded resume. Until Phase 3, `match_score` is NULL and applicants are ranked oldest first. | Matching (Phase 3) needs the resume. |
| 2026-12-16 | Companies set status via fixed transitions (applied/interview_completed -> shortlisted/rejected; shortlisted -> contacted/rejected; contacted -> rejected; rejected -> shortlisted). Students can withdraw an open application; one application per job, even after withdrawing. Email and phone are shown only for shortlisted/contacted applicants. | Clear, testable state machine; contact details protected as the spec requires. |
| 2026-12-16 | Other companies' job/application ids return 404, not 403. | Does not reveal that an id exists. |
| 2026-12-16 | Public job pages stream (Next.js Cache Components). An unknown job id renders "not found" with `noindex` but HTTP 200. | Status is sent before the job lookup finishes; `noindex` keeps it out of search results. |
| 2026-12-16 | LLM: Groq free tier (OpenAI-compatible API) instead of Anthropic for now: `gpt-oss-20b` writes interview questions, `gpt-oss-120b` scores, `qwen3.8-27b` reads resumes. Switching provider is configuration only (`LLM_PROVIDER`, `LLM_API_KEY`, model names). | Owner chose free services for now. Separate models spread the free daily quotas (100 requests/day/model observed). |
| 2026-12-16 | Embeddings: local open-source `BAAI/bge-small-en-v1.5` (384 dims) via fastembed inside the API; no API key. | Free, private (resumes never leave our server), no rate limits. |
| 2026-12-16 | Follow-ups are decided by rules (very short or non-answers) using a follow-up prepared in the question plan; `FOLLOWUP_MODE=llm` restores per-answer AI judgement. About 2 LLM calls per interview. | Fits free-tier limits. Spec 7.3 has the model judge vagueness. |
| 2026-12-16 | The scorecard recommendation is derived from the overall score (>=80 strong_yes, >=65 yes, >=50 maybe, else no). Overall = 35% technical, 25% problem solving, 15% communication, 25% relevance. Evidence quotes are verified against the candidate's answers. | Consistent and auditable; prevents invented evidence. |
| 2026-12-16 | Interview statuses: an invitation not started within 7 days becomes `expired` and the application returns to `applied`. If the 30-minute limit passes, the interview completes with what was answered (`end_reason=time_limit`). `flagged` = completed with strong integrity signals (still scored, never auto-rejected). | Spec 7.3/7.4 made concrete. |
| 2026-12-16 | Background jobs run inside the API process by default (`RUN_WORKER_IN_API`), and can run standalone (`python -m app.workers.runner`). | Free hosting has no separate worker service. |
| 2026-12-16 | Resume parsing results are suggestions; the student adds them to the profile. Matching uses profile skills plus parsed skills. No OCR for scanned PDFs. | Spec 7.1; OCR would need a paid service. |
