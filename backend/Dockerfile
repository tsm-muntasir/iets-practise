# syntax=docker/dockerfile:1.7
# Backend image. The API, the migration job and the Celery worker all use this one image with
# different commands. Base image tags are pinned to a minor version. Pin digests in Phase 10.

FROM python:3.11-slim-bookworm AS builder
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /build
COPY requirements.lock ./
# argon2-cffi, asyncpg and cryptography ship wheels for this platform, so no compiler is needed.
RUN python -m venv /opt/venv && /opt/venv/bin/pip install --require-hashes -r requirements.lock

FROM python:3.11-slim-bookworm AS runtime
ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1
# Run as an unprivileged user.
RUN groupadd --system --gid 10001 app && useradd --system --uid 10001 --gid app --home /app --shell /usr/sbin/nologin app
# ffprobe and ffmpeg measure how long an uploaded recording really is. The learner's claim is never trusted.
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/* \
    && mkdir -p /data/storage && chown app:app /data/storage
WORKDIR /app
COPY --from=builder /opt/venv /opt/venv
COPY --chown=app:app alembic.ini ./
COPY --chown=app:app migrations ./migrations
COPY --chown=app:app app ./app
USER app
EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=5 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health/live', timeout=3).status == 200 else 1)"

# `--factory` builds the app per process. Two workers is a starting point for a small VM. Tune with
# measured load. TLS and client IPs are handled by Nginx in front of this process.
CMD ["uvicorn", "app.main:app_factory", "--factory", "--host", "0.0.0.0", "--port", "8000", "--workers", "2"]

# ---- test image: adds dev dependencies and tests (used by CI) ----------------------------------
FROM runtime AS test
USER root
COPY requirements-dev.lock ./
RUN pip install --require-hashes -r requirements-dev.lock
COPY --chown=app:app tests ./tests
COPY --chown=app:app pyproject.toml ./
USER app
CMD ["pytest", "-q"]
