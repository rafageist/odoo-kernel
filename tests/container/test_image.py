"""The OCI image, operated exactly as docs/container.md and docs/operations.md describe.

Needs Docker with Compose v2 and KERNEL_IMAGE (an image built from a verified distribution).
Uses the Compose example of container/ in a temporary project directory.
"""
import base64
import json
import os
import re
import shutil
import socket
import subprocess
import time
import xmlrpc.client
from pathlib import Path

import pytest
import requests

pytestmark = [pytest.mark.container]

ROOT = Path(__file__).resolve().parents[2]
IMAGE = os.environ.get('KERNEL_IMAGE')
DB = 'odoo'
ADMIN_PASSWD = 'master-test-password'


def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


class Project:
    def __init__(self, path, port):
        self.path, self.port, self.url = path, port, f'http://127.0.0.1:{port}'

    def compose(self, *args, stdin=None, check=True, binary=False):
        p = subprocess.run(['docker', 'compose', *args], cwd=self.path, input=stdin, capture_output=True,
                           text=not binary, timeout=1800)
        if check and p.returncode:
            raise AssertionError(f'docker compose {" ".join(args)} failed:\n{p.stdout}\n{p.stderr}'[-6000:])
        return p

    def odoo(self, *args):
        """One-off Odoo command, as in the documentation."""
        return self.compose('run', '--rm', '-T', 'odoo', 'odoo', *args)

    def rpc(self, service):
        return xmlrpc.client.ServerProxy(f'{self.url}/xmlrpc/2/{service}', allow_none=True)

    def call(self, db, model, method, *args, **kw):
        uid = self.rpc('common').authenticate(db, 'admin', 'admin', {})
        assert uid, 'admin login failed'
        return self.rpc('object').execute_kw(db, uid, 'admin', model, method, list(args), kw)

    def wait_http(self):
        for _ in range(180):
            try:
                if requests.get(self.url + '/web/health', timeout=5).status_code == 200:
                    return
            except requests.ConnectionError:
                pass
            time.sleep(1)
        raise AssertionError(self.compose('logs', '--no-color', 'odoo').stdout[-4000:])


@pytest.fixture(scope='module')
def project(tmp_path_factory):
    if not IMAGE:
        pytest.skip('KERNEL_IMAGE not set')
    d = tmp_path_factory.mktemp('compose')
    for f in ('compose.yaml', '.env.example'):
        shutil.copy(ROOT / 'container' / f, d / f)
    shutil.copytree(ROOT / 'container' / 'config', d / 'config')
    shutil.copytree(ROOT / 'container' / 'addons', d / 'addons')
    series = json.loads(subprocess.run(['docker', 'image', 'inspect', IMAGE, '--format', '{{json .Config.Labels}}'],
                                       capture_output=True, text=True, check=True).stdout
                        )['io.github.odoo-kernel.distribution'].split('-')[2]     # odoo-kernel-<series>-...
    shutil.copytree(ROOT / 'tests' / 'fixtures' / f'addons-{series}' / 'kernel_demo', d / 'addons' / 'kernel_demo')
    # attachment content field over RPC (base64): 'datas' up to 19.0; Odoo 20 removed it in favour of 'raw'
    content_field = 'datas' if series == '19.0' else 'raw'
    conf = d / 'config' / 'odoo.conf'
    conf.write_text(conf.read_text().replace('admin_passwd = CHANGE-ME', f'admin_passwd = {ADMIN_PASSWD}'))
    conf.chmod(0o666)                       # uid 101 in the container may rewrite it (documented)
    for p in (d / 'addons').rglob('*'):
        p.chmod(0o755 if p.is_dir() else 0o644)
    port = free_port()
    (d / '.env').write_text(f'ODOO_KERNEL_IMAGE={IMAGE}\nDB_PASSWORD=db-test-password\nODOO_PORT={port}\n')
    prj = Project(d, port)
    prj.content_field = content_field
    prj.series = series
    prj.compose('up', '-d', '--wait', 'db')
    yield prj
    prj.compose('down', '-v', '--remove-orphans', check=False)


def binary_content(value):
    """Base64 content of a binary field read over RPC: a string up to 19.0; in Odoo 20 a dict
    {'content': <base64>, 'size': n, 'filename'?: name}."""
    return value['content'] if isinstance(value, dict) else value


