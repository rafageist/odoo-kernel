"""Odoo Enterprise commercial promotions are removed at build time (odoo_kernel.transforms).

  * the distribution: exactly the declared files are transformed, as recorded in the manifest;
  * a fresh database: no Enterprise app record but the preserved ones, no Upgrade button, no
    Enterprise setting; a language still loads (its translations mention the removed records);
  * an existing database created from an untransformed build (as odoo-kernel 0.2.0 made them): the
    documented upgrade (`-u all`) updates the views but keeps the app records (Odoo gives module
    records noupdate XML ids); the one-time migration shipped in the distribution removes them;
  * the official payment addon, supplied later, still installs and links its SEPA provider to the
    preserved record.
"""
import json

import pytest

from odoo_kernel import profiles, transforms
from odoo_kernel.build import build
from odoo_kernel.check import check_paths
from odoo_kernel.stage import stage

from kit import SERIES, Odoo, installed_modules, log_problems, sql

DATA, VIEWS, SETTINGS = transforms.MODULE_DATA, transforms.MODULE_VIEWS, transforms.SETTINGS_VIEW
RECORDS = next(s for s in transforms.SPECS[SERIES] if isinstance(s, transforms.RecordRemoval))
REMOVED = set(RECORDS.remove)
PRESERVED = set(RECORDS.preserve)

# combined views as the web client receives them: no Upgrade link, no Enterprise setting
VIEWS_CHECK = r'''
import json
module_views = env['ir.module.module'].get_views([(False, 'kanban'), (False, 'form')])['views']
settings = env['res.config.settings'].get_views([(False, 'form')])['views']['form']['arch']
print('RESULT ' + json.dumps({
    'pricing': any('odoo.com/pricing' in v['arch'] for v in module_views.values()),
    'upgrade_boolean': 'upgrade_boolean' in settings,
    'inter_company': 'id="inter_company"' in settings or 'module_account_inter_company_rules' in settings,
}))
'''


def to_buy_names(db):
    return {r[0] for r in sql(db, 'SELECT name FROM ir_module_module WHERE to_buy')}


def removed_xmlids_left(db):
    return sql(db, "SELECT name FROM ir_model_data WHERE module = 'base' AND model = 'ir.module.module' "
                   "AND name = ANY(%s)", [[f'module_{n}' for n in REMOVED]])


def shell_result(odoo, db, code):
    p = odoo.shell(db, code)
    line = next((ln for ln in p.log.splitlines() if ln.startswith('RESULT ')), None)
    assert line, p.log[-3000:]
    return json.loads(line[len('RESULT '):])


def test_distribution_declares_exactly_the_transformations(dist, manifest):
    tr = {t['path']: t for t in manifest['transformations']}
    fixes = {s.path for s in transforms.SPECS[SERIES] if s.category == 'upstream-fix'}
    assert set(tr) == {DATA, VIEWS, SETTINGS} | fixes        # the kernel profile ships base_setup and web_tour
    assert {t['category'] for t in tr.values() if t['path'] in (DATA, VIEWS, SETTINGS)} == {'enterprise-promotion'}
    assert {f['path'] for f in manifest['files'] if f['origin'] == 'transformed'} == set(tr)
    assert {x.removeprefix('base.module_') for x in tr[DATA]['removed_xml_ids']} == REMOVED
    assert {x.removeprefix('base.module_') for x in tr[DATA]['preserved_xml_ids']} == PRESERVED
    assert 'payment_sepa_direct_debit' in PRESERVED
    assert tr[VIEWS]['affected_xml_ids'] == ['base.module_form', 'base.module_view_kanban']
    assert tr[SETTINGS]['affected_xml_ids'] == ['base_setup.res_config_settings_view_form']
    assert 'odoo.com/pricing' not in (dist / VIEWS).read_text()
    assert 'upgrade_boolean' not in (dist / SETTINGS).read_text()
    # the promotional records were the only reason for the category placeholders
    assert manifest['placeholders'] == []
    # the one-time migration for existing databases is shipped and declared
    assert (dist / transforms.MIGRATION_PATH).read_text() == transforms.MIGRATION_SCRIPT
    assert transforms.MIGRATION_PATH in {g['path'] for g in manifest['generated_files']}


def test_fresh_database_has_no_promotions(kernel_db, dist, data_dir):
    assert to_buy_names(kernel_db) == PRESERVED
    assert removed_xmlids_left(kernel_db) == []
    res = shell_result(Odoo(dist, data_dir), kernel_db, VIEWS_CHECK)
    assert res == {'pricing': False, 'upgrade_boolean': False, 'inter_company': False}, res


def test_a_language_loads_without_the_removed_records(kernel_db, dist, data_dir):
    """base's translations still translate the removed records: loading them must stay clean."""
    code = ("lang = env['res.lang']._activate_lang('fr_FR')\n"
            "env['base.language.install'].create({'lang_ids': [(6, 0, lang.ids)]}).lang_install()\n"
            "env.cr.commit()\n"
            "print('RESULT ' + str(env['ir.module.module'].with_context(lang='fr_FR')"
            ".search([('name', '=', 'payment_sepa_direct_debit')]).shortdesc))\n")
    p = Odoo(dist, data_dir).shell(kernel_db, code)
    assert any(ln.startswith('RESULT ') for ln in p.log.splitlines()), p.log[-3000:]
    assert not log_problems(p.log), log_problems(p.log)


