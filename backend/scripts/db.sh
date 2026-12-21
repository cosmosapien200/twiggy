#!/usr/bin/env bash
# Local Postgres for development and tests. Usage: scripts/db.sh setup|start|stop
# setup does everything a new database needs: start it, create the tables, load the dataset.
set -euo pipefail

NAME=twiggy-postgres

start() {
  if docker container inspect "$NAME" >/dev/null 2>&1; then
    docker start "$NAME" >/dev/null
  else
    # Only reachable from this machine, so a simple password is fine.
    docker run -d --name "$NAME" \
      -e POSTGRES_USER=twiggy -e POSTGRES_PASSWORD=twiggy -e POSTGRES_DB=twiggy \
      -p 127.0.0.1:5432:5432 \
      -v twiggy-pgdata:/var/lib/postgresql/data \
      postgres:17-alpine >/dev/null
  fi
  # Check over TCP: the image's temporary first-run server only uses a socket.
  for _ in $(seq 60); do
    if docker exec "$NAME" pg_isready -q -h 127.0.0.1 -U twiggy -d twiggy; then ready=1; break; fi
    sleep 1
  done
  [ "${ready:-}" ] || { echo "Postgres did not become ready" >&2; exit 1; }
  docker exec "$NAME" psql -U twiggy -d twiggy -tAc \
    "SELECT 1 FROM pg_database WHERE datname = 'twiggy_test'" | grep -q 1 ||
    docker exec "$NAME" createdb -U twiggy twiggy_test
  echo "Postgres is ready on localhost:5432 (databases: twiggy, twiggy_test)"
}

case "${1:-}" in
  setup)
    cd "$(dirname "$0")/.."
    start
    uv run alembic upgrade head
    uv run python -m seed.load
    ;;
  start)
    start
    ;;
  stop)
    docker stop "$NAME" >/dev/null
    echo "Postgres stopped. Data is kept in the twiggy-pgdata volume."
    ;;
  *)
    echo "Usage: $0 setup|start|stop" >&2
    exit 1
    ;;
esac
