"""Build-time removal of Odoo Enterprise commercial promotions (odoo_kernel.transforms)."""
import hashlib
import json

import pytest

from odoo_kernel import transforms
from odoo_kernel.build import BuildError, build, content_digest, git_blob_id
from odoo_kernel.locks import locked_series
from odoo_kernel.verify import verify_integrity, verify_upstream

from fakerepo import FILES, make_repo

pytestmark = pytest.mark.unit
DATA, VIEWS = transforms.MODULE_DATA, transforms.MODULE_VIEWS
REAL = dict(transforms.SPECS)        # read at import, before the fixture replaces the fake series


def test_build_records_the_transformations(repo, kernel_profile, tmp_path):
    out = tmp_path / 'dist'
    build(kernel_profile, repo, out)
    meta = json.loads((out / 'BUILD-MANIFEST.json').read_text())
    assert meta['schema'] == 'odoo-kernel/build-manifest/v2'
    tr = {t['path']: t for t in meta['transformations']}
    assert set(tr) == {DATA, VIEWS}
    files = {f['path']: f for f in meta['files']}
    for path, t in tr.items():
        original, result = repo.read(path), (out / path).read_bytes()
        assert t['upstream_git_blob'] == git_blob_id(original) == files[path]['upstream_git_blob']
        assert t['upstream_sha256'] == hashlib.sha256(original).hexdigest()
        assert t['sha256'] == hashlib.sha256(result).hexdigest() == files[path]['sha256']
        assert t['git_blob'] == git_blob_id(result) and files[path]['origin'] == 'transformed'
        assert t['purpose'] and t['kind'] in ('remove-records', 'remove-elements')
    assert tr[DATA]['removed_xml_ids'] == ['base.module_web_studio']
    assert list(tr[DATA]['preserved_xml_ids']) == ['base.module_payment_sepa_direct_debit']
    assert tr[VIEWS]['affected_xml_ids'] == ['base.module_view_kanban'] and tr[VIEWS]['count'] == 1
    data = (out / DATA).read_text()
    assert 'module_web_studio' not in data and 'base.module_payment_sepa_direct_debit' in data
    # the preserved record is byte-identical to upstream
    sepa = FILES[DATA][FILES[DATA].index('        <record model="ir.module.module" id="base.module_payment_sepa'):]
    assert data.endswith(sepa)
    assert 'odoo.com/pricing' not in (out / VIEWS).read_text()
    # every other upstream file is untouched
    assert all(f['origin'] != 'transformed' for p, f in files.items() if p not in tr)
    # the category only the removed promotion used needs no placeholder any more
    assert 'kernel_category_marketing_promo' not in {p['addon'] for p in meta['placeholders']}
    assert 'Transformed upstream files' in (out / 'KERNEL-NOTICE.md').read_text()
    assert verify_integrity(out) == [] and verify_upstream(out, repo) == []


def test_transformation_is_deterministic():
    for spec in transforms.SPECS['19.0']:
        data = FILES[spec.path].encode()
        assert transforms.apply(spec, data) == transforms.apply(spec, data)


def _rewrite_consistently(out, path, new: bytes):
    """Change a file and every hash that lists it: only verify_upstream can tell."""
    (out / path).write_bytes(new)
    meta = json.loads((out / 'BUILD-MANIFEST.json').read_text())
    sha, blob = hashlib.sha256(new).hexdigest(), git_blob_id(new)
    for f in meta['files']:
        if f['path'] == path:
            f.update(sha256=sha, size=len(new), git_blob=blob)
    for t in meta['transformations']:
        if t['path'] == path:
            t.update(sha256=sha, git_blob=blob)
    meta['distribution']['content_digest'] = content_digest(meta['files'])
    (out / 'BUILD-MANIFEST.json').write_text(json.dumps(meta, indent=1) + '\n')
    sums = (out / 'SHA256SUMS').read_text().splitlines()
    fix = {path: sha, 'BUILD-MANIFEST.json': hashlib.sha256((out / 'BUILD-MANIFEST.json').read_bytes()).hexdigest()}
    (out / 'SHA256SUMS').write_text(''.join(
        f"{fix.get(ln.split('  ', 1)[1], ln.split('  ', 1)[0])}  {ln.split('  ', 1)[1]}\n" for ln in sums))


def test_verify_applies_the_transformation_again(repo, kernel_profile, tmp_path):
    out = tmp_path / 'dist'
    build(kernel_profile, repo, out)
    (out / VIEWS).chmod(0o644)
    _rewrite_consistently(out, VIEWS, (out / VIEWS).read_bytes() + b'<!-- extra -->\n')
    assert verify_integrity(out) == []
    assert verify_upstream(out, repo) == [f'transformed file is not the declared transformation of the upstream blob: {VIEWS}']


