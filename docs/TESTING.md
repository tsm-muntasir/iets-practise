# Testing

This file states what is tested, how to run it, and which results have actually been observed. A test that has never run is listed as such.

## How to run

| What | Command | Needs |
|---|---|---|
| Backend, all | `cd backend && pytest -q` | Python 3.11, `pip install -r requirements-dev.txt`. Integration tests also need `TEST_DATABASE_URL=postgresql+asyncpg://user:pw@host/db` pointing at a **throwaway** database: the run drops and recreates its schema |
| Backend, pure logic only | `cd backend && pytest tests/unit -q` | Python 3.11 and `pytest` only |
| Frontend | `cd frontend && npm install && npm run typecheck && npm run lint && npm test` | Node 20 or newer |
| Everything in CI | see `.github/workflows/ci.yml` | GitHub Actions |

Without `TEST_DATABASE_URL`, database tests are **skipped, not passed**, and the pytest summary says so. SQLite is not used because the schema depends on `citext`, JSONB, partial unique indexes and check constraints.

## Phase 1 test inventory

**Backend unit tests** (`tests/unit`, no services needed): tokens and PKCE (RFC 7636 test vector), password policy, sliding-window rate limiting and one-time key store, refresh-token rotation decisions (valid, expired, reuse, race window), plan entitlements (validation, override and cap resolution, the owner-approved limits), quota periods (UTC day, month rollover, timezone cannot change the period) and allowance warnings, provider configuration status (including "never reveal secret values" and "dev fallback refused in production"), retry with backoff and circuit breaker, half-band rounding and overall-band arithmetic, JSON log redaction.

**Backend integration tests** (`tests/integration`, need PostgreSQL):
- `test_auth_flow`: registration, verification (single use, expiry, supersession), login, indistinguishable failures, per-account rate limit, expired and forged tokens, suspended accounts, refresh rotation, reuse revokes the whole family, concurrent-refresh race does not, CSRF header and origin checks, logout and logout-all, session list and ownership (another user's session returns 404), password reset (single use, weak password does not burn the link, revokes sessions), audit events, security headers and request IDs, no-cache on auth responses.
- `test_profile_and_onboarding`: defaults, all onboarding fields persist, validation matrix (invalid band, minutes, goals, level, past exam date, timezone, missing IELTS fields), privileged fields cannot be set through the profile endpoint, preferences bounds, users see only their own data.
- `test_rbac`: anonymous and ordinary users are refused on every admin route (routes are enumerated automatically), role grants and revocations take effect immediately, permissions are granular per role, provider status never reveals values.
- `test_google_oauth`: PKCE URL, state is single use, code exchange sends the verifier, consent required for new accounts, unverified Google email refused, Google rejection and outage, account linking rules including pre-hijack protection. Google's endpoints are mocked, so these tests prove our flow and **not** that Google accepts our credentials.
- `test_database_schema`: models and migrations match (`alembic check`), seed data and its validity against the application schema, case-insensitive unique email, cascade and retention rules on user deletion, check constraints, quota counter constraints, one live subscription per user, price shape, webhook idempotency key.

**Frontend** (Vitest and Testing Library): validation rules, error normalisation, safe redirects, auth message mapping, token manager (single-flight refresh, race retry, session-ended handling, memory-only storage), login and registration pages (validation, focus management, server errors, network errors, consent), route guards, auth context (restore, expiry, sign-out).

## Observed results (honest status)

| Suite | Result | Where it ran |
|---|---|---|
| Backend unit tests (70) | **70 passed** | Build sandbox, Python 3.11 |
| Frontend pure-logic tests (40: validation, errors, redirects, messages, token manager) | **40 passed**, and strict `tsc` type-check clean | Build sandbox, Node 24 type stripping with a small Vitest stand-in. Mutation spot-checks confirmed the tests fail when validation, single-flight refresh or the password minimum is broken |
| Backend integration tests (65 test functions, more once parametrised cases are expanded) | **Written, not run** | The build sandbox has no PostgreSQL, no network and cannot install FastAPI or SQLAlchemy |
| Frontend component and flow tests (25 cases in 4 files) | **Written, not run** | No React, Vite or Vitest installed in the sandbox |
| Migrations apply, downgrade and match models | **Not run.** Table, column, index and constraint names were cross-checked between models and migrations by script | |
| Docker builds, Compose, `nginx -t` | **Not run.** YAML syntax and duplicate-key checks passed, and the Nginx selector script was exercised in a scratch directory | |

The first CI run is therefore the first real execution of the integration tests, the component tests, the migrations and the images. Expect some failures there. They are findings, not surprises to hide, and they get fixed before Phase 1 is called done.

## Not yet tested (later phases)

AI provider contract tests, exam timing, audio upload validation, payment webhooks, quota enforcement endpoints, end-to-end browser journey, load tests, accessibility audit with assistive technology, and the restore drill.
