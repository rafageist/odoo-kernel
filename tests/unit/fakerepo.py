"""A tiny synthetic upstream repository that mimics the Odoo layout (offline, fast)."""
import json
import os
import subprocess
from pathlib import Path

import pytest

from odoo_kernel.gitsrc import GitSource
from odoo_kernel.profiles import Profile

FILES = {
    'odoo-bin': '#!/usr/bin/env python3\nimport odoo.cli\n',
    'LICENSE': 'LGPL-3 text\n', 'COPYRIGHT': 'Copyright (c) Odoo S.A.\n', 'README.md': 'odoo\n',
    'requirements.txt': 'lxml\n', 'setup.py': 'from setuptools import setup\n', 'setup/odoo': '#!/usr/bin/env python3\n',
    'odoo/__init__.py': '', 'odoo/release.py': "version_info = (19, 0, 0, FINAL, 0, '')\n",
    'odoo/addons/base/__manifest__.py': "{'name': 'Base', 'category': 'Hidden', 'data': ['data/mods.xml'], 'license': 'LGPL-3'}\n",
    'odoo/addons/base/data/mods.xml': '<odoo><record id="module_x" model="ir.module.module">'
                                      '<field name="category_id" ref="base.module_category_sales_sales"/>'
                                      '<field name="other" ref="base.module_category_hidden"/></record></odoo>\n',
    'odoo/addons/base/i18n/fr.po': 'msgid ""\n',
    'odoo/addons/test_thing/__manifest__.py': "{'name': 'T', 'depends': ['base']}\n",
    'addons/web/__manifest__.py': "{'name': 'Web', 'depends': ['base'], 'auto_install': True, 'license': 'LGPL-3'}\n",
    'addons/web/static/src/x.js': 'export const x = 1;\n',
    'addons/rpc/__manifest__.py': "{'name': 'RPC', 'depends': ['base'], 'auto_install': True, 'license': 'LGPL-3'}\n",
    'addons/sale/__manifest__.py': "{'name': 'Sales', 'category': 'Sales/Sales', 'depends': ['web'], 'application': True}\n",
    'addons/mail/__manifest__.py': "{'name': 'Mail', 'depends': ['web', 'bus']}\n",
    'addons/mail/__init__.py': 'from . import controllers\n',
    'addons/mail/controllers/main.py': 'from odoo.addons.iap.tools import x\n',
    'addons/mail/data/features.xml': '<odoo><field name="module_id" ref="base.module_sale"/></odoo>\n',
    'addons/mail/tests/test_x.py': 'from odoo.addons.sale import y\n',
    'addons/bus/__manifest__.py': "{'name': 'Bus', 'depends': ['base']}\n",
    'addons/iap/__manifest__.py': "{'name': 'IAP', 'depends': ['web', 'mail'], 'auto_install': True}\n",
    'addons/proprietary/__manifest__.py': "{'name': 'P', 'depends': ['base'], 'license': 'OEEL-1'}\n",
}


def make_repo(path: Path, overrides=None) -> GitSource:
    files = {**FILES, **(overrides or {})}
    path.mkdir(parents=True)
    for rel, content in files.items():
        if content is None:
            continue
        p = path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content)
        if rel in ('odoo-bin', 'setup/odoo'):
            p.chmod(0o755)
    env = {**os.environ, 'GIT_AUTHOR_DATE': '2026-12-01T00:00:00Z', 'GIT_COMMITTER_DATE': '2026-12-01T00:00:00Z',
           'GIT_AUTHOR_NAME': 't', 'GIT_AUTHOR_EMAIL': 't@example.invalid',
           'GIT_COMMITTER_NAME': 't', 'GIT_COMMITTER_EMAIL': 't@example.invalid'}
    for cmd in (['init', '-q', '-b', 'main'], ['add', '-A'], ['commit', '-q', '-m', 'fake upstream']):
        subprocess.run(['git', '-C', str(path), *cmd], check=True, env=env)
    sha = subprocess.run(['git', '-C', str(path), 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip()
    return GitSource(path, sha, 'https://example.invalid/odoo.git').ensure()


@pytest.fixture
def repo(tmp_path):
    return make_repo(tmp_path / 'upstream')


@pytest.fixture
def kernel_profile():
    return Profile('kernel', 'stable', ('base', 'web', 'rpc'), ('base', 'rpc', 'web'), default=True)
