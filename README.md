# SpeakMaster AI

AI English-speaking tutor and IELTS Speaking practice platform (SaaS).

All AI band scores are **AI-generated practice estimates, not official IELTS scores**. This product is not affiliated with or endorsed by IELTS.

## Status

Phases 1 and 2 are done and CI is green: 175 backend tests on real PostgreSQL and 195 frontend tests (including automated accessibility checks on every screen), type-checks, lint, builds, migration round-trip, container builds, `nginx -t`, secret scan and dependency audit.

What a visitor can use today: the public site, registration and login (email or Google), the set-up wizard, a dashboard built from their plan, and Settings (profile, password, devices, data download, account deletion). **The practice features (IELTS mock test, tutor, pronunciation, grammar, vocabulary) are not built yet** and are labelled that way. No AI provider is integrated. The legal pages are unreviewed drafts. See [docs/DEVELOPMENT_PROGRESS.md](docs/DEVELOPMENT_PROGRESS.md).

## Quick start (development)

```bash
cp .env.example .env        # edit: set the passwords and SECRET_KEY (see comments in the file)
make dev                    # frontend http://localhost:5173, API http://localhost:8000/api/docs
make create-admin EMAIL=you@example.com
```

Set `SUPPORT_EMAIL` in `.env` to switch the contact form on.

AI providers are optional. With no keys configured, each capability reports `not_configured` (see `/api/v1/admin/system/providers`) and nothing is faked. Never commit `.env` files or keys: set them in the server environment. Variable reference: [.env.example](.env.example) and [docs/PROVIDERS.md](docs/PROVIDERS.md).

## Documents

| Document | Contents |
|---|---|
| [PRD](docs/PRD.md) | Product requirements and decisions |
| [Architecture](docs/ARCHITECTURE.md) | System design, security, scoring method |
| [Database](docs/DATABASE.md) | Schema, retention rules, migration plan |
| [Providers](docs/PROVIDERS.md) | OpenAI, Deepgram and Azure integration design, fallbacks, accent policy |
| [Quotas](docs/QUOTAS.md) | Plan limits and how they are enforced |
| [Payments](docs/PAYMENTS.md) | Stripe and Bangladesh prepaid workflows |
| [Calibration](docs/CALIBRATION.md) | How AI band estimates are checked against human raters |
| [API](docs/API.md) | Endpoints that exist today |
| [Deployment](docs/DEPLOYMENT.md) | Single-VM Docker Compose deployment, backups |
| [Testing](docs/TESTING.md) | What is tested and the observed results |
| [Data controls](docs/DATA_CONTROLS.md) | Account deletion, data export and retention |
| [Legal drafts](docs/legal/README.md) | Draft Terms, Privacy, Cookie and Retention policies and their open items |
| [Calibration dataset](docs/calibration/DATASET_FORMAT.md) | File formats and rating workflow for human calibration |
| [Roadmap](docs/DEVELOPMENT_ROADMAP.md) | Phases, exit criteria, open decisions |
| [Progress](docs/DEVELOPMENT_PROGRESS.md) | Completed, pending, test results, blockers |

## Layout

```
frontend/          React + TypeScript + Vite + Bootstrap 5
backend/           FastAPI, SQLAlchemy (async), Alembic, Celery
infrastructure/    Nginx templates, backup and restore scripts
e2e/               End-to-end tests (Phase 10)
docs/              Product and engineering documents
.github/workflows/ CI
```
