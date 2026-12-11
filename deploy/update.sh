#!/usr/bin/env bash
set -euo pipefail

if [ "$(id -u)" -ne 0 ]; then
  echo "Please run deploy/update.sh as root." >&2
  exit 1
fi

APP_DIR="/opt/rent"
cd "$APP_DIR"
PREV_COMMIT="$(git rev-parse --short HEAD 2>/dev/null || echo unknown)"

echo "[1/6] Running pre-upgrade online SQLite backup as user 'rent'..."
runuser -u rent -- "$APP_DIR/deploy/backup.sh"

echo "[2/6] Pulling latest code from private GitHub repository (fast-forward only)..."
git pull --ff-only

echo "[3/6] Syncing Python backend dependencies..."
"$APP_DIR/.venv/bin/pip" install -r "$APP_DIR/backend/requirements.txt" -q

echo "[4/6] Running Alembic database migrations as user 'rent'..."
runuser -u rent -- bash -c "cd '$APP_DIR/backend' && RENT_CONFIG_FILE='$APP_DIR/config.yaml' '$APP_DIR/.venv/bin/alembic' upgrade head"

echo "[5/6] Refreshing permissions and restarting rent.service..."
chown -R root:rent "$APP_DIR"
chown -R rent:rent "$APP_DIR/data" /opt/backups/rent
chmod +x "$APP_DIR/deploy/backup.sh" "$APP_DIR/deploy/update.sh"
cp "$APP_DIR/deploy/rent.service" /etc/systemd/system/rent.service
systemctl daemon-reload
systemctl restart rent.service

echo "[6/6] Verifying /api/v1/health..."
sleep 2
if curl -fsS http://127.0.0.1:8080/api/v1/health; then
  echo ""
  echo "Update succeeded! (previous commit: $PREV_COMMIT -> current: $(git rev-parse --short HEAD))"
else
  echo "ERROR: Health check failed! Rollback instructions:" >&2
  echo "  1. cd /opt/rent && git checkout $PREV_COMMIT" >&2
  echo "  2. Restore latest snapshot from /opt/backups/rent/ to /opt/rent/data/data.db (chown rent:rent)" >&2
  echo "  3. systemctl restart rent.service" >&2
  exit 1
fi
