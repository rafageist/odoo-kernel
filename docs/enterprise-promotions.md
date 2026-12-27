# Removal of Odoo Enterprise commercial promotions

Odoo Community advertises Odoo Enterprise inside the product: Enterprise apps listed in Apps with an
**Upgrade** button to the price page of odoo.com, and settings that only open an "Odoo Enterprise"
dialog. A kernel is meant to contain nothing it does not need, so the generator removes those
promotions **at build time**, with a few deterministic transformations of the upstream files.

All retained upstream files are byte-identical to the upstream commit **except** the files of
these transformations. Nothing is hidden at runtime: there is no extra addon, no hook, no CSS, and
no periodic cleanup of the database. The code is in `src/odoo_kernel/transforms.py`.

## What is transformed

Three files, the same on 19.0 and 20.0. `base_setup` is shipped only by the `kernel` profile, so
`kernel-core` and `kernel-strict` have two transformed files.

| File | Transformation | Affected XML ids |
|---|---|---|
| `odoo/addons/base/data/ir_module_module.xml` | remove the `ir.module.module` records of Enterprise apps, by XML id (lists below) | the removed records |
| `odoo/addons/base/views/ir_module_views.xml` | remove the 2 `<a href="https://odoo.com/pricing...">Upgrade</a>` buttons | `base.module_form`, `base.module_view_kanban` |
| `addons/base_setup/views/res_config_settings_views.xml` | remove `<setting id="inter_company">`, whose only field is an `upgrade_boolean` | `base_setup.res_config_settings_view_form` |

Each removal deletes whole lines. The rest of each file stays byte for byte as upstream.

### Removed and preserved app records

Records are removed **by explicit XML id**. `to_buy=True` is never the criterion: the generator
only *checks* that every removed record still has `to_buy=True` and the `OEEL-1` license.

| Series | Removed (`base.module_<name>`) | Preserved, and why |
|---|---|---|
| 19.0 | `web_studio`, `timesheet_grid`, `knowledge`, `helpdesk`, `hr_appraisal`, `marketing_automation`, `mrp_plm`, `quality_control`, `sale_amazon`, `planning`, `sale_subscription`, `sign`, `stock_barcode`, `voip`, `appointment`, `social`, `mrp_workorder`, `web_mobile`, `industry_fsm` (19) | `payment_sepa_direct_debit`: the Community addon `payment` links its SEPA Direct Debit provider to it (`payment/data/payment_provider_data.xml`, `module_id`). `accountant`: `account_edi_ubl_cii/tests/test_ubl_cii.py` calls `env.ref('base.module_accountant')` without `raise_if_not_found` |
| 20.0 | the same 18, plus `accountant` (19) | `payment_sepa_direct_debit` (same reason) |

The preserved records stay unchanged. They are not applications, so the default **Apps** filter does
not list them, and they lost their Upgrade button with the view transformation.

### What is not transformed

- The `upgrade_boolean` widget and its dialog (`web/static/src/webclient/settings_form_view/`). They
  are generic infrastructure with no offer of their own. External official addons added later may
  still use them in their own settings.
- Translations (`i18n/*.po`). They still contain the texts of the removed records. Odoo skips the
  terms of records that do not exist, and a test loads a language to check this.
- The field `module_account_inter_company_rules` of `res.config.settings`. Only its setting is
  removed from the view.

## Safety checks (the build fails otherwise)

For every transformation, the build checks that:

1. **The file is as expected.** The data file contains exactly the listed records, removed and
   preserved. A new, missing or renamed record fails the build. Each view fragment matches exactly
   the expected number of times, and must still contain the expected markers (`to_buy`, and
   `widget="upgrade_boolean"` as its only field for the setting).