@pytest.fixture(scope='module')
def untransformed_dist(upstream, tmp_path_factory):
    """The same commit built without the transformations, as odoo-kernel 0.2.0 built it."""
    out = tmp_path_factory.mktemp('untransformed') / 'dist'
    saved = transforms.SPECS[SERIES]
    transforms.SPECS[SERIES] = ()
    try:
        build(profiles.load('kernel'), upstream, out)
    finally:
        transforms.SPECS[SERIES] = saved
    return out


@pytest.fixture(scope='module')
def upgraded_existing_db(untransformed_dist, dist, manifest, dbs, data_dir):
    """A database created from the untransformed build, then upgraded as docs/operations.md says."""
    old_meta = json.loads((untransformed_dist / 'BUILD-MANIFEST.json').read_text())
    assert old_meta['transformations'] == [] and old_meta['placeholders']
    db = dbs.name('kt_promo')
    p = Odoo(untransformed_dist, data_dir).init(db, ','.join(old_meta['profile']['init_modules']))
    assert p.returncode == 0, p.log[-4000:]
    assert to_buy_names(db) == REMOVED | PRESERVED                  # the promotions are there
    assert shell_result(Odoo(untransformed_dist, data_dir), db,
                        "env['res.partner'].create({'name': 'kept across the upgrade'}); env.cr.commit(); "
                        "print('RESULT true')") is True
    installed = installed_modules(db)
    u = Odoo(dist, data_dir).run(db, '-u', 'all', '--stop-after-init')
    assert u.returncode == 0, u.log[-4000:]
    assert not log_problems(u.log), log_problems(u.log)
    yield db, installed
    dbs.drop(db)


def test_existing_database_upgrade_updates_views_but_keeps_the_records(upgraded_existing_db, dist, manifest, data_dir):
    db, installed = upgraded_existing_db
    # Odoo gives every module record an XML id with noupdate=True: updating base never deletes them
    assert to_buy_names(db) == REMOVED | PRESERVED
    res = shell_result(Odoo(dist, data_dir), db, VIEWS_CHECK)      # the views are updated
    assert res == {'pricing': False, 'upgrade_boolean': False, 'inter_company': False}, res
    assert installed_modules(db) == installed == set(manifest['profile']['addons'])
    assert sql(db, "SELECT count(*) FROM res_partner WHERE name = 'kept across the upgrade'") == [(1,)]
    # the old placeholders are not on disk any more; they were never installable and stay so
    states = dict(sql(db, 'SELECT name, state FROM ir_module_module WHERE name LIKE %s', ['kernel_category_%']))
    assert states and set(states.values()) == {'uninstallable'}, states


def run_migration(dist, data_dir, db):
    p = Odoo(dist, data_dir).shell(db, (dist / transforms.MIGRATION_PATH).read_text())
    line = next((ln for ln in p.log.splitlines() if ln.startswith('odoo-kernel migration: ')), None)
    assert line, p.log[-3000:]
    assert not log_problems(p.log), log_problems(p.log)
    return json.loads(line.split(': ', 1)[1])


def test_one_time_migration_of_an_existing_database(upgraded_existing_db, dist, manifest, data_dir):
    """docs/enterprise-promotions.md, "Existing databases": run once, by hand, after `-u all`."""
    db, installed = upgraded_existing_db
    first = run_migration(dist, data_dir, db)
    assert first == {'removed': sorted(f'base.module_{n}' for n in REMOVED), 'absent': [], 'kept_not_uninstalled': []}
    assert to_buy_names(db) == PRESERVED and removed_xmlids_left(db) == []
    assert installed_modules(db) == installed
    assert sql(db, "SELECT count(*) FROM res_partner WHERE name = 'kept across the upgrade'") == [(1,)]
    # idempotent
    again = run_migration(dist, data_dir, db)
    assert again['removed'] == [] and again['absent'] == first['removed']
    # a later update of base does not bring them back (they are not in the data files any more)
    u = Odoo(dist, data_dir).run(db, '-u', 'base', '--stop-after-init')
    assert u.returncode == 0 and not log_problems(u.log), log_problems(u.log) or u.log[-3000:]
    assert to_buy_names(db) == PRESERVED


@pytest.mark.addons
def test_official_payment_installs_afterwards(kernel_db, dist, manifest, upstream, data_dir, tmp_path):
    ext = tmp_path / 'external-addons'
    stage(upstream, manifest, ext, ['payment'])
    assert check_paths(manifest, [ext])['ok']
    p = Odoo(dist, data_dir, ['--addons-path', str(ext)]).run(kernel_db, '-i', 'payment', '--stop-after-init')
    assert p.returncode == 0, p.log[-4000:]
    assert not log_problems(p.log), log_problems(p.log)
    rows = sql(kernel_db, "SELECT m.name, m.to_buy FROM payment_provider p JOIN ir_module_module m ON m.id = p.module_id "
                          "WHERE m.name = 'payment_sepa_direct_debit'")
    assert rows == [('payment_sepa_direct_debit', True)], rows
