import json
import tarfile

import pytest

from odoo_kernel.build import BuildError, build, build_tree
from odoo_kernel.placeholders import PlaceholderError
from odoo_kernel.profiles import Profile, available, default
from odoo_kernel.verify import verify_integrity, verify_upstream

from fakerepo import make_repo

pytestmark = pytest.mark.unit


def test_shipped_profiles():
    names = {p.name: p for p in available()}
    assert default().name == 'kernel'
    assert {'base', 'web', 'rpc', 'mail', 'html_editor', 'iap'} <= set(names['kernel'].addons)
    assert names['kernel'].status == 'stable'
    assert names['kernel-core'].addons == ('base', 'web', 'rpc') and names['kernel-core'].status == 'experimental'
    assert names['kernel-strict'].addons == ('base', 'web') and names['kernel-strict'].status == 'experimental'
    assert names['kernel-strict'].server_wide_modules == ('base', 'web')


def test_build_contents(repo, kernel_profile, tmp_path):
    out = tmp_path / 'dist'
    res = build(kernel_profile, repo, out)
    assert res['status'] == 'created'
    meta = json.loads((out / 'BUILD-MANIFEST.json').read_text())
    assert meta['upstream']['commit'] == repo.commit
    assert [a['name'] for a in meta['addons']] == ['base', 'web', 'rpc']
    assert meta['excluded']['excluded_framework_entries'] == ['test_thing']
    assert not (out / 'odoo/addons/test_thing').exists() and not (out / 'addons/sale').exists()
    assert (out / 'odoo/addons/base/i18n/fr.po').exists()          # translations kept
    assert (out / 'odoo-bin').stat().st_mode & 0o111                # exec bit kept
    assert [p['addon'] for p in meta['placeholders']] == ['kernel_category_sales_sales']
    assert meta['placeholders'][0]['upstream_providers'] == ['sale']
    gen = {g['path'] for g in meta['generated_files']}
    assert gen == {'KERNEL-NOTICE.md', 'odoo-kernel.conf', 'addons/kernel_category_sales_sales/__manifest__.py',
                   'odoo-kernel-migrations/remove-enterprise-promotions.py'}
    assert 'server_wide_modules = base,rpc,web' in (out / 'odoo-kernel.conf').read_text()
    assert verify_integrity(out) == [] and verify_upstream(out, repo) == []


def test_deterministic_and_idempotent(repo, kernel_profile, tmp_path):
    r1 = build(kernel_profile, repo, tmp_path / 'a', archive_dir=tmp_path / 'arch_a')
    r2 = build(kernel_profile, repo, tmp_path / 'b', archive_dir=tmp_path / 'arch_b')
    assert r1['content_digest'] == r2['content_digest']
    assert r1['archive']['sha256'] == r2['archive']['sha256']
    assert r1['archive']['tar_sha256'] == r2['archive']['tar_sha256']
    assert (tmp_path / 'a/BUILD-MANIFEST.json').read_bytes() == (tmp_path / 'b/BUILD-MANIFEST.json').read_bytes()
    before = {p: p.stat().st_mtime_ns for p in (tmp_path / 'a').rglob('*')}
    assert build(kernel_profile, repo, tmp_path / 'a')['status'] == 'unchanged'
    assert before == {p: p.stat().st_mtime_ns for p in (tmp_path / 'a').rglob('*')}


def test_tamper_is_detected_and_force_repairs(repo, kernel_profile, tmp_path):
    out = tmp_path / 'dist'
    build(kernel_profile, repo, out)
    (out / 'addons/web/static/src/x.js').write_text('export const x = 2;\n')
    (out / 'extra.txt').write_text('x')
    problems = verify_integrity(out)
    assert any('content changed: addons/web/static/src/x.js' in p for p in problems)
    assert any('not in manifest: extra.txt' in p for p in problems)
    with pytest.raises(BuildError):
        build(kernel_profile, repo, out)
    assert build(kernel_profile, repo, out, force=True)['status'] == 'replaced'
    assert verify_integrity(out) == []


def test_archive_metadata(repo, kernel_profile, tmp_path):
    res = build(kernel_profile, repo, tmp_path / 'd', archive_dir=tmp_path / 'arch')
    ts = json.loads((tmp_path / 'd/BUILD-MANIFEST.json').read_text())['distribution']['source_date_epoch']
    with tarfile.open(tmp_path / 'arch' / res['archive']['file']) as tf:
        members = tf.getmembers()
    assert all(m.uid == 0 and m.gid == 0 and m.mtime == ts and m.uname == '' for m in members)
    assert {m.mode for m in members} <= {0o644, 0o755}
    names = [m.name for m in members]
    assert names == sorted(names, key=str.encode) and names[0] == res['name']


def test_reserved_prefix_guard(tmp_path, kernel_profile):
    src = make_repo(tmp_path / 'up', {'addons/kernel_category_foo/__manifest__.py': "{'name': 'x'}\n"})
    with pytest.raises(PlaceholderError):
        build_tree(kernel_profile, src, tmp_path / 'out')


