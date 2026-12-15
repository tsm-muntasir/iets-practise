# API Reference (Phases 1 and 2)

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

## Admin

All admin routes need a database-granted permission. Anonymous callers get `401`, authenticated users without the permission get `403`. A test enumerates every `/admin` route so a new one cannot ship without a guard.

| Method and path | Permission | Notes |
|---|---|---|
| `GET /admin/users` | `admin:users:read` | Paginated. Filters: `q` (email or name, literal match), `status` |
| `GET /admin/system/providers` | `admin:system:read` | State of each AI and speech provider: `configured`, `not_configured` (with the names of missing settings, never values), `disabled`, `dev_fallback` |

## Background jobs

`accounts.purge` (Celery beat, hourly) permanently deletes accounts whose grace period has ended, and removes login sessions that expired more than 30 days ago and one-time tokens more than 7 days after use or expiry.

## Not built yet

Listed in the roadmap: IELTS tests, speaking, tutor, pronunciation, vocabulary, analytics, subscriptions, usage allowances, remaining admin routes.
