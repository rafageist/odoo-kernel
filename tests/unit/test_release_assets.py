"""scripts/release_assets.py with synthetic distributions of two series (offline)."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / 'scripts' / 'release_assets.py'
PROFILES = {'kernel': ['mail'], 'kernel-core': ['base'], 'kernel-strict': ['base']}
COMMITS = {'19.0': '1' * 40, '20.0': '2' * 40}


def make_dists(d: Path, series=('19.0', '20.0'), skip=()):
    d.mkdir()
    for s in series:
        for p, init in PROFILES.items():
            if (s, p) in skip:
                continue
            name = f'odoo-kernel-{s}-{p}-20261226-{COMMITS[s][:12]}'
            (d / f'{name}.tar.gz').write_bytes(name.encode())
            (d / f'{name}.tar.gz.sha256').write_text(
                f'{hashlib.sha256(name.encode()).hexdigest()}  {name}.tar.gz\n')
            (d / f'{name}.json').write_text('{}')
            (d / f'{name}.BUILD-MANIFEST.json').write_text(json.dumps({
                'distribution': {'name': name, 'series': s},
                'profile': {'name': p, 'status': 'stable', 'init_modules': init, 'addons': ['base']},
                'upstream': {'commit': COMMITS[s], 'repository': 'https://github.com/odoo/odoo.git',
                             'commit_date': '2026-12-26T00:00:00Z'}}))
    return d


def run(*args):
    return subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], capture_output=True, text=True)


@pytest.mark.unit
def test_two_series(tmp_path):
    out = tmp_path / 'out'
    p = run(make_dists(tmp_path / 'd'), out, '--version', '0.2.0')
    assert p.returncode == 0, p.stderr
    assert len(list(out.glob('*.tar.gz.sha256'))) == 6
    assert (out / f"odoo-kernel-19.0-0.2.0-kernel-core-20261226-{COMMITS['19.0'][:12]}.tar.gz").is_file()
    assert not list(out.glob('odoo-kernel-19.0-kernel*'))        # assets use the release name
    per_file = subprocess.run('sha256sum -c *.tar.gz.sha256', shell=True, cwd=out, capture_output=True, text=True)
    assert per_file.returncode == 0, per_file.stdout + per_file.stderr
    notes = (out / 'RELEASE-NOTES.md').read_text()
    assert notes.index('## Odoo 19.0') < notes.index('## Odoo 20.0')
    assert COMMITS['19.0'] in notes and COMMITS['20.0'] in notes
    # 'latest' goes to the default profile of the newest series only
    line = lambda s, pr: next(ln for ln in notes.splitlines() if ln.startswith(f'- `{s}` `{pr}`'))
    assert 'latest' in line('20.0', 'kernel') and 'latest' not in line('19.0', 'kernel')
    assert ', 19.0)' in line('19.0', 'kernel')
    sums = subprocess.run(['sha256sum', '-c', 'SHA256SUMS'], cwd=out, capture_output=True, text=True)
    assert sums.returncode == 0, sums.stdout + sums.stderr


@pytest.mark.unit
def test_a_missing_profile_is_refused(tmp_path):
    p = run(make_dists(tmp_path / 'd', skip={('20.0', 'kernel-core')}), tmp_path / 'out', '--version', '0.2.0')
    assert p.returncode != 0 and '20.0: expected profiles' in p.stderr


@pytest.mark.unit
def test_images_must_cover_every_distribution(tmp_path):
    d = make_dists(tmp_path / 'd')
    img = tmp_path / 'images'
    img.mkdir()
    for s in COMMITS:
        for pr in PROFILES:
            if (s, pr) == ('20.0', 'kernel-strict'):
                continue
            (img / f'image-{s}-{pr}.json').write_text(json.dumps({
                'series': s, 'profile': pr, 'pinned': f'x:{s}-{pr}@sha256:0', 'moving_tags': [f'{s}-{pr}']}))
    p = run(d, tmp_path / 'out', '--version', '0.2.0', '--images', img)
    assert p.returncode != 0 and 'images.json' in p.stderr
    (img / 'image-20.0-kernel-strict.json').write_text(json.dumps({
        'series': '20.0', 'profile': 'kernel-strict', 'pinned': 'x@sha256:0', 'moving_tags': []}))
    p = run(d, tmp_path / 'out2', '--version', '0.2.0', '--images', img)
    assert p.returncode == 0, p.stderr
    order = [(i['series'], i['profile']) for i in json.loads((tmp_path / 'out2' / 'images.json').read_text())]
    assert order[0] == ('19.0', 'kernel') and order[-1] == ('20.0', 'kernel-strict')
