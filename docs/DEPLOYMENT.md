# Deployment

Status: Phase 1 baseline. **None of these commands have been run against a real server yet.** The build sandbox cannot run Docker, so the first deployment is also the first test of these files. CI validates the Compose files, builds both images and runs `nginx -t` on the rendered configuration, which catches most mistakes before a server is involved. Treat the first staging deploy as a rehearsal. This document grows in Phase 10 (monitoring, restore drill, upgrade and rollback procedure).

## Topology

One Ubuntu VM per environment, running Docker Compose: `web` (Nginx: TLS, static SPA, `/api` proxy), `api`, `worker`, `beat` (scheduler), `postgres`, `redis`. Run exactly one `beat`. Database and Redis are on an internal network and publish no ports. Recordings go to external S3-compatible storage (used from Phase 4). Staging and production are separate stacks with separate env files, volumes, credentials, buckets and domains, and should be on separate machines.

## Local development

```bash
cp .env.example .env              # then edit: set the passwords and SECRET_KEY
make dev                          # Vite on :5173, API on :8000, Postgres, Redis, MinIO
make create-admin EMAIL=you@example.com   # prompts for a password; there are no default admin credentials
```

With `EMAIL_BACKEND=console`, verification and reset links are printed in the API log (`make logs`).

Without Docker: run Postgres and Redis yourself, then `cd backend && pip install -r requirements-dev.txt && alembic upgrade head && uvicorn app.main:app_factory --factory --reload`, and `cd frontend && npm install && npm run dev`.

## First deploy of staging or production

1. **Server.** Ubuntu LTS, a non-root deploy user in the `docker` group, firewall allowing only 22, 80 and 443, automatic security updates, and a DNS `A` record for the host name pointing at the VM.
2. **Install** Docker Engine with the Compose plugin from Docker's official repository.
3. **Code.** `git clone` the repository on the VM.
4. **Secrets.** `cp .env.example .env.staging` (or `.env.production`), then `chmod 600` it and fill in every value:
   - `APP_ENV=staging|production`, `SERVER_NAME=<host>`, `FRONTEND_URL=https://<host>`, `CORS_ORIGINS=https://<host>`
   - `COOKIE_SECURE=true`, `TRUSTED_PROXY_COUNT=1`, `EMAIL_BACKEND=smtp` and the SMTP settings
   - random values for `SECRET_KEY`, `POSTGRES_PASSWORD`, `REDIS_PASSWORD` (the URLs must contain the same passwords)
   - `SUPPORT_EMAIL`, the inbox for contact-form messages (leave empty to switch the form off)
   - provider keys when you have them (`OPENAI_API_KEY` and so on). Leave them empty to keep a capability off.

   The application refuses to start in staging or production with a weak `SECRET_KEY`, a non-HTTPS `FRONTEND_URL`, `COOKIE_SECURE=false`, the console email backend, a wildcard CORS origin or the dev-fallback providers. Those errors appear in `docker compose logs api`.
5. **Start without TLS** so certbot can prove control of the domain: set `NGINX_TLS=off` in the env file, then `make deploy ENV=staging`.
6. **Issue a certificate:**
   ```bash
   COMPOSE="docker compose --env-file .env.staging -f docker-compose.yml -f docker-compose.prod.yml"
   export COMPOSE_PROJECT_NAME=speakmaster-staging ENV_FILE=.env.staging
   $COMPOSE --profile tools run --rm certbot certonly --webroot -w /var/www/certbot \
       -d <host> --email <you@example.com> --agree-tos --no-eff-email
   ```
7. **Turn TLS on:** set `NGINX_TLS=on` and run `make deploy ENV=staging` again. Check that `https://<host>/health/ready` returns `{"status":"ok"}` and point an uptime monitor at it.
8. **Renewal.** Add a cron entry that runs `$COMPOSE --profile tools run --rm certbot renew` and then `$COMPOSE exec web nginx -s reload`, weekly.
9. **First administrator:** `$COMPOSE run --rm api python -m app.cli create-admin --email you@example.com`.

## Migrations

The `migrate` service runs `alembic upgrade head` on every `up`, and the API and worker wait for it to succeed. A failed migration leaves the old API containers running and the new ones stopped, so read `docker compose logs migrate`. Migrations are written per phase and are reversible (`alembic downgrade -1`). CI checks that they apply from an empty database, downgrade to base, and match the models.

## Backups

`infrastructure/scripts/backup-postgres.sh <env>` takes a compressed `pg_dump`, verifies it can be listed by `pg_restore`, prunes old local copies and, if `BACKUP_REMOTE_CMD` is set, copies the file off the VM. Example cron (daily at 02:30):

```
30 2 * * * BACKUP_REMOTE_CMD="aws s3 cp --sse AES256" /path/to/repo/infrastructure/scripts/backup-postgres.sh production
```

`restore-postgres.sh <env> <dump>` restores into the running stack after an explicit confirmation. **Rehearse a restore on staging before launch.** An untested backup is a hope. Recordings live in object storage, so enable the provider's versioning or replication there.

## Recordings

Recordings go to the place chosen by `STORAGE_BACKEND`:

- `local` (the default): a Docker volume named `recordings`, mounted at `/data/storage` in the API and the worker. It suits one server. **It holds learners' audio, so include it in your backups.** The app logs a warning in staging and production when it is used.
- `s3`: set `S3_BUCKET`, `S3_REGION`, the keys, and `S3_ENDPOINT_URL` for a service other than Amazon S3. The bucket must be private. Enable versioning or replication on it.

The backend image installs `ffmpeg`, which provides `ffprobe`. The server uses it to measure how long each recording really is. Without it, uploads in WebM, Ogg or MP4 are refused with a 503 (WAV still works). The worker runs the report job and the two-minute sweep, so it must be running for reports to appear.

## What is not covered yet

Monitoring and alerting, log shipping, the upgrade and rollback runbook, firewall and SSH hardening details, secret rotation steps, and the production restore drill. These are Phase 10 deliverables.
