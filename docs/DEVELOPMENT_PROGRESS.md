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

## Not yet verified

- Whether Docker can run containers in this sandbox (only the CLI version was checked).
- Current model IDs, pricing, and rate limits for every AI provider.
- en-GB phoneme-level pronunciation assessment.
- Recurring-billing support in Bangladesh payment gateways.

## Features: implemented vs verified

Nothing is implemented yet.
