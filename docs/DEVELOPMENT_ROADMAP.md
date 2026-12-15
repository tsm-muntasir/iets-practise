# SpeakMaster AI: Development Roadmap

Status: Proposed v0.1. Each phase ends with a review gate. The next phase does not start until the exit criteria pass and you approve.

Working rules
- A task is done only when its tests pass and the behaviour was exercised end to end, not when the page renders.
- Migrations, `.env.example`, `docs/API.md`, and `docs/DEVELOPMENT_PROGRESS.md` are updated in the same change as the code.
- Previous phases' tests run in CI on every change, which is how regressions are caught.
- Integrations that need credentials are implemented against the real API, documented, and reported as "not configured" until keys exist. I will tell you plainly which parts were verified live and which were verified only against recorded or mocked responses in tests.

## Phase 1: Foundation

Split into steps so each can be reviewed.

| Step | Scope | Status |
|---|---|---|
| 1a | PRD, architecture, database design, roadmap, repository skeleton | Done in this delivery, awaiting approval |
| 1b | Backend scaffold: FastAPI app factory, settings, structured logging, request IDs, error format, health endpoints, async DB session, Alembic with `0001_identity` and `0002_plans`, seeds | Planned |
| 1c | Auth backend: register, verify email, login, refresh rotation with reuse detection, logout, forgot/reset password, `GET /auth/me`, Google OAuth (code + PKCE), `GET/PATCH /users/me` and preferences, onboarding endpoint, RBAC dependency, rate limiting, audit log, email sender interface with a console/dev backend and an SMTP backend | Planned |
| 1d | Frontend scaffold: Vite, Bootstrap 5 tokens, router, API client with refresh, AuthContext, toast, shared components, login/register/verify/reset pages (functional, not styled to final) | Planned |
| 1e | Docker: backend and frontend Dockerfiles, Compose (postgres, redis, minio, api, worker, nginx), `.env.example`, Makefile, GitHub Actions for lint + test + migration check | Planned |

Exit criteria
- `docker compose up` starts all services and `/health/ready` reports DB and Redis healthy.
- A user can register, verify email (dev email backend prints the link to logs), log in, refresh, log out, and reset a password, through the real UI and API.
- Backend tests pass against real Postgres: password hashing, token rotation and reuse revocation, verification/reset single-use, RBAC denial for non-admins, rate-limit behaviour, user isolation for profile data, migration up/down/check.
- Frontend tests pass: form validation, auth flow, expired-session handling.
- CI is green.

Not in Phase 1: onboarding UI polish and the dashboard (Phase 2), payments behaviour (Phase 8), any AI feature.

## Phase 2: User interface

- Public pages: landing, features, IELTS preparation, pricing, about, contact, privacy, terms.
- Onboarding wizard (9 data points) saving to the API, with validation and resume.
- App shell: sidebar, responsive layouts, navigation for all modules (module pages exist as routed shells that state "coming in phase N" only until built; they are not counted as done).
- Dashboard reading real profile data (target band, daily goal, level, exam countdown). Sections that depend on later phases show true empty states, not fake numbers.
- Shared component library with loading, empty, error, confirm dialog.
- Exit: keyboard and screen-reader pass on forms, responsive checks at three widths, component tests, and a legal-review note on privacy and terms copy (I will draft them, but they need review by a qualified person).

## Phase 3: AI foundation

- Provider interfaces and OpenAI LLM implementation (plus a second implementation stub-tested against the interface, to prove portability).
- Prompt registry with versions; structured output with Pydantic validation and repair retry.
- Metered gateway: quota check, usage logging, cost estimate, error mapping, timeouts, retries.
- Provider status endpoint and admin-visible configuration state.
- Dev fallback provider that is clearly labelled in responses and UI, and refused in production.
- Exit: contract tests that every provider implementation passes; tests for invalid JSON, timeout, rate limit, quota exhaustion; one live smoke test if a key is provided.
- Task: verify current model IDs and prices from vendor docs and record them in `docs/ARCHITECTURE.md`.

## Phase 4: IELTS examination

