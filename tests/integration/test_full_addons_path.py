"""All upstream community addons supplied through one external path (the common real-world setup)."""
import pytest

from odoo_kernel.check import check_paths
from odoo_kernel.manifests import auto_install_closure, dep_closure, install_closure, local_addons
from odoo_kernel.stage import stage

from kit import Odoo, log_problems, module_states


@pytest.mark.addons
def test_full_community_addons_path(dist, manifest, upstream, data_dir, kernel_db, tmp_path):
    ext = tmp_path / 'community-addons'
    res = stage(upstream, manifest, ext, all_addons=True)
    assert len(res['staged']) > 600
    assert check_paths(manifest, [ext])['ok']

    p = Odoo(dist, data_dir, ['--addons-path', str(ext)]).run(kernel_db, '-i', 'hr', '--stop-after-init')
    assert p.returncode == 0, p.log[-4000:]
    assert not log_problems(p.log), log_problems(p.log)

    available = local_addons(dist / 'odoo' / 'addons', ext, dist / 'addons')
    expected = install_closure(available, {'base', 'web', 'rpc'}, ['hr'])
    states = module_states(kernel_db)
    installed = {n for n, s in states.items() if s == 'installed'}
    assert installed == expected, {'unexpected': sorted(installed - expected), 'missing': sorted(expected - installed)}
    # applications beyond hr's own dependencies come only from upstream auto_install declarations
    extra_apps = {n for n in installed if available[n].application} - dep_closure(available, ['hr'])
    assert extra_apps == {'hr_skills'}                     # upstream: application + auto_install on hr
    # every module is a dependency of hr or of a triggered auto_install module (whose non-required
    # dependencies, for list-valued auto_install, are installed with it)
    triggered = {n for n in installed if available[n].auto_install}
    assert installed <= {'base', 'web', 'rpc'} | dep_closure(available, ['hr', *triggered])

    # documented difference with a stock database: technical auto_install modules whose
    # dependencies were already installed (e.g. auth_totp -> web) are not installed retroactively
    stock_fresh = auto_install_closure(available, ['base'])
    not_retroactive = sorted(stock_fresh - installed)
    assert 'auth_totp' in not_retroactive and 'base_import' in not_retroactive
    # every placeholder is still inert, and the official providers are now visible as installable
    for ph in manifest['placeholders']:
        assert states[ph['addon']] == 'uninstallable'
        assert any(states.get(prov) == 'uninstalled' for prov in ph['upstream_providers'])
