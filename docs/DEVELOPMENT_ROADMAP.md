# SpeakMaster AI: Development Roadmap

Status: v0.2 (owner decisions incorporated). Each phase ends with a review gate. The next phase does not start until the exit criteria pass and you approve.

Working rules
- A task is done only when its tests pass and the behaviour was exercised end to end, not when the page renders.
- Migrations, `.env.example`, `docs/API.md`, and `docs/DEVELOPMENT_PROGRESS.md` are updated in the same change as the code.
- Previous phases' tests run in CI on every change, which is how regressions are caught.
- Integrations that need credentials are implemented against the real API, documented, and reported as "not configured" until keys exist. Progress reports state plainly which parts were verified live, which only against recorded or mocked responses, and which were written but not run.
- The build sandbox has no external network, no Docker runtime, no PostgreSQL and no Redis, and Python and Node dependencies cannot be installed (see DEVELOPMENT_PROGRESS.md). Code is therefore written here and **executed in CI and on your machine**. The test pipeline in step 1e is what turns "written" into "verified". Until it has run green, features are reported as "written, not yet run".

## Phase 1: Foundation

Split into steps so each can be reviewed.

| Step | Scope | Status |
|---|---|---|
| 1a | PRD, architecture, database design, roadmap, repository skeleton | Done |
| 1a-2 | Owner decisions incorporated; PROVIDERS, QUOTAS, PAYMENTS, CALIBRATION documents | Done |
| 1b | Backend scaffold: FastAPI app factory, settings with provider configuration, structured logging, request IDs, error format, health endpoints, async DB session, models and Alembic migrations `0001_identity` and `0002_plans` with seeds, provider interfaces with typed status (no vendor calls yet) | Done, CI green |
| 1c | Auth backend: register, verify email, login, refresh rotation with reuse detection, logout, forgot/reset password, `GET /auth/me`, session list and revoke, Google OAuth (code + PKCE), `GET/PATCH /users/me`, preferences, onboarding, RBAC dependency, rate limiting, audit log, email sender interface (console and SMTP), admin user list as the RBAC proof route | Done, CI green |
| 1d | Frontend scaffold: Vite, strict TypeScript, Bootstrap 5 tokens, router, API client with refresh, AuthContext, toast, shared components, login/register/verify/reset/Google callback pages | Done, CI green |
| 1e | Docker (backend, frontend, Compose with dev/staging/prod overrides), Nginx, `.env.example`, Makefile, GitHub Actions (lint, type-check, tests against Postgres and Redis service containers, migration check) | Done, CI green |

Exit criteria
- `docker compose up` starts all services and `/health/ready` reports DB and Redis healthy. **Verified only when run in CI or on your machine.**
- A user can register, verify email (dev email backend prints the link to logs), log in, refresh, log out, and reset a password, through the real UI and API.
- Backend tests pass against real Postgres: password hashing, token rotation and reuse revocation, verification/reset single-use, RBAC denial for non-admins, rate-limit behaviour, user isolation for profile data, migration up/down/check.
- Frontend tests pass: form validation, auth flow, expired-session handling.
- CI is green.

Not in Phase 1: onboarding UI polish and the dashboard (Phase 2), payments behaviour (Phase 8), any AI feature.

## Phase 2: User interface (done, CI green, awaiting review)

- Public pages: landing, features, IELTS preparation, pricing, about, contact, privacy, terms.
- Onboarding wizard (9 data points) saving to the API, with validation and resume.
- App shell: sidebar, responsive layouts, navigation for all modules (module pages exist as routed shells that state "coming in phase N" only until built; they are not counted as done).
- Dashboard reading real profile data (target band, daily goal, level, exam countdown). Sections that depend on later phases show true empty states, not fake numbers.
- Shared component library with loading, empty, error, confirm dialog.
- Exit: keyboard and screen-reader pass on forms, responsive checks at three widths, component tests, and a legal-review note on privacy and terms copy (I will draft them, but they need review by a qualified person).

## Phase 3: AI foundation (done, CI green, awaiting review)

- Provider interfaces and OpenAI LLM implementation (plus a second implementation stub-tested against the interface, to prove portability).
- Prompt registry with versions; structured output with Pydantic validation and repair retry.
- Metered gateway: quota check, usage logging, cost estimate, error mapping, timeouts, retries.
- Provider status endpoint and admin-visible configuration state.
- Dev fallback provider that is clearly labelled in responses and UI, and refused in production.
- Exit: contract tests that every provider implementation passes; tests for invalid JSON, timeout, rate limit, quota exhaustion; one live smoke test if a key is provided.
- Task: verify current model IDs and prices from vendor docs. **Not done**: no model or price is hardcoded, and the owner supplies them. Verification happens with the admin provider test once a key exists (see PROVIDERS.md section 8).

