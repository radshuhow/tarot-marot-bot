#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
test -s .env
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.lock
.venv/bin/pip check
(cd web && npm ci && npm run build)
.venv/bin/alembic upgrade head
.venv/bin/python seed.py
pm2 startOrRestart ecosystem.config.cjs --update-env
pm2 save
curl --retry 6 --retry-connrefused -fsS http://127.0.0.1:8000/api/health | grep -q '"ready":true'