def test_tampering_a_transformed_file_is_detected(repo, kernel_profile, tmp_path):
    out = tmp_path / 'dist'
    build(kernel_profile, repo, out)
    (out / DATA).write_bytes(repo.read(DATA))        # put the promotions back
    assert f'content changed: {DATA}' in verify_integrity(out)


def _with(tmp_path, **overrides):
    return make_repo(tmp_path / 'up', overrides)


def test_upstream_changes_fail_the_build(tmp_path, kernel_profile):
    extra = FILES[DATA].replace('    </data>', '        <record model="ir.module.module" id="base.module_new_app">\n'
                                              '            <field name="to_buy" eval="True"/>\n        </record>\n    </data>')
    with pytest.raises(BuildError, match=r"changed upstream: new records \['new_app'\]"):
        build(kernel_profile, _with(tmp_path / 'a', **{DATA: extra}), tmp_path / 'o1')
    not_enterprise = FILES[DATA].replace('<field name="license">OEEL-1</field>\n            <field name="to_buy" eval="True"/>\n        </record>\n\n',
                                         '<field name="license">LGPL-3</field>\n        </record>\n\n', 1)
    assert not_enterprise != FILES[DATA]
    with pytest.raises(BuildError, match='no longer an Enterprise app'):
        build(kernel_profile, _with(tmp_path / 'b', **{DATA: not_enterprise}), tmp_path / 'o2')
    two_links = FILES[VIEWS].replace('            </footer>', '                <a href="https://odoo.com/pricing?x" '
                                     't-if="record.to_buy.raw_value">Upgrade</a>\n            </footer>')
    with pytest.raises(BuildError, match='expected 1 x pricing link, found 2'):
        build(kernel_profile, _with(tmp_path / 'c', **{VIEWS: two_links}), tmp_path / 'o3')
    with pytest.raises(BuildError, match='transformation target missing'):
        build(kernel_profile, _with(tmp_path / 'd', **{VIEWS: None}), tmp_path / 'o4')


def test_references_to_removed_items_fail_the_build(tmp_path, kernel_profile):
    # in any upstream addon, shipped or not, tests included
    ref = {'addons/sale/tests/test_promo.py': "self.env.ref('base.module_web_studio')\n"}
    with pytest.raises(BuildError, match=r'(?s)reference what the transformation removes.*addons/sale/tests/test_promo.py:1'):
        build(kernel_profile, _with(tmp_path / 'a', **ref), tmp_path / 'o1')
    xpath = {'addons/sale/views/x.xml': '<odoo><xpath expr="//a[contains(@href, \'pricing\')]" position="replace"/></odoo>\n'}
    with pytest.raises(BuildError, match='addons/sale/views/x.xml:1'):
        build(kernel_profile, _with(tmp_path / 'b', **xpath), tmp_path / 'o2')
    # translations only translate the removed texts; a preserved record may be referenced
    ok = {'odoo/addons/base/i18n/fr.po': '#: model:ir.module.module,shortdesc:base.module_web_studio\nmsgid ""\n',
          'addons/sale/data/y.xml': '<odoo><field ref="base.module_payment_sepa_direct_debit"/></odoo>\n',
          'addons/sale/data/z.xml': '<odoo><field ref="base.module_web_studio_extra"/></odoo>\n'}
    build(kernel_profile, _with(tmp_path / 'c', **ok), tmp_path / 'o3')


def test_unshipped_targets_are_skipped_and_unknown_series_refused(tmp_path, kernel_profile, monkeypatch):
    other = transforms.ElementRemoval('addons/sale/views/s.xml', 'sale', 'p', 'd', pattern='x', expected=1,
                                      must_contain=(), absent_after=())
    monkeypatch.setitem(transforms.SPECS, '19.0', transforms.SPECS['19.0'] + (other,))
    meta = build(kernel_profile, make_repo(tmp_path / 'a'), tmp_path / 'o1')
    assert meta['status'] == 'created'          # sale is not shipped: its transformation does not apply
    with pytest.raises(BuildError, match='no Enterprise-promotion transformations are defined for Odoo 99.0'):
        build(kernel_profile, make_repo(tmp_path / 'b', {'odoo/release.py': "version_info = (99, 0, 0, FINAL, 0, '')\n"}),
              tmp_path / 'o2')


