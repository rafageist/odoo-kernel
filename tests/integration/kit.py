"""Integration fixtures: the real upstream commit, PostgreSQL, one Odoo process at a time.

Environment:
  PGHOST/PGPORT/PGUSER/PGPASSWORD   PostgreSQL to use (default: private cluster via scripts/pg.sh)
  KERNEL_DIST / KERNEL_STRICT_DIST  prebuilt distributions to test (default: built for the session)
  KERNEL_PYTHON                     interpreter with Odoo's requirements (default: work/venv)
  ODOO_KERNEL_CACHE                 git cache with the upstream commit (default: work/upstream)
  ODOO_KERNEL_LOCK / _SERIES        upstream lock of the series under test (default: the newest upstream/*.json)
"""
import contextlib
import json
import os
import re
import shutil
import socket
import subprocess
import time
import uuid
from pathlib import Path

import pytest
import requests

from odoo_kernel import profiles
from odoo_kernel.build import build
from odoo_kernel.gitsrc import GitSource
from odoo_kernel.locks import lock_path, read_lock

ROOT = Path(__file__).resolve().parents[2]
WORK = ROOT / 'work'
PY = os.environ.get('KERNEL_PYTHON', str(WORK / 'venv' / 'bin' / 'python'))
CACHE = Path(os.environ.get('ODOO_KERNEL_CACHE', WORK / 'upstream'))
# lock of the series under test: ODOO_KERNEL_LOCK, else upstream/<ODOO_KERNEL_SERIES>.json, else the newest series
LOCK = Path(os.environ.get('ODOO_KERNEL_LOCK') or lock_path(os.environ.get('ODOO_KERNEL_SERIES') or None, ROOT))
LOCK_DATA = read_lock(LOCK)
SERIES = LOCK_DATA['branch']                              # Odoo series under test, e.g. '20.0'
# Fixture addons: series-independent ones, plus those written for the series under test (like real custom
# addons, kernel_demo is maintained per series: Odoo 20 replaced ir.model.access and ir.rule with ir.access)
FIXTURE_ADDONS = f"{ROOT / 'tests' / 'fixtures' / 'addons'},{ROOT / 'tests' / 'fixtures' / f'addons-{SERIES}'}"
LOG_LINE = re.compile(r'^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d,\d+ \d+ (DEBUG|INFO|WARNING|ERROR|CRITICAL) ')
ALLOWED_WARNINGS = (
    'odoo.http: Access Denied',                       # wrong-password test
    'cannot be called remotely',                      # private-method test
    'You are not allowed to',                         # ACL tests
    'endpoints are deprecated in Odoo',               # xmlrpc test (upstream deprecation notice)
    # 20.0: mail imports the optional markdown2 and warns when it is missing; upstream lists it neither in
    # requirements.txt nor in debian/control, so a distribution installed from them always logs this
    'markdown2 is not installed, markdown will not be rendered',
    'Invalid apikey',                                 # json2 bad-key test
)


def pytest_collection_modifyitems(items):
    for it in items:
        if '/integration/' in str(it.fspath):
            it.add_marker(pytest.mark.integration)


def log_problems(text, levels=('WARNING', 'ERROR', 'CRITICAL'), allowed=ALLOWED_WARNINGS):
    return [l for l in text.splitlines() if (m := LOG_LINE.match(l)) and m.group(1) in levels
            and not (m.group(1) == 'WARNING' and any(a in l for a in allowed))]


# -- PostgreSQL -------------------------------------------------------------------------------
@pytest.fixture(scope='session')
def pg():
    if not os.environ.get('PGHOST'):
        subprocess.run([str(ROOT / 'scripts' / 'pg.sh'), 'start'], check=True)
        os.environ.update(PGHOST=str(WORK / 'pg' / 'run'), PGPORT=os.environ.get('PGPORT', '55432'), PGUSER='odoo')
    return {k: os.environ.get(k, '') for k in ('PGHOST', 'PGPORT', 'PGUSER', 'PGPASSWORD')}


def connect(db='postgres'):
    import psycopg2
    conn = psycopg2.connect(dbname=db, host=os.environ['PGHOST'], port=os.environ.get('PGPORT', '5432'),
                            user=os.environ.get('PGUSER'), password=os.environ.get('PGPASSWORD') or None)
    conn.autocommit = True
    return conn


def sql(db, query, args=None):
    with contextlib.closing(connect(db)) as c, c.cursor() as cr:
        cr.execute(query, args)
        return cr.fetchall() if cr.description else None


def module_states(db):
    return dict(sql(db, 'SELECT name, state FROM ir_module_module'))


def installed_modules(db):
    return {n for n, s in module_states(db).items() if s == 'installed'}


# -- distributions ----------------------------------------------------------------------------
@pytest.fixture(scope='session')
def upstream():
    return GitSource(CACHE, LOCK_DATA['commit'], LOCK_DATA['repository'], LOCK_DATA.get('branch')).ensure()


def _dist(env, profile, upstream, tmp_path_factory):
    if os.environ.get(env):
        return Path(os.environ[env])
    out = tmp_path_factory.mktemp(profile) / 'dist'
    build(profiles.load(profile), upstream, out)
    return out


@pytest.fixture(scope='session')
def dist(upstream, tmp_path_factory):
    return _dist('KERNEL_DIST', 'kernel', upstream, tmp_path_factory)


@pytest.fixture(scope='session')
def strict_dist(upstream, tmp_path_factory):
    return _dist('KERNEL_STRICT_DIST', 'kernel-strict', upstream, tmp_path_factory)


