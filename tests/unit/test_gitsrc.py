import subprocess

import pytest

from odoo_kernel import gitsrc


def _git(*args, cwd):
    return subprocess.run(['git', *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def upstream(tmp_path):
    up = tmp_path / 'up'
    up.mkdir()
    _git('init', '-q', '-b', '19.0', cwd=up)
    commits = []
    for n in '12':
        (up / 'f').write_text(n)
        _git('add', '.', cwd=up)
        _git('-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-qm', n, cwd=up)
        commits.append(_git('rev-parse', 'HEAD', cwd=up))
    return up, commits


@pytest.mark.unit
def test_fetch_non_tip_commit(tmp_path, upstream, monkeypatch):
    monkeypatch.setattr(gitsrc.time, 'sleep', lambda s: None)
    up, (old, _new) = upstream
    src = gitsrc.GitSource(tmp_path / 'cache', old, f'file://{up}', '19.0').ensure()
    assert src.commit == old and src.read_many(['f']) == {'f': b'1'}


@pytest.mark.unit
def test_fetch_retries_then_fails_cleanly(tmp_path, upstream, monkeypatch):
    up, _ = upstream
    sleeps = []
    monkeypatch.setattr(gitsrc.time, 'sleep', sleeps.append)
    with pytest.raises(gitsrc.GitError, match='cannot fetch'):
        gitsrc.GitSource(tmp_path / 'cache', 'f' * 40, f'file://{up}', '19.0').ensure()
    assert sleeps == [5, 10, 20]


@pytest.mark.unit
def test_cache_inside_another_repository(tmp_path, upstream):
    up, (_old, new) = upstream
    outer = tmp_path / 'project'
    outer.mkdir()
    _git('init', '-q', cwd=outer)
    _git('remote', 'add', 'origin', 'https://example.invalid/other.git', cwd=outer)
    cache = outer / '.upstream'
    src = gitsrc.GitSource(cache, new, f'file://{up}', '19.0').ensure()
    assert (cache / '.git').is_dir() and src.read_many(['f']) == {'f': b'2'}
    assert _git('remote', 'get-url', 'origin', cwd=outer) == 'https://example.invalid/other.git'
