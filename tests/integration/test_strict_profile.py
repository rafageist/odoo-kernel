"""Experimental profile kernel-strict (base + web)."""
import json

import requests

from kit import Odoo, Session, installed_modules, log_problems


def test_strict_profile_with_its_conf(strict_dist, dbs, data_dir, tmp_path):
    odoo = Odoo(strict_dist, data_dir, ['-c', str(strict_dist / 'odoo-kernel.conf')])
    db = dbs.name()
    p = odoo.init(db)
    assert p.returncode == 0, p.log[-3000:]
    assert not log_problems(p.log), log_problems(p.log)
    # base + web, plus the series addons of the series (base_report_wkhtmltox on 20.0)
    profile = json.loads((strict_dist / 'BUILD-MANIFEST.json').read_text())['profile']
    assert installed_modules(db) == set(profile['addons'])
    assert {'base', 'web'} <= set(profile['addons']) and 'rpc' not in profile['addons']
    with odoo.serve(db, tmp_path / 'server.log') as url:
        s = Session(url, db)
        assert s.authenticate('admin', 'admin')['result']['uid'] == 2
        assert s.s.get(url + '/odoo', timeout=60).status_code == 200
        assert requests.post(url + '/xmlrpc/2/common', timeout=30).status_code == 404
        # without rpc there is no /json/2 API: the URL falls to web's `/json/<path>` route,
        # which requires a web session and redirects to the login page
        r = requests.post(url + '/json/2/res.users/search', timeout=30, allow_redirects=False,
                          headers={'Authorization': 'bearer x', 'X-Odoo-Database': db}, json={})
        assert r.status_code == 303 and '/web/login' in r.headers['Location']
    assert not log_problems((tmp_path / 'server.log').read_text())
    dbs.drop(db)


def test_strict_profile_without_conf_logs_the_rpc_coupling(strict_dist, dbs, data_dir):
    db = dbs.name()
    p = Odoo(strict_dist, data_dir).init(db)
    assert p.returncode == 0
    assert any('Failed to load server-wide module `rpc`' in l for l in log_problems(p.log, ('ERROR',)))
    dbs.drop(db)
