# API Reference (Phases 1 to 7)

Base path `/api/v1`. JSON in, JSON out. In development, interactive docs are served at `/api/docs` (disabled in staging and production). This file lists what exists today. It is updated whenever endpoints change.

## Conventions

**Authentication.** Send `Authorization: Bearer <access_token>`. Access tokens last 15 minutes. The refresh token is an `HttpOnly` cookie named `sm_refresh`, scoped to `/api/v1/auth`, and is never returned in a response body.

**CSRF.** `POST /auth/refresh` and `POST /auth/logout` use the cookie, so they require the header `X-Requested-With: XMLHttpRequest`, and the `Origin` header (if present) must be in `CORS_ORIGINS`.

**Errors.** Every error has the same shape:

```json
{ "error": { "code": "invalid_credentials", "message": "Incorrect email or password.", "details": {}, "request_id": "9f2c..." } }
```

Validation failures use status 422 with `code: "validation_error"` and `details.fields: [{field, message, type}]`. Submitted values are never echoed back.

**Request IDs.** Every response carries `X-Request-ID`. A client may send its own (8-64 characters of `A-Za-z0-9._-`).

**Rate limits.** Exceeding a limit returns `429`, `code: "rate_limited"`, and a `Retry-After` header. Defaults (configurable in `app/core/config.py`): login 30 per 10 min per IP and 6 per 15 min per account; registration 10 per hour per IP; email-based flows 10 per hour per IP and 3 per hour per account; authenticated API calls 300 per minute per user.

**Pagination.** `?page=1&page_size=20` (`page_size` at most 100). Responses: `{items, total, page, page_size}`.

## Health (no prefix)

| Method and path | Auth | Purpose |
|---|---|---|
| `GET /health/live` | none | Process is running. Used by container health checks |
| `GET /health/ready` | none | Database and Redis reachable. `503` with per-check status if not |

## Auth

| Method and path | Auth | Notes |
|---|---|---|
| `POST /auth/register` | none | Body: `email, password, full_name, accept_terms, confirm_age`. Always `202` with the same message, whether or not the email exists (existing owners get an email instead). `422` codes: `weak_password`, `terms_required`, `age_required` |
| `POST /auth/login` | none | Body: `email, password`. Returns `{access_token, token_type, expires_at}` and sets the refresh cookie. `401 invalid_credentials` (identical for unknown email and wrong password), `403 account_suspended`, `429` |
| `POST /auth/refresh` | cookie + CSRF header | Rotates the refresh token and returns a new access token. `401 invalid_refresh`, `401 session_revoked` (a used token was presented again, so the whole login is revoked), `409 refresh_in_progress` (another tab refreshed a moment ago, retry) |
| `POST /auth/logout` | cookie + CSRF header | Revokes the refresh token. `204` |
| `POST /auth/logout-all` | bearer | Revokes every session of the user. `204` |
| `POST /auth/verify-email` | none | Body: `{token}`. Single use. `400 invalid_token` |
| `POST /auth/resend-verification` | bearer | `202` |
| `POST /auth/forgot-password` | none | Body: `{email}`. Always `202` |
| `POST /auth/reset-password` | none | Body: `{token, new_password}`. Single use. Revokes all sessions. `400 invalid_token`, `422 weak_password` |
| `GET /auth/me` | bearer | Same body as `GET /users/me` |
| `GET /auth/sessions` | bearer | Active sessions with `current` flag. No token material |
| `DELETE /auth/sessions/{id}` | bearer | `204`. `404` if the session is not yours |
| `POST /auth/change-password` | bearer | Body: `{current_password, new_password}`. Ends every other login session and keeps this one, then emails a notice. Lives under `/auth` because only that path receives the refresh cookie, which is how the server knows which session is current. `401 invalid_password`, `400 no_password` (Google-only account), `422 weak_password` |
| `POST /auth/cancel-deletion` | none | Body: `{token}` from the deletion email. Restores an account that is pending deletion. Single use. `400 invalid_token`, `400 not_pending` |
| `POST /auth/google/start` | none | Body: `{accept_terms, confirm_age}` (only used if a new account is created). Returns `{authorization_url}`. `503 oauth_not_configured` |
| `POST /auth/google/callback` | none | Body: `{code, state}`. Same response as login. Errors: `oauth_invalid_state`, `oauth_email_unverified`, `consent_required` (422), `oauth_unavailable` (502) |

