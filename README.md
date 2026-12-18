# SpeakMaster AI

AI English-speaking tutor and IELTS Speaking practice platform (SaaS).

All AI band scores are **AI-generated practice estimates, not official IELTS scores**. This product is not affiliated with or endorsed by IELTS.

## Status

Phases 1 to 5 are built and merged. Phase 6 is merged but partial (vocabulary, grammar coach and daily practice). Phase 7 (analytics) is merged. Phase 8 (subscriptions, payments and the cost model) is built and awaiting review. CI is green: 768 backend tests on real PostgreSQL, 387 frontend tests (including automated accessibility checks), type-checks, lint, builds, migration round-trip, container builds, `nginx -t`, secret scan and dependency audits.

What exists: the public site, accounts (email or Google), the set-up wizard, a dashboard built from the learner's plan, Settings (including data download and account deletion), the AI foundation, **the IELTS Speaking mock test**, **the AI speaking tutor**, **a vocabulary notebook, a grammar coach and daily practice**, and **progress analytics**: charts, weekly and monthly reports, practice history and comparison of two mock tests, with estimated bands always kept apart from measured numbers and never trended across a change of scoring method. Pronunciation is not scored yet, and **the pronunciation lab and the study plan are not built.** **None of the AI features has run against a real AI or speech provider, and nobody has used them with a real microphone.** **Payments are built and off by default**: Stripe card subscriptions and manual Bangladesh prepaid passes with admin approval, plus a cost report. **They have never run against Stripe**, and promo codes, tax and invoices, reminder emails and a local Bangladesh gateway are not built. The admin area is only partly built. The legal pages are unreviewed drafts. See [docs/DEVELOPMENT_PROGRESS.md](docs/DEVELOPMENT_PROGRESS.md).

## Quick start (development)

```bash
cp .env.example .env        # edit: set the passwords and SECRET_KEY (see comments in the file)
make dev                    # frontend http://localhost:5173, API http://localhost:8000/api/docs
make create-admin EMAIL=you@example.com
```

Set `SUPPORT_EMAIL` in `.env` to switch the contact form on.

To try the tutor, set the OpenAI settings below. Speaking to it also needs Deepgram, and hearing its replies needs `TTS_PROVIDER=openai` with `OPENAI_TTS_MODEL` and `OPENAI_TTS_VOICE`. Typing works with only the AI model, and a conversation's feedback is made by the worker.

To try the mock test you need three things: `STT_PROVIDER=deepgram` with `DEEPGRAM_API_KEY` and `DEEPGRAM_MODEL`, the OpenAI settings below, and recording storage (the default `STORAGE_BACKEND=local` needs nothing). Run the worker too (`make dev` starts it), because the report is made in the background. Without them the page says the mock test is not available and nothing is charged.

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
