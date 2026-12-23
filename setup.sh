#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
export MODE=test BOT_TOKEN='' AI_KEY='' STARS='{}' KEITARO_URL=''
export DATABASE_URL="postgresql+asyncpg://arcana@/postgres?host=$PWD/.local"
export REDIS_URL="unix://$PWD/.local/redis.sock"
python3.12 -m venv .venv
.venv/bin/python -m pip install --no-cache-dir -q -r requirements.lock
.venv/bin/python -m pip check
bash services.sh
.venv/bin/alembic upgrade head
.venv/bin/python seed.py
(cd web && npm ci --no-audit --no-fund && npm run build)
.venv/bin/python worker.py
.venv/bin/python -m pytest -q
