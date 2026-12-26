import json
import re
from pathlib import Path

import pytest

from odoo_kernel import __version__
from odoo_kernel.versioning import SEMVER, image_tags, parse_distribution

ROOT = Path(__file__).resolve().parents[2]
NAME = 'odoo-kernel-19.0-kernel-20261224-c7f2795da3e0'


@pytest.mark.unit
def test_release_tags():
    t = image_tags(NAME, 'release', version='0.1.0', default_profile=True)
    assert t == {'immutable': '19.0-0.1.0-kernel-20261224-c7f2795da3e0',
                 'moving': ['19.0-0.1.0-kernel', '19.0-kernel', '19.0', 'latest']}
    t = image_tags('odoo-kernel-19.0-kernel-core-20261224-c7f2795da3e0', 'release', version='0.1.0')
    assert t['moving'] == ['19.0-0.1.0-kernel-core', '19.0-kernel-core']
    from odoo_kernel.versioning import release_name
    assert release_name(NAME, '0.1.0') == 'odoo-kernel-19.0-0.1.0-kernel-20261224-c7f2795da3e0'
    # a release name is not a distribution id (no confusion between the two)
    with pytest.raises(ValueError):
        parse_distribution(release_name(NAME, '0.1.0'))


@pytest.mark.unit
def test_latest_only_for_the_newest_series():
    t = image_tags(NAME, 'release', version='0.2.0', default_profile=True, newest_series=False)
    assert t['moving'] == ['19.0-0.2.0-kernel', '19.0-kernel', '19.0']
    t = image_tags('odoo-kernel-20.0-kernel-20261226-66a3a1d3ba92', 'release', version='0.2.0', default_profile=True)
    assert t['moving'] == ['20.0-0.2.0-kernel', '20.0-kernel', '20.0', 'latest']


@pytest.mark.unit
def test_locks(tmp_path):
    from odoo_kernel.locks import lock_path, locked_series, newest_series, read_lock
    assert locked_series(tmp_path) == [] and newest_series(tmp_path) is None
    with pytest.raises(FileNotFoundError):
        lock_path(root=tmp_path)
    (tmp_path / 'upstream').mkdir()
    for s in ('9.0', '19.0', '20.0'):
        (tmp_path / 'upstream' / f'{s}.json').write_text(json.dumps({'branch': s, 'commit': 'a' * 40}))
    (tmp_path / 'upstream' / 'notes.json').write_text('{}')
    assert locked_series(tmp_path) == ['9.0', '19.0', '20.0']          # numeric order, not text order
    assert lock_path(root=tmp_path) == tmp_path / 'upstream' / '20.0.json'
    assert read_lock(lock_path('19.0', tmp_path))['branch'] == '19.0'
    with pytest.raises(ValueError):
        lock_path('master', tmp_path)
    (tmp_path / 'upstream' / '20.0.json').write_text(json.dumps({'branch': '19.0', 'commit': 'a' * 40}))
    with pytest.raises(ValueError):
        read_lock(lock_path('20.0', tmp_path))                            # branch must match the file name


@pytest.mark.unit
def test_repository_locks_are_consistent():
    from odoo_kernel.locks import locked_series, read_lock, lock_path
    series = locked_series(ROOT)
    assert series and not (ROOT / 'upstream.lock.json').exists()
    for s in series:
        lock = read_lock(lock_path(s, ROOT))
        assert re.fullmatch(r'[0-9a-f]{40}', lock['commit']) and lock['repository'].startswith('https://')


@pytest.mark.unit
def test_rolling_tags_never_collide_with_release():
    t = image_tags(NAME, 'rolling', generator_commit='1a2b3c4d5e')
    assert t == {'immutable': 'rolling-19.0-kernel-20261224-c7f2795da3e0-g1a2b3c4', 'moving': ['rolling-19.0-kernel']}
    assert not SEMVER.match(t['immutable']) and 'latest' not in t['moving']


@pytest.mark.unit
@pytest.mark.parametrize('bad', [dict(mode='release', version='v0.1.0'), dict(mode='release'),
                                 dict(mode='rolling'), dict(mode='nightly')])
def test_invalid(bad):
    with pytest.raises(ValueError):
        image_tags(NAME, bad.pop('mode'), **bad)


@pytest.mark.unit
def test_distribution_id():
    assert parse_distribution(NAME) == {'series': '19.0', 'profile': 'kernel', 'date': '20261224',
                                        'sha': 'c7f2795da3e0'}
    with pytest.raises(ValueError):
        parse_distribution('odoo-kernel-19.0-kernel-20261224-c7f2795da3e')


@pytest.mark.unit
def test_versions_agree():
    pyproject = (ROOT / 'pyproject.toml').read_text()
    assert re.search(r'^version = "([^"]+)"', pyproject, re.M).group(1) == __version__
    assert SEMVER.fullmatch(__version__)
    assert f'## {__version__} ' in (ROOT / 'CHANGELOG.md').read_text()


@pytest.mark.unit
def test_upstream_lock_is_the_only_source_of_the_revision():
    """README and the user documentation never name an upstream commit; the locks in upstream/ do."""
    commits = [json.loads(p.read_text())['commit'] for p in (ROOT / 'upstream').glob('*.json')]
    assert commits
    docs = [ROOT / 'README.md', *[p for p in (ROOT / 'docs').glob('*.md')]]
    for p in docs:
        text = p.read_text()
        assert not re.search(r'\b(?=[0-9a-f]*[a-f])[0-9a-f]{7,40}\b', text), f'{p.name} names a revision or digest'
        assert not any(c[:8] in text for c in commits), p.name
