#!/usr/bin/env bash
# Dump the PostgreSQL database of one environment, keep recent dumps locally, and optionally copy
# the dump off the VM. Run from cron (see docs/DEPLOYMENT.md). A backup that only exists on the
# machine it protects is not a backup, so set BACKUP_REMOTE_CMD to copy it elsewhere.
#
# Usage:  infrastructure/scripts/backup-postgres.sh <staging|production>
# Config (environment):
#   BACKUP_DIR         where dumps are written       (default: /var/backups/speakmaster)
#   BACKUP_KEEP_DAYS   local retention in days        (default: 14)
#   BACKUP_REMOTE_CMD  command that receives the dump path as its last argument, for example
#                      "aws s3 cp --sse AES256" or "rclone copyto" style wrappers. Optional.
set -euo pipefail

env_name="${1:?usage: $0 <staging|production>}"
case "$env_name" in staging|production) ;; *) echo "environment must be staging or production" >&2; exit 2 ;; esac

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
env_file="$repo_root/.env.$env_name"
[ -f "$env_file" ] || { echo "missing $env_file" >&2; exit 1; }

backup_dir="${BACKUP_DIR:-/var/backups/speakmaster}"
keep_days="${BACKUP_KEEP_DAYS:-14}"
stamp="$(date -u +%Y%m%dT%H%M%SZ)"
target="$backup_dir/$env_name-$stamp.dump"

umask 077
mkdir -p "$backup_dir"

compose=(docker compose --env-file "$env_file" -f "$repo_root/docker-compose.yml" -f "$repo_root/docker-compose.prod.yml")
export COMPOSE_PROJECT_NAME="speakmaster-$env_name" ENV_FILE="$env_file"

# Custom format (-Fc) is compressed and lets pg_restore restore selectively. Credentials are taken
# from the container's own environment, so nothing secret is on the command line.
"${compose[@]}" exec -T postgres sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$target.partial"
mv "$target.partial" "$target"

# Refuse to call an empty or truncated dump a success.
if [ "$(stat -c %s "$target")" -lt 1024 ]; then
  echo "backup is suspiciously small: $target" >&2; exit 1
fi
"${compose[@]}" exec -T postgres pg_restore --list < "$target" > /dev/null

echo "backup written: $target ($(stat -c %s "$target") bytes)"

if [ -n "${BACKUP_REMOTE_CMD:-}" ]; then
  # shellcheck disable=SC2086  # the command is intentionally word-split
  $BACKUP_REMOTE_CMD "$target"
  echo "copied off-host"
else
  echo "WARNING: BACKUP_REMOTE_CMD is not set, so this backup exists only on this machine" >&2
fi

find "$backup_dir" -name "$env_name-*.dump" -mtime +"$keep_days" -delete