## Users

| Method and path | Auth | Notes |
|---|---|---|
| `GET /users/me` | bearer | Account (`has_password` is false for Google-only accounts), profile, preferences, goals, roles, `onboarding_completed` |
| `PATCH /users/me` | bearer | Any of `full_name, native_language, country, timezone, current_level, ielts_status, ielts_module, target_band, exam_date, daily_minutes`. Unknown fields are ignored. Email, status and roles cannot be changed here |
| `PUT /users/me/onboarding` | bearer | Body: `native_language, current_level, ielts_status, ielts_module?, target_band?, exam_date?, daily_minutes, goals[], full_name?, timezone?`. `target_band` is in 0.5 steps from 0 to 9. `daily_minutes` is one of 5, 10, 15, 30, 60. `ielts_module` and `target_band` are required when `ielts_status` is `preparing` or `booked`. `exam_date` may not be in the past. Replaces the goal list |
| `GET /usage/allowances` | bearer | What the user may still use, from the same function that enforces the limits. Per feature (`speaking_seconds`, `mock_tests`, `ai_text_requests`): `limit`, `used`, `remaining`, `unit`, `resets_at` (UTC), and `warning` (`near_limit` from 80 percent, `exhausted` at 100). Daily allowances reset at UTC midnight, mock tests at the end of the billing period (paid) or the UTC calendar month (Free) |
| `GET /users/me/plan` | bearer | The user's plan and resolved entitlements: plan, then any admin override, then global caps. Free unless a live subscription exists |
| `POST /users/me/export` | bearer | Returns the user's personal data as a JSON download (`Content-Disposition: attachment`, `no-store`). Rate limited. Excludes password hashes and token values |
| `POST /users/me/delete-request` | bearer | Body: `{password, confirm: true}`. The password is required when the account has one (`has_password` in `/users/me`). Marks the account `pending_deletion`, ends all sessions, emails a cancel link. Returns `{scheduled_for, grace_days}`. `401 invalid_password`, `422 confirmation_required` |
| `GET /users/me/preferences` | bearer | `accent` (`en-GB`/`en-US`), `tts_voice`, `feedback_mode`, `recording_retention_days` (0-365), `email_reminders`, `reminder_time` |
| `PATCH /users/me/preferences` | bearer | Same fields |

## Public

| Method and path | Auth | Notes |
|---|---|---|
| `GET /plans` | none | Active plans with their limits, and prices if an admin has added any. `payments_enabled` is false until payments exist. Limits come from the database, so the pricing page cannot disagree with what is enforced |
| `POST /contact` | none | Body: `{name, email, message (10-2000 chars), website}`. `website` is a honeypot and must be empty. Emails `SUPPORT_EMAIL` with Reply-To set to the sender. The subject is fixed, so user text cannot inject headers. `503 contact_unavailable` when `SUPPORT_EMAIL` is empty. Rate limited per IP |

## Subscriptions and payments (Phase 8)

Payments are off unless `PAYMENTS_ENABLED=true`. Card payments also need both Stripe secrets. See [PAYMENTS.md](PAYMENTS.md).

