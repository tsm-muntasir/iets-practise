# SpeakMaster AI

AI English-speaking tutor and IELTS Speaking practice platform (SaaS).

All AI band scores are estimated practice scores. They are not official IELTS results, and this product is not affiliated with or endorsed by IELTS.

## Status

Phase 1a (planning) is complete. No application code exists yet. See [docs/DEVELOPMENT_PROGRESS.md](docs/DEVELOPMENT_PROGRESS.md).

## Documents

- [Product requirements](docs/PRD.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Database design](docs/DATABASE.md)
- [Roadmap and open decisions](docs/DEVELOPMENT_ROADMAP.md)
- [Progress log](docs/DEVELOPMENT_PROGRESS.md)

## Layout

```
frontend/          React + Vite + Bootstrap 5 SPA
backend/           FastAPI, SQLAlchemy, Alembic, Celery tasks
infrastructure/    Dockerfiles, Nginx config, scripts
e2e/               End-to-end tests
docs/              Product and engineering documents
.github/workflows/ CI/CD
```

Run instructions will be added in Phase 1e.
