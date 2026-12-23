#!/usr/bin/env bash
# Private, throwaway PostgreSQL cluster for the experiment (does not touch any system cluster).
# Usage: pg.sh start|stop|status   (env: KERNEL_WORK, PGPORT)
set -euo pipefail
WORK=${KERNEL_WORK:-$(cd "$(dirname "$0")/.." && pwd)/work}
PGBIN=${PGBIN:-$(ls -d /usr/lib/postgresql/*/bin | sort -V | tail -1)}
PGPORT=${PGPORT:-55432}
DATA=$WORK/pg/data; RUN=$WORK/pg/run
case "${1:-status}" in
  start)
    if [ -f "$DATA/postmaster.pid" ] && "$PGBIN/pg_ctl" -D "$DATA" status >/dev/null 2>&1; then
      echo "postgres already up: socket $RUN port $PGPORT"; exit 0
    fi
    mkdir -p "$RUN"
    if [ ! -f "$DATA/PG_VERSION" ]; then
      "$PGBIN/initdb" -D "$DATA" -U odoo --auth=trust -E UTF8 --locale=C.UTF-8 >/dev/null
    fi
    "$PGBIN/pg_ctl" -D "$DATA" -l "$WORK/pg/server.log" -w -o \
      "-p $PGPORT -k $RUN -c listen_addresses='' -c shared_buffers=32MB -c max_connections=30 -c fsync=off -c synchronous_commit=off -c full_page_writes=off" start >/dev/null
    echo "postgres up: socket $RUN port $PGPORT";;
  stop) "$PGBIN/pg_ctl" -D "$DATA" -m fast stop >/dev/null && echo stopped;;
  status) "$PGBIN/pg_ctl" -D "$DATA" status || true;;
esac