| Method and path | Auth | Notes |
|---|---|---|
| `GET /subscriptions/current` | bearer | `payments_enabled`, `card_payments_available`, `manual_payments_available`, the live `subscription` (status, provider, `kind`, plan, `current_period_end`, `cancel_at_period_end`, `grace_until`, `grants_access`), the `open_manual_order` and the owner's `manual_payment_instructions` (only while payments are on) |
| `GET /subscriptions/payments` | bearer | The learner's payments, newest first. Manual payments show the reference and the transaction ID. Card payments link to Stripe's invoice |
| `POST /subscriptions/checkout` | verified | Body `{plan_code, interval: month\|year}`. Returns `{url}` of Stripe's hosted page. Grants nothing. `503 payments_unavailable`, `404 price_not_found`, `409 already_subscribed`, `502 payment_provider_error` (never repeats Stripe's message) |
| `POST /subscriptions/portal` | bearer | Returns `{url}` of Stripe's customer portal. `404 no_billing_account` |
| `POST /subscriptions/cancel` | bearer | Card subscriptions: cancel at the end of the paid period. `409 pass_cannot_be_canceled` for a prepaid pass, `404 no_subscription` |
| `POST /subscriptions/manual-orders` | verified | Body `{plan_code, duration_days}`. `201` with the order and its reference. `503` until payments are on and the instructions are written. `409 order_already_open`, `already_subscribed`, `different_pass_active` |
| `POST /subscriptions/manual-orders/{id}/submit` | bearer | Body `{transaction_id}` (4 to 60 letters, digits, `.`, `_`, `-`; stored upper-case). Moves the order to `pending_review`. `409 transaction_already_used`, `order_not_open`. Another learner's order is `404` |
| `POST /subscriptions/manual-orders/{id}/withdraw` | bearer | Closes an order not yet sent for review |
| `POST /webhooks/stripe` | signature | Stripe only. Raw body, `Stripe-Signature` header. `400 invalid_signature` (nothing stored), `200 {status}` (`subscription_created`, `payment_succeeded`, `duplicate`, `ignored`, `unknown_price`, ...), `500 webhook_retry` when an event arrived ahead of its subscription so Stripe delivers it again, `503` when Stripe is not configured, `429`, `413` |

## Admin

All admin routes need a database-granted permission. Anonymous callers get `401`, authenticated users without the permission get `403`. A test enumerates every `/admin` route so a new one cannot ship without a guard.

| Method and path | Permission | Notes |
|---|---|---|
| `GET /admin/users` | `admin:users:read` | Paginated. Filters: `q` (email or name, literal match), `status` |
| `POST /admin/system/providers/llm/test` | `admin:system:write` | One tiny real call through the gateway, to confirm a key and model name work. Costs a few tokens, is logged, and is charged to nobody. Returns `{ok, provider, model, latency_ms, input_tokens, output_tokens, attempts, dev_fallback}` or `{ok: false, error_code, message}`. The message never contains the vendor's own error text |
| `GET /admin/ai-usage?days=30` | `admin:system:read` | Calls, tokens and cost for the window, grouped by provider and model, feature, status and day, plus the failure rate. Cost sums only calls whose price was known, and `calls_with_unknown_cost` says how many were not |
| `GET /admin/system/ai-pricing` | `admin:system:read` | The price table (USD per million tokens). Warns when empty |
| `PUT /admin/system/ai-pricing` | `admin:system:write` | Replace the price table. Validated, audit-logged. `422 invalid_pricing` |
| `GET /admin/costs?days=30` | `admin:system:read` | The cost model: per feature and capability, calls, tokens, audio seconds, characters, known language-model cost, estimated speech cost and calls with an unknown cost. Also the mock-test cost (an average only when every call in it has a price). Unknown is never zero |
| `GET /admin/system/speech-pricing` | `admin:system:read` | Speech prices: speech to text in USD per audio minute, text to speech in USD per million characters, each with a start date |
| `PUT /admin/system/speech-pricing` | `admin:system:write` | Replace the speech prices. Validated, audit-logged. `422 invalid_pricing` |
| `GET /admin/system/manual-payment-instructions` | `admin:payments:read` | The text shown to learners who order a prepaid pass |
| `PUT /admin/system/manual-payment-instructions` | `admin:system:write` | Body `{text}` (10 to 2000 characters). Audit-logged |
| `GET /admin/payments` | `admin:payments:read` | Paginated. Filters `status`, `provider`. Includes the learner's email, the reference and the transaction ID |
| `GET /admin/payments/webhook-events` | `admin:payments:read` | Gateway events, newest first. Filter `status` (`failed` ones were not applied and need a person) |
| `POST /admin/payments/{id}/approve` | `admin:payments:approve` | A manual payment in `pending_review`. Grants or extends the pass. Audit-logged. `409` if it is not reviewable, if the learner has a card subscription, or has a pass for another plan |
| `POST /admin/payments/{id}/reject` | `admin:payments:approve` | Body `{note}` (the learner sees it). Audit-logged |
| `GET /admin/system/providers` | `admin:system:read` | State of each AI and speech provider: `configured`, `not_configured` (with the names of missing settings, never values), `disabled`, `dev_fallback` |