@pytest.fixture(scope='session')
def manifest(dist):
    return json.loads((dist / 'BUILD-MANIFEST.json').read_text())


@pytest.fixture(scope='session')
def kernel(manifest):
    """Addons the profile installs on a fresh database."""
    return set(manifest['profile']['addons'])


def series(manifest):
    """Odoo series of a distribution (its upstream branch, e.g. '20.0')."""
    return manifest['upstream']['branch']


def init_modules(dist):
    return ','.join(json.loads((dist / 'BUILD-MANIFEST.json').read_text())['profile']['init_modules'])


# -- Odoo -------------------------------------------------------------------------------------
def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


class Odoo:
    def __init__(self, dist, data_dir, extra=()):
        self.dist, self.data_dir, self.extra = Path(dist), Path(data_dir), list(extra)

    def args(self, db, command=()):
        self.port = free_port()
        a = [PY, str(self.dist / 'odoo-bin'), *command, '-d', db, '--db_host', os.environ['PGHOST'],
             '--db_port', os.environ.get('PGPORT', '5432'), '--db_user', os.environ.get('PGUSER', 'odoo'),
             '--data-dir', str(self.data_dir), '--http-interface', '127.0.0.1', '--http-port', str(self.port),
             '--workers', '0', '--max-cron-threads', '0', '--without-demo', '1', *self.extra]
        if os.environ.get('PGPASSWORD'):
            a += ['--db_password', os.environ['PGPASSWORD']]
        return a

    def run(self, db, *args, stdin=None, timeout=1800, command=()):
        p = subprocess.run(self.args(db, command) + list(args), input=stdin, capture_output=True, text=True,
                           timeout=timeout)
        p.log = p.stdout + p.stderr
        return p

    def init(self, db, modules='base', *args):
        return self.run(db, '-i', modules, '--stop-after-init', *args)

    def shell(self, db, code):
        return self.run(db, '--no-http', '--shell-interface', 'python', stdin=code, command=('shell',))

    @contextlib.contextmanager
    def serve(self, db, logfile):
        args = self.args(db) + ['--db-filter', f'^{db}$']
        url = f'http://127.0.0.1:{self.port}'
        with open(logfile, 'w') as log:
            proc = subprocess.Popen(args, stdout=log, stderr=subprocess.STDOUT)
        try:
            for _ in range(240):
                if proc.poll() is not None:
                    raise RuntimeError(f'odoo exited: {Path(logfile).read_text()[-3000:]}')
                with contextlib.suppress(requests.ConnectionError):
                    if requests.get(url + '/web/health', timeout=5).status_code == 200:
                        break
                time.sleep(0.5)
            else:
                raise RuntimeError('odoo did not start')
            yield url
        finally:
            proc.terminate()
            with contextlib.suppress(subprocess.TimeoutExpired):
                proc.wait(30)
            if proc.poll() is None:
                proc.kill()


@pytest.fixture(scope='session')
def data_dir(tmp_path_factory):
    return tmp_path_factory.mktemp('odoo-data')


class Databases:
    """Creates databases (fresh or cloned from a template, filestore included) and drops them."""
    def __init__(self, data_dir):
        self.data_dir, self.created = Path(data_dir), []

    def name(self, prefix='kt'):
        n = f'{prefix}_{uuid.uuid4().hex[:8]}'
        self.created.append(n)
        return n

    def filestore(self, db):
        return self.data_dir / 'filestore' / db

    def clone(self, template):
        n = self.name()
        sql('postgres', f'CREATE DATABASE "{n}" TEMPLATE "{template}"')
        if self.filestore(template).exists():
            shutil.copytree(self.filestore(template), self.filestore(n))
        return n

    def drop(self, db):
        if os.environ.get('KERNEL_KEEP_DBS'):
            return
        sql('postgres', f'DROP DATABASE IF EXISTS "{db}" WITH (FORCE)')
        shutil.rmtree(self.filestore(db), ignore_errors=True)


@pytest.fixture(scope='session')
def dbs(pg, data_dir):
    d = Databases(data_dir)
    yield d
    for db in d.created:
        d.drop(db)


@pytest.fixture(scope='session')
def kernel_template(dist, dbs, data_dir):
    """A fresh kernel database, created with the profile's `-i` list (see BUILD-MANIFEST.json)."""
    db = dbs.name('kt_template')
    p = Odoo(dist, data_dir).init(db, init_modules(dist))
    assert p.returncode == 0, p.log[-4000:]
    assert not log_problems(p.log), log_problems(p.log)
    return db


@pytest.fixture
def kernel_db(kernel_template, dbs):
    db = dbs.clone(kernel_template)
    yield db
    dbs.drop(db)


class Session:
    """Minimal JSON-RPC web client session (same endpoints the web client uses)."""
    def __init__(self, url, db):
        self.url, self.db, self.s = url, db, requests.Session()

    def rpc(self, path, params):
        r = self.s.post(self.url + path, json={'jsonrpc': '2.0', 'method': 'call', 'id': 1, 'params': params}, timeout=120)
        r.raise_for_status()
        return r.json()

    def authenticate(self, login, password):
        return self.rpc('/web/session/authenticate', {'db': self.db, 'login': login, 'password': password})

    def call(self, model, method, *args, **kwargs):
        return self.rpc(f'/web/dataset/call_kw/{model}/{method}',
                        {'model': model, 'method': method, 'args': list(args), 'kwargs': kwargs})