2. **Nothing depends on what is removed.** Every file of the upstream commit is searched with `git
   grep`: all official Community addons, shipped or not, tests included. Translations are left out,
   and so is the transformed file itself. Any of the following fails the build:
   - a reference to a removed record (`base.module_<name>`, or an unqualified `ref="module_<name>"`
     inside `base`)
   - an `xpath` aimed at the pricing links
   - a reference to the ids of the removed setting (`inter_company`, `inter_companies_rules`)
3. **The result is well-formed XML**, contains none of the removed markers (`odoo.com/pricing`,
   `upgrade_boolean`), and keeps exactly the preserved records.
4. **The series is known.** A series without transformations (for example a new `21.0` lock) fails
   until its lists are reviewed and added to `transforms.py`.

The daily upstream tracker builds every new upstream commit, so an upstream change that breaks one
of these checks fails CI. The lock does not move, and the tracker opens an issue (see
[build.md](build.md#tracking-upstream)). Fixing it means reviewing the change and updating
`transforms.py`, never relaxing a check.

## Recorded in the build manifest

Each transformed file appears in `files[]` with `origin: "transformed"`, the `git_blob` and `sha256`
of the result, and `upstream_git_blob`, the blob at the commit. The manifest also has a
`transformations[]` section, one entry per file:

| Key | Content |
|---|---|
| `path`, `addon`, `kind` | the file, its addon, `remove-records` or `remove-elements` |
| `purpose` | why the transformation exists |
| `upstream_git_blob`, `upstream_sha256` | the original file |
| `git_blob`, `sha256` | the resulting file |
| `removed_xml_ids`, `preserved_xml_ids` | records: what was removed, and what was kept and why |
| `removed_elements`, `count`, `affected_xml_ids` | views: what was removed, how many times, in which views |

`KERNEL-NOTICE.md` lists the transformed files and their purpose.

## Verification

- `verify DIST` (integrity) checks that the transformed files are exactly those declared, and that
  their hashes match `files[]`, `transformations[]` and `SHA256SUMS`.
- With the git cache, `verify` (upstream identity) checks that each transformed file's original blob
  is the one at the commit. It then **applies the transformation again** to that blob and requires
  the exact bytes of the distribution. The transformations are pure functions of the upstream bytes.
- Builds are reproducible as before: two independent builds give identical trees and archives.

## Effect on category placeholders

Up to 0.2.0 every distribution shipped four category placeholders (`kernel_category_*`). They existed
only because the Enterprise app records reference categories that no shipped addon creates. Without
those records, none is needed, so the generator no longer emits them. The placeholder mechanism is
kept for any future need ([compatibility.md](compatibility.md#placeholders)).

## Existing databases

No separate migration is needed. When `base` is updated, Odoo deletes every record of the module
whose XML id is no longer in its data files (`ir.model.data._process_end`). The documented upgrade
(`-u all`, [operations.md](operations.md)) therefore removes the Enterprise app records from a
database created with an earlier distribution. Until that update runs, the old records stay in the
database, and only the new views apply.

- **Placeholders:** the old `kernel_category_*` placeholders are no longer on disk. They stay in the
  database as uninstallable modules, which they always were, and their categories stay as well.
- **Test:** `tests/integration/test_enterprise_promotions.py` covers this case. It creates a database
  with the same commit built without the transformations (as 0.2.0 built it), runs `-u all` with the
  transformed distribution, and checks:
  - the records, the Upgrade buttons and the setting are gone
  - the data is kept
  - the installed set is unchanged
  - the log is clean

## Tests

| Where | What |
|---|---|
| `tests/unit/test_transforms.py` | manifest records and hashes, determinism, verification re-applying the transformation, tampering, and build failures on upstream changes (new record, non-Enterprise record, unexpected count, missing file, references in any addon, unknown series) |
| `tests/integration/test_enterprise_promotions.py` | the real files of each series, a fresh database, loading a language, an existing database upgraded with `-u all`, and the official `payment` addon installed afterwards (SEPA provider linked to the preserved record) |
| `tests/integration/test_distribution.py` | identity and integrity, including the transformed files; no placeholders |