## IELTS mock test (Phase 4)

All routes need a signed-in user. Starting a test and sending audio also need a confirmed email. Another learner's test, recording or report always answers `404 test_not_found` (or `recording_not_found`), the same as a test that does not exist.

| Route | What it does |
|---|---|
| `GET /ielts/status` | `{available, missing[], minimum_audio_ms}`. `missing` names what is not set up (`speech_recognition`, `ai_model`, `recording_storage`), never a setting or a value |
| `POST /ielts/tests` | Start a test. Body `{module, accent?}`. Takes one mock test from the allowance. 201 with the test view. 503 `exam_unavailable` (nothing charged), 402 `quota_exceeded`, 409 `test_in_progress` (`details.test_id`) |
| `GET /ielts/tests` | The learner's tests, newest first, with the estimated band and label when there is one |
| `GET /ielts/tests/{id}` | The test view. Applies any deadlines that have passed, so it is always current |
| `PATCH /ielts/tests/{id}/notes` | Part 2 notes, up to 2000 characters. 409 `wrong_phase` outside Part 2 |
| `POST /ielts/tests/{id}/speaking/start` | End preparation early and start the speaking clock |
| `PUT /ielts/tests/{id}/turns/{seq}/audio` | The recording for the current question, as the raw request body with its audio `Content-Type` |
| `POST /ielts/tests/{id}/leave` | Stop the test. No report, no refund |
| `GET /ielts/tests/{id}/report` | `status`: `not_ready`, `pending`, `processing`, `ready`, `failed` or `abandoned`. When ready: the evaluation, the signals and every question with its transcript |
| `GET` / `DELETE /ielts/tests/{id}/turns/{seq}/audio` | Play or delete one's own recording. Delete keeps the transcript and the report. 404 `recording_deleted` afterwards |

The test view holds the current question, the cue card during Part 2, progress counts, `server_time`, `phase_deadline_at` and `seconds_left`. It never holds a question that has not been asked yet. The browser draws its countdown against `server_time`, and the server alone decides when a question has run out.

| Code | Status | Meaning |
|---|---|---|
| `exam_unavailable` | 503 | Speech recognition, the AI model or recording storage is not set up, or the audio tools are down |
| `test_in_progress` | 409 | One test at a time. Enforced by a database index |
| `wrong_turn`, `already_answered`, `too_late`, `no_open_question`, `wrong_phase`, `test_finished` | 409 | The request does not fit the state of the test. `too_late` means the question ran out of time and was skipped |
| `audio_invalid` | 415 | Not a supported audio type, or the bytes are not the type they claim to be |
| `audio_empty`, `audio_too_short`, `audio_too_long`, `audio_unreadable` | 422 | Checked from the file itself. The client's claimed duration is never used |
| `audio_too_large` | 413 | Over `MAX_AUDIO_BYTES` |

## AI speaking tutor (Phase 5)

