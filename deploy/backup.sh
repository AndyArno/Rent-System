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
RECENT_DAYS=20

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

"$APP_DIR/.venv/bin/python" - "$BACKUP_DIR" "$OUT_FILE" "$RECENT_DAYS" <<'PY'
from datetime import datetime, timedelta
from pathlib import Path
import re
import sys

backup_dir = Path(sys.argv[1])
out_path = Path(sys.argv[2]).resolve()
recent_days = int(sys.argv[3])

pattern = re.compile(r"^rent-data-(\d{8})-(\d{6})\.db$")
now = datetime.now()
cutoff = now - timedelta(days=recent_days)

candidates = []
for p in backup_dir.iterdir():
    if not p.is_file():
        continue
    m = pattern.match(p.name)
    if not m:
        continue
    try:
        st = p.stat()
    except OSError:
        continue
    if st.st_size <= 0:
        continue
    date_part, time_part = m.group(1), m.group(2)
    try:
        dt = datetime.strptime(f"{date_part}-{time_part}", "%Y%m%d-%H%M%S")
    except ValueError:
        continue
    candidates.append((p, date_part[:6], dt))

monthly_latest = {}
for p, ym, dt in candidates:
    prev = monthly_latest.get(ym)
    if prev is None or (dt, p.name) > (prev[1], prev[0].name):
        monthly_latest[ym] = (p, dt)

pruned = 0
retained = 0
for p, ym, dt in candidates:
    if p.resolve() == out_path or dt >= cutoff or p == monthly_latest[ym][0]:
        retained += 1
        continue
    try:
        p.unlink()
        pruned += 1
    except OSError as exc:
        print(f"[backup.sh] Warning: failed to prune {p.name}: {exc}", file=sys.stderr)

if pruned > 0:
    print(f"[backup.sh] Pruned {pruned} expired backup(s); total retained: {retained}")
PY
