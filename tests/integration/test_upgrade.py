"""Upgrade between two upstream revisions, with an existing database, and the rollback path.

Revision A (the baseline) is KERNEL_UPGRADE_FROM, or else the previous lock of the same series in
the git history. Revision B is the distribution under test (KERNEL_DIST or the locked commit).

On A, one database gets users, persistent records, a chatter message, a filestore attachment, the
custom addon kernel_demo and official addons staged from A (contacts, project, calendar). Before
the upgrade, a backup copy is taken (database + filestore). Then:
- upgrade: distribution B, official addons staged from B, `-u all`; everything must survive
- rollback: distribution A must still open the backup copy unchanged
"""
import json
import os
import subprocess

import pytest

from odoo_kernel import profiles
from odoo_kernel.build import build
from odoo_kernel.gitsrc import GitSource
from odoo_kernel.stage import stage

from kit import CACHE, FIXTURE_ADDONS, LOCK_DATA, ROOT, SERIES, Odoo, Session, init_modules, log_problems, module_states

pytestmark = [pytest.mark.upgrade]

OFFICIAL = ['contacts', 'project', 'calendar']
PAYLOAD = b'odoo-kernel upgrade payload \x00\x01\x02'

POPULATE = r'''
import base64, json
partner = env['res.partner'].create({'name': 'Upgrade Partner', 'email': 'partner@example.com'})
user = env['res.users'].create({'name': 'Upgrade User', 'login': 'upgrade_user', 'password': 'Upgrade-pass-1',
                                'group_ids': [(6, 0, [env.ref('base.group_user').id,
                                                             env.ref('kernel_demo.group_kernel_demo_user').id])]})
item = env['kernel.demo.item'].create({'name': 'Upgrade Item', 'quantity': 21, 'partner_id': partner.id, 'owner_id': user.id,
                                       'notes': '<p>rich <b>text</b></p>'})
project = env['project.project'].create({'name': 'Upgrade Project'})
task = env['project.task'].create({'name': 'Upgrade Task', 'project_id': project.id})
event = env['calendar.event'].create({'name': 'Upgrade Meeting', 'start': '2026-01-05 10:00:00',
                                      'stop': '2026-01-05 11:00:00'})
att = env['ir.attachment'].create({'name': 'upgrade.bin', 'raw': PAYLOAD, 'res_model': 'res.partner',
                                   'res_id': partner.id})
partner.message_post(body='message before the upgrade', message_type='comment')
env.cr.commit()
print('SNAP ' + json.dumps({'partner': partner.id, 'user': user.id, 'item': item.id, 'project': project.id,
                            'task': task.id, 'event': event.id, 'attachment': att.id,
                            'store_fname': att.store_fname}))
'''

CHECK = r'''
import json
ids = IDS
p = env['res.partner'].browse(ids['partner'])
att = env['ir.attachment'].browse(ids['attachment'])
item = env['kernel.demo.item'].browse(ids['item'])
out = {
    'partner': p.name,
    'user': env['res.users'].browse(ids['user']).login,
    'item': [item.name, item.double_quantity, item.state],
    'project': env['project.project'].browse(ids['project']).name,
    'task': env['project.task'].browse(ids['task']).project_id.id,
    'event': env['calendar.event'].browse(ids['event']).name,
    # Odoo 20 returns a BinaryValue (its bytes in .content); 19.0 returns bytes
    'attachment': getattr(att.raw, 'content', att.raw) == PAYLOAD,
    'messages': [m.body for m in p.message_ids if m.message_type == 'comment'],
}
print('CHECK ' + json.dumps(out))
'''


# where the lock of a series lived in the project's history (one lock file before series were added)
LOCK_PATHS = [f'upstream/{SERIES}.json', 'upstream.lock.json']


def baseline_commit(current):
    """KERNEL_UPGRADE_FROM, else the previous locked commit of the same series in this repository's history."""
    if os.environ.get('KERNEL_UPGRADE_FROM'):
        return os.environ['KERNEL_UPGRADE_FROM']
    try:
        revs = subprocess.run(['git', '-C', str(ROOT), 'log', '--format=%H', '--', *LOCK_PATHS],
                              capture_output=True, text=True, check=True).stdout.split()
    except (OSError, subprocess.CalledProcessError):
        return None
    for rev in revs:
        for path in LOCK_PATHS:
            show = subprocess.run(['git', '-C', str(ROOT), 'show', f'{rev}:{path}'], capture_output=True, text=True)
            if show.returncode != 0:
                continue
            lock = json.loads(show.stdout)
            if lock.get('branch') == SERIES and lock['commit'] != current:
                return lock['commit']
    return None


