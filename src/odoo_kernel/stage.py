"""Stage excluded official addons into an external addons directory (verbatim, same commit)."""
from __future__ import annotations

import ast
import json
import tarfile
from pathlib import Path

from .gitsrc import GitSource
from .manifests import load_addons


def py_imports(src: GitSource, path: str) -> set[str]:
    """Addons imported by non-test python code of an addon (`odoo.addons.X`), declared or not."""
    found = src.grep(r'odoo\.addons\.[a-z0-9_]+', [f'{path}/*.py', f':!{path}/tests/*', f':!{path}/**/tests/*'])
    return {x.rsplit('.', 1)[1] for x in found} - {path.rsplit('/', 1)[1]}


def module_refs(src: GitSource, path: str) -> set[str]:
    """`base.module_X` xmlids used by non-test data of an addon. Odoo creates those records only
    for addons present on disk (ir.module.module.update_list), so X must be on the addons path."""
    found = src.grep(r'base\.module_[a-z0-9_]+', [f'{path}/*.xml', f'{path}/*.csv', f'{path}/*.py',
                                                    f':!{path}/tests/*', f':!{path}/**/tests/*'])
    return {x.split('.module_', 1)[1] for x in found}


def resolve(src: GitSource, dist_meta: dict, modules: list[str]) -> tuple[dict, dict]:
    """Closure over manifest `depends` AND python imports. Returns (name->path, undeclared)."""
    addons = load_addons(src)
    kept = set(dist_meta['profile']['addons']) | set(dist_meta['profile'].get('support_addons', []))
    todo, staged, undeclared = list(modules), {}, {}
    while todo:
        m = todo.pop()
        if m in kept or m in staged:
            continue
        if m not in addons:
            raise KeyError(f'addon {m} not found at {src.commit}')
        a = addons[m]
        staged[m] = a.path
        deps = set(a.depends)
        extra = {x for x in py_imports(src, a.path) if x in addons} - deps - {'base'}
        if extra:
            undeclared[m] = sorted(extra)
        todo += sorted(deps | extra)
    return staged, undeclared


def presence_only(src: GitSource, dist_meta: dict, staged: dict) -> dict:
    """Addons referenced as `base.module_X` by staged addons: staged verbatim so their module
    record exists, WITHOUT their dependencies (they are not meant to be installed)."""
    addons = load_addons(src)
    kept = set(dist_meta['profile']['addons']) | set(dist_meta['profile'].get('support_addons', []))
    extra = {}
    for name, path in sorted(staged.items()):
        for ref in sorted(module_refs(src, path)):
            if ref in addons and ref not in staged and ref not in kept and ref not in extra:
                extra[ref] = addons[ref].path
    return extra


def stage(src: GitSource, dist_meta: dict, out: Path, modules: list[str] | None = None, *, all_addons=False) -> dict:
    if src.commit != dist_meta['upstream']['commit']:
        raise ValueError('staging must use the same upstream commit as the distribution')
    kept = set(dist_meta['profile']['addons']) | set(dist_meta['profile'].get('support_addons', []))
    if all_addons:
        addons = load_addons(src, roots=('addons',))
        staged = {n: a.path for n, a in addons.items() if n not in kept}
        undeclared = {}
        reference_only = {}
    else:
        staged, undeclared = resolve(src, dist_meta, modules or [])
        reference_only = presence_only(src, dist_meta, staged)
        staged = {**staged, **reference_only}
    out.mkdir(parents=True, exist_ok=False)
    proc = src.archive_stream(sorted(staged.values()))
    with tarfile.open(fileobj=proc.stdout, mode='r|') as tf:
        for member in tf:
            parts = member.name.split('/')
            member.name = '/'.join(parts[1:] if parts[0] == 'addons' else parts[2:])
            if member.name:
                tf.extract(member, out, filter='data')
    if proc.wait():
        raise RuntimeError(proc.stderr.read().decode())
    return {'staged': sorted(staged), 'undeclared_python_imports': undeclared,
            'reference_only': sorted(reference_only)}