def test_image_contents():
    if not IMAGE:
        pytest.skip('KERNEL_IMAGE not set')
    run = lambda *a: subprocess.run(['docker', 'run', '--rm', *a], capture_output=True, text=True, timeout=600)
    p = run('--entrypoint', 'sh', IMAGE, '-c',
            'id -u && cd /opt/odoo-kernel && sha256sum --quiet -c SHA256SUMS && echo VERIFIED')
    assert p.returncode == 0 and p.stdout.split()[0] == '101' and 'VERIFIED' in p.stdout, p.stdout + p.stderr
    p = run('--entrypoint', 'wkhtmltopdf', IMAGE, '--version')
    assert p.returncode == 0 and '0.12.6' in p.stdout and 'patched qt' in p.stdout, p.stdout + p.stderr
    p = run('--entrypoint', 'cat', IMAGE, '/opt/odoo-kernel/BUILD-MANIFEST.json')
    meta = json.loads(p.stdout)
    p = run(IMAGE, 'odoo', '--version')
    assert p.returncode == 0 and f"Odoo Server {meta['upstream']['branch']}" in p.stdout, p.stdout + p.stderr
    labels = json.loads(subprocess.run(['docker', 'image', 'inspect', IMAGE, '--format', '{{json .Config.Labels}}'],
                                       capture_output=True, text=True, check=True).stdout)
    assert labels['io.github.odoo-kernel.distribution'] == meta['distribution']['name']


def test_deploy_operate_backup_restore(project, tmp_path):
    prj = project
    # create the database once, then start the service
    prj.odoo('-d', DB, '-i', 'mail', '--stop-after-init', '--without-demo', '1')
    prj.compose('up', '-d', 'odoo')
    prj.wait_http()

    # login page and its frontend CSS bundle compile
    html = requests.get(prj.url + '/web/login', timeout=60).text
    assert 'name="login"' in html
    for css in re.findall(r'href="(/web/assets/[^"]+\.css)"', html):
        assert b'css_error_message' not in requests.get(prj.url + css, timeout=300).content, css

    # custom addon from /mnt/extra-addons
    prj.odoo('-d', DB, '-i', 'kernel_demo', '--stop-after-init')
    prj.compose('restart', 'odoo')
    prj.wait_http()
    item = prj.call(DB, 'kernel.demo.item', 'create', {'name': 'From the image', 'quantity': 4})
    assert prj.call(DB, 'kernel.demo.item', 'read', [item], ['double_quantity'])[0]['double_quantity'] == 8

    # filestore persists across container re-creation
    payload = b'filestore payload'
    field = prj.content_field
    att = prj.call(DB, 'ir.attachment', 'create', {'name': 'p.bin', field: base64.b64encode(payload).decode()})
    prj.compose('down')                     # volumes are kept
    prj.compose('up', '-d', 'odoo')
    prj.wait_http()
    datas = prj.call(DB, 'ir.attachment', 'read', [att], [field])[0][field]
    assert base64.b64decode(binary_content(datas)) == payload

    # PDF report (wkhtmltopdf inside the image; report.url as documented in docs/container.md)
    set_str = 'set_param' if prj.series == '19.0' else 'set_str'      # Odoo 20: typed set_str/set_int/...
    prj.call(DB, 'ir.config_parameter', set_str, 'report.url', 'http://127.0.0.1:8069')
    s = requests.Session()
    r = s.post(prj.url + '/web/session/authenticate', timeout=60, json={
        'jsonrpc': '2.0', 'method': 'call', 'params': {'db': DB, 'login': 'admin', 'password': 'admin'}})
    assert r.json()['result']['uid']
    mod = prj.call(DB, 'ir.module.module', 'search', [('name', '=', 'base')])[0]
    pdf = s.get(f'{prj.url}/report/pdf/base.report_irmodulereference/{mod}', timeout=300)
    assert pdf.status_code == 200 and pdf.content.startswith(b'%PDF'), pdf.text[:500]

    # backup (database + filestore) and restore under another name, as in docs/operations.md
    dump = prj.compose('exec', '-T', 'db', 'pg_dump', '-U', 'odoo', '-Fc', DB, binary=True).stdout
    files = prj.compose('run', '--rm', '-T', '--entrypoint', 'tar', 'odoo', '-C', f'/var/lib/odoo/filestore/{DB}',
                        '-czf', '-', '.', binary=True).stdout
    assert len(dump) > 100000 and len(files) > 100
    restored = 'odoo_restored'
    prj.compose('exec', '-T', 'db', 'createdb', '-U', 'odoo', restored)
    prj.compose('exec', '-T', 'db', 'pg_restore', '-U', 'odoo', '--no-owner', '-d', restored, stdin=dump, binary=True)
    prj.compose('run', '--rm', '-T', '--entrypoint', 'sh', 'odoo', '-c',
                f'mkdir -p /var/lib/odoo/filestore/{restored} && tar -xzf - -C /var/lib/odoo/filestore/{restored}',
                stdin=files, binary=True)
    datas = prj.call(restored, 'ir.attachment', 'read', [att], [field])[0][field]
    assert base64.b64decode(binary_content(datas)) == payload
    assert prj.call(restored, 'kernel.demo.item', 'search_count', [('name', '=', 'From the image')]) == 1

    # no errors in the server log
    logs = prj.compose('logs', '--no-color', 'odoo').stdout
    errors = [ln for ln in logs.splitlines() if re.search(r' (ERROR|CRITICAL) ', ln)]
    assert not errors, errors[:20]