def test_real_specifications():
    """Every locked series has its transformations; the lists are explicit and consistent."""
    real = transforms
    assert set(locked_series()) <= set(REAL)
    for series, specs in REAL.items():
        records = [s for s in specs if isinstance(s, real.RecordRemoval)]
        promos = {real.MODULE_DATA, real.MODULE_VIEWS, real.SETTINGS_VIEW}
        assert len(records) == 1 and {s.path for s in specs if s.category == 'enterprise-promotion'} == promos
        assert {s.category for s in specs} <= {'enterprise-promotion', 'upstream-fix'}
        for spec in records:
            assert 'payment_sepa_direct_debit' in spec.preserve and 'payment_sepa_direct_debit' not in spec.remove
            assert not set(spec.remove) & set(spec.preserve) and len(set(spec.remove)) == len(spec.remove)
            assert all(spec.preserve.values())
    assert real.PRICING_LINKS.expected == 2 and real.INTER_COMPANY_SETTING.expected == 1
    assert real.INTER_COMPANY_SETTING.addon == 'base_setup'
    assert 'accountant' in REAL['19.0'][0].preserve and 'accountant' in REAL['20.0'][0].remove
    # the tour clipboard fix exists only where the defect exists (20.0)
    assert real.TOUR_CLIPBOARD in REAL['20.0'] and real.TOUR_CLIPBOARD not in REAL['19.0']


def test_text_replacement():
    """An upstream fix replaces the exact text, records it, and fails when upstream changed or fixed it."""
    spec = transforms.TOUR_CLIPBOARD
    src = ('import x;\n\n' + spec.old + '\npatch();\n').encode()
    out, details = transforms.apply(spec, src)
    assert out == src.replace(spec.old.encode(), spec.new.encode()) and out != src
    assert details['count'] == 1 and details['old_text'] == spec.old and details['new_text'] == spec.new
    assert transforms.apply(spec, src) == (out, details)                       # deterministic
    with pytest.raises(transforms.TransformError, match='found 0'):
        transforms.apply(spec, b'import x;\n')                                 # changed upstream
    with pytest.raises(transforms.TransformError, match='found 2'):
        transforms.apply(spec, src + spec.old.encode())
    with pytest.raises(transforms.TransformError, match='found 0'):
        transforms.apply(spec, out)                                              # fixed upstream
    assert transforms.reference_patterns(spec) == []


class _Rec:
    def __init__(self, store, xid, state, model='ir.module.module'):
        self.store, self.xid, self.state, self._name = store, xid, state, model

    def __bool__(self):
        return True

    def unlink(self):
        del self.store[self.xid]


class _Env:
    def __init__(self, records):
        self.store = {x: _Rec(None, x, s) for x, s in records.items()}
        for r in self.store.values():
            r.store = self.store
        self.cr = type('Cr', (), {'commit': lambda self: None})()

    def ref(self, xid, raise_if_not_found=True):
        return self.store.get(xid)


def test_one_time_migration_script(repo, kernel_profile, tmp_path, monkeypatch, capsys):
    """The shipped script removes exactly the manifest's removed_xml_ids, never an installed module,
    and changes nothing when run again (offline: a fake env and odoo package)."""
    import sys
    import types
    out = tmp_path / 'dist'
    build(kernel_profile, repo, out)
    meta = json.loads((out / 'BUILD-MANIFEST.json').read_text())
    gen = {g['path']: g for g in meta['generated_files']}
    assert transforms.MIGRATION_PATH in gen and 'one-time migration' in gen[transforms.MIGRATION_PATH]['purpose']
    script = (out / transforms.MIGRATION_PATH).read_text()
    assert script == transforms.MIGRATION_SCRIPT and transforms.MIGRATION_PATH in (out / 'KERNEL-NOTICE.md').read_text()
    fake_odoo, fake_release = types.ModuleType('odoo'), types.ModuleType('odoo.release')
    fake_odoo.__file__ = None                                  # a namespace package, as in Odoo 19 and 20
    fake_release.__file__ = str(out / 'odoo' / 'release.py')
    fake_odoo.release = fake_release
    monkeypatch.setitem(sys.modules, 'odoo', fake_odoo)
    monkeypatch.setitem(sys.modules, 'odoo.release', fake_release)
    env = _Env({'base.module_web_studio': 'uninstalled', 'base.module_payment_sepa_direct_debit': 'uninstalled'})
    exec(compile(script, transforms.MIGRATION_PATH, 'exec'), {'env': env})
    first = json.loads(capsys.readouterr().out.split('odoo-kernel migration: ', 1)[1])
    assert first == {'removed': ['base.module_web_studio'], 'absent': [], 'kept_not_uninstalled': []}
    assert set(env.store) == {'base.module_payment_sepa_direct_debit'}          # the preserved record stays
    exec(compile(script, transforms.MIGRATION_PATH, 'exec'), {'env': env})
    again = json.loads(capsys.readouterr().out.split('odoo-kernel migration: ', 1)[1])
    assert again == {'removed': [], 'absent': ['base.module_web_studio'], 'kept_not_uninstalled': []}
    installed = _Env({'base.module_web_studio': 'installed'})
    exec(compile(script, transforms.MIGRATION_PATH, 'exec'), {'env': installed})
    guarded = json.loads(capsys.readouterr().out.split('odoo-kernel migration: ', 1)[1])
    assert guarded['kept_not_uninstalled'] == ['base.module_web_studio'] and 'base.module_web_studio' in installed.store
