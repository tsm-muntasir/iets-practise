# SpeakMaster AI

AI English-speaking tutor and IELTS Speaking practice platform (SaaS).

All AI band scores are **AI-generated practice estimates, not official IELTS scores**. This product is not affiliated with or endorsed by IELTS.

## Status

Phases 1 to 3 are done and CI is green: 291 backend tests on real PostgreSQL, 205 frontend tests (including automated accessibility checks), type-checks, lint, builds, migration round-trip, container builds, `nginx -t`, secret scan and dependency audits.

What exists: the public site, accounts (email or Google), the set-up wizard, a dashboard built from the learner's plan, Settings (including data download and account deletion), and the AI foundation: a language-model gateway with quotas, usage and cost tracking, and admin tools. **No AI feature is built on it yet, and the practice features (IELTS mock test, tutor, pronunciation, grammar, vocabulary) are not built.** No call has been made to a real AI provider. The legal pages are unreviewed drafts. See [docs/DEVELOPMENT_PROGRESS.md](docs/DEVELOPMENT_PROGRESS.md).

## Quick start (development)

```bash
cp .env.example .env        # edit: set the passwords and SECRET_KEY (see comments in the file)
make dev                    # frontend http://localhost:5173, API http://localhost:8000/api/docs
make create-admin EMAIL=you@example.com
```

Set `SUPPORT_EMAIL` in `.env` to switch the contact form on.

To try the AI layer, set `LLM_PROVIDER=openai`, `OPENAI_API_KEY`, `OPENAI_MODEL_FAST` and `OPENAI_MODEL_QUALITY`, create an admin, and call `POST /api/v1/admin/system/providers/llm/test`. For development without a key, `LLM_PROVIDER=dev-fallback` answers only the connectivity check, labelled as a fallback, and is refused in staging and production.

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
