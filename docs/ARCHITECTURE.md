# SpeakMaster AI: Architecture

Status: v0.2 (owner decisions incorporated). Decisions marked **[Decision]** are approved or my stated defaults. Related documents: PROVIDERS.md, QUOTAS.md, PAYMENTS.md, CALIBRATION.md. Provider facts marked **[Verify]** must be re-checked against current vendor documentation before the phase that depends on them.

## 1. System overview

```mermaid
flowchart LR
  B[Browser<br/>React + Vite SPA] -- HTTPS REST /api/v1 --> N[Nginx]
  B -- WSS /api/v1/ws --> N
  N --> API[FastAPI app<br/>uvicorn workers]
  API --> PG[(PostgreSQL)]
  API --> R[(Redis)]
  API --> S3[(S3-compatible storage<br/>private bucket)]
  API -- enqueue --> R
  R --> W[Celery workers]
  W --> PG
  W --> S3
  API --> LLM[LLM provider]
  API --> STT[STT provider]
  API --> TTS[TTS provider]
  API --> PA[Pronunciation<br/>assessment provider]
  W --> LLM
  W --> PA
  API --> PAY[Stripe / BD gateway]
  PAY -- signed webhooks --> N
  B -. direct upload/download<br/>signed URL .-> S3
```

Principles
1. The browser never holds a permanent provider key. All provider calls go through the backend.
2. Every AI or audio operation passes through one metered gateway that checks quota first and logs usage after.
3. The server decides entitlements, exam timing, and ownership. The client only displays them.
4. Providers sit behind interfaces. Application services never import a vendor SDK.
5. A feature that depends on an unconfigured provider reports its status and disables itself. It does not return fabricated output. A development fallback is allowed only when labelled in the UI and API response (`"provider": "dev-fallback"`).

## 2. Technology choices

| Layer | Choice | Notes |
|---|---|---|
| Frontend | React 18, TypeScript, Vite, React Router, Bootstrap 5, separate CSS files, Recharts, Axios | **[Decision, owner]** TypeScript with `strict: true` (plus `noUncheckedIndexedAccess`), `.tsx` files. API types live in `src/types/api.ts`, and are kept in step with the backend OpenAPI schema (generated types are a Phase 2 improvement). Bootstrap 5 with separate CSS files. No Tailwind. |
| State | React Context + `useReducer` for auth and UI; TanStack Query for server state | Query handles caching, loading and error states uniformly. |
| Backend | Python 3.11, FastAPI, Pydantic v2, SQLAlchemy 2.x (async) with asyncpg, Alembic | **[Decision]** Async end to end because voice sessions hold many concurrent WebSockets and provider calls. |
| Database | PostgreSQL 16 | Tests run against real Postgres, not SQLite, because we rely on JSONB, enums, partial indexes and constraint behaviour. |
| Queue | Redis + Celery | Redis is also used for rate limiting, OAuth state, one-time WebSocket tickets and short-lived caches. It is not the source of truth for quotas. |
| Storage | S3-compatible (MinIO in dev, S3 or equivalent in prod) | Private bucket, signed URLs, lifecycle rules. |
| Proxy | Nginx | TLS termination, static SPA, `/api` proxy, WebSocket upgrade, request size limits. |
| CI/CD | GitHub Actions | Lint, test, build images, migration check, deploy. |

## 3. Backend structure and layering

```
backend/app/
  api/v1/        # routers only: parse request, call a service, shape response
  core/          # config (pydantic-settings), security, logging, errors, db session
  models/        # SQLAlchemy models
  schemas/       # Pydantic request/response + AI output schemas
  services/      # business logic; the only place that orchestrates repos + providers
  repositories/  # data access; every query for user-owned data takes a user_id
  ai/            # LLMProvider interface, implementations, prompts, output validation
  speech/        # STT, TTS, pronunciation assessment interfaces and implementations
  payments/      # PaymentProvider interface, Stripe, BD gateway
  tasks/         # Celery tasks
  middleware/    # request id, access log, rate limit, security headers
  utils/
```

