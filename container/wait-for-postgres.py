#!/usr/bin/env python3
"""Wait until PostgreSQL accepts connections (libpq settings come from PG* variables)."""
import sys
import time

import psycopg2

timeout = float(sys.argv[1]) if len(sys.argv) > 1 else 60
deadline = time.monotonic() + timeout
while True:
    try:
        psycopg2.connect(dbname='postgres', connect_timeout=5).close()
        break
    except psycopg2.OperationalError as e:
        if time.monotonic() > deadline:
            print(f'PostgreSQL not reachable after {timeout:.0f}s: {e}', file=sys.stderr)
            sys.exit(1)
        time.sleep(1)
