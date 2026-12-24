#!/usr/bin/env python3
"""Assemble the assets of a release from the CI distribution artifacts.

    scripts/release_assets.py DIST_DIR OUT_DIR --version 0.1.0 [--generator GEN_DIR] [--images IMAGES_DIR]

DIST_DIR   the 'odoo-kernel-distributions' CI artifact: per profile <id>.tar.gz, .tar.gz.sha256,
           <id>.json and <id>.BUILD-MANIFEST.json
OUT_DIR    receives every release asset, RELEASE-NOTES.md and SHA256SUMS
GEN_DIR    optional: generator sdist/wheel to include
IMAGES_DIR optional: image-<profile>.json files from image-publish.yml, merged into images.json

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
from odoo_kernel.versioning import SEMVER, image_tags, parse_distribution  # noqa: E402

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

    manifests = {}
    for m in sorted(src.glob('*.BUILD-MANIFEST.json')):
        meta = json.loads(m.read_text())
        name = meta['distribution']['name']
        parse_distribution(name)
        tgz = src / f'{name}.tar.gz'
        want = (src / f'{name}.tar.gz.sha256').read_text().split()[0]
        if sha256(tgz) != want:
            sys.exit(f'checksum mismatch: {tgz.name}')
        for suffix in ('.tar.gz', '.tar.gz.sha256', '.json', '.BUILD-MANIFEST.json'):
            shutil.copy2(src / f'{name}{suffix}', out / f'{name}{suffix}')
        manifests[meta['profile']['name']] = meta
    if sorted(manifests) != sorted(PROFILE_ORDER):
        sys.exit(f'expected profiles {PROFILE_ORDER}, got {sorted(manifests)}')
    commits = {m['upstream']['commit'] for m in manifests.values()}
    if len(commits) != 1:
        sys.exit(f'distributions of different upstream commits: {commits}')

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
        images.sort(key=lambda i: PROFILE_ORDER.index(i['profile']))
        (out / 'images.json').write_text(json.dumps(images, indent=1) + '\n')

    (out / 'RELEASE-NOTES.md').write_text(notes(a.version, manifests, images))
    sums = [f'{sha256(p)}  {p.name}' for p in sorted(out.iterdir()) if p.is_file() and p.name != 'SHA256SUMS']
    (out / 'SHA256SUMS').write_text('\n'.join(sums) + '\n')
    print('\n'.join(sums))
    return 0


def notes(version: str, manifests: dict, images: list) -> str:
    any_meta = next(iter(manifests.values()))
    up = any_meta['upstream']
    lines = [f'# odoo-kernel {version}', '',
             f"Odoo Community {any_meta['distribution']['series']}, upstream commit "
             f"[`{up['commit']}`]({up['repository'].removesuffix('.git')}/commit/{up['commit']}) ({up['commit_date']}).",
             '', 'Every distribution file except the declared generated files is byte-identical to that commit '
             '(see each BUILD-MANIFEST.json).', '',
             '| Profile | Status | Distribution | Create a database with | Installed addons |',
             '|---|---|---|---|---|']
    for p in PROFILE_ORDER:
        m = manifests[p]
        lines.append(f"| `{p}` | {m['profile']['status']} | `{m['distribution']['name']}` | "
                     f"`-i {','.join(m['profile']['init_modules'])}` | {', '.join(m['profile']['addons'])} |")
    lines += ['', '## Container images', '']
    if images:
        lines += ['Pin deployments to the digest (docs/versioning.md):', '']
        lines += [f"- `{i['profile']}`: `{i['pinned']}`" for i in images]
        lines += ['', 'Moving tags (added when this release is published): ' + ', '.join(
            f"`{t}`" for i in images for t in i['moving_tags'])]
    else:
        lines += ['Image tags of this release (pushed by the release workflow):', '']
        for p in PROFILE_ORDER:
            t = image_tags(manifests[p]['distribution']['name'], 'release', version=version,
                           default_profile=p == 'kernel')
            lines.append(f"- `{p}`: `{t['immutable']}`")
    lines += ['', '## Verify', '', '```', 'sha256sum -c SHA256SUMS --ignore-missing', '```', '',
              'Installation, configuration, upgrades and rollback: see the `docs/` directory of the source '
              f'tree at tag `v{version}`.', '']
    return '\n'.join(lines)


if __name__ == '__main__':
    sys.exit(main())