Dependency rule: `api -> services -> repositories/providers -> models`. Routers contain no business logic. Services contain no SQL. Repositories contain no HTTP or provider calls.

Ownership enforcement: repositories for user-owned tables expose only methods that require `user_id` (`get_for_user(id, user_id)`). There is no `get(id)` for recordings, transcripts, evaluations, or messages. A missing or foreign row returns 404, not 403, to avoid confirming existence.

## 4. Provider abstraction

Interfaces live in `ai/` and `speech/` as `typing.Protocol` or ABCs. Each returns normalized dataclasses and raises a small common exception set (`ProviderUnavailable`, `ProviderRateLimited`, `ProviderBadRequest`, `ProviderTimeout`). Implementations translate vendor errors.

```python
class LLMProvider(Protocol):
    name: str
    async def complete_json(self, *, system: str, messages: list[Msg], schema: type[BaseModel],
                            model_tier: Literal["fast", "quality"], max_tokens: int) -> LLMResult[T]: ...
    def stream_text(self, *, system: str, messages: list[Msg], model_tier: str) -> AsyncIterator[str]: ...

class SpeechToTextProvider(Protocol):
    capabilities: STTCapabilities   # word_timestamps, streaming, punctuation, language_id
    async def transcribe(self, audio: AudioInput, *, language_hint: str | None) -> Transcript: ...
    def stream(self, *, language_hint: str | None) -> StreamingSession: ...

class TextToSpeechProvider(Protocol):
    async def synthesize(self, text: str, *, voice: str, locale: str) -> AudioOutput: ...
    def synthesize_stream(self, text: str, *, voice: str, locale: str) -> AsyncIterator[bytes]: ...

class PronunciationAssessmentProvider(Protocol):
    def capabilities(self, locale: str) -> PronCapabilities  # phoneme_level, stress, prosody, mode(scripted/unscripted)
    async def assess(self, audio: AudioInput, *, reference_text: str | None, locale: str) -> PronunciationResult: ...
```

Selection is by configuration (`LLM_PROVIDER=openai`, etc.), resolved by a factory at startup. Provider config can be overridden at runtime by admin only for non-secret settings (model tier mapping, enable/disable); secrets stay in environment or a secret manager.

Approved initial implementations **[Decision, owner]**

| Capability | Provider | Notes |
|---|---|---|
| LLM and evaluation | OpenAI | Two model tiers (`fast`, `quality`) configured by environment variables |
| Text-to-speech | OpenAI | Voice configurable per user and globally |
| Speech-to-text | Deepgram | Batch first. Streaming arrives with the real-time module |
| Pronunciation assessment | Azure AI Speech | Capability declared per locale (section 7) |

Model IDs, voices and prices are configuration, not code, and the repository ships **no guessed model names or prices**. A provider is `configured` only when its key and required model settings exist, otherwise features report `not_configured`. Full details (environment variables, retries, circuit breaker, fallbacks, accent policy) are in [PROVIDERS.md](PROVIDERS.md). The interface layer is built first, with a contract test suite, so providers are replaceable.

## 5. Metered AI gateway (implemented in Phase 3, see PROVIDERS.md section 8)

All provider calls go through `services/ai_gateway.py`:

1. Resolve the user's entitlements (plan, plus admin override, plus global caps).
2. Atomically reserve quota in **PostgreSQL** with a conditional `UPDATE ... WHERE used + n <= limit` on `usage_counters`. Counters are per user, so multiple sessions or devices cannot multiply the allowance. See [QUOTAS.md](QUOTAS.md).
3. Check the per-user monthly cost ceiling (active only when provider prices are configured).
4. Call the provider with timeout, bounded retry (idempotent calls only) and circuit breaker.
5. Write `ai_usage_logs`: provider, model, feature, tokens, audio seconds or characters, cost (or `NULL` if no price is configured), latency, status, request ID.
6. On provider failure, refund the reservation and return a typed error. The UI shows the reason.

