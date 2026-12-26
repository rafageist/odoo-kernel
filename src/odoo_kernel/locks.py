"""Upstream locks: one file per Odoo series, upstream/<series>.json (see docs/versioning.md).

Each lock is the single source of truth of the upstream revision of its series:
{"repository": ..., "branch": "<series>", "commit": "<40 hex>"}. The set of lock files is the set of
supported series; the newest one is the default.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

LOCK_DIR = 'upstream'
SERIES = re.compile(r'(\d+)\.(\d+)')


def _key(series: str) -> tuple[int, int]:
    m = SERIES.fullmatch(series)
    if not m:
        raise ValueError(f'not an Odoo series: {series!r}')
    return int(m.group(1)), int(m.group(2))


def locked_series(root: Path = Path('.')) -> list[str]:
    """Series that have a lock under <root>/upstream, oldest first."""
    names = [p.stem for p in (Path(root) / LOCK_DIR).glob('*.json') if SERIES.fullmatch(p.stem)]
    return sorted(names, key=_key)


def newest_series(root: Path = Path('.')) -> str | None:
    s = locked_series(root)
    return s[-1] if s else None


def lock_path(series: str | None = None, root: Path = Path('.')) -> Path:
    """Lock file of a series (default: the newest locked series)."""
    series = series or newest_series(root)
    if not series:
        raise FileNotFoundError(f'no upstream lock under {Path(root) / LOCK_DIR}')
    _key(series)
    return Path(root) / LOCK_DIR / f'{series}.json'


def read_lock(path: Path) -> dict:
    lock = json.loads(Path(path).read_text())
    if Path(path).parent.name == LOCK_DIR and SERIES.fullmatch(Path(path).stem) and lock.get('branch') != Path(path).stem:
        raise ValueError(f'{path}: branch {lock.get("branch")!r} does not match the file name')
    return lock
