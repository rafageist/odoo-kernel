"""The distribution built from the real commit: identity, minimality, licensing, reproducibility."""
import json

from odoo_kernel import profiles
from odoo_kernel.analyze import references
from odoo_kernel.build import build
from odoo_kernel.compare import compare
from odoo_kernel.verify import verify_integrity, verify_upstream

from kit import LOCK_DATA

COMMIT = LOCK_DATA['commit']


def test_identity_and_integrity(dist, manifest, upstream):
    assert manifest['upstream']['commit'] == COMMIT
    assert verify_integrity(dist) == []
    assert verify_upstream(dist, upstream) == []


def test_minimal_inventory(dist, manifest):
    addons = {p.parent.name for r in ('odoo/addons', 'addons') for p in (dist / r).glob('*/__manifest__.py')}
    placeholders = {p['addon'] for p in manifest['placeholders']}
    prof = manifest['profile']
    assert addons == set(prof['addons']) | set(prof['support_addons']) | placeholders
    roles = {a['name']: a['role'] for a in manifest['addons']}
    assert roles == {**{a: 'installed' for a in prof['addons']}, **{a: 'support' for a in prof['support_addons']}}
    # the four category placeholders of 0.2.0 existed only for the Enterprise app promotions of
    # base/data/ir_module_module.xml, which the build now removes (see test_enterprise_promotions.py)
    assert manifest['placeholders'] == []
    framework = manifest['excluded']['excluded_framework_entries']   # odoo/addons/test_* and .gitkeep only
    assert framework and all(e.rsplit('/', 1)[-1].startswith('test_') or e.endswith('.gitkeep') for e in framework), framework
    for d in ('doc', 'debian', 'addons/sale', 'addons/account', 'addons/portal'):
        assert not (dist / d).exists()


def test_upstream_notices_preserved(dist, manifest, upstream):
    for f in ('LICENSE', 'COPYRIGHT'):
        assert (dist / f).read_bytes() == upstream.read(f)
    assert 'LGPL' in (dist / 'LICENSE').read_text()
    licenses = {a['name']: a['license'] for a in manifest['addons']}
    assert set(licenses.values()) == {'LGPL-3'}
    notice = (dist / 'KERNEL-NOTICE.md').read_text()
    assert COMMIT in notice and 'Transformed upstream files' in notice
    # third-party license files inside the kept addons are shipped too
    assert any('LICENSE' in f['path'] and f['path'].startswith('addons/web/static/lib/') for f in manifest['files'])


# Non-test hits of excluded addon names that are not dependencies (by file; line numbers move upstream):
# - account: a docstring example in base/models/ir_ui_view.py
# - im_livechat (20.0): asset bundles named im_livechat.* that mail itself defines in its manifest
# - website (20.0): the 'website' model, which base itself defines
KNOWN_NAME_HITS = {
    '19.0': {'account': ['base/models/ir_ui_view.py']},
    '20.0': {'account': ['base/models/ir_ui_view.py'], 'im_livechat': ['mail/__manifest__.py'],
             'website': ['base/models/website.py']},
}


def test_no_references_to_excluded_addons(dist, manifest, upstream):
    refs = references(dist, manifest, upstream)
    non_test = {t: [x for v in k.values() for x in v if '[test]' not in x] for t, k in refs.items()}
    non_test = {t: sorted({x.rsplit(':', 1)[0] for x in v}) for t, v in non_test.items() if v}
    assert non_test == KNOWN_NAME_HITS[manifest['upstream']['branch']], non_test


def test_rebuild_is_identical(dist, upstream, tmp_path):
    """Second build from the same commit, into another directory, with archives."""
    a = build(profiles.load('kernel'), upstream, tmp_path / 'a', archive_dir=tmp_path / 'arch_a')
    b = build(profiles.load('kernel'), upstream, tmp_path / 'b', archive_dir=tmp_path / 'arch_b')
    res = compare(tmp_path / 'a', tmp_path / 'b', tmp_path / 'arch_a' / f"{a['name']}.json",
                  tmp_path / 'arch_b' / f"{b['name']}.json")
    assert res['identical'] and res['archive']['tar_gz_sha256_equal'], res
    mine = json.loads((tmp_path / 'a/BUILD-MANIFEST.json').read_text())
    ref = json.loads((dist / 'BUILD-MANIFEST.json').read_text())
    assert [k for k in ref if ref[k] != mine.get(k)] == [], 'manifest keys differ from the distribution under test'