This provides the admin AI-usage and cost views, the circuit breaker, and the data for pricing validation.

## 6. Structured AI outputs

- Every AI call that feeds product logic returns JSON validated against a Pydantic model (`schemas/ai/`).
- Prompts are files under `ai/prompts/` with a `prompt_id` and `version`. The version is stored with each result.
- On validation failure: one repair retry (send the validation error back), then fail with `AIOutputInvalid`. Never store unvalidated output.
- Schema-level quality rules for feedback: each criterion requires at least N evidence items quoting the transcript. A post-validation check confirms each quote actually appears in the transcript (normalised substring match). Items that fail the check are dropped, and if too few remain the evaluation is retried. This is what prevents generic or invented feedback.
- Transcripts are passed to the LLM inside clearly delimited data blocks, and the system prompt states that transcript content is data, not instructions (prompt-injection defence). Output is never executed or rendered as HTML.

## 7. Scoring methodology (how estimated bands are produced)

This section exists because the product's credibility depends on it.

Signals per criterion

| Criterion | Measured signals (deterministic code) | LLM judgement (rubric-based) |
|---|---|---|
| Fluency and Coherence | words per minute, speaking-time ratio, pause count and mean/max pause length from word timestamps, filler rate, self-repetition rate | organisation, linking, idea development |
| Lexical Resource | type-token ratio on a length-normalised window, repeated-word list, CEFR distribution of vocabulary | precision, collocation, idiom, appropriateness |
| Grammatical Range and Accuracy | sentence length distribution, clause-complexity heuristics | error list with corrections, range of structures |
| Pronunciation | **only** acoustic scores from the PronunciationAssessmentProvider | none (the LLM does not score pronunciation) |

Rules
- Pronunciation band is derived from acoustic assessment output. If no acoustic provider is configured, or it does not support the locale, the pronunciation criterion is `not_assessed`. The overall band is then computed from three criteria and labelled "estimated from 3 of 4 criteria".
- Provider scores (for example 0-100 accuracy) are mapped to bands by a documented, versioned mapping table. That mapping is an engineering approximation until calibrated against human-rated samples, and the report states this.
- Transcript-based criteria depend on STT accuracy, and accented speech may be mis-transcribed. The report shows a transcript confidence note when STT word confidence is low, and the learner can correct the transcript and re-run evaluation.
- Every evaluation row stores `rubric_version`, `scoring_method`, `prompt_version`, `model`, and `signals` (JSON). Analytics only trends scores sharing `rubric_version` and `scoring_method`.
- Overall band is the mean of available criterion bands rounded to the nearest 0.5, which follows the published convention for IELTS Speaking. Output bands are clamped to 0-9 in 0.5 steps.
- Calibration against qualified human raters follows [CALIBRATION.md](CALIBRATION.md). Human scores are stored in separate tables and never mixed with AI scores. Until the acceptance criteria there are met, every score carries the label **"AI-generated practice estimate — not an official IELTS score."** (`score_label` in every evaluation response).
- Accent: the pronunciation assessment is locale-driven. Capability (`phoneme`, `word`, `none`) is recorded per evaluation. If the learner prefers en-GB and en-GB phoneme data is unavailable, word-level feedback is labelled en-GB and any phoneme feedback comes from the en-US model and is labelled so. Valid accent variants are not counted as errors (PROVIDERS.md section 7).

### 7a. As built in Phase 4

What the evaluation actually does, so this document and the code agree.

