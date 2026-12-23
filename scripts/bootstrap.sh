#!/usr/bin/env bash
# Local development environment under work/ (nothing outside this checkout is touched):
#   work/upstream  locked upstream commit (shallow fetch by SHA)
#   work/venv      Python 3.12 with the commit's requirements.txt + test tools
#   work/pg        private PostgreSQL on a unix socket only (scripts/pg.sh)
# KERNEL_SKIP_LDAP=1 skips python-ldap (needs libldap2-dev/libsasl2-dev; only auth_ldap uses it).
set -euo pipefail
HERE=$(cd "$(dirname "$0")/.." && pwd); WORK=$HERE/work
mkdir -p "$WORK"
"$HERE/bin/odoo-kernel" --cache "$WORK/upstream" --lock "$HERE/upstream.lock.json" fetch >/dev/null
if [ ! -x "$WORK/venv/bin/python" ]; then
  uv venv -q --python 3.12 "$WORK/venv"
  COMMIT=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["commit"])' "$HERE/upstream.lock.json")
  git -C "$WORK/upstream" show "$COMMIT:requirements.txt" > "$WORK/requirements.txt"
  [ "${KERNEL_SKIP_LDAP:-0}" = 1 ] && sed -i '/^python-ldap/d' "$WORK/requirements.txt"
  VIRTUAL_ENV=$WORK/venv uv pip install -q -r "$WORK/requirements.txt" -r "$HERE/tests/requirements.txt"
fi
[ -n "${PGHOST:-}" ] || "$HERE/scripts/pg.sh" start