def shell_json(odoo, db, code, marker):
    p = odoo.shell(db, code)
    assert p.returncode == 0, p.log[-4000:]
    line = next((ln for ln in p.log.splitlines() if ln.startswith(marker + ' ')), None)
    assert line, p.log[-4000:]
    return json.loads(line[len(marker) + 1:])


def installed(db):
    return {n for n, s in module_states(db).items() if s == 'installed'}


@pytest.fixture(scope='module')
def revisions(dist, manifest, upstream, tmp_path_factory):
    commit_b = manifest['upstream']['commit']
    commit_a = baseline_commit(commit_b)
    if not commit_a:
        pytest.skip('no baseline revision (set KERNEL_UPGRADE_FROM)')
    lock = LOCK_DATA
    src_a = GitSource(CACHE, commit_a, lock['repository'], lock.get('branch')).ensure()
    root = tmp_path_factory.mktemp('upgrade')
    build(profiles.load(manifest['profile']['name']), src_a, root / 'dist_a', branch=lock.get('branch'))
    dist_a = root / 'dist_a'
    meta_a = json.loads((dist_a / 'BUILD-MANIFEST.json').read_text())
    ext_a, ext_b = root / 'ext_a', root / 'ext_b'
    stage(src_a, meta_a, ext_a, OFFICIAL)
    stage(upstream, manifest, ext_b, OFFICIAL)
    return {'a': (commit_a, dist_a, ext_a), 'b': (commit_b, dist, ext_b)}


def test_upgrade_and_rollback(revisions, data_dir, dbs, tmp_path):
    (commit_a, dist_a, ext_a), (commit_b, dist_b, ext_b) = revisions['a'], revisions['b']
    odoo_a = Odoo(dist_a, data_dir, ['--addons-path', f'{ext_a},{FIXTURE_ADDONS}'])
    odoo_b = Odoo(dist_b, data_dir, ['--addons-path', f'{ext_b},{FIXTURE_ADDONS}'])
    print(f'upgrade {commit_a} -> {commit_b}')

    # 1. database on revision A
    db = dbs.name('kt_upgrade')
    p = odoo_a.init(db, f'{init_modules(dist_a)},kernel_demo,{",".join(OFFICIAL)}')
    assert p.returncode == 0, p.log[-4000:]
    assert not log_problems(p.log), log_problems(p.log)
    ids = shell_json(odoo_a, db, f'PAYLOAD = {PAYLOAD!r}\n' + POPULATE, 'SNAP')
    before = installed(db)
    assert {'kernel_demo', *OFFICIAL} <= before
    check = f'PAYLOAD = {PAYLOAD!r}\nIDS = {json.dumps(ids)}\n' + CHECK
    expected = shell_json(odoo_a, db, check, 'CHECK')
    assert expected['attachment'] and expected['item'] == ['Upgrade Item', 42.0, 'draft'], expected

    # 2. backup copy (database + filestore), as in docs/upgrade.md
    backup = dbs.clone(db)

    # 3. upgrade with revision B
    p = odoo_b.run(db, '-u', 'all', '--stop-after-init')
    assert p.returncode == 0, p.log[-4000:]
    assert not log_problems(p.log), log_problems(p.log)
    after = installed(db)
    assert before <= after, sorted(before - after)
    states = module_states(db)
    assert all(s in ('installed', 'uninstalled', 'uninstallable') for s in states.values()), \
        {n: s for n, s in states.items() if s not in ('installed', 'uninstalled', 'uninstallable')}
    assert shell_json(odoo_b, db, check, 'CHECK') == expected

    # the upgraded database serves requests; the user created on A can log in
    with odoo_b.serve(db, tmp_path / 'b.log') as url:
        s = Session(url, db)
        r = s.authenticate('upgrade_user', 'Upgrade-pass-1')
        assert r.get('result', {}).get('uid') == ids['user'], (r, (tmp_path / 'b.log').read_text()[-3000:])
        r = s.call('kernel.demo.item', 'search_count', [('name', '=', 'Upgrade Item')])
        assert r.get('result') == 1, r
    assert not log_problems((tmp_path / 'b.log').read_text())

    # 4. rollback: previous distribution + backup copy
    assert installed(backup) == before
    assert shell_json(odoo_a, backup, check, 'CHECK') == expected
    with odoo_a.serve(backup, tmp_path / 'a.log') as url:
        r = Session(url, backup).authenticate('upgrade_user', 'Upgrade-pass-1')
        assert r.get('result', {}).get('uid') == ids['user'], (r, (tmp_path / 'a.log').read_text()[-3000:])