- **Measured signals** (`app/core/speech_signals.py`): speaking rate, pause counts and lengths, filler and repetition counts, and speech-recognition confidence from word timings; word variety (MATTR) from the text; sentence length and subordinator counts as a rough guide to structure. The answers of a test are joined end to end before measuring, so the examiner's turn is never counted as a pause. Anything that needs timings is `null` when the provider sent none, and is never estimated. The CEFR vocabulary distribution listed in the table above is **not built**.
- **Model judgement:** one call per test on the `quality` tier. Each criterion gets a half-band score, a summary, a confidence and at least two quotes. The prompt gives short paraphrased descriptions of what bands 5 to 8 look like for each criterion. They are my own wording and are not the official IELTS descriptors.
- **Verification** (`app/ai/evaluation.py`): every quote must appear in what the learner said (case, punctuation and spacing ignored, at least three words, questions excluded). Quotes that fail are dropped. If a criterion is left with fewer than two, the model is asked once more with the failures listed. A second failure rejects the evaluation, no score is shown, and the allowance is given back. Grammar and vocabulary examples are checked the same way and dropped if not said.
- **Overall band:** computed by code from the assessed criteria (`overall_band()`), rounded to a half band, with the basis stored (`3_of_4`). Pronunciation is `not_assessed` and has no band.
- **Too little speech:** under 3 answers or 100 words, no model call is made and no score is produced.
- **Stored with every result:** `rubric_version`, `scoring_method`, `prompt_version`, provider, model and the signals.
- **Not built:** conversion of acoustic pronunciation scores to bands, the learner correcting a transcript and re-running, and the calibration tooling (tables, import, blind rating data, metrics). **The bands have not been compared with ratings from a qualified examiner**, and every report says so.

Differences from section 9 below: transcription happens in the report job after each answer is stored, not before the next question, because the questions are fixed in advance and nothing needs the previous transcript. No follow-up questions are generated by the model. Idle time of 10 minutes ends a test, and only answers and the learner pressing "start speaking" count as activity.

## 8. Real-time voice pipeline (tutor and exam)

**[Decision, owner]** Delivery order: standard recording and transcription workflows come first (exam in Phase 4, turn-based tutor in Phase 5). The streaming pipeline below is built afterwards as a **separate real-time module** once the exam workflow is stable. Turn-based tutor interactions use the same service layer (STT, LLM, TTS interfaces), so the streaming module adds a transport and does not replace the logic.

**[Decision]** For the streaming module: backend-mediated WebSocket, not browser-direct provider connections.

```mermaid
sequenceDiagram
  participant C as Browser
  participant A as FastAPI WS
  participant S as STT stream
  participant L as LLM stream
  participant T as TTS stream
  C->>A: connect /ws/tutor/{session_id}?ticket=... (one-time ticket)
  C->>A: audio frames (16 kHz PCM or Opus chunks)
  A->>S: forward frames
  S-->>A: interim + final transcripts
  A-->>C: transcript events
  Note over A: end-of-turn = final transcript + silence window (configurable, default longer for learners)
  A->>L: history + turn
  L-->>A: token stream
  A->>T: sentence-sized chunks
  T-->>A: audio chunks
  A-->>C: audio chunks + text events
  C->>A: barge-in (user starts speaking)
  A->>T: cancel
```

Why backend-mediated: it keeps keys server-side, gives us exact usage metering and quota enforcement, writes transcripts and recordings to our database, works with any provider combination, and keeps one code path for the exam and tutor. The cost is latency from an extra hop and our having to run the pipeline. A provider-native realtime API (WebRTC with ephemeral tokens) can be added later as another `VoiceSessionProvider` if measured latency demands it.

