#!/usr/bin/env bash
set -euo pipefail

if [ "$(id -u)" -ne 0 ]; then
  echo "Please run deploy/install.sh as root." >&2
  exit 1
fi

APP_DIR="/opt/rent"
BACKUP_DIR="/opt/backups/rent"

echo "[1/7] Installing Debian system packages (python3-venv, sqlite3)..."
apt-get update -qq
apt-get install -y -qq python3-venv sqlite3

echo "[2/7] Creating dedicated no-login system user 'rent'..."
if ! id -u rent >/dev/null 2>&1; then
  useradd --system --no-create-home --shell /usr/sbin/nologin rent
fi

echo "[3/7] Preparing directories and permissions..."
mkdir -p "$APP_DIR/data" "$BACKUP_DIR"
chown -R root:rent "$APP_DIR"
chown -R rent:rent "$APP_DIR/data" "$BACKUP_DIR"
chmod 750 "$APP_DIR/data" "$BACKUP_DIR"
chmod +x "$APP_DIR/deploy/backup.sh" "$APP_DIR/deploy/update.sh"

echo "[4/7] Initializing config.yaml if missing..."
if [ ! -f "$APP_DIR/config.yaml" ]; then
  SECRET="$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')"
  cat > "$APP_DIR/config.yaml" <<EOF
secret_key: "${SECRET}"
database_path: "/opt/rent/data/data.db"
backup_dir: "/opt/backups/rent"
https_enabled: true
host: "127.0.0.1"
port: 8080
access_token_expire_minutes: 30
refresh_token_expire_days: 180
log_level: "INFO"
EOF
  chown root:rent "$APP_DIR/config.yaml"
  chmod 640 "$APP_DIR/config.yaml"
  echo "Generated $APP_DIR/config.yaml with random secret_key."
fi

echo "[5/7] Setting up Python .venv and installing backend requirements..."
if [ ! -x "$APP_DIR/.venv/bin/python" ]; then
  python3 -m venv "$APP_DIR/.venv"
fi
"$APP_DIR/.venv/bin/pip" install --upgrade pip -q
"$APP_DIR/.venv/bin/pip" install -r "$APP_DIR/backend/requirements.txt" -q
chown -R root:rent "$APP_DIR/.venv"

echo "[6/7] Running Alembic database migrations as user 'rent'..."
runuser -u rent -- bash -c "cd '$APP_DIR/backend' && RENT_CONFIG_FILE='$APP_DIR/config.yaml' '$APP_DIR/.venv/bin/alembic' upgrade head"

echo "[7/7] Installing systemd service and daily backup cron..."
cp "$APP_DIR/deploy/rent.service" /etc/systemd/system/rent.service
systemctl daemon-reload
systemctl enable --now rent.service

cat > /etc/cron.d/rent-backup <<'CRON'
30 3 * * * rent /opt/rent/deploy/backup.sh >> /opt/backups/rent/backup.log 2>&1
CRON
chmod 644 /etc/cron.d/rent-backup

sleep 2
curl -fsS http://127.0.0.1:8080/api/v1/health && echo ""
echo "=========================================================="
echo "Install complete! Next step: create initial admin via CLI:"
echo "  runuser -u rent -- bash -c 'cd /opt/rent/backend && RENT_CONFIG_FILE=/opt/rent/config.yaml /opt/rent/.venv/bin/python -m app.cli create-admin --username admin --display-name Admin'"
echo "=========================================================="
