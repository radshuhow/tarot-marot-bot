#!/bin/bash
set -eu
cd "$(dirname "$0")"
SITE="$PWD/.venv/lib/python3.12/site-packages"
export PATH="$PWD/.venv/bin:$SITE/pgserver/pginstall/bin:$SITE/redislite/bin:$PATH"
D="$PWD/.local"
mkdir -pm 700 "$D"
chmod 700 "$D"
test -f "$D/db/PG_VERSION" || initdb -D "$D/db" -U arcana -A trust --locale=C -E UTF8
pg_ctl -D "$D/db" status || pg_ctl -D "$D/db" -l "$D/postgres.log" -o "-k '$D' -h ''" -w start
if ! test -S "$D/redis.sock" || ! python -c 'import redis;assert redis.Redis(unix_socket_path=".local/redis.sock").ping()'; then
  redis-server --dir "$D" --port 0 --unixsocket "$D/redis.sock" --daemonize yes --pidfile "$D/redis.pid"
fi