Details
- WebSocket auth: the client requests a one-time ticket (`POST /tutor/sessions/{id}/ticket`, 60 s TTL, stored in Redis, bound to user and session). The WS URL carries the ticket, not the JWT, so tokens never appear in logs.
- Turn-taking: the tutor waits for a silence window after a final transcript before responding, and the window is a per-level setting, because learners pause more. The client can also send an explicit "I'm done" signal.
- Latency budget (p50 target, to be measured): STT finalisation 400 ms, LLM first token 700 ms, TTS first audio 400 ms, network 300 ms.
- Full-session audio is saved server-side as chunks and assembled on session end for storage and later pronunciation assessment.
- Reconnect: session state lives in Redis and Postgres, so a dropped socket can resume the same session. The exam resumes with the same server-side deadlines.
- Fallback when the microphone is denied or MediaRecorder is unsupported: a clear message and, for the tutor only, a text input mode. The IELTS exam requires audio for the speaking and pronunciation criteria, so without a microphone the user cannot take the mock test, and the app says so.

## 9. IELTS exam state machine

States: `created -> part1 -> part2_prep -> part2_speaking -> part3 -> processing -> completed | failed | abandoned`.

- The server stores `phase`, `phase_started_at`, `phase_deadline_at`. Transitions are validated server-side (no skipping, no going back).
- Part 1 and Part 3 questions are produced one at a time. Next-question generation runs after the previous answer's transcript is final. Unasked questions are never serialized to the client.
- Part 2: server starts the 60 s preparation clock, then the 120 s speaking clock. At the deadline the server finalises the turn even if the client is silent or offline.
- Anti-repetition: question selection excludes items in the user's `ielts_questions` history and de-duplicates semantically similar generated follow-ups via a normalised comparison plus the LLM's instructions.
- Completion enqueues a Celery job: assemble full audio, run pronunciation assessment, compute fluency signals, run the LLM evaluation, validate, persist, snapshot progress. The client polls `GET /ielts/tests/{id}/report` (status `processing|ready|failed`).
- Quota is consumed when the test starts, and refunded automatically if it fails for a provider reason.

## 10. Security architecture

Authentication
- Argon2id password hashing (`argon2-cffi`) with parameters stored in config and rehash-on-login when parameters change.
- Access token: JWT, 15 min, kept in memory in the SPA (not localStorage). Refresh token: opaque random value, stored hashed in the DB, rotated on every use with reuse detection (reuse revokes the whole token family), delivered as an `HttpOnly; Secure; SameSite=Lax` cookie scoped to `/api/v1/auth`.
- CSRF: refresh and logout rely on a cookie, so they require a custom header (`X-Requested-With`) plus an Origin check against the allowlist. Other endpoints use Bearer tokens and are not CSRF-prone.
- Email verification and password reset use single-use, hashed, expiring tokens. Reset responses never reveal whether an email exists. Resetting a password revokes all sessions.
- Google OAuth: authorization code flow with PKCE, state validation, verified-email requirement, account linking only on verified email match.
- Login throttling: per-IP and per-account counters in Redis with progressive delay.

Authorisation
- RBAC with `roles`, `permissions`, `user_roles`. Admin routes use a router-level dependency `require_permission("admin:...")`. The UI hiding the admin menu is cosmetic only.
- Tests assert that every route under `/admin` returns 401/403 for anonymous and ordinary users (a test enumerates the OpenAPI routes so new admin routes cannot be forgotten).

Data and uploads
- Audio upload: size limit (default 25 MB) at Nginx and application level, MIME type allowlist plus magic-byte sniffing, duration limit, no filesystem paths from user input, random object keys (`users/{uuid}/recordings/{uuid}`), private bucket, signed URLs valid for 10 minutes and issued only after an ownership check.
- Secrets: environment variables or a secret manager only. `.env` is git-ignored. `.env.example` has no real values. A CI secret scan (gitleaks) is part of the pipeline.
- Headers: HSTS, `X-Content-Type-Options`, frame denial, a restrictive CSP (the SPA is served same-origin, and `connect-src` lists only our API and storage hosts).
- Rate limiting: Redis token buckets per user and per IP, with stricter limits on auth, AI and upload endpoints.
- Webhooks: signature verification on the raw body, timestamp tolerance, idempotency table keyed by provider event ID, and handlers that are safe to replay.
- Audit log: auth events, admin actions, subscription changes, data deletions, role changes. Append-only at the application level.