def test_unproducible_category(tmp_path, kernel_profile):
    src = make_repo(tmp_path / 'up', {'odoo/addons/base/data/mods.xml':
                                      '<odoo><field ref="base.module_category_nowhere"/></odoo>\n'})
    with pytest.raises(PlaceholderError):
        build_tree(kernel_profile, src, tmp_path / 'out')


def test_profile_must_be_closed_and_licensed(repo, tmp_path):
    with pytest.raises(BuildError, match='not dependency-closed'):
        build_tree(Profile('p', 'experimental', ('base', 'mail'), ('base',)), repo, tmp_path / 'o1')
    with pytest.raises(BuildError, match='license'):
        build_tree(Profile('p', 'experimental', ('base', 'proprietary'), ('base',)), repo, tmp_path / 'o2')
    with pytest.raises(BuildError, match='server-wide'):
        build_tree(Profile('p', 'experimental', ('base',), ('base', 'web')), repo, tmp_path / 'o3')


def test_strict_profile_conf(repo, tmp_path):
    strict = Profile('kernel-strict', 'experimental', ('base', 'web'), ('base', 'web'))
    meta = build_tree(strict, repo, tmp_path / 'o')
    assert 'server_wide_modules = base,web' in (tmp_path / 'o/odoo-kernel.conf').read_text()
    assert not (tmp_path / 'o/addons/rpc').exists() and meta['profile']['status'] == 'experimental'


def test_bytecode_caches_are_runtime_artifacts(repo, kernel_profile, tmp_path):
    out = tmp_path / 'dist'
    build(kernel_profile, repo, out)
    (out / 'addons/web/__pycache__').mkdir()
    (out / 'addons/web/__pycache__/x.cpython-312.pyc').write_bytes(b'\0')
    assert verify_integrity(out) == []
    assert verify_integrity(out, strict=True) != []


def test_init_modules(repo, kernel_profile, tmp_path):
    """mail is not auto_install: the manifest records `-i mail`; bus comes along as its dependency."""
    from dataclasses import replace
    from odoo_kernel.build import BuildError, fresh_init_modules
    from odoo_kernel.manifests import load_addons
    build(kernel_profile, repo, tmp_path / 'core')
    core = json.loads((tmp_path / 'core' / 'BUILD-MANIFEST.json').read_text())
    assert core['profile']['init_modules'] == ['base']
    with_mail = replace(kernel_profile, addons=('base', 'web', 'rpc', 'bus', 'mail'))
    build(with_mail, repo, tmp_path / 'mail')
    meta = json.loads((tmp_path / 'mail' / 'BUILD-MANIFEST.json').read_text())
    assert meta['profile']['init_modules'] == ['mail']
    assert '-i mail` installs exactly' in (tmp_path / 'mail' / 'KERNEL-NOTICE.md').read_text()
    # a shipped auto_install addon outside the profile would be installed too: refused
    addons = load_addons(repo)
    kept = {n: addons[n] for n in ('base', 'web', 'rpc')}
    with pytest.raises(BuildError, match='would install'):
        fresh_init_modules(replace(kernel_profile, addons=('base', 'web')), kept)


def test_series_addons(repo, tmp_path):
    """series_addons join the installed addons only on their series (the fake repository is 19.0)."""
    import json as _json
    from odoo_kernel.profiles import load
    p = Profile('p', 'experimental', ('base', 'web'), ('base',),
                series_addons={'20.0': ('rpc',), '19.0': ('rpc',)}, series_reason={'rpc': 'test'})
    assert p.for_series('20.0').addons == ('base', 'web', 'rpc')
    assert p.for_series('18.0') is p
    meta = build_tree(p, repo, tmp_path / 'o')                 # repo is 19.0: rpc joins
    assert meta['profile']['addons'] == ['base', 'web', 'rpc'] and (tmp_path / 'o/addons/rpc').exists()
    assert meta['profile']['series_addons'] == {'20.0': ['rpc'], '19.0': ['rpc']}
    only20 = Profile('p', 'experimental', ('base', 'web'), ('base',), series_addons={'20.0': ('rpc',)})
    meta = build_tree(only20, repo, tmp_path / 'o2')
    assert meta['profile']['addons'] == ['base', 'web'] and not (tmp_path / 'o2/addons/rpc').exists()
    # every shipped profile adds base_report_wkhtmltox on 20.0 only (PDF rendering left base in Odoo 20)
    for prof in available():
        assert prof.series_addons == {'20.0': ('base_report_wkhtmltox',)}, prof.name
        assert 'base_report_wkhtmltox' not in prof.for_series('19.0').addons
    bad = tmp_path / 'bad.json'
    bad.write_text(_json.dumps({'name': 'b', 'status': 'experimental', 'addons': ['base'],
                                'server_wide_modules': ['base'], 'series_addons': {'20.0': ['rpc']}}))
    with pytest.raises(ValueError, match='series_reason'):
        load(str(bad))
