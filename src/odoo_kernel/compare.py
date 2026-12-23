"""Compare two independently generated distributions (and their archives)."""
from __future__ import annotations

import json
from pathlib import Path

from .build import MANIFEST_FILE, SUMS_FILE


def compare(a: Path, b: Path, archive_a: Path | None = None, archive_b: Path | None = None) -> dict:
    diffs = []
    for f in (MANIFEST_FILE, SUMS_FILE):
        if (a / f).read_bytes() != (b / f).read_bytes():
            diffs.append(f'{f} differs')
    fa = {e['path']: e['sha256'] for e in json.loads((a / MANIFEST_FILE).read_text())['files']}
    fb = {e['path']: e['sha256'] for e in json.loads((b / MANIFEST_FILE).read_text())['files']}
    diffs += [f'only in A: {p}' for p in sorted(set(fa) - set(fb))]
    diffs += [f'only in B: {p}' for p in sorted(set(fb) - set(fa))]
    diffs += [f'content differs: {p}' for p in sorted(set(fa) & set(fb)) if fa[p] != fb[p]]
    res = {'identical_trees': not diffs, 'differences': diffs[:50], 'files': len(fa)}
    if archive_a and archive_b:
        ia, ib = json.loads(archive_a.read_text()), json.loads(archive_b.read_text())
        res['archive'] = {
            'tar_sha256_equal': ia['archive']['tar_sha256'] == ib['archive']['tar_sha256'],
            'tar_gz_sha256_equal': ia['archive']['sha256'] == ib['archive']['sha256'],
            'a': ia['archive'], 'b': ib['archive']}
    res['identical'] = res['identical_trees'] and (
        'archive' not in res or res['archive']['tar_sha256_equal'])
    return res
