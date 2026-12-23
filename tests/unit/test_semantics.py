import json

import pytest

from odoo_kernel.build import build
from odoo_kernel.check import check_paths
from odoo_kernel.manifests import Addon, auto_install_closure, install_closure
from odoo_kernel.stage import stage

pytestmark = pytest.mark.unit


def A(name, depends=(), auto=False, **kw):
    return Addon(name, f'addons/{name}', {'depends': list(depends), 'auto_install': auto, **kw})


def test_fresh_db_vs_existing_db_auto_install():
    addons = {a.name: a for a in [A('base'), A('web', ['base'], True), A('totp', ['web'], True),
                                  A('mail', ['web']), A('mail_bot', ['mail'], True),
                                  A('l10n_x', ['mail'], True, countries=['be'])]}
    # fresh database: every satisfiable auto_install module
    assert auto_install_closure(addons, ['base']) == {'base', 'web', 'totp'}
    # existing database where only base+web are installed: totp (deps already installed) is NOT
    # triggered by installing mail; mail_bot is; the country-specific module needs a company there
    assert install_closure(addons, {'base', 'web'}, ['mail']) == {'base', 'web', 'mail', 'mail_bot'}
    assert install_closure(addons, {'base', 'web'}, ['mail'], ['be']) == {'base', 'web', 'mail', 'mail_bot', 'l10n_x'}


def test_auto_install_requires_all_deps_on_disk():
    addons = {a.name: a for a in [A('base'), A('mail', ['base']), A('bridge', ['mail', 'absent'], True)]}
    assert install_closure(addons, {'base'}, ['mail']) == {'base', 'mail'}


def test_stage_follows_undeclared_imports(repo, kernel_profile, tmp_path):
    build(kernel_profile, repo, tmp_path / 'dist')
    meta = json.loads((tmp_path / 'dist/BUILD-MANIFEST.json').read_text())
    res = stage(repo, meta, tmp_path / 'ext', ['mail'])
    assert res['staged'] == ['bus', 'iap', 'mail', 'sale']         # iap: imported, not declared
    assert res['reference_only'] == ['sale']                       # base.module_sale referenced by data
    assert res['undeclared_python_imports'] == {'mail': ['iap']}   # test-only import of sale ignored
    assert (tmp_path / 'ext/mail/controllers/main.py').read_text() == 'from odoo.addons.iap.tools import x\n'
    assert check_paths(meta, [tmp_path / 'ext'])['ok']


def test_stage_all_excludes_kernel_addons(repo, kernel_profile, tmp_path):
    build(kernel_profile, repo, tmp_path / 'dist')
    meta = json.loads((tmp_path / 'dist/BUILD-MANIFEST.json').read_text())
    res = stage(repo, meta, tmp_path / 'ext', all_addons=True)
    assert 'web' not in res['staged'] and 'rpc' not in res['staged'] and 'sale' in res['staged']


def test_check_path_flags_shadowing(repo, kernel_profile, tmp_path):
    build(kernel_profile, repo, tmp_path / 'dist')
    meta = json.loads((tmp_path / 'dist/BUILD-MANIFEST.json').read_text())
    ext = tmp_path / 'ext'
    for name, man in {'web': "{'name': 'web'}", 'kernel_category_sales_sales': "{'name': 'x'}",
                      'old': "{'name': 'o', 'version': '18.0.1.0.0'}"}.items():
        (ext / name).mkdir(parents=True)
        (ext / name / '__manifest__.py').write_text(man)
    res = check_paths(meta, [ext])
    assert not res['ok']
    assert any("shadows shipped addon 'web'" in e for e in res['errors'])
    assert any('reserved prefix' in e for e in res['errors'])
    assert any('not for series 19.0' in w for w in res['warnings'])
