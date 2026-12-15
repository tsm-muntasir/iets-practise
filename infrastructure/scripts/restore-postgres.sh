#!/usr/bin/env bash
# Restore a dump made by backup-postgres.sh. DESTRUCTIVE: it replaces the contents of the target
# database. Rehearse this on staging before you ever need it on production.
#
# Usage:  infrastructure/scripts/restore-postgres.sh <staging|production> <dump-file>
set -euo pipefail

env_name="${1:?usage: $0 <staging|production> <dump-file>}"
dump="${2:?usage: $0 <staging|production> <dump-file>}"
case "$env_name" in staging|production) ;; *) echo "environment must be staging or production" >&2; exit 2 ;; esac
[ -f "$dump" ] || { echo "no such file: $dump" >&2; exit 1; }

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
env_file="$repo_root/.env.$env_name"
[ -f "$env_file" ] || { echo "missing $env_file" >&2; exit 1; }

echo "This will REPLACE the $env_name database with: $dump"
read -r -p "Type the environment name ($env_name) to continue: " answer
[ "$answer" = "$env_name" ] || { echo "aborted"; exit 1; }

compose=(docker compose --env-file "$env_file" -f "$repo_root/docker-compose.yml" -f "$repo_root/docker-compose.prod.yml")
export COMPOSE_PROJECT_NAME="speakmaster-$env_name" ENV_FILE="$env_file"

echo "stopping api and worker so nothing writes during the restore"
"${compose[@]}" stop api worker web || true

"${compose[@]}" exec -T postgres sh -c \
  'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists --no-owner --exit-on-error' < "$dump"

echo "restore finished. Starting services again (migrations run first)."
"${compose[@]}" up -d