## Phase 4: IELTS examination (built, CI green, awaiting review)

- Done: seed question bank, exam state machine with server-authoritative timers, per-answer upload with validation and storage, speech-to-text (Deepgram, **unverified live**), fixed question order with anti-repetition (follow-up questions generated by the model were **not** built), exam room and recorder with microphone, unsupported-browser and interruption states, notes pad, countdown synced to server time, evaluation with measured signals, LLM rubric scoring and quote verification, report persistence and page, retention and deletion of recordings, refund on provider failure.
- Pronunciation assessment is **not** part of Phase 4. It arrives with the Azure provider in Phase 6. Reports show it as "not assessed".
- **Not done:** the calibration tables and tooling. Until they exist and the acceptance criteria in CALIBRATION.md are met, scores stay labelled "AI-generated practice estimate — not an official IELTS score."
- Exit criterion "a full test completes in a browser with a real microphone against real providers" is **not met**. It needs your keys. Tests for timer expiry, late uploads, skipped phases, foreign-test access and provider failure refund are done and pass.

## Phase 5: AI speaking tutor (built, awaiting review)

- Done: turn-based tutor with nine modes, an optional topic, level taken from the profile (or chosen), instant or natural feedback, typed or spoken answers, replies read aloud, session memory by summarising older turns, a turn limit, one open conversation per learner on Free and Pro, end-of-session written feedback, history, deletion and export. **Not run against any real provider.**
- **Level adaptation is fixed per conversation.** The tutor is told the level at the start and does not re-assess it mid-conversation. Adjusting during a session is not built.
- **Not done:** streaming voice (Phase 5b), a way to correct a transcript, accent-labelled voices, per-turn audio kept for replay or pronunciation analysis, and logging of mock-test transcription usage.
- Exit criterion "an end-to-end tutor session works against real providers" is **not met**. It needs your keys. Tests for quota stops, provider errors and invalid audio are done and pass.

## Phase 5b: Real-time voice module (separate, after the exam is stable)

- Starts only after the IELTS exam workflow has passed its Phase 4 exit review.
- Streaming WebSocket pipeline (STT, LLM, TTS) with ticket auth, barge-in, turn-taking settings, reconnect, interval-based quota charging.
- Measure and record latency per stage.
- Exit: end-to-end streaming session works; latency numbers recorded; tests for quota stops, disconnects, provider errors mid-stream.

## Phase 6: Learning modules (partly built, awaiting review)

- **Built:** vocabulary notebook with SM-2 review and quizzes (the scheduler is a pure, unit-tested function), grammar coach (mistakes grouped by kind from tutor conversations and mock tests, repeated-pattern detection, AI-written exercises with the answers kept on the server), daily practice with streaks counted in the learner's own time zone, and a plan built from facts. **Not run against any real provider.**
- **Not built:** the **pronunciation lab** (needs the Azure provider, which does not exist yet, plus reference audio and a decision on accent labelling), the **personalised study plan**, listening and sentence-construction tasks, points and achievements, and a weekly target. Reports and the tutor still say pronunciation is "not assessed".
- Exit criterion "scheduler and streak logic unit-tested including timezone boundaries" is **met**. "Each module has an end-to-end test" is met for what was built, against scripted providers.

## Phase 7: Analytics (built, awaiting review)

- Built: overview, weekly series, weekly and monthly reports, practice history, attempt comparison and recommendations, six charts, and the two module pages (Progress Analytics, Practice History). **Computed from source on each request, with no snapshot table** (see DATABASE.md). Estimated and measured values are kept apart, trends are cut where the scoring method changes, and every estimate is labelled.
- **Not built:** the dashboard sections the PRD lists (recent reports, weakness analysis, weekly activity chart on the home page), points and achievements, notifications, and the `analytics_level` tiers (undefined).
- Exit criteria: aggregation tests on fixed fixtures are done. "Rebuild-from-source test" has no meaning without stored snapshots, so it is not applicable. Chart tests with empty and sparse data are done.

## Phase 8: Monetization (built, awaiting review)

- Built: the cost model report (`GET /admin/costs`, speech prices, speech to text now logged for mock tests), the subscription state machine, Stripe checkout, customer portal, cancellation and signed webhooks (idempotent, tolerant of late and out-of-order events), failed payment and grace, manual Bangladesh prepaid passes with admin approval, payment history, the subscription page, upgrade links on quota errors, and the hourly sweep. Details and what is unverified: [PAYMENTS.md](PAYMENTS.md).
- **Not built:** promo codes, tax and invoices, reminder and approval emails, a local Bangladesh gateway (none chosen), screenshots for manual payments, automatic access changes on refund or dispute.
- **Not verified:** no real Stripe call has been made. A test-mode run needs your keys and Price ids.
- Exit criteria met except the Stripe test-mode run.

