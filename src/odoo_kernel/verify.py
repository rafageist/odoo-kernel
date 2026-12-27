"""Verification of a built distribution: integrity (offline) and upstream identity (needs git)."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

from . import placeholders, transforms
from .build import MANIFEST_FILE, SCHEMAS, SUMS_FILE, content_digest, git_blob_id
from .gitsrc import GitSource


def load_manifest(dist: Path) -> dict:
    """From a distribution directory, or directly from a BUILD-MANIFEST.json file (a release asset)."""
    dist = Path(dist)
    return json.loads((dist if dist.is_file() else dist / MANIFEST_FILE).read_text())


def is_runtime_artifact(rel: str) -> bool:
    """Python bytecode written next to the sources when Odoo runs from the tree."""
    return '/__pycache__/' in f'/{rel}' and rel.endswith('.pyc')


def verify_integrity(dist: Path, strict: bool = False) -> list[str]:
    """Problems found (empty list = intact). Bytecode caches are ignored unless strict."""
    problems = []
    if not (dist / MANIFEST_FILE).is_file() or not (dist / SUMS_FILE).is_file():
        return [f'{dist}: missing {MANIFEST_FILE} or {SUMS_FILE}']
    meta = load_manifest(dist)
    if meta.get('schema') not in SCHEMAS:
        problems.append(f'unknown manifest schema {meta.get("schema")!r}')
    listed = {f['path']: f for f in meta['files']}
    on_disk = set()
    for dp, _, fns in os.walk(dist):
        for n in fns:
            rel = Path(dp, n).relative_to(dist).as_posix()
            if rel not in (MANIFEST_FILE, SUMS_FILE) and (strict or not is_runtime_artifact(rel)):
                on_disk.add(rel)
    for rel in sorted(on_disk - set(listed)):
        problems.append(f'not in manifest: {rel}')
    for rel in sorted(set(listed) - on_disk):
        problems.append(f'missing: {rel}')
    for rel in sorted(on_disk & set(listed)):
        p, e = dist / rel, listed[rel]
        data = p.read_bytes()
        mode = '0755' if p.stat().st_mode & 0o100 else '0644'
        if hashlib.sha256(data).hexdigest() != e['sha256'] or len(data) != e['size']:
            problems.append(f'content changed: {rel}')
        elif e['origin'] in ('upstream', 'transformed') and git_blob_id(data) != e.get('git_blob'):
            problems.append(f'git blob mismatch: {rel}')
        if mode != e['mode']:
            problems.append(f'mode changed: {rel}')
    sums = {}
    for line in (dist / SUMS_FILE).read_text().splitlines():
        sha, rel = line.split('  ', 1)
        sums[rel] = sha
    expected_sums = set(listed) | {MANIFEST_FILE}
    if set(sums) != expected_sums:
        problems.append('SHA256SUMS does not list exactly the distribution files')
    for rel, sha in sums.items():
        if (dist / rel).is_file() and hashlib.sha256((dist / rel).read_bytes()).hexdigest() != sha:
            problems.append(f'SHA256SUMS mismatch: {rel}')
    if content_digest(meta['files']) != meta['distribution']['content_digest']:
        problems.append('content_digest mismatch')
    generated = {f['path'] for f in meta['files'] if f['origin'] == 'generated'}
    declared = {g['path'] for g in meta['generated_files']}
    if generated != declared:
        problems.append(f'generated files differ from declaration: {sorted(generated ^ declared)}')
    transformed = {f['path']: f for f in meta['files'] if f['origin'] == 'transformed'}
    declared_tr = {t['path']: t for t in meta.get('transformations', [])}
    if set(transformed) != set(declared_tr):
        problems.append(f'transformed files differ from declaration: {sorted(set(transformed) ^ set(declared_tr))}')
    for rel in sorted(set(transformed) & set(declared_tr)):
        f, t = transformed[rel], declared_tr[rel]
        if (f['sha256'], f.get('git_blob'), f.get('upstream_git_blob')) != (t['sha256'], t['git_blob'], t['upstream_git_blob']):
            problems.append(f'transformation record does not match the file: {rel}')
    if bad := sorted({f['origin'] for f in meta['files']} - {'upstream', 'transformed', 'generated'}):
        problems.append(f'unknown file origins: {bad}')
    for ph in meta['placeholders']:
        problems += placeholders.validate_dir(dist / 'addons' / ph['addon'], ph)
    addon_dirs = {p.parent.name for root in ('odoo/addons', 'addons') for p in (dist / root).glob('*/__manifest__.py')}
    expected_addons = (set(meta['profile']['addons']) | set(meta['profile'].get('support_addons', []))
                       | {ph['addon'] for ph in meta['placeholders']})
    if addon_dirs != expected_addons:
        problems.append(f'addon set differs from profile: {sorted(addon_dirs ^ expected_addons)}')
    return problems


def verify_upstream(dist: Path, src: GitSource) -> list[str]:
    """Every upstream-origin file equals the commit's blob; every transformed file is the declared
    transformation of the commit's blob, applied again here; kept addons and root files complete."""
    meta = load_manifest(dist)
    problems = []
    if src.commit != meta['upstream']['commit']:
        problems.append(f"commit {src.commit} != manifest {meta['upstream']['commit']}")
        return problems
    if src.tree_id() != meta['upstream']['tree']:
        problems.append('upstream tree id mismatch')
    tree = src.ls_tree()
    files = {f['path']: f for f in meta['files']}
    for rel, f in files.items():
        if f['origin'] == 'upstream':
            if rel not in tree:
                problems.append(f'declared upstream but absent at commit: {rel}')
            elif tree[rel][1] != git_blob_id((dist / rel).read_bytes()):
                problems.append(f'differs from upstream: {rel}')
        elif f['origin'] == 'transformed':
            problems += _verify_transformed(dist, meta, src, tree, f)
        elif rel in tree:
            problems.append(f'generated file shadows an upstream path: {rel}')
    for a in meta['addons']:
        if src.tree_id(a['path']) != a['upstream_tree']:
            problems.append(f"addon tree id mismatch: {a['name']}")
        for p in tree:
            if p.startswith(a['path'] + '/') and p not in files:
                problems.append(f'incomplete addon {a["name"]}: missing {p}')
    for p in ('LICENSE', 'COPYRIGHT'):
        if files.get(p, {}).get('origin') != 'upstream':
            problems.append(f'upstream notice missing: {p}')
    return problems


def _verify_transformed(dist: Path, meta: dict, src: GitSource, tree: dict, f: dict) -> list[str]:
    rel = f['path']
    if rel not in tree:
        return [f'declared transformed but absent at commit: {rel}']
    if tree[rel][1] != f.get('upstream_git_blob'):
        return [f'upstream blob of transformed file differs from the commit: {rel}']
    spec = next((s for s in transforms.SPECS.get(meta['distribution']['series'], ()) if s.path == rel), None)
    if spec is None:
        return [f'no transformation of this generator applies to {rel}']
    try:
        expected, _ = transforms.apply(spec, src.read(rel))
    except transforms.TransformError as e:
        return [f'transformation no longer applies to {rel}: {e}']
    if expected != (dist / rel).read_bytes():
        return [f'transformed file is not the declared transformation of the upstream blob: {rel}']
    return []
