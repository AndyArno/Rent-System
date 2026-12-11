#!/usr/bin/env bash
set -euo pipefail

# Always execute SQLite online backup as the low-privilege 'rent' user
# to prevent creating root-owned -wal/-shm files that lock out rent.service.
if [ "$(id -un)" = "root" ]; then
  exec runuser -u rent -- "$0" "$@"
fi

APP_DIR="/opt/rent"
DB_PATH="$APP_DIR/data/data.db"
BACKUP_DIR="/opt/backups/rent"
RETENTION_DAYS=30

mkdir -p "$BACKUP_DIR"

if [ ! -f "$DB_PATH" ]; then
  echo "[backup.sh] Database not found at $DB_PATH, skipping backup."
  exit 0
fi

TS="$(date +%Y%m%d-%H%M%S)"
OUT_FILE="$BACKUP_DIR/rent-data-${TS}.db"

"$APP_DIR/.venv/bin/python" - "$DB_PATH" "$OUT_FILE" <<'PY'
import sqlite3, sys
src_path, dst_path = sys.argv[1], sys.argv[2]
src = sqlite3.connect(src_path, timeout=10.0)
dst = sqlite3.connect(dst_path)
try:
    src.backup(dst)
finally:
    dst.close()
    src.close()
print(f"[backup.sh] Created consistent SQLite backup: {dst_path}")
PY

chmod 640 "$OUT_FILE"
find "$BACKUP_DIR" -maxdepth 1 -type f -name "rent-data-*.db" -mtime "+${RETENTION_DAYS}" -delete
