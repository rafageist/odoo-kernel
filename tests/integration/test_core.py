"""Fresh database, authentication, permissions and web client on the kernel profile."""
import datetime
import re
import subprocess
import xmlrpc.client

import pytest
import requests

from kit import Odoo, Session, installed_modules, log_problems, module_states


@pytest.fixture(scope='module')
def odoo(dist, data_dir):
    return Odoo(dist, data_dir)


@pytest.fixture(scope='module')
def db(kernel_template, dbs):
    name = dbs.clone(kernel_template)
    yield name
    dbs.drop(name)


@pytest.fixture(scope='module')
def server(odoo, db, tmp_path_factory):
    log = tmp_path_factory.mktemp('logs') / 'server.log'
    with odoo.serve(db, log) as url:
        yield url, log
    assert not log_problems(log.read_text()), log_problems(log.read_text())


@pytest.fixture(scope='module')
def api_key(odoo, db):
    p = odoo.shell(db, "import datetime\n"
                       "k = env['res.users.apikeys'].with_user(env.ref('base.user_admin')).sudo()._generate("
                       "'rpc', 'kernel-test', datetime.datetime.now() + datetime.timedelta(days=1))\n"
                       "print('APIKEY', k)\nenv.cr.commit()\n")
    assert 'APIKEY ' in p.log, p.log[-2000:]
    return p.log.split('APIKEY ')[1].split()[0]


def xmlid(session, ref):
    module, name = ref.split('.')
    return session.call('ir.model.data', 'search_read', [('module', '=', module), ('name', '=', name)],
                        fields=['res_id'])['result'][0]['res_id']


def test_fresh_database_installs_exactly_the_profile(kernel_template, manifest, kernel):
    states = module_states(kernel_template)
    assert {n for n, s in states.items() if s == 'installed'} == kernel
    for ph in manifest['placeholders']:
        assert states[ph['addon']] == 'uninstallable'
    assert states['http_routing'] == 'uninstalled'          # support addon: shipped, not installed


def test_login_page(server):
    url, _ = server
    r = requests.get(url + '/web/login', timeout=30)
    assert r.status_code == 200 and 'name="login"' in r.text


def test_authentication(server, db):
    url, _ = server
    assert Session(url, db).authenticate('admin', 'admin')['result']['uid'] == 2
    bad = Session(url, db).authenticate('admin', 'wrong')
    assert 'AccessDenied' in bad['error']['data']['name']


def _check_assets(session, url, html, tmp_path):
    assets = sorted(set(re.findall(r'(?:src|href)="(/web/assets/[^"]+)"', html)))
    for a in assets:
        resp = session.get(url + a, timeout=300)
        assert resp.status_code == 200 and len(resp.content) > 100, a
        if a.endswith('.js'):
            f = tmp_path / a.rsplit('/', 1)[-1]
            f.write_bytes(resp.content)
            chk = subprocess.run(['node', '--check', str(f)], capture_output=True, text=True)
            assert chk.returncode == 0, chk.stderr[-2000:]
        else:   # Odoo turns SCSS failures into an error stylesheet
            assert b'css_error_message' not in resp.content and b'must be a color' not in resp.content, a
    return assets


def test_login_page_assets_compile(server, tmp_path):
    url, log = server
    s = requests.Session()
    html = s.get(url + '/web/login', timeout=60).text
    assets = _check_assets(s, url, html, tmp_path)
    assert any(a.endswith('.css') for a in assets) and any(a.endswith('.js') for a in assets), assets
    assert not log_problems(log.read_text()), log_problems(log.read_text())


def test_web_client_renders_and_assets_compile(server, db, tmp_path):
    url, log = server
    s = Session(url, db)
    s.authenticate('admin', 'admin')
    r = s.s.get(url + '/odoo', timeout=60)
    assert r.status_code == 200 and '__session_info__' in r.text
    assets = _check_assets(s.s, url, r.text, tmp_path)
    assert any('web.assets_web' in a and a.endswith('.js') for a in assets), assets
    assert any('web.assets_web' in a and a.endswith('.css') for a in assets), assets
    # dark-mode and print bundles are compiled on demand: request them explicitly
    for bundle in ('web.assets_web_dark', 'web.report_assets_common'):
        r = s.s.get(f'{url}/web/assets/debug/{bundle}.css', timeout=300)
        assert r.status_code in (200, 404), bundle
        assert b'css_error_message' not in r.content and b'must be a color' not in r.content, bundle
    assert 'root' in s.s.get(url + '/web/webclient/load_menus', timeout=60).json()


