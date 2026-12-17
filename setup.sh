set -eu
cd "$(dirname "$0")"
python3.12 -m venv .venv
.venv/bin/python -m pip install --no-cache-dir -q -r requirements.lock
.venv/bin/python -m pip check
bash services.sh
.venv/bin/alembic upgrade head
.venv/bin/python seed.py
(cd web && npm ci --cache=/tmp/arcana-npm --no-audit --no-fund && npm run build)
.venv/bin/python -m pytest -q
