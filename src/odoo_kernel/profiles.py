"""Distribution profiles (src/odoo_kernel/profiles/*.json or a custom JSON file)."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, asdict, replace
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
    series_addons: dict = None     # {series: [addons]}: installed addons that only some series have
    series_reason: dict = None

    def for_series(self, series: str) -> 'Profile':
        """The profile as built for one Odoo series: its series_addons join the installed addons."""
        extra = tuple(a for a in (self.series_addons or {}).get(series, ()) if a not in self.addons)
        return replace(self, addons=self.addons + extra) if extra else self

    @property
    def shipped(self) -> tuple:
        return self.addons + tuple(a for a in self.support_addons if a not in self.addons)

    def as_dict(self):
        d = asdict(self)
        d['addons'], d['server_wide_modules'] = list(self.addons), list(self.server_wide_modules)
        d['support_addons'], d['support_reason'] = list(self.support_addons), dict(self.support_reason or {})
        d['series_addons'] = {s: list(a) for s, a in (self.series_addons or {}).items()}
        d['series_reason'] = dict(self.series_reason or {})
        return d


def load(name_or_path: str) -> Profile:
    p = Path(name_or_path)
    if not p.suffix:
        p = PROFILE_DIR / f'{name_or_path}.json'
    d = json.loads(p.read_text())
    if d.get('status') not in ('stable', 'experimental'):
        raise ValueError(f'{p}: status must be stable or experimental')
    series_addons = d.get('series_addons') or {}
    for s, extra in series_addons.items():
        if not re.fullmatch(r'\d+\.\d+', s) or not isinstance(extra, list):
            raise ValueError(f'{p}: series_addons must map a series (e.g. "20.0") to a list of addons')
        if missing := [a for a in extra if a not in (d.get('series_reason') or {})]:
            raise ValueError(f'{p}: series_addons without a series_reason: {missing}')
    return Profile(name=d['name'], status=d['status'], addons=tuple(d['addons']),
                   server_wide_modules=tuple(d['server_wide_modules']),
                   description=d.get('description', ''), default=bool(d.get('default')),
                   support_addons=tuple(d.get('support_addons', ())), support_reason=d.get('support_reason') or {},
                   series_addons={s: tuple(a) for s, a in series_addons.items()},
                   series_reason=d.get('series_reason') or {})


def available() -> list[Profile]:
    return [load(str(p)) for p in sorted(PROFILE_DIR.glob('*.json'))]


def default() -> Profile:
    return next(p for p in available() if p.default)
