#!/usr/bin/env bash
set -euo pipefail
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

if [ ! -x ".venv/bin/python" ]; then
  python3 -m venv .venv
  .venv/bin/pip install -r backend/requirements.txt
fi

if [ ! -f "config.yaml" ]; then
  cp config.example.yaml config.yaml
fi

cd "$ROOT_DIR/backend"
"$ROOT_DIR/.venv/bin/python" -m alembic upgrade head
exec "$ROOT_DIR/.venv/bin/python" -m uvicorn app.main:app --host 127.0.0.1 --port 8080 --workers 1
