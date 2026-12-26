#!/usr/bin/env bash
# Independent reproducibility check: two fresh shallow fetches of the locked commit into separate
# caches, two builds with archives, then a byte comparison of trees, manifests and archives.
# Usage: scripts/repro_check.sh [profile] [workdir]   (network: ~2 x 250 MB download)
set -euo pipefail
HERE=$(cd "$(dirname "$0")/.." && pwd)
# lock of the series to use: ODOO_KERNEL_SERIES (default: the newest series in upstream/)
LOCK=$(cd "$HERE" && PYTHONPATH=src python3 -c 'import os; from odoo_kernel.locks import lock_path; print(lock_path(os.environ.get("ODOO_KERNEL_SERIES") or None).resolve())')
PROFILE=${1:-kernel}
W=${2:-$(mktemp -d)}
for r in a b; do
  "$HERE/bin/odoo-kernel" --cache "$W/cache-$r" --lock "$LOCK" fetch >/dev/null
  "$HERE/bin/odoo-kernel" --cache "$W/cache-$r" --lock "$LOCK" \
    build --profile "$PROFILE" --out "$W/dist-$r" --archive-dir "$W/out-$r" >/dev/null
done
NAME=$(basename "$(ls "$W"/out-a/*.tar.gz)" .tar.gz)
"$HERE/bin/odoo-kernel" compare "$W/dist-a" "$W/dist-b" --archive-a "$W/out-a/$NAME.json" --archive-b "$W/out-b/$NAME.json"
cmp "$W/out-a/$NAME.tar.gz" "$W/out-b/$NAME.tar.gz"
echo "reproducible: $NAME $(cut -d' ' -f1 "$W/out-a/$NAME.tar.gz.sha256")"
