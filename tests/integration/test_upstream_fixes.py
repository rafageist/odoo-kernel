"""Documented fixes of upstream defects applied at build time (odoo_kernel.transforms, category
`upstream-fix`; docs/upstream-fixes.md)."""
import pytest

from odoo_kernel import transforms

from kit import SERIES

from test_enterprise_promotions import shell_result

FIXES = [s for s in transforms.SPECS[SERIES] if s.category == 'upstream-fix']


def test_fixes_are_declared_and_applied(dist, manifest, upstream):
    tr = {t['path']: t for t in manifest['transformations'] if t['category'] == 'upstream-fix'}
    assert set(tr) == {s.path for s in FIXES}
    for spec in FIXES:
        t = tr[spec.path]
        assert (t['kind'], t['old_text'], t['new_text'], t['count']) == ('replace-text', spec.old, spec.new, spec.expected)
        original = upstream.read(spec.path).decode()
        assert (dist / spec.path).read_text() == original.replace(spec.old, spec.new) != original


@pytest.mark.skipif(transforms.TOUR_CLIPBOARD not in transforms.SPECS[SERIES], reason='defect absent in this series')
def test_tour_helper_is_in_the_web_client_bundle_with_the_fix(kernel_db, dist, data_dir):
    """The fixed file is the one the web client loads for tours (bundle web_tour.interactive, loaded
    lazily by TourPlugin.resumeTour), so tours work over plain HTTP."""
    from kit import Odoo
    res = shell_result(Odoo(dist, data_dir), kernel_db, r'''
import json
hits = sorted({x for p in env['ir.asset']._get_asset_paths('web_tour.interactive', {}) for x in p
               if isinstance(x, str) and x.endswith('/web_tour/static/src/tour_helpers/tour_helpers_clipboard.js')
               and x.startswith('/web_tour/')})
print('RESULT ' + json.dumps(hits))
''')
    assert res == ['/web_tour/static/src/tour_helpers/tour_helpers_clipboard.js'], res
    assert 'navigator.clipboard?.writeText' in (dist / transforms.TOUR_CLIPBOARD.path).read_text()