Original plan, for reference:

- Cost model task first: measure per-minute and per-mock-test AI cost from `ai_usage_logs`, then review quotas and prices (QUOTAS.md section 7).
- Quota and entitlement service (`usage_counters`, atomic reservation, refunds, `GET /usage/allowances`). The reservation code is written earlier, in Phase 3, because the AI gateway needs it.
- Stripe: checkout, billing portal, webhooks (signature, idempotency), renewal, cancellation, failed payment and grace, invoices.
- Bangladesh gateway: select after checking recurring-billing support; implement behind `PaymentProvider`.
- Entitlement enforcement on every metered endpoint (server side), upgrade prompts in UI, 402 handling.
- Promo codes.
- Exit: webhook tests with signed fixtures, replay safety, state-machine tests for each subscription transition, test-mode Stripe run through checkout (needs your Stripe test keys).

## Phase 9: Administration

- Admin layout and routes, RBAC enforcement tests over all admin routes.
- User management, content management (questions, cue cards, topics, exercises, resources), subscription and promo management, analytics (users, MRR, conversion, AI usage and cost), system settings (limits, flags, provider config view), logs view, audit view.
- Exit: authorization test matrix, audit-log assertions for every mutating admin action.

## Phase 10: Production

- Security review against the checklist in ARCHITECTURE.md section 10: dependency scanning, secret scanning, header checks, upload fuzzing, authorization matrix, load test of the auth and voice paths.
- Performance: query plans for hot paths, indexes verified, caching where measured.
- Production Compose, Nginx hardening, TLS, backup and restore drill, monitoring dashboards and alerts, log retention.
- Full E2E suite (the ten-step journey plus failure cases) in CI against a stack with provider test doubles, plus a manual run with real providers.
- Docs: `API.md`, `DEPLOYMENT.md`, `TESTING.md` complete. Privacy policy and terms reviewed by a qualified person.
- Exit: Definition of Done checklist from the master prompt, each item with evidence.

## Cross-cutting backlog

- Email delivery provider choice (SMTP relay or transactional service).
- Error monitoring service choice (Sentry-compatible).
- Local-language explanations (Bangla, Hindi, Urdu, Nepali) using `native_language`. Post-launch.
- Institutional plan tables and teacher dashboard. After Phase 9.
- Mobile apps. Not planned.

## Decisions recorded (owner, 2026-12-15)

1. Frontend: TypeScript (strict), React, Vite, Bootstrap 5, separate CSS, no Tailwind.
2. Providers: OpenAI (LLM, TTS), Deepgram (STT), Azure AI Speech (pronunciation). Credentials via server environment variables, which the owner will set. Standard recording and transcription first, real-time voice later as its own module.
3. en-GB fallback: word-level en-GB feedback, en-US phoneme feedback clearly labelled, user-selected accent, no penalty for valid variants.
4. Payments: Stripe (monthly and yearly, auto-renew) for international users. Bangladesh: manual verified prepaid 30 and 90 day passes first, local gateway after eligibility and API verification. Providers modular. No simulated payments.
5. Quotas: Free 10 min per day and 1 mock per month, Pro 45 and 8, Premium 120 and 20. Configurable, enforced in the backend, provisional.
6. Calibration: human calibration with anonymised, consented samples, separate human-score storage, tune/validate split.
7. Legal: draft policies (lawyer review required before commercial launch). Hosting: single Ubuntu VM, Docker Compose, no Kubernetes.

## Still open (none block Phase 1)

| # | Item | Needed by |
|---|---|---|
| 1 | Yearly price points (suggested: about 10x monthly) and BDT prices for prepaid passes | Phase 8 |
| 2 | Which Bangladesh gateway, once merchant eligibility is known | Phase 8 |
| 3 | Add Azure TTS for accent-verified reference audio, alongside OpenAI TTS for the tutor voice? (PROVIDERS.md section 6) | Phase 6 |
| 4 | Minimum age 16: confirm or change after legal advice | Phase 2 |
| 5 | Email provider and sender domain (Phase 1 ships console and SMTP backends) | Phase 1 deploy |
| 6 | Cloud VM provider and domain name | Phase 10 |
| 7 | Who will rate calibration samples, and whether a second rater is available | Phase 4 |
| 8 | Whether a refund or dispute should remove access (PAYMENTS.md sections 3 and 10). Today neither does | Open |
| 9 | Tax and invoice requirements per country (accountant) | Phase 8 |
