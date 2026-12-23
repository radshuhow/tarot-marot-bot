#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
test -s .env
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.lock
.venv/bin/pip check
.venv/bin/python release.py --production
.venv/bin/python -m pytest -q
(cd web && npm ci && npm run build)
.venv/bin/alembic upgrade head
.venv/bin/python seed.py
pm2 startOrRestart ecosystem.config.cjs --update-env
curl --retry 6 --retry-connrefused -fsS http://127.0.0.1:8000/api/health | .venv/bin/python -c 'import json,sys;sys.exit(json.load(sys.stdin).get("ready") is not True)'
pm2 save
