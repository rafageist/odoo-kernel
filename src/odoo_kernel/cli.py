"""odoo-kernel command line."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from . import __version__, profiles


def _lock_file(args) -> Path | None:
    """--lock (or ODOO_KERNEL_LOCK), else upstream/<--series>.json, else the newest locked series."""
    from .locks import lock_path
    if args.lock:
        return Path(args.lock)
    try:
        return lock_path(args.series)
    except FileNotFoundError:
        return None


def _lock(args) -> dict:
    from .locks import read_lock
    lock = {}
    path = _lock_file(args)
    if path and path.is_file():
        lock = read_lock(path)
    elif args.lock or args.series:
        sys.exit(f'no lock file {path}')
    if getattr(args, 'commit', None):
        lock['commit'] = args.commit
    if getattr(args, 'repository', None):
        lock['repository'] = args.repository
    if 'commit' not in lock:
        sys.exit('no upstream commit: give --commit or a lock file (--lock)')
    return lock


def _source(args, commit=None, repository=None, branch=None):
    from .gitsrc import GitSource
    lock = _lock(args) if commit is None else {'commit': commit, 'repository': repository, 'branch': branch}
    return GitSource(Path(args.cache), lock['commit'], lock.get('repository'), lock.get('branch')).ensure(), lock


def _print(obj, ok=True):
    print(json.dumps(obj, indent=1))
    return 0 if ok else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog='odoo-kernel', description=__doc__)
    ap.add_argument('--version', action='version', version=__version__)
    ap.add_argument('--cache', default=os.environ.get('ODOO_KERNEL_CACHE', 'work/upstream'),
                    help='git cache holding the upstream commit (default: work/upstream)')
    ap.add_argument('--series', default=os.environ.get('ODOO_KERNEL_SERIES') or None,
                    help='Odoo series whose lock upstream/<series>.json to use (default: the newest locked series)')
    ap.add_argument('--lock', default=os.environ.get('ODOO_KERNEL_LOCK') or None,
                    help='explicit lock file (overrides --series)')
    sub = ap.add_subparsers(dest='cmd', required=True)

    sub.add_parser('profiles', help='list profiles')
    sub.add_parser('series', help='locked Odoo series, oldest first, as one compact JSON list')
    p = sub.add_parser('fetch', help='fetch the locked upstream commit into the cache')
    p.add_argument('--commit'); p.add_argument('--repository')
    p = sub.add_parser('build', help='build a distribution')
    p.add_argument('--profile', default=None, help='profile name or JSON file (default: the default profile)')
    p.add_argument('--commit'); p.add_argument('--repository')
    p.add_argument('--out', required=True); p.add_argument('--archive-dir')
    p.add_argument('--force', action='store_true', help='replace an existing, different output')
    p = sub.add_parser('verify', help='verify a distribution (integrity; upstream identity if the commit is cached)')
    p.add_argument('dist'); p.add_argument('--offline', action='store_true')
    p.add_argument('--strict', action='store_true', help='also reject __pycache__ bytecode written at runtime')
    p = sub.add_parser('stage', help='stage excluded official addons into an external addons dir')
    p.add_argument('dist', help='distribution directory or its BUILD-MANIFEST.json')
    p.add_argument('out'); p.add_argument('modules', nargs='*')
    p.add_argument('--all', action='store_true', help='all upstream addons/ except the kernel ones')
    p = sub.add_parser('check-path', help='check external addons paths against the compatibility contract')
    p.add_argument('dist'); p.add_argument('paths', nargs='+')
    p = sub.add_parser('analyze', help='static references from shipped addons to excluded addons')
    p.add_argument('dist')
    sub.add_parser('survey-imports', help='upstream addons importing addons they do not depend on')
    sub.add_parser('survey-module-refs', help='upstream addons referencing base.module_X of addons they do not depend on')
    p = sub.add_parser('image-tags', help='OCI image tags of a distribution (docs/versioning.md)')
    p.add_argument('dist', help='distribution directory or its BUILD-MANIFEST.json')
    p.add_argument('--mode', choices=['release', 'rolling'], required=True)
    p.add_argument('--version'); p.add_argument('--generator-commit')
    p.add_argument('--newest-series', help="series that gets 'latest' (default: the newest locked series)")
    p = sub.add_parser('compare', help='compare two builds (and their archive descriptors)')
    p.add_argument('a'); p.add_argument('b')
    p.add_argument('--archive-a'); p.add_argument('--archive-b')
    args = ap.parse_args(argv)

    if args.cmd == 'profiles':
        return _print([pr.as_dict() for pr in profiles.available()])
    if args.cmd == 'series':
        from .locks import locked_series
        print(json.dumps(locked_series()))
        return 0
    if args.cmd == 'fetch':
        src, lock = _source(args)
        return _print({'commit': src.commit, 'cache': str(src.cache)})
    if args.cmd == 'build':
        from .build import BuildError, build
        prof = profiles.load(args.profile) if args.profile else profiles.default()
        src, lock = _source(args)
        try:
            res = build(prof, src, Path(args.out), archive_dir=Path(args.archive_dir) if args.archive_dir else None,
                        force=args.force, branch=lock.get('branch'))
        except BuildError as e:
            print(f'build failed: {e}', file=sys.stderr)
            return 1
        return _print(res)
    if args.cmd in ('verify', 'stage', 'analyze'):
        from .verify import load_manifest
        dist = Path(args.dist)
        meta = load_manifest(dist)
    if args.cmd == 'verify':
        from .verify import verify_integrity, verify_upstream
        problems = verify_integrity(dist, strict=args.strict)
        checked = ['integrity']
        if not args.offline:
            src, _ = _source(args, meta['upstream']['commit'], meta['upstream']['repository'],
                            meta['upstream'].get('branch'))
            problems += verify_upstream(dist, src)
            checked.append('upstream')
        return _print({'dist': str(dist), 'checked': checked, 'files': len(meta['files']),
                       'commit': meta['upstream']['commit'], 'ok': not problems, 'problems': problems[:100]},
                      ok=not problems)
    if args.cmd == 'stage':
        from .stage import stage
        src, _ = _source(args, meta['upstream']['commit'], meta['upstream']['repository'],
                            meta['upstream'].get('branch'))
        return _print(stage(src, meta, Path(args.out), args.modules, all_addons=args.all))
    if args.cmd == 'check-path':
        from .check import check_paths
        from .verify import load_manifest
        res = check_paths(load_manifest(Path(args.dist)), [Path(p) for p in args.paths])
        return _print(res, ok=res['ok'])
    if args.cmd == 'analyze':
        from .analyze import references
        src, _ = _source(args, meta['upstream']['commit'], meta['upstream']['repository'],
                            meta['upstream'].get('branch'))
        return _print(references(dist, meta, src))
    if args.cmd == 'survey-imports':
        from .analyze import undeclared_imports
        src, _ = _source(args)
        return _print(undeclared_imports(src))
    if args.cmd == 'survey-module-refs':
        from .analyze import undeclared_module_refs
        src, _ = _source(args)
        return _print(undeclared_module_refs(src))
    if args.cmd == 'image-tags':
        from .verify import load_manifest
        from .versioning import image_tags
        meta = load_manifest(Path(args.dist))
        try:
            from .locks import newest_series
            tags = image_tags(meta['distribution']['name'], args.mode, version=args.version,
                              generator_commit=args.generator_commit,
                              default_profile=meta['profile']['name'] == profiles.default().name,
                              newest_series=meta['distribution']['series'] == (args.newest_series or newest_series()))
        except ValueError as e:
            print(str(e), file=sys.stderr)
            return 1
        return _print(tags)
    if args.cmd == 'compare':
        from .compare import compare
        res = compare(Path(args.a), Path(args.b), Path(args.archive_a) if args.archive_a else None,
                      Path(args.archive_b) if args.archive_b else None)
        return _print(res, ok=res['identical'])
    return 2
