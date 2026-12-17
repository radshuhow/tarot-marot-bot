#!/bin/bash
set -eu
cd "$(dirname "$0")"
export PATH="$PWD/.venv/bin:$PWD/.venv/lib/python3.12/site-packages/pgserver/pginstall/bin:$PATH"
D="$PWD/.local"
mkdir -pm 700 "$D"
test -f "$D/db/PG_VERSION" || initdb -D "$D/db" -U arcana -A trust --locale=C -E UTF8
pg_ctl -D "$D/db" status || pg_ctl -D "$D/db" -l "$D/postgres.log" -o "-k $D -h ''" start
test -S "$D/redis.sock" && python -c 'import redis;assert redis.Redis(unix_socket_path=".local/redis.sock").ping()' || redis-server --dir "$D" --port 0 --unixsocket "$D/redis.sock" --daemonize yes --pidfile "$D/redis.pid"