- Content: seed bank of Part 1 topics, cue cards, and Part 3 questions (authored or AI-drafted, then human-reviewable in admin later).
- Exam state machine with server-authoritative timers; per-turn upload, validation, storage; STT integration with word timestamps; question sequencing and follow-ups; anti-repetition.
- Frontend: exam room, recorder, countdown synced to server time, notes pad, auto-finalise, microphone permission and unsupported-browser states, reconnect.
- Evaluation pipeline: fluency signals, pronunciation assessment (if configured), LLM rubric evaluation, quote verification, report persistence, report page.
- Calibration set: collect reference transcripts, have them scored by a qualified human, measure LLM agreement, and publish the result in `docs/TESTING.md`. This needs you to supply or arrange human raters.
- Exit: full three-part test completes in a browser with a real microphone against real providers (needs keys); tests for timer expiry, late uploads, skipped phases, foreign-test access, provider failure refund.

## Phase 5: AI speaking tutor

- Streaming WebSocket pipeline (STT, LLM, TTS) with ticket auth, barge-in, turn-taking settings, reconnect.
- Modes (nine), topics, level adaptation, session memory with summarisation of long histories, instant and natural feedback modes, end-of-session correction report.
- Text fallback.
- Measure and record latency per stage.
- Exit: end-to-end voice session works; latency numbers recorded; tests for quota stops, disconnects, provider errors mid-stream.

## Phase 6: Learning modules

- Pronunciation lab: record, assess, phoneme and word feedback, per-locale capability labelling, playback of own audio, reference TTS, difficult-word clips, repeated-difficulty tracking.
- Grammar coach: analysis, categories, repeated pattern detection, exercises.
- Vocabulary builder: notebook, flashcards, quizzes, SM-2 scheduler with unit tests, review history.
- Daily practice: weakness-driven generation, duration options, streaks, points, achievements, weekly target.
- Personalised study plan (Premium).
- Exit: scheduler and streak logic unit-tested including timezone boundaries; each module has an end-to-end test.

## Phase 7: Analytics

- Snapshot aggregation jobs and endpoints (`overview`, `progress`, `weekly`, `monthly`).
- Six charts, reports, history, attempt comparison, recommendations.
- Comparability rule enforced in queries and tested: series break on rubric or method change; "estimated" and "measured" labels.
- Exit: aggregation tests with fixed fixtures, rebuild-from-source test, chart tests with empty/sparse data.

## Phase 8: Monetization

- Cost model task first: measure per-session AI cost from `ai_usage_logs`, then finalise quotas and prices.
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

## Decisions I need from you at this gate

1. **Frontend language:** JavaScript (JSX, as in your suggested layout) or TypeScript? My default is JSX. TypeScript costs a little speed up front and catches more errors in a codebase this size.
2. **Initial providers:** OpenAI (LLM and TTS), Deepgram (STT), Azure Speech (pronunciation assessment). Are you able to provide keys for these, and is there a different vendor you prefer or have credits with? Without a pronunciation provider the pronunciation criterion shows "not assessed".
3. **Pronunciation locales:** my reading of Microsoft's documentation is that full phoneme and prosody assessment is documented for en-US, and en-GB support is less complete (one user report says en-GB phoneme output was empty while in preview). I could not load the official locale table from this sandbox (HTTP 403), so I will verify against a live key in Phase 6. If en-GB phoneme feedback is unavailable, do you want to ship with en-US phoneme feedback and en-GB word-level feedback (my default), or find another vendor?
4. **Bangladesh payments:** which gateway do you want, if any, at launch? Many local gateways do not support recurring billing. If that holds, my default is prepaid 30 and 90 day passes for local payments and Stripe subscriptions for international users.
5. **Hosting target:** a single VM with Docker Compose (my default for launch) or a managed container platform? This affects Phase 10 only.
6. **Human calibration:** can you arrange for a qualified IELTS examiner or teacher to score 20-30 sample transcripts so the AI estimates can be checked? Without this, scores stay labelled "rough estimate".
7. **Legal copy:** privacy policy and terms will be drafted by me as templates. Do you have a lawyer who will review them before launch?
8. **Plan quotas:** are the placeholder limits in PRD section 5 acceptable as a starting point, to be tuned in Phase 8 with measured cost data?
9. **Email:** which sender domain and provider will be used for verification and reset emails? Phase 1 uses a console email backend in development.