All routes need a signed-in user. Starting a conversation and sending a turn also need a confirmed email. Another learner's conversation always answers `404 tutor_session_not_found`, the same as one that does not exist.

| Route | What it does |
|---|---|
| `GET /tutor/status` | `{available, voice_input, voice_output, missing[], max_turns, max_text_chars}`. Typing needs the AI model. Speaking also needs speech recognition. Replies read aloud need a voice |
| `GET /tutor/modes` | The nine modes: casual, daily, academic, business, job_interview, ielts, travel, debate, storytelling |
| `POST /tutor/sessions` | Start. Body `{mode, topic?, feedback_mode?, level?, accent?}`. Anything left out comes from the learner's profile and preferences. Returns the conversation with the tutor's opening message. Takes one AI text request |
| `GET /tutor/sessions`, `GET /tutor/sessions/{id}` | History, and one conversation with all its messages |
| `POST /tutor/sessions/{id}/turns/text` | A typed turn, `{text}` up to 1000 characters. Takes one AI text request |
| `PUT /tutor/sessions/{id}/turns/audio` | A spoken turn, as the raw request body with its audio `Content-Type`, up to 120 seconds. Takes the measured seconds from the daily speaking allowance |
| `POST /tutor/sessions/{id}/end` | End the conversation. With 3 or more turns, written feedback is prepared in the background |
| `GET /tutor/sessions/{id}/report` | `status` of the feedback (`none`, `pending`, `processing`, `ready`, `failed`) and, when ready, the feedback itself |
| `GET /tutor/sessions/{id}/messages/{seq}/speech` | A tutor reply as audio (MP3). Rate limited. 503 when no voice is set up |
| `DELETE /tutor/sessions/{id}` | Delete the conversation, its transcripts and its feedback |

| Code | Status | Meaning |
|---|---|---|
| `tutor_unavailable` | 503 | The AI model is not set up, speech recognition is not set up (for a spoken turn), no voice is set up (for speech), or the audio tools are down |
| `too_many_sessions` | 409 | The plan's `max_concurrent_sessions` is reached. `details.session_ids` names the open ones |
| `session_ended`, `turn_limit`, `turn_in_progress` | 409 | The conversation has ended, has had 40 turns, or another turn arrived at the same moment |
| `empty_message`, `message_too_long`, `no_speech` | 422 | Checked before or right after the model or speech recognition |
| `audio_*` | 413, 415, 422 | Same checks as the mock test: type, real container, size, measured length |

## Vocabulary, grammar coach and daily practice (Phase 6)

All routes need a signed-in user, and every row belongs to one learner. Another learner's word or exercise answers `404`.