Privacy
- Per-user deletion of recordings, transcripts, and the full account, with storage objects removed by a background job. Retention setting per user and a scheduled purge task. No training use of user data.

## 11. Payments

**As built in Phase 8** (full detail in [PAYMENTS.md](PAYMENTS.md)). The interface is in `app/payments/interfaces.py`: `create_checkout`, `parse_webhook` (verifies the signature on the raw body, then returns one normalised `PaymentEvent` or `None`), `cancel_at_period_end` and `create_portal_session`. The subscription rules are a pure state machine (`app/core/subscription.py`), applied by `SubscriptionService`, so a gateway can be added or replaced without touching them.

- Stripe is the only gateway built (hosted Checkout, customer portal, subscriptions). It has not been run against Stripe.
- No Bangladesh gateway is built or chosen. Local payments are prepaid fixed-term passes bought outside the app and approved by an admin. They use the same `subscriptions` model (`provider = manual`, `auto_renew = false`).
- Entitlements derive only from the subscription row, which changes only through a verified webhook, an admin's approval of a manual payment, or the expiry sweep. The success redirect page waits for the server and never grants access itself.
- Failed payment: `past_due` with a grace period (default 5 days). The plan turns off at the end of grace. A late successful payment turns it back on. The record is not closed by the sweep (see PAYMENTS.md section 5).
- Reminder emails are not built.

## 12. Background jobs (Celery)

| Queue | Tasks |
|---|---|
| `default` | emails, notifications, achievement checks |
| `audio` | audio assembly, transcoding, pronunciation assessment |
| `reports` | exam and tutor evaluation, study plan generation |
| `priority` | same task types for Premium users |
| `beat` (scheduled) | retention purge, daily challenge generation, analytics snapshots, quota reconciliation, subscription expiry sweep, practice reminders |

Tasks are idempotent and keyed by entity ID, retried with backoff, with dead-letter logging. Task status is stored on the entity (`processing|ready|failed`), not inferred from the broker.

## 13. Frontend architecture

```
frontend/src/
  components/    # reusable UI: Button, FormField, Modal, Toast, Spinner, EmptyState, ErrorState, ConfirmDialog, Chart wrappers
  layouts/       # PublicLayout, AppLayout (sidebar), AdminLayout
  pages/         # thin route components for public pages
  features/<x>/  # pages, components, hooks, api for each module
  services/      # apiClient (Axios instance, auth refresh interceptor, error normalisation)
  context/       # AuthContext, ToastContext
  hooks/         # useRecorder, useCountdown (server-time offset aware), useMediaPermission
  styles/        # tokens.css (design variables), base.css, per-component CSS files
  utils/
```

- Routing: public routes, an authenticated `AppLayout` tree, and a lazy-loaded admin tree guarded by role (UI guard only).
- API client: one Axios instance, base URL from `VITE_API_BASE_URL`, automatic single-flight token refresh on 401, normalized error object `{code, message, details, requestId}`.
- Bootstrap 5 is the base. Brand tokens (navy, indigo, teal) are overridden through CSS variables in `styles/tokens.css`. Fonts: Inter for body, Manrope for headings. No Tailwind.
- Audio: `MediaRecorder` for capture, with a feature check and typed error states (`denied`, `no_device`, `unsupported`, `interrupted`). Streaming sessions use an `AudioWorklet` to send PCM frames.
- Timers show server time: the client calls a time-sync endpoint and corrects for offset. At zero the client waits for the server's phase event instead of deciding by itself.
- Every data view implements loading, empty, and error states through shared components.

## 14. API conventions

