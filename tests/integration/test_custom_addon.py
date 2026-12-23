"""A custom addon (tests/fixtures/addons/kernel_demo) installs and its own Odoo tests pass."""
import re

from kit import FIXTURE_ADDONS, Odoo, Session, init_modules, installed_modules, log_problems


def test_install_custom_addon_and_run_its_tests(dist, data_dir, kernel_db, kernel):
    odoo = Odoo(dist, data_dir, ['--addons-path', str(FIXTURE_ADDONS)])
    p = odoo.run(kernel_db, '-i', 'kernel_demo', '--test-enable', '--test-tags', '/kernel_demo', '--stop-after-init')
    assert p.returncode == 0, p.log[-4000:]
    assert not log_problems(p.log), log_problems(p.log)
    m = re.search(r'(\d+) failed, (\d+) error\(s\) of (\d+) tests', p.log)
    assert m and m.groups()[:2] == ('0', '0') and int(m.group(3)) >= 4, p.log[-2000:]
    assert installed_modules(kernel_db) == kernel | {'kernel_demo'}


def test_custom_addon_through_web(dist, data_dir, kernel_db, tmp_path):
    odoo = Odoo(dist, data_dir, ['--addons-path', str(FIXTURE_ADDONS)])
    assert odoo.run(kernel_db, '-i', 'kernel_demo', '--stop-after-init').returncode == 0
    with odoo.serve(kernel_db, tmp_path / 'server.log') as url:
        s = Session(url, kernel_db)
        s.authenticate('admin', 'admin')
        menus = s.s.get(url + '/web/webclient/load_menus', timeout=60).json()
        assert any(m.get('name') == 'Kernel Demo' for m in menus.values() if isinstance(m, dict))
        rid = s.call('kernel.demo.item', 'create', {'name': 'via web', 'quantity': 3})['result']
        s.call('kernel.demo.item', 'action_done', [rid])
        rec = s.call('kernel.demo.item', 'web_read', [rid], specification={'state': {}, 'double_quantity': {}})['result'][0]
        assert rec['state'] == 'done' and rec['double_quantity'] == 6
    assert not log_problems((tmp_path / 'server.log').read_text())


def test_fresh_database_with_test_enable(dist, data_dir, dbs, kernel):
    """The common CI pattern: one command creates the database, installs and tests an addon.
    With --test-enable Odoo imports the tests of every module installed in the run, including
    web's (which import http_routing, shipped as a support addon for this reason)."""
    db = dbs.name()
    p = Odoo(dist, data_dir, ['--addons-path', str(FIXTURE_ADDONS)]).run(
        db, '-i', f'{init_modules(dist)},kernel_demo', '--test-enable', '--test-tags', '/kernel_demo', '--stop-after-init')
    assert p.returncode == 0, p.log[-4000:]
    assert not log_problems(p.log), log_problems(p.log)
    assert re.search(r'0 failed, 0 error\(s\) of [4-9]\d* tests', p.log), p.log[-2000:]
    assert installed_modules(db) == kernel | {'kernel_demo'}
    dbs.drop(db)
