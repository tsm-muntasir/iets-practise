# Development Progress

Last updated: 2026-12-15

## Current state

| Phase | Status |
|---|---|
| 1a Planning documents and skeleton | Delivered, awaiting review |
| 1b-1e Backend scaffold, auth, frontend scaffold, Docker/CI | Not started (waiting for approval) |
| Phases 2-10 | Not started |

## Log

### 2026-12-15: Phase 1a
- Inspected the workspace: empty, no git repository, so there was no existing code to preserve.
- Environment: Python 3.11, Node 24, npm 11, Docker CLI present. `psql` is not installed locally, so tests will use Postgres from Docker or a pip-installable test database. This is not yet verified (see risks).
- Created repository skeleton (`frontend/`, `backend/`, `infrastructure/`, `docs/`, `e2e/`, `.github/workflows/`).
- Wrote `docs/PRD.md`, `docs/ARCHITECTURE.md`, `docs/DATABASE.md`, `docs/DEVELOPMENT_ROADMAP.md`.
- Web check on Azure pronunciation assessment: phoneme and prosody support is documented for en-US. en-GB coverage could not be confirmed from the official page (403 from the sandbox). Treated as unverified.

## Environment limits found

- `docker ps` fails here (container runtime storage is on a read-only filesystem). I can write Dockerfiles and Compose files in this sandbox but cannot run them. Exit criterion "`docker compose up` works" must be verified by the CI pipeline or on your machine.
- Backend tests need a real PostgreSQL. Plan: install a Postgres binary in user space for the sandbox (to be tried in step 1b), with CI using a Postgres service container. If that fails, I will tell you rather than fall back to SQLite, which would hide real bugs.

## Not yet verified

- Current model IDs, pricing, and rate limits for every AI provider.
- en-GB phoneme-level pronunciation assessment.
- Recurring-billing support in Bangladesh payment gateways.

## Features: implemented vs verified

Nothing is implemented yet.
