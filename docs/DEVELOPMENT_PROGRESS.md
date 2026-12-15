# Development Progress

Last updated: 2026-12-15

## Where things stand

| Phase | Status |
|---|---|
| 1a Planning documents, owner decisions, skeleton | Done |
| 1b Backend scaffold, models, migrations | **Written, not run** |
| 1c Authentication, profile, onboarding data, RBAC | **Written, not run** (pure logic: run and passing) |
| 1d Frontend scaffold and auth pages | **Written, not built** (pure logic: run and passing) |
| 1e Docker, Compose, Nginx, CI | **Written, not run** |
| Phases 2-10 | Not started |

**Phase 1 is not finished.** Its exit criteria require a running stack and green integration tests, and neither has happened. The build environment cannot do either (see Blockers). The first CI run is the real test. I expect it to find defects in code I could only read, not execute.

## What was built in Phase 1

Backend (`backend/`)
- FastAPI app factory, typed settings (staging and production refuse unsafe configuration), JSON logging with request IDs and secret redaction, consistent error format, security headers, health endpoints.
- Authentication: registration (identical response whether or not the email exists), email verification, login, rotating refresh tokens with reuse detection, logout and logout-all, session list and revoke, forgot and reset password, Google sign-in (authorization code with PKCE, with pre-hijack protection when linking), Argon2id hashing, 16+ age and terms consent stored with timestamps.
- Profile, preferences (accent en-GB or en-US), onboarding endpoint with validation of every data point, learning goals.
- RBAC: roles, permissions, database-checked guards, an admin user list and a provider-status endpoint as the first guarded routes, and a CLI to create the first administrator (no default credentials).
- 20 tables in two reversible migrations (`0001_identity`, `0002_plans`), seeded with roles, permissions and the Free, Pro and Premium limits you approved (10/45/120 speaking minutes per day, 1/8/20 mock tests per month), stored in the database so admins can change them.
- Provider layer: interfaces for LLM, speech-to-text, text-to-speech and pronunciation assessment, configuration status with no guessed model names, timeouts, retry with backoff and a circuit breaker. No vendor is called yet.
- Quota arithmetic (UTC periods, allowance warnings), entitlement validation and resolution, score label constant and band arithmetic.
- Celery app with a health-check task (real tasks arrive in later phases).

Frontend (`frontend/`)
- React, strict TypeScript, Vite, Bootstrap 5 with design tokens in separate CSS files, no Tailwind.
- Login, registration (with both consents), email verification, forgot and reset password, Google callback, route guards, a minimal signed-in shell that shows real account data, toast notifications, accessible form fields with focus management.
- In-memory access token with single-flight refresh, expired-session handling, safe redirects, normalised API errors.

Infrastructure
- Backend and frontend Dockerfiles, Compose base plus development and staging/production overlays, Nginx templates (TLS, CSP and other security headers, rate limiting on auth, SPA fallback), backup and restore scripts, Makefile, `.env.example`, GitHub Actions CI (lint, tests against PostgreSQL, migration round-trip and drift check, builds, `nginx -t`, secret scan, dependency audit).

Documents added or updated: PRD, ARCHITECTURE, DATABASE, ROADMAP, PROVIDERS, QUOTAS, PAYMENTS, CALIBRATION, API, DEPLOYMENT, TESTING, README.

## Test results

| Suite | Result |
|---|---|
| Backend unit tests (70) | **70 passed** (Python 3.11) |
| Frontend pure-logic tests (40) | **40 passed**, strict TypeScript type-check clean (Node 24) |
| Lint | `ruff check` and `ruff format --check`: clean |
| Mutation spot-checks | Weakening the password minimum, or breaking single-flight refresh, makes tests fail as intended. Removing one redirect guard did not, because a second check covers it (equivalent mutant) |
| Backend integration tests (65 functions) | **Not run** |
| Frontend component and flow tests (25 cases) | **Not run** |
| Migrations, Docker builds, Compose, Nginx | **Not run.** Static checks only: models vs migrations (tables, columns, indexes, constraint names) match by script, YAML valid with no duplicate keys, shell scripts pass `bash -n`, the Nginx selector script behaves correctly in a scratch directory |
| Secret scan of the tree | No credentials found (`.env` files are git-ignored, only `.env.example` files are tracked) |

Details: [TESTING.md](TESTING.md).

## Defects found and fixed along the way

Found by review or by running what could be run: Python 3.12-only syntax in a 3.11 project (twice), a backslash inside an f-string expression, a duplicate `web` key in Compose that would have silently dropped the build config, a "session ended" message that would have shown to first-time visitors, a JWKS client rebuilt on every Google sign-in, `signOut` that could throw on a failed network call, inline comments in `.env.example` that different parsers read differently, and several test-helper mistakes. None of this proves the rest is free of defects.

## Blockers and risks

1. **No execution environment for the framework layer.** The sandbox has no network, no Docker, no PostgreSQL or Redis, and cannot install FastAPI, SQLAlchemy, React or Vite. Everything that needs them is unrun. *Action:* push the repository to GitHub and let CI run it, then fix what fails. I can do that next if you give me a repository to push to.
2. **No lock files.** `requirements.txt` and `package.json` use version ranges. CI uploads the generated `package-lock.json`, and a pinned `requirements.lock` should be committed after the first green run so builds are reproducible.
3. **Provider facts unverified.** Model IDs, prices, rate limits, and Azure's en-GB phoneme support are unconfirmed. `.env.example` leaves models empty on purpose.
4. **Legal text does not exist yet.** The register page links to Terms and Privacy placeholders that say "not published". Drafting is scheduled for Phase 2, and a lawyer must review before launch. Minimum age 16 is my default pending that review.
5. **mypy** is informational in CI until it has had a first clean run.
6. **Actions are pinned by major tag, not commit SHA.** Hardening item for Phase 10.
7. **Account deletion and data export** endpoints are not built (privacy requirement). Scheduled with settings in Phase 2.

## Pending for Phase 1 to close

- Push, run CI, fix failures until backend, frontend, container and migration jobs are green.
- Commit `package-lock.json` and a pinned Python lock file.
- Manual check in a browser: register, verify via the logged link, log in, refresh the page (session restores), log out, reset password, expire the session.
- Rehearse `make deploy ENV=staging` on a real VM, then the backup and restore scripts.

## Owner decisions still open

Unchanged from the roadmap: yearly price points and BDT prepaid prices, which Bangladesh gateway, whether to add Azure TTS for accent-verified reference audio, final minimum age, email provider and sender domain, VM provider and domain name, who rates calibration samples, dispute and refund policy, tax and invoicing requirements.
