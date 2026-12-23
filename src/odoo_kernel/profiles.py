"""Distribution profiles (src/odoo_kernel/profiles/*.json or a custom JSON file)."""
from __future__ import annotations

import json
from dataclasses import dataclass, asdict
from pathlib import Path

PROFILE_DIR = Path(__file__).parent / 'profiles'


@dataclass(frozen=True)
class Profile:
    name: str
    status: str                    # stable | experimental
    addons: tuple
    server_wide_modules: tuple
    description: str = ''
    default: bool = False
    support_addons: tuple = ()     # shipped verbatim, not auto-installed (see docs/profiles.md)
    support_reason: dict = None

    @property
    def shipped(self) -> tuple:
        return self.addons + tuple(a for a in self.support_addons if a not in self.addons)

    def as_dict(self):
        d = asdict(self)
        d['addons'], d['server_wide_modules'] = list(self.addons), list(self.server_wide_modules)
        d['support_addons'], d['support_reason'] = list(self.support_addons), dict(self.support_reason or {})
        return d


def load(name_or_path: str) -> Profile:
    p = Path(name_or_path)
    if not p.suffix:
        p = PROFILE_DIR / f'{name_or_path}.json'
    d = json.loads(p.read_text())
    if d.get('status') not in ('stable', 'experimental'):
        raise ValueError(f'{p}: status must be stable or experimental')
    return Profile(name=d['name'], status=d['status'], addons=tuple(d['addons']),
                   server_wide_modules=tuple(d['server_wide_modules']),
                   description=d.get('description', ''), default=bool(d.get('default')),
                   support_addons=tuple(d.get('support_addons', ())), support_reason=d.get('support_reason') or {})


def available() -> list[Profile]:
    return [load(str(p)) for p in sorted(PROFILE_DIR.glob('*.json'))]


def default() -> Profile:
    return next(p for p in available() if p.default)
