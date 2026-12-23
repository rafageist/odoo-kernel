"""Addon manifests at an upstream commit, dependency and auto_install semantics."""
from __future__ import annotations

import ast
import re
from dataclasses import dataclass, field

from .gitsrc import GitSource

ADDON_ROOTS = ('odoo/addons', 'addons')
MANIFEST_RE = re.compile(r'^(odoo/addons|addons)/([a-z0-9_]+)/__manifest__\.py$')


@dataclass
class Addon:
    name: str
    path: str                      # path inside the upstream tree, e.g. addons/web
    manifest: dict = field(repr=False)

    @property
    def depends(self) -> list[str]:
        deps = list(self.manifest.get('depends', []))
        return deps if deps or self.name == 'base' else ['base']

    @property
    def auto_install(self):
        return self.manifest.get('auto_install', False)

    @property
    def installable(self) -> bool:
        return self.manifest.get('installable', True)

    @property
    def application(self) -> bool:
        return bool(self.manifest.get('application', False))

    @property
    def category(self) -> str:
        return self.manifest.get('category', 'Uncategorized')


def load_addons(src: GitSource, roots=ADDON_ROOTS) -> dict[str, Addon]:
    tree = src.ls_tree(*roots)
    paths = sorted(p for p in tree if (m := MANIFEST_RE.match(p)) and m.group(1) in roots)
    blobs = src.read_many(paths)
    addons = {}
    for p in paths:
        m = MANIFEST_RE.match(p)
        name = m.group(2)
        if name in addons:          # odoo/addons is listed first and wins, as in Odoo
            continue
        addons[name] = Addon(name, f'{m.group(1)}/{name}', ast.literal_eval(blobs[p].decode('utf-8')))
    return addons


def dep_closure(addons: dict[str, Addon], names) -> set[str]:
    seen, stack = set(), list(names)
    while stack:
        n = stack.pop()
        if n in seen:
            continue
        seen.add(n)
        if n in addons:
            stack.extend(addons[n].depends)
    return seen


def auto_install_closure(addons: dict[str, Addon], installed) -> set[str]:
    """Modules Odoo ends up installing (odoo/modules/db.py and ir.module.module.button_install):
    an auto_install module is installed once all its dependencies are available on disk and
    its auto_install-required dependencies (all deps if auto_install is True) are installed."""
    inst = set(installed)
    changed = True
    while changed:
        changed = False
        for name, a in sorted(addons.items()):
            if not a.auto_install or name in inst or not a.installable:
                continue
            required = set(a.depends) if a.auto_install is True else set(a.auto_install)
            if all(d in addons for d in a.depends) and required <= inst:
                inst |= dep_closure(addons, [name])
                changed = True
    return inst


def install_closure(addons: dict[str, Addon], installed, targets, company_countries=()) -> set[str]:
    """Modules installed when `targets` are installed on an EXISTING database
    (ir.module.module.button_install): dependencies of the targets, plus auto_install modules
    whose auto_install-required dependencies are all installed or to install AND at least one of
    them is newly 'to install' (and, for country-specific modules, a company is in one of their
    countries). Returns the full installed set afterwards."""
    installed = set(installed)
    to_install = dep_closure(addons, targets) - installed
    changed = True
    while changed:
        changed = False
        for name, a in sorted(addons.items()):
            if not a.auto_install or name in installed or name in to_install or not a.installable:
                continue
            if any(d not in addons for d in a.depends):
                continue
            required = set(a.depends) if a.auto_install is True else set(a.auto_install)
            countries = set(a.manifest.get('countries', []))
            if (required <= installed | to_install and required & to_install
                    and (not countries or countries & set(company_countries))):
                to_install |= dep_closure(addons, [name]) - installed
                changed = True
    return installed | to_install


def local_addons(*roots) -> dict[str, Addon]:
    """Addons found in directories on disk (first root wins, like odoo.addons.__path__)."""
    import os
    res = {}
    for root in roots:
        for name in sorted(os.listdir(root)):
            mf = os.path.join(root, name, '__manifest__.py')
            if name not in res and os.path.isfile(mf):
                with open(mf, encoding='utf-8') as f:
                    res[name] = Addon(name, os.path.join(str(root), name), ast.literal_eval(f.read()))
    return res
