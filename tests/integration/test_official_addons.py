"""Official addons from several domains, supplied later through an external addons path.

For every target the installed set must be EXACTLY the prediction of Odoo's install semantics
(dependencies + triggered auto_install modules, see odoo_kernel.manifests.install_closure): no
unrelated business addon may appear. Targets that provide a category referenced by base also check
that it exists exactly once (it used to come from a category placeholder; since the Enterprise app
promotions are removed at build time no placeholder is needed, and the official addon creates it).
"""
import pytest

from odoo_kernel.check import check_paths
from odoo_kernel.manifests import dep_closure, install_closure, local_addons
from odoo_kernel.stage import stage

from kit import Odoo, log_problems, module_states, sql

# applications that upstream auto-installs together with a target (pinned on purpose)
EXTRA_APPS = {}   # minimal staging: only the target's closure is on disk

# (target, domain, categories it provides that base referenced, marks)
TARGETS = [
    ('calendar', 'Productivity', [], ()),
    ('contacts', 'Contacts', [], ()),
    ('hr', 'Human Resources', [], ()),
    ('project', 'Services', ['base.module_category_services_project'], ()),
    ('hr_timesheet', 'Services', ['base.module_category_services_timesheets', 'base.module_category_services_project'], ()),
    ('product', 'Sales', ['base.module_category_sales_sales'], ()),
    ('mass_mailing', 'Marketing', ['base.module_category_marketing_email_marketing'], (pytest.mark.heavy,)),
    ('account', 'Accounting', [], (pytest.mark.heavy,)),
    ('stock', 'Inventory', [], (pytest.mark.heavy,)),
    ('website', 'Website', [], (pytest.mark.heavy,)),
]


@pytest.mark.addons
@pytest.mark.parametrize('target,domain,categories', [pytest.param(t, d, c, marks=m, id=t) for t, d, c, m in TARGETS])
def test_official_addon_from_external_path(target, domain, categories, dist, manifest, upstream, data_dir,
                                           kernel_db, kernel, tmp_path):
    ext = tmp_path / 'external-addons'
    res = stage(upstream, manifest, ext, [target])
    assert check_paths(manifest, [ext])['ok']

    p = Odoo(dist, data_dir, ['--addons-path', str(ext)]).run(kernel_db, '-i', target, '--stop-after-init')
    assert p.returncode == 0, p.log[-4000:]
    assert not log_problems(p.log), log_problems(p.log)

    available = local_addons(dist / 'odoo' / 'addons', ext, dist / 'addons')
    expected = install_closure(available, kernel, [target])
    states = module_states(kernel_db)
    installed = {n for n, s in states.items() if s == 'installed'}
    assert installed == expected, {'unexpected': sorted(installed - expected), 'missing': sorted(expected - installed)}

    # anything beyond the target's declared dependencies must be an upstream auto_install module;
    # applications among those are recorded so a change upstream is noticed
    declared = dep_closure(available, [target])
    triggered = {n for n in installed if available[n].auto_install}
    assert installed <= kernel | dep_closure(available, [target, *triggered])
    extra_apps = sorted(n for n in installed - declared if available[n].application)
    assert extra_apps == EXTRA_APPS.get(target, []), extra_apps

    # placeholders (if any) stay inert; each provided category exists once and is used
    for ph in manifest['placeholders']:
        assert states[ph['addon']] == 'uninstallable'
    for xmlid in categories:
        rows = sql(kernel_db, "SELECT res_id FROM ir_model_data WHERE module='base' AND name=%s "
                              "AND model='ir.module.category'", [xmlid.split('.', 1)[1]])
        assert len(rows) == 1
        users = sql(kernel_db, 'SELECT name FROM ir_module_module WHERE category_id=%s AND state=%s', [rows[0][0], 'installed'])
        assert users, f'no installed addon in {xmlid}'
    dup = sql(kernel_db, "SELECT name->>'en_US', parent_id, count(*) FROM ir_module_category "
                         "GROUP BY 1, 2 HAVING count(*) > 1")
    assert not dup, dup

    if target == 'hr_timesheet':
        # upgrading base with the providers present keeps everything consistent
        u = Odoo(dist, data_dir, ['--addons-path', str(ext)]).run(kernel_db, '-u', 'base', '--stop-after-init')
        assert u.returncode == 0 and not log_problems(u.log), log_problems(u.log) or u.log[-3000:]
        after = module_states(kernel_db)
        assert {n for n, s in after.items() if s == 'installed'} == installed
        assert all(after[ph['addon']] == 'uninstallable' for ph in manifest['placeholders'])
