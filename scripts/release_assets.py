#!/usr/bin/env python3
"""Assemble the assets of a release from the CI distribution artifacts.

    scripts/release_assets.py DIST_DIR OUT_DIR --version 0.1.0 [--generator GEN_DIR] [--images IMAGES_DIR]

DIST_DIR   the 'odoo-kernel-distributions' CI artifact: per series and profile <id>.tar.gz,
           .tar.gz.sha256, <id>.json and <id>.BUILD-MANIFEST.json (every series needs every profile,
           all of one series built from the same upstream commit)
OUT_DIR    receives every release asset, RELEASE-NOTES.md and SHA256SUMS
GEN_DIR    optional: generator sdist/wheel to include
IMAGES_DIR optional: image-<series>-<profile>.json files from image-publish.yml, merged into images.json

The Compose bundle is a deterministic archive (same bytes for the same sources and version).
"""
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from odoo_kernel.archive import write_archive  # noqa: E402
from odoo_kernel.locks import _key as series_key  # noqa: E402
from odoo_kernel.versioning import SEMVER, image_tags, parse_distribution, release_name  # noqa: E402

COMPOSE_FILES = ['compose.yaml', '.env.example', 'config/odoo.conf', 'addons/README.md']
PROFILE_ORDER = ['kernel', 'kernel-core', 'kernel-strict']


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def source_epoch() -> int:
    out = subprocess.run(['git', '-C', str(ROOT), 'log', '-1', '--format=%ct'], capture_output=True, text=True)
    return int(out.stdout.strip()) if out.returncode == 0 and out.stdout.strip() else 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('dist_dir'); ap.add_argument('out_dir')
    ap.add_argument('--version', required=True)
    ap.add_argument('--generator'); ap.add_argument('--images')
    a = ap.parse_args()
    if not SEMVER.fullmatch(a.version):
        sys.exit(f'not a SemVer version: {a.version}')
    src, out = Path(a.dist_dir), Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)

    manifests = {}                      # series -> profile -> manifest
    for m in sorted(src.glob('*.BUILD-MANIFEST.json')):
        meta = json.loads(m.read_text())
        name = meta['distribution']['name']
        parse_distribution(name)
        tgz = src / f'{name}.tar.gz'
        want = (src / f'{name}.tar.gz.sha256').read_text().split()[0]
        if sha256(tgz) != want:
            sys.exit(f'checksum mismatch: {tgz.name}')
        # release assets carry the generator version after the series; the archive is unchanged
        # (its top directory is still the distribution id)
        rel = release_name(name, a.version)
        for suffix in ('.tar.gz', '.json', '.BUILD-MANIFEST.json'):
            shutil.copy2(src / f'{name}{suffix}', out / f'{rel}{suffix}')
        (out / f'{rel}.tar.gz.sha256').write_text(f'{want}  {rel}.tar.gz\n')
        manifests.setdefault(meta['distribution']['series'], {})[meta['profile']['name']] = meta
    if not manifests:
        sys.exit(f'no distribution in {src}')
    manifests = dict(sorted(manifests.items(), key=lambda kv: series_key(kv[0])))
    for series, by_profile in manifests.items():
        if sorted(by_profile) != sorted(PROFILE_ORDER):
            sys.exit(f'{series}: expected profiles {PROFILE_ORDER}, got {sorted(by_profile)}')
        commits = {m['upstream']['commit'] for m in by_profile.values()}
        if len(commits) != 1:
            sys.exit(f'{series}: distributions of different upstream commits: {commits}')

    # Compose bundle (deterministic)
    with tempfile.TemporaryDirectory() as t:
        bundle = Path(t) / f'odoo-kernel-compose-{a.version}'
        for f in COMPOSE_FILES:
            (bundle / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / 'container' / f, bundle / f)
        write_archive(bundle, bundle.name, source_epoch(), out)
        for extra in out.glob(f'{bundle.name}.*'):
            if not extra.name.endswith('.tar.gz'):
                extra.unlink()

    if a.generator:
        for f in sorted(Path(a.generator).iterdir()):
            shutil.copy2(f, out / f.name)

    images = []
    if a.images:
        for f in sorted(Path(a.images).rglob('image-*.json')):
            images.append(json.loads(f.read_text()))
        images.sort(key=lambda i: (series_key(i['series']), PROFILE_ORDER.index(i['profile'])))
        built = {(s, p) for s, by_profile in manifests.items() for p in by_profile}
        if {(i['series'], i['profile']) for i in images} != built:
            sys.exit('images.json does not cover exactly the released distributions')
        (out / 'images.json').write_text(json.dumps(images, indent=1) + '\n')

    (out / 'RELEASE-NOTES.md').write_text(notes(a.version, manifests, images))
    sums = [f'{sha256(p)}  {p.name}' for p in sorted(out.iterdir()) if p.is_file() and p.name != 'SHA256SUMS']
    (out / 'SHA256SUMS').write_text('\n'.join(sums) + '\n')
    print('\n'.join(sums))
    return 0


