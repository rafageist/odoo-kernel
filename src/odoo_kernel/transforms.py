"""Deterministic build-time transformations of upstream files.

There are two categories, and nothing else is ever changed:

  * `enterprise-promotion`: removal of Odoo Enterprise commercial promotions (below);
  * `upstream-fix`: a minimal fix of an upstream defect that breaks a kernel feature, kept only
    until upstream fixes it (the build fails when the expected text is gone, so a fixed upstream is
    noticed and the transformation removed).

Odoo Community advertises Odoo Enterprise from three places of the files a kernel ships:

  * `base/data/ir_module_module.xml` creates `ir.module.module` records for Enterprise apps whose
    code is not on the server; Apps lists them with an "Upgrade" button;
  * `base/views/ir_module_views.xml` shows that button, a link to the price page of odoo.com;
  * `base_setup/views/res_config_settings_views.xml` holds a setting whose only field is an
    `upgrade_boolean` (it opens the "Odoo Enterprise" dialog).

Every transformation here is explicit and checked:

  * records are removed by their XML id, from a per-series list; `to_buy=True` is never the
    criterion (it is only checked, with the OEEL-1 license, as a consistency assertion);
  * records that Community code references are preserved, each with its reason;
  * the file must contain exactly the listed records, and each XML fragment must match the expected
    number of times, or the build fails: an upstream change is reviewed, never guessed;
  * the build searches every file of the upstream commit (all official addons, not only the kernel's)
    for references to what is removed, and fails if it finds one;
  * the result is a pure function of the upstream bytes, so `verify` can apply it again.

Upstream fixes are text replacements: the exact original text must occur the expected number of
times, the replacement is fixed, and the result must contain it.

Everything else stays byte-identical to upstream.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass


class TransformError(RuntimeError):
    pass


@dataclass(frozen=True)
class RecordRemoval:
    """Remove `ir.module.module` records, by XML id, from a data file."""
    path: str
    addon: str
    purpose: str
    remove: tuple            # record names without the 'base.module_' prefix
    preserve: dict           # name -> reason it is kept

    kind = 'remove-records'
    category = 'enterprise-promotion'


@dataclass(frozen=True)
class ElementRemoval:
    """Remove an XML element, matched textually (whole lines), a fixed number of times."""
    path: str
    addon: str
    purpose: str
    description: str
    pattern: str             # regex (re.S | re.M), matches the element's whole lines
    expected: int
    must_contain: tuple      # every match contains all of these
    absent_after: tuple      # the transformed file contains none of these
    references: tuple = ()   # regexes (POSIX ERE, for git grep) that would mean another file depends on it
    only_fields: str = ''    # if set, every <field> inside a match must contain this text

    kind = 'remove-elements'
    category = 'enterprise-promotion'


@dataclass(frozen=True)
class TextReplacement:
    """Replace an exact text, a fixed number of times: a minimal fix of an upstream defect."""
    path: str
    addon: str
    purpose: str
    description: str
    old: str
    new: str
    expected: int
    defect: str              # what fails upstream, and where it is documented

    kind = 'replace-text'
    category = 'upstream-fix'


MODULE_DATA = 'odoo/addons/base/data/ir_module_module.xml'
MODULE_VIEWS = 'odoo/addons/base/views/ir_module_views.xml'
SETTINGS_VIEW = 'addons/base_setup/views/res_config_settings_views.xml'

SEPA = {'payment_sepa_direct_debit': 'module_id of the SEPA Direct Debit provider in '
                                     'payment/data/payment_provider_data.xml (Community addon payment)'}
COMMON_APPS = ('web_studio', 'timesheet_grid', 'knowledge', 'helpdesk', 'hr_appraisal', 'marketing_automation',
               'mrp_plm', 'quality_control', 'sale_amazon', 'planning', 'sale_subscription', 'sign',
               'stock_barcode', 'voip', 'appointment', 'social', 'mrp_workorder', 'web_mobile')
APPS_PURPOSE = ('remove the Odoo Enterprise app promotions: ir.module.module records of Enterprise apps whose '
                'code is not in the distribution, listed in Apps with an Upgrade button to odoo.com')

PRICING_LINKS = ElementRemoval(
    path=MODULE_VIEWS, addon='base',
    purpose='remove the Upgrade buttons of Enterprise apps (links to the price page of odoo.com)',
    description='<a href="https://odoo.com/pricing..."> Upgrade button, in the module form and kanban views',
    pattern=r'^[ \t]*<a href="https://odoo\.com/pricing\?[^"]*"[^>]*>Upgrade</a>[ \t]*\n',
    expected=2, must_contain=('to_buy',), absent_after=('odoo.com/pricing',),
    references=(r'xpath[^>]*(pricing|to_buy)',))

INTER_COMPANY_SETTING = ElementRemoval(
    path=SETTINGS_VIEW, addon='base_setup',
    purpose='remove the promotional setting "Inter-Company Transactions", whose only field is an '
            'upgrade_boolean that opens the Odoo Enterprise dialog',
    description='<setting id="inter_company"> in the General Settings form',
    pattern=r'^[ \t]*<setting id="inter_company"[^>]*>\n.*?^[ \t]*</setting>[ \t]*\n',
    expected=1, must_contain=('widget="upgrade_boolean"',), absent_after=('upgrade_boolean',),
    references=(r'''["']inter_company["']''', r'''["']inter_companies_rules["']'''),
    only_fields='widget="upgrade_boolean"')

TOUR_CLIPBOARD = TextReplacement(
    'addons/web_tour/static/src/tour_helpers/tour_helpers_clipboard.js', 'web_tour',
    'fix an upstream defect: read navigator.clipboard with optional chaining at module load, so the '
    'tours work in a non-secure context (plain HTTP on an address other than localhost)',
    'module-level read of navigator.clipboard.writeText',
    old='const originalClipboardWriteText = window.navigator.clipboard.writeText;\n',
    new='const originalClipboardWriteText = window.navigator.clipboard?.writeText;\n',
    expected=1,
    defect='navigator.clipboard is undefined outside secure contexts; the module throws at load, '
           'TourInteractive is never defined and every tour fails ("Cannot destructure property '
           "'TourInteractive'\"); docs/upstream-fixes.md")

SPECS: dict[str, tuple] = {
    '19.0': (
        RecordRemoval(MODULE_DATA, 'base', APPS_PURPOSE, remove=COMMON_APPS + ('industry_fsm',),
                      preserve={**SEPA, 'accountant': 'env.ref("base.module_accountant") without '
                                'raise_if_not_found in account_edi_ubl_cii/tests/test_ubl_cii.py (Community)'}),
        PRICING_LINKS, INTER_COMPANY_SETTING),
    '20.0': (
        RecordRemoval(MODULE_DATA, 'base', APPS_PURPOSE, remove=COMMON_APPS + ('accountant',), preserve=dict(SEPA)),
        PRICING_LINKS, INTER_COMPANY_SETTING, TOUR_CLIPBOARD),
}

RECORD_RE = re.compile(r'^[ \t]*<record model="ir\.module\.module" id="base\.module_([a-z0-9_]+)">\n'
                       r'.*?^[ \t]*</record>[ \t]*\n(?:[ \t]*\n)?', re.M | re.S)
# a view record, whatever the order of its attributes
VIEW_RECORD_RE = re.compile(r'''<record\s+(?=[^>]*\bmodel=["']ir\.ui\.view["'])[^>]*\bid=["']([^"']+)["']''')


def specs_for(series: str) -> tuple:
    if series not in SPECS:
        raise TransformError(f'no Enterprise-promotion transformations are defined for Odoo {series} '
                             '(src/odoo_kernel/transforms.py): review the series before building it')
    return SPECS[series]


def _parse(path: str, data: bytes):
    try:
        return ET.fromstring(data)
    except ET.ParseError as e:
        raise TransformError(f'{path}: not well-formed XML after the transformation: {e}') from None


def _remove_records(spec: RecordRemoval, text: str) -> tuple[str, dict]:
    blocks = list(RECORD_RE.finditer(text))
    names = [m.group(1) for m in blocks]
    if len(blocks) != text.count('<record '):
        raise TransformError(f'{spec.path}: records not in the expected layout '
                             f'({len(blocks)} matched of {text.count("<record ")})')
    expected = set(spec.remove) | set(spec.preserve)
    if len(set(names)) != len(names) or set(names) != expected:
        raise TransformError(f'{spec.path} changed upstream: new records {sorted(set(names) - expected)}, '
                             f'missing records {sorted(expected - set(names))}; review the list in transforms.py')
    out, pos = [], 0
    for m in blocks:
        if m.group(1) in spec.remove:
            block = m.group(0)
            if '<field name="to_buy" eval="True"/>' not in block or '<field name="license">OEEL-1</field>' not in block:
                raise TransformError(f'{spec.path}: base.module_{m.group(1)} is no longer an Enterprise app '
                                     '(to_buy and OEEL-1 expected); review transforms.py')
            out.append(text[pos:m.start()])
            pos = m.end()
    out.append(text[pos:])
    result = ''.join(out)
    left = {r.get('id') for r in _parse(spec.path, result.encode()).iter('record')}
    if left != {f'base.module_{n}' for n in spec.preserve}:
        raise TransformError(f'{spec.path}: unexpected records left: {sorted(left)}')
    return result, {'removed_xml_ids': [f'base.module_{n}' for n in names if n in spec.remove],
                    'preserved_xml_ids': {f'base.module_{n}': spec.preserve[n] for n in names if n in spec.preserve}}


def _remove_elements(spec: ElementRemoval, text: str) -> tuple[str, dict]:
    matches = list(re.finditer(spec.pattern, text, re.M | re.S))
    if len(matches) != spec.expected:
        raise TransformError(f'{spec.path}: expected {spec.expected} x {spec.description}, found {len(matches)} '
                             '(changed upstream); review transforms.py')
    affected = []
    for m in matches:
        frag = m.group(0)
        if missing := [s for s in spec.must_contain if s not in frag]:
            raise TransformError(f'{spec.path}: {spec.description} no longer contains {missing}')
        if spec.only_fields and any(spec.only_fields not in f for f in re.findall(r'<field\b[^>]*>', frag)):
            raise TransformError(f'{spec.path}: {spec.description} now holds a real field, not only an offer')
        rec = list(VIEW_RECORD_RE.finditer(text, 0, m.start()))
        affected.append(rec[-1].group(1) if rec else None)
    result = re.sub(spec.pattern, '', text, flags=re.M | re.S)
    if left := [s for s in spec.absent_after if s in result]:
        raise TransformError(f'{spec.path}: still contains {left} after the transformation')
    _parse(spec.path, result.encode())
    addon = spec.addon
    return result, {'removed_elements': spec.description, 'count': len(matches),
                    'affected_xml_ids': sorted({f'{addon}.{a}' if a and '.' not in a else a for a in affected})}


def _replace_text(spec: TextReplacement, text: str) -> tuple[str, dict]:
    found = text.count(spec.old)
    if found != spec.expected:
        raise TransformError(f'{spec.path}: expected {spec.expected} x {spec.description}, found {found} '
                             '(changed or fixed upstream); review transforms.py')
    if spec.new in text:
        raise TransformError(f'{spec.path}: already contains the replacement (fixed upstream?)')
    result = text.replace(spec.old, spec.new)
    return result, {'replaced': spec.description, 'count': found, 'old_text': spec.old, 'new_text': spec.new,
                    'defect': spec.defect}


def apply(spec, data: bytes) -> tuple[bytes, dict]:
    """Transformed bytes and the details recorded in the manifest. Pure and deterministic."""
    text = data.decode('utf-8')
    if isinstance(spec, RecordRemoval):
        result, details = _remove_records(spec, text)
    elif isinstance(spec, TextReplacement):
        result, details = _replace_text(spec, text)
    else:
        result, details = _remove_elements(spec, text)
    return result.encode('utf-8'), details


def reference_patterns(spec) -> list[tuple[str, str]]:
    """(POSIX ERE pattern, path prefix it applies to) pairs: a hit in another upstream file means that
    file depends on what is removed."""
    if isinstance(spec, RecordRemoval):
        names = '|'.join(sorted(spec.remove))
        return [(rf'base\.module_({names})([^a-z0-9_]|$)', ''),
                # an unqualified ref="module_x" only points at base's record from inside base
                (rf'''ref(=|\(\s*)["']module_({names})["']''', 'odoo/addons/base/')]
    return [(p, '') for p in getattr(spec, 'references', ())]   # a replacement removes nothing


def find_references(spec, src) -> list[str]:
    """References to removed items in every file of the upstream commit except the transformed file
    itself and translations (which only translate the removed texts)."""
    hits = []
    for pattern, prefix in reference_patterns(spec):
        for path, line, text in src.grep_lines(pattern, ['.', f':(exclude){spec.path}', ':(exclude)*.po',
                                                         ':(exclude)*.pot']):
            if path.startswith(prefix):
                hits.append(f'{path}:{line}: {text.strip()[:160]}')
    return hits


# One-time migration of an existing database (see docs/enterprise-promotions.md, "Existing databases").
# Odoo gives every ir.module.module record an XML id with noupdate=True, so updating base never
# deletes the removed records; this script, shipped in the distribution, does it once, on request.
MIGRATION_PATH = 'odoo-kernel-migrations/remove-enterprise-promotions.py'
MIGRATION_SCRIPT = """\
# Generated by odoo-kernel. One-time migration, run by hand, never automatically.
#
# A database created with a distribution that still had the Odoo Enterprise app promotions
# (odoo-kernel 0.2.0 or earlier) keeps their ir.module.module records after an upgrade: Odoo gives
# module records an XML id with noupdate=True, so updating base never deletes them. Run this once,
# after the documented upgrade (-u all) with this distribution:
#
#   python3 odoo-bin shell -c <conf> -d <db> --no-http < odoo-kernel-migrations/remove-enterprise-promotions.py
#
# It removes exactly the records listed as removed_xml_ids in this distribution's
# BUILD-MANIFEST.json, and only those that are not installed. Running it again changes nothing.
import json
import os

from odoo import release as _release      # odoo is a namespace package: no odoo.__file__

_root = os.path.dirname(os.path.dirname(os.path.abspath(_release.__file__)))
with open(os.path.join(_root, 'BUILD-MANIFEST.json'), encoding='utf-8') as _f:
    _meta = json.load(_f)
_xids = sorted({x for t in _meta.get('transformations', []) for x in t.get('removed_xml_ids', [])})
_result = {'removed': [], 'absent': [], 'kept_not_uninstalled': []}
for _xid in _xids:
    _rec = env.ref(_xid, raise_if_not_found=False)
    if not _rec:
        _result['absent'].append(_xid)
    elif _rec._name != 'ir.module.module' or _rec.state not in ('uninstalled', 'uninstallable'):
        _result['kept_not_uninstalled'].append(_xid)
    else:
        _rec.unlink()
        _result['removed'].append(_xid)
env.cr.commit()
print('odoo-kernel migration: ' + json.dumps(_result, sort_keys=True))
"""
