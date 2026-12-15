# Convenience wrappers. Everything here is plain `docker compose`, so nothing is hidden.
#   make dev            start the development stack (Vite, API with reload, Postgres, Redis, MinIO)
#   make test           run backend and frontend tests in containers
#   make deploy ENV=staging|production

ENV ?= development
SHELL := /bin/bash

COMPOSE_DEV  = docker compose --env-file .env -f docker-compose.yml -f docker-compose.dev.yml
COMPOSE_PROD = ENV_FILE=.env.$(ENV) COMPOSE_PROJECT_NAME=speakmaster-$(ENV) \
               docker compose --env-file .env.$(ENV) -f docker-compose.yml -f docker-compose.prod.yml

.PHONY: help dev dev-down logs migrate create-admin test test-backend test-frontend lint deploy backup

help:
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | sed 's/:.*##/ -/' || true

dev: ## Start the development stack
	@test -f .env || (echo "Copy .env.example to .env first" && exit 1)
	$(COMPOSE_DEV) up --build

dev-down: ## Stop the development stack (keeps data)
	$(COMPOSE_DEV) down

logs: ## Follow API logs (development)
	$(COMPOSE_DEV) logs -f api worker

migrate: ## Apply migrations (development)
	$(COMPOSE_DEV) run --rm migrate

create-admin: ## Create the first administrator: make create-admin EMAIL=you@example.com
	@test -n "$(EMAIL)" || (echo "Usage: make create-admin EMAIL=you@example.com" && exit 1)
	$(COMPOSE_DEV) run --rm api python -m app.cli create-admin --email "$(EMAIL)"

test: test-backend test-frontend ## Run all tests

# Needs a running Postgres. The test run rebuilds the schema from migrations in the TEST database,
# so point TEST_DATABASE_URL at a throwaway database, never at real data.
test-backend: ## Backend tests (TEST_DATABASE_URL must point at a throwaway database)
	cd backend && python -m pytest -q

test-frontend: ## Frontend type-check, lint and tests
	cd frontend && npm run typecheck && npm run lint && npm test

lint: ## Backend lint and format check
	cd backend && ruff check . && ruff format --check .

deploy: ## Build and start staging or production: make deploy ENV=staging
	@test -f .env.$(ENV) || (echo "Missing .env.$(ENV). Copy .env.example and fill in real values." && exit 1)
	@test "$$(stat -c %a .env.$(ENV))" = "600" || (echo ".env.$(ENV) must have mode 600 (chmod 600 .env.$(ENV))" && exit 1)
	$(COMPOSE_PROD) up -d --build
	$(COMPOSE_PROD) ps

backup: ## Back up the database of ENV=staging|production
	./infrastructure/scripts/backup-postgres.sh $(ENV)
