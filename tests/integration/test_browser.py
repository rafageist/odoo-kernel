"""Real Chromium tests.

1. Bare kernel, production mode: the web client boots and renders a custom addon's list and
   form views with no JavaScript error, driven through the DevTools protocol (no Odoo test mode).
2. Supported setup for HttpCase browser tests: they switch Odoo to test mode, which loads
   web.assets_tests; the tours shipped in web and base import `bus` and `web_tour`, so those two
   official addons must be supplied (here: staged from the same commit) and installed.
"""
import os
import re
import shutil

import pytest

from odoo_kernel.stage import stage

from kit import FIXTURE_ADDONS, Odoo, Session, log_problems

CHROME = os.environ.get('ODOO_BROWSER_BIN') or next(
    (shutil.which(b) for b in ('google-chrome', 'chromium', 'chromium-browser', 'google-chrome-stable') if shutil.which(b)), None)
# KERNEL_REQUIRE_BROWSER=1 (CI) turns a missing browser into a failure instead of a skip
if os.environ.get('KERNEL_REQUIRE_BROWSER') and not CHROME:
    raise RuntimeError('KERNEL_REQUIRE_BROWSER is set but no Chrome/Chromium was found')
pytestmark = [pytest.mark.browser, pytest.mark.skipif(not CHROME, reason='no Chrome/Chromium (set ODOO_BROWSER_BIN)')]


def test_bare_kernel_web_client_in_real_browser(dist, data_dir, kernel_db, tmp_path):
    from cdp import Chrome
    odoo = Odoo(dist, data_dir, ['--addons-path', str(FIXTURE_ADDONS)])
    assert odoo.run(kernel_db, '-i', 'kernel_demo', '--stop-after-init').returncode == 0
    with odoo.serve(kernel_db, tmp_path / 'server.log') as url:
        s = Session(url, kernel_db)
        s.authenticate('admin', 'admin')
        with Chrome(CHROME) as chrome:
            chrome.set_cookie(url, 'session_id', s.s.cookies['session_id'])
            chrome.goto(url + '/odoo')
            chrome.wait("odoo.isReady === true && document.querySelector('.o_main_navbar')")
            # production mode: the test bundle (with its bus/web_tour dependent tours) is not loaded
            assert chrome.evaluate("[...document.scripts].some(s => s.src.includes('assets_tests'))") is False
            chrome.goto(url + '/odoo/action-kernel_demo.kernel_demo_item_action')
            chrome.wait("document.querySelector('.o_list_view')")
            chrome.evaluate("document.querySelector('.o_list_button_add').click()")
            chrome.wait("document.querySelector('.o_form_view .o_field_widget[name=\"name\"] input')")
            chrome.wait("document.querySelector('.o_form_view .o_field_widget[name=\"notes\"]')")
            chrome.evaluate("""(() => { const i = document.querySelector('.o_field_widget[name="name"] input');
                                i.value = 'from browser'; i.dispatchEvent(new Event('input', {bubbles: true}));
                                i.dispatchEvent(new Event('change', {bubbles: true})); })()""")
            chrome.evaluate("document.querySelector('.o_form_button_save').click()")
            chrome.wait("document.querySelector('.o_breadcrumb') && "
                        "document.querySelector('.o_breadcrumb').textContent.includes('from browser')")
            errors = list(chrome.errors)
        assert s.call('kernel.demo.item', 'search_count', [('name', '=', 'from browser')])['result'] == 1
    assert errors == [], errors
    assert not log_problems((tmp_path / 'server.log').read_text()), log_problems((tmp_path / 'server.log').read_text())


def test_httpcase_browser_tests_with_web_tour_and_bus(dist, manifest, upstream, data_dir, kernel_db, tmp_path):
    ext = tmp_path / 'external-addons'
    shipped = set(manifest['profile']['addons'])
    stage(upstream, manifest, ext, sorted({'web_tour', 'bus'} - shipped))   # default profile ships both
    odoo = Odoo(dist, data_dir, ['--addons-path', f'{ext},{FIXTURE_ADDONS}'])
    p = odoo.run(kernel_db, '-i', 'kernel_smoke', '--test-enable', '--test-tags', '/kernel_smoke', '--stop-after-init')
    assert p.returncode == 0, p.log[-5000:]
    assert not log_problems(p.log), log_problems(p.log)
    m = re.search(r'(\d+) failed, (\d+) error\(s\) of (\d+) tests', p.log)
    assert m and m.groups() == ('0', '0', '2'), p.log[-3000:]