| Route | What it does |
|---|---|
| `GET /vocabulary/words` | The notebook, with counts by status and how many are due. Optional `?status=new\|learning\|learned` |
| `POST /vocabulary/words` | Save `{word, definition?, example?, source?}`. 409 `word_exists` (any case) or `notebook_full` (the plan's `vocabulary_notebook_limit`) |
| `PATCH` / `DELETE /vocabulary/words/{id}` | Edit the meaning and example, or delete the word and its review history |
| `GET /vocabulary/review` | Words due now, oldest first (up to 20) and the total due |
| `POST /vocabulary/words/{id}/review` | `{quality: 0-5}`. Reschedules by SM-2 and records the review |
| `GET /vocabulary/quiz`, `POST /vocabulary/quiz/answer` | Match words to meanings using the learner's own words. 409 `not_enough_words` below four with meanings |
| `POST /vocabulary/suggest` | An AI-written meaning and example for a word, labelled `ai_generated`. Takes one AI text request |
| `GET /grammar/patterns` | The learner's mistakes grouped by kind, most frequent first, with `repeated` and up to three recent examples |
| `GET /grammar/mistakes` | Individual mistakes, optional `?category=` |
| `POST /grammar/exercises` | Five multiple-choice questions built from the learner's own mistakes of one kind. The answers are not in the reply. Takes one AI text request. 409 `no_mistakes_yet` |
| `POST /grammar/exercises/{id}/submit` | `{answers: [index, ...]}`. Returns the score and, per question, the right answer and why. 409 `already_completed` |
| `GET /practice/today` | The streak and today's plan. Each task carries the fact that put it there, and an estimated time |

## Analytics (Phase 7)

All routes need a signed-in user and are limited to the days the learner's plan allows (`history_days`: 7 on Free, no limit on Pro and Premium). Days are the learner's own calendar days, in the time zone of their profile. Every response keeps **measured** values (counts, minutes, words per minute) in a `measured` section and **estimated** values (bands) in an `estimated` section, and the estimated section always carries the score label. Nothing is stored: each answer is worked out from the sessions, evaluations, reviews and mistakes on request.

| Route | What it does |
|---|---|
| `GET /analytics/overview` | Streak, totals, the latest estimated band and its criteria, progress to the target band, and up to four recommendations, each with the fact behind it |
| `GET /analytics/progress?weeks=12` | Weekly measured series (minutes, days practised, sessions, words, reviews, mistakes, notebook size), words per minute per mock test, and the estimated bands as **separate series for each scoring method** |
| `GET /analytics/report/weekly?week=YYYY-MM-DD` | The week (Monday to Sunday) containing that day, or this week, with the week before and the change |
| `GET /analytics/report/monthly?month=YYYY-MM` | The same for a calendar month. 422 `invalid_month` for anything else |
| `GET /analytics/history?kind=&offset=&limit=` | Finished mock tests and tutor conversations, newest first, with the estimated band of each mock test |
| `GET /analytics/compare?first=&second=` | Two mock tests side by side. Bands are compared only if both were scored by the same rubric version and scoring method, otherwise `estimated.comparable` is false, with the reason and no numbers. Measured changes are always given. 404 `test_not_found`, 422 `same_test`, 403 `history_limited` |

## Background jobs

`ielts.evaluate` (queued when a test finishes) transcribes each answer, measures the transcript, runs the evaluation and saves the report. It retries with a growing delay when a provider is struggling, and after the last attempt it marks the report failed and gives the allowance back. `tutor.report` (queued when a conversation of 3 or more turns ends) writes the end-of-session feedback and retries like `ielts.evaluate`. `tutor.sweep` (beat, every five minutes) ends conversations idle for 30 minutes, queues feedback that was never queued, and resets stuck jobs. `ielts.sweep` (beat, every two minutes) moves on tests nobody is looking at, queues reports that were never queued, and deletes recordings past their retention date.

`billing.sweep` (Celery beat, hourly) ends prepaid passes and canceled subscriptions whose paid period is over. It never closes a card subscription that is only late: the gateway may still renew it.

`accounts.purge` (Celery beat, hourly) permanently deletes accounts whose grace period has ended, and removes login sessions that expired more than 30 days ago and one-time tokens more than 7 days after use or expiry.

## Error codes added in Phase 3

| Code | Status | Meaning |
|---|---|---|
| `quota_exceeded` | 402 | Allowance used up. `details` has `feature`, `limit`, `used`, `remaining`, `resets_at`, `plan` |
| `cost_ceiling_reached` | 402 | The user's monthly AI cost ceiling was reached (only active when a ceiling and prices are set) |
| `ai_not_configured` | 503 | No provider is configured for this feature |
| `ai_unavailable` | 503 | The provider is down, slow, rate limiting, rejecting our key or out of credit. The reason is in the usage log, never in the response. `Retry-After` is set when known |
| `ai_output_invalid` | 502 | The model did not return a usable answer after one repair attempt |
| `ai_refused` | 422 | The model declined |

## Not built yet

Listed in the roadmap: the pronunciation lab, promo codes, a Bangladesh payment gateway, remaining admin routes.