def notes(version: str, manifests: dict, images: list) -> str:
    newest = next(reversed(manifests))
    lines = [f'# odoo-kernel {version}', '',
             'Odoo Community series in this release: ' + ', '.join(f'`{s}`' for s in manifests) + '. '
             'Every upstream file is byte-identical to the upstream commit of its series, except the declared, '
             'deterministic transformations that remove Odoo Enterprise commercial promotions '
             '(docs/enterprise-promotions.md) or fix an upstream defect (docs/upstream-fixes.md); '
             'see each BUILD-MANIFEST.json.', '']
    for series, by_profile in manifests.items():
        up = next(iter(by_profile.values()))['upstream']
        lines += [f'## Odoo {series}', '',
                  f"Upstream commit [`{up['commit']}`]({up['repository'].removesuffix('.git')}/commit/{up['commit']}) "
                  f"({up['commit_date']}).", '',
                  '| Profile | Status | Archive | Create a database with | Installed addons |',
                  '|---|---|---|---|---|']
        for p in PROFILE_ORDER:
            m = by_profile[p]
            lines.append(f"| `{p}` | {m['profile']['status']} | `{release_name(m['distribution']['name'], version)}.tar.gz` | "
                         f"`-i {','.join(m['profile']['init_modules'])}` | {', '.join(m['profile']['addons'])} |")
        lines.append('')
    lines += ['## Container images', '']
    if images:
        lines += ['Pin deployments to the digest (docs/versioning.md):', '']
        lines += [f"- `{i['series']}` `{i['profile']}`: `{i['pinned']}`" for i in images]
        lines += ['', 'Moving tags (added when this release is published): ' + ', '.join(
            f"`{t}`" for i in images for t in i['moving_tags'])]
    else:
        lines += ['Image tags of this release (pushed by the release workflow):', '']
        for series, by_profile in manifests.items():
            for p in PROFILE_ORDER:
                t = image_tags(by_profile[p]['distribution']['name'], 'release', version=version,
                               default_profile=p == 'kernel', newest_series=series == newest)
                lines.append(f"- `{series}` `{p}`: `{t['immutable']}` (moving: {', '.join(t['moving'])})")
    lines += ['', 'Each archive unpacks into a directory named after its distribution id '
              '(`odoo-kernel-<series>-<profile>-<date>-<sha12>`), as recorded in its BUILD-MANIFEST.json.']
    lines += ['', '## Verify', '', '```', 'sha256sum -c SHA256SUMS --ignore-missing', '```', '',
              'Installation, configuration, upgrades and rollback: see the `docs/` directory of the source '
              f'tree at tag `v{version}`.', '']
    return '\n'.join(lines)

if __name__ == '__main__':
    sys.exit(main())