def test_orm_through_web_client_rpc(server, db):
    url, _ = server
    s = Session(url, db)
    s.authenticate('admin', 'admin')
    views = s.call('res.partner', 'get_views', [[False, 'list'], [False, 'form'], [False, 'search']])
    assert set(views['result']['views']) == {'list', 'form', 'search'}
    pid = s.call('res.partner', 'create', {'name': 'Kernel Partner'})['result']
    assert s.call('res.partner', 'search_read', [('id', '=', pid)], fields=['name'])['result'][0]['name'] == 'Kernel Partner'


def test_permissions(server, db):
    url, _ = server
    admin = Session(url, db)
    admin.authenticate('admin', 'admin')
    assert 'error' in admin.call('ir.model.data', '_xmlid_to_res_id', 'base.group_user')   # private: refused
    uid = admin.call('res.users', 'create', {'name': 'Restricted', 'login': 'restricted', 'password': 'restricted-pass-1',
                                             'group_ids': [[6, 0, [xmlid(admin, 'base.group_user')]]]})['result']
    user = Session(url, db)
    assert user.authenticate('restricted', 'restricted-pass-1')['result']['uid'] == uid
    assert user.call('res.partner', 'search_count', [])['result'] >= 1
    assert user.call('res.users', 'create', {'name': 'x', 'login': 'x'})['error']['data']['name'] == 'odoo.exceptions.AccessError'
    assert user.call('ir.config_parameter', 'search_read', [])['error']['data']['name'] == 'odoo.exceptions.AccessError'
    assert admin.call('res.users', 'write', [uid], {'group_ids': [[4, xmlid(admin, 'base.group_system')]]})['result'] is True
    user2 = Session(url, db)
    user2.authenticate('restricted', 'restricted-pass-1')
    assert 'result' in user2.call('ir.config_parameter', 'search_read', [], fields=['key'])


def test_external_api_xmlrpc(server, db, manifest):
    url, _ = server
    common = xmlrpc.client.ServerProxy(url + '/xmlrpc/2/common')
    assert common.version()['server_serie'] == manifest['upstream']['branch']
    uid = common.authenticate(db, 'admin', 'admin', {})
    models = xmlrpc.client.ServerProxy(url + '/xmlrpc/2/object')
    assert models.execute_kw(db, uid, 'admin', 'res.users', 'search_count', [[]]) >= 1


def test_external_api_json2_with_api_key(server, db, api_key):
    url, _ = server
    h = {'Authorization': f'bearer {api_key}', 'X-Odoo-Database': db}
    r = requests.post(url + '/json/2/res.users/search_read', headers=h, timeout=60,
                      json={'domain': [['login', '=', 'admin']], 'fields': ['login']})
    assert r.status_code == 200 and r.json()[0]['login'] == 'admin', r.text
    r = requests.post(url + '/json/2/res.users/search_read', timeout=60, json={'domain': []},
                      headers={'Authorization': 'bearer invalid', 'X-Odoo-Database': db})
    assert r.status_code == 401


def test_chatter_message_post(server, db, kernel):
    """mail is part of the default profile: post on a record's chatter and read it back."""
    if 'mail' not in kernel:
        pytest.skip('profile without mail')
    url, _ = server
    s = Session(url, db)
    s.authenticate('admin', 'admin')
    pid = s.call('res.partner', 'create', {'name': 'Chatter target'})['result']
    r = s.call('res.partner', 'message_post', [pid], body='hello from the kernel', message_type='comment')
    assert 'error' not in r, r
    msgs = s.call('mail.message', 'search_read', [('model', '=', 'res.partner'), ('res_id', '=', pid)],
                  fields=['body', 'message_type'])['result']
    assert any('hello from the kernel' in m['body'] and m['message_type'] == 'comment' for m in msgs), msgs
