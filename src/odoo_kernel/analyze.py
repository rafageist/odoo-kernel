"""Static dependency analysis (read-only)."""
from __future__ import annotations

import os
import re
from collections import defaultdict
from pathlib import Path

from .gitsrc import GitSource
from .manifests import dep_closure, load_addons

PY_IMPORT = re.compile(r'(?:from|import)\s+odoo\.addons\.([a-z0-9_]+)|from\s+odoo\.addons\s+import\s+([a-z0-9_, ]+)')
XMLID = re.compile(r'''(?:ref|inherit_id|t-call|t-call-assets|groups|parent|action|eval|domain|context|\bref\(|env\.ref\(|_for_xml_id\(|%\()\s*[=(]?\s*["']?!?([a-z0-9_]+)\.([a-zA-Z0-9_]+)''')
ASSET_PATH = re.compile(r'''["'](?:/)?([a-z0-9_]+)/static/''')
ASSET_BUNDLE = re.compile(r'''["']([a-z0-9_]+)\.(assets_[a-z0-9_]+)["']''')
JS_IMPORT = re.compile(r'''(?:from|import)\s*\(?\s*["']@([a-z0-9_]+)/''')
SCSS_IMPORT = re.compile(r'''@import\s+["'](?:/)?([a-z0-9_]+)/static''')


def references(dist: Path, dist_meta: dict, src: GitSource) -> dict:
    """References from shipped addons to upstream addons that are not shipped."""
    upstream = set(load_addons(src))
    kept = {a['name']: a['path'] for a in dist_meta['addons']}
    outside = upstream - set(kept)
    hits = defaultdict(lambda: defaultdict(set))
    for name, rel in kept.items():
        base = dist / rel
        for dp, dns, fns in os.walk(base):
            for fn in fns:
                ext = os.path.splitext(fn)[1]
                if ext not in ('.py', '.xml', '.csv', '.js', '.scss', '.css'):
                    continue
                p = Path(dp, fn)
                r = p.relative_to(dist / Path(rel).parent).as_posix()
                is_test = '/tests/' in f'/{r}' or '/static/tests/' in r
                for i, line in enumerate(p.read_text(encoding='utf-8', errors='replace').splitlines(), 1):
                    loc = f'{r}:{i}' + (' [test]' if is_test else '')
                    cands = []
                    if ext == '.py':
                        for a, b in PY_IMPORT.findall(line):
                            cands += [('python-import', t) for t in ([a] if a else [x.strip() for x in b.split(',')])]
                    if ext in ('.py', '.xml', '.csv'):
                        cands += [('xmlid', t) for t, _ in XMLID.findall(line)]
                    cands += [('asset-path', t) for t in ASSET_PATH.findall(line)]
                    cands += [('asset-bundle', t) for t, _ in ASSET_BUNDLE.findall(line)]
                    if ext == '.js':
                        cands += [('js-import', t) for t in JS_IMPORT.findall(line)]
                    if ext in ('.scss', '.css'):
                        cands += [('scss-import', t) for t in SCSS_IMPORT.findall(line)]
                    for kind, t in cands:
                        if t in outside:
                            hits[t][kind].add(loc)
    return {t: {k: sorted(v) for k, v in kinds.items()} for t, kinds in sorted(hits.items())}


def undeclared_imports(src: GitSource) -> dict:
    """Upstream addons whose non-test python code imports addons outside their dependency closure."""
    addons = load_addons(src)
    path_to_name = {a.path: n for n, a in addons.items()}
    out = src.git('grep', '-nE', r'odoo\.addons\.[a-z0-9_]+', src.commit, '--', '*.py', check=False).stdout
    res: dict[str, dict[str, str]] = {}
    closures: dict[str, set] = {}
    for line in out.splitlines():
        _, path, lineno, code = line.split(':', 3)
        parts = path.split('/')
        root = '/'.join(parts[:3]) if path.startswith('odoo/addons/') else '/'.join(parts[:2])
        name = path_to_name.get(root)
        if not name or name.startswith('test_') or any(d in ('tests', 'static', 'upgrades', 'migrations') for d in parts):
            continue
        if code.lstrip().startswith('#'):
            continue
        closure = closures.setdefault(name, dep_closure(addons, [name]))
        for t in re.findall(r'odoo\.addons\.([a-z0-9_]+)', code):
            if t in addons and t not in closure:
                res.setdefault(name, {}).setdefault(t, f'{path}:{lineno}')
    return dict(sorted(res.items()))


def undeclared_module_refs(src: GitSource) -> dict:
    """Upstream addons whose data reference `base.module_X` records of addons outside their
    dependency closure (those records exist only when X is present on disk)."""
    addons = load_addons(src)
    path_to_name = {a.path: n for n, a in addons.items()}
    out = src.git('grep', '-nE', r'base\.module_[a-z0-9_]+', src.commit, '--', '*.xml', '*.csv', '*.py',
                  check=False).stdout
    res: dict[str, dict[str, str]] = {}
    closures: dict[str, set] = {}
    for line in out.splitlines():
        _, path, lineno, code = line.split(':', 3)
        parts = path.split('/')
        root = '/'.join(parts[:3]) if path.startswith('odoo/addons/') else '/'.join(parts[:2])
        name = path_to_name.get(root)
        if not name or name.startswith('test_') or 'tests' in parts or name == 'base':
            continue
        closure = closures.setdefault(name, dep_closure(addons, [name]))
        for t in re.findall(r'base\.module_([a-z0-9_]+)', code):
            if t in addons and t not in closure:
                res.setdefault(name, {}).setdefault(t, f'{path}:{lineno}')
    return dict(sorted(res.items()))