- Prefix `/api/v1`. JSON. Snake_case fields.
- Errors: `{"error": {"code": "quota_exceeded", "message": "...", "details": {...}, "request_id": "..."}}` with correct status codes (400 validation, 401, 403, 404, 409, 422, 429, 402 for plan-required, 5xx).
- Pagination: `?page=1&page_size=20` returning `{items, total, page, page_size}`. Cursor pagination for history lists that can grow large.
- Idempotency: `Idempotency-Key` header supported on checkout and test start.
- OpenAPI is generated by FastAPI. `docs/API.md` is maintained from it.
- Webhooks live under `/api/v1/webhooks/{provider}` and are exempt from auth but require a valid signature.

## 15. Deployment

- Images: `backend` (API and Celery share one image with different commands), `frontend` (multi-stage build, static assets served by Nginx).
- Compose services: `postgres`, `redis`, `minio` (dev), `api`, `worker`, `beat`, `nginx`, `frontend` (dev only).
- Environments: `development`, `staging`, `production`, chosen with `APP_ENV`. Settings are validated at startup. Production refuses to boot with the default secret, with debug enabled, or with dev-fallback providers enabled.
- Migrations: Alembic run as a separate one-shot step before the new API version starts. CI checks that the model metadata matches the migration head (no drift).
- Observability: JSON logs with `request_id` and `user_id` (no PII beyond ID), `/health/live` and `/health/ready` (checks DB, Redis, storage), Prometheus-format metrics endpoint (restricted at Nginx), Sentry-compatible error reporting enabled by DSN. Metrics: request latency, AI latency per provider, token and audio-second usage, queue depth, webhook failures.
- Backups: nightly `pg_dump` to separate storage with 30-day retention, plus a documented, tested restore procedure. Object storage versioning for recordings is off by default (privacy), and on for exports.
- **[Decision, owner]** Initial hosting is a single Ubuntu VM running Docker Compose with Nginx. No Kubernetes at the MVP stage. Components stay portable (12-factor configuration, stateless API and workers, external object storage and database volumes) so a later move to managed containers or a managed database is a configuration change.
- Staging and production are separate stacks with separate env files, databases, buckets, domains and provider credentials (`.env.staging`, `.env.production`, both uncommitted, with `.env.example` as the template). Compose uses a base file plus `docker-compose.dev.yml` (development) and `docker-compose.prod.yml` (staging and production, selected by `ENV=staging|production`, which picks the env file and the Compose project name). One production overlay serves both environments because they differ only by configuration, so they cannot drift apart.
- HTTPS: Nginx terminates TLS with Let's Encrypt certificates (certbot with automatic renewal). HTTP redirects to HTTPS, and HSTS is enabled in staging and production.
- Object storage: any S3-compatible service. MinIO runs in development only. Production uses an external S3-compatible service (recommended) so recordings survive loss of the VM. The bucket is private.
- Persistent volumes for PostgreSQL and Redis (AOF). Database backups are automated and copied off the VM. Restore is rehearsed before launch.
- Secrets: env files with mode 600 owned by the deploy user, never in the repository or images. Rotation procedure documented in `DEPLOYMENT.md`.
- Monitoring: health checks in Compose, uptime monitoring against `/health/ready`, log rotation, disk and memory alerts on the VM, and error reporting by DSN.

## 16. Key trade-offs

| Decision | Chosen | Rejected | Reason |
|---|---|---|---|
| Voice transport | Backend WebSocket | Browser-to-provider WebRTC | Metering, quota, persistence, provider portability. Costs some latency. |
| Admin app | Same SPA, separate layout | Separate repo/app | One toolchain, shared components. Security is enforced on the API. |
| Pronunciation score | Dedicated acoustic provider | LLM or STT-confidence | Requirement, and the only defensible method. |
| Quota store | PostgreSQL atomic conditional update | Redis counters | One source of truth, no reconciliation drift, adequate at MVP scale. Redis may cache entitlement lookups only. |
| Scores in analytics | Trend only comparable versions | Single continuous line | Prevents false improvement claims. |
| Async ORM | SQLAlchemy async | Sync with threadpool | Many concurrent long-lived connections. More care needed in tests and migrations. |
