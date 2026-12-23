"""Check external addons paths against a distribution (the addon compatibility contract).

Odoo resolves an addon by the first directory of odoo.addons.__path__ that contains it:
odoo/addons (base) first, then the data dir, then --addons-path in order, then the distribution's
own addons/ directory LAST. An external path can therefore shadow `web`, `rpc` or a placeholder.
"""
from __future__ import annotations

import ast
from pathlib import Path

from .placeholders import PREFIX


def check_paths(dist_meta: dict, paths: list[Path]) -> dict:
    kept = set(dist_meta['profile']['addons']) | set(dist_meta['profile'].get('support_addons', []))
    placeholders = {p['addon'] for p in dist_meta['placeholders']}
    series = dist_meta['distribution']['series']
    errors, warnings, seen = [], [], {}
    for root in paths:
        if not root.is_dir():
            errors.append(f'{root}: not a directory')
            continue
        for mf in sorted(root.glob('*/__manifest__.py')):
            name = mf.parent.name
            if name in kept:
                errors.append(f'{mf.parent}: shadows shipped addon {name!r} (external paths take precedence)')
            if name in placeholders or name.startswith(PREFIX):
                errors.append(f'{mf.parent}: uses the reserved prefix {PREFIX!r}')
            if name in seen:
                warnings.append(f'{mf.parent}: duplicate of {seen[name]} (the first one wins)')
                continue
            seen[name] = mf.parent
            try:
                man = ast.literal_eval(mf.read_text(encoding='utf-8'))
            except Exception as e:      # noqa: BLE001
                errors.append(f'{mf}: unreadable manifest ({e})')
                continue
            v = str(man.get('version', ''))
            if v.count('.') >= 3 and not v.startswith(series + '.'):
                warnings.append(f'{mf.parent}: version {v} is not for series {series}')
    return {'ok': not errors, 'errors': errors, 'warnings': warnings, 'addons': len(seen)}
