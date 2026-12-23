# Technical report: extracting a minimal application framework from Odoo Community 19.0

> Historical report of the proof of concept. The `scripts/*.sh|py` tools it mentions were replaced
> by the `odoo-kernel` generator (see [02-generator.md](02-generator.md) and `docs/`).

Date: 2026-12-23. Status: feasibility experiment finished. Nothing has been published, forked or patched.

## 1. Verdict

**Feasible.** A physically minimal distribution with the framework plus **3 upstream addons (`base`,
`web`, `rpc`)** does all of the following, with every Odoo file byte-identical to upstream:

- initializes a fresh PostgreSQL database
- authenticates users through the web session, XML-RPC and `/json/2` with an API key
- enforces ACLs and record rules
- serves the web client, with all asset bundles compiling
- installs a custom addon and passes that addon's own tests
- installs an excluded official addon (`mail`) supplied later from an external addons directory

**Removing folders is not enough.** One implicit coupling breaks database creation outright. It is
handled without patching Odoo by generating 4 manifest-only placeholder addons that can never be
installed (§4.1). A second coupling, undeclared Python imports, breaks adding official addons back
unless the staging step follows imports as well as manifests (§4.4).

## 2. Upstream

| | |
|---|---|
| Repository | https://github.com/odoo/odoo.git, branch `19.0` |
| Commit | `ee4370acb7cb176e6149db8e4eef7463ea151049` (2026-12-22T22:57:28Z, "[FIX] website_sale: ratings only in product review") |
| `odoo/release.py` | `version_info = (19, 0, 0, FINAL, 0, '')` |
| Tested with | Python 3.12.16 (uv venv), PostgreSQL 18.7 (private cluster), Linux |

## 3. Minimum addon inventory (exact)

| Addon | Location | Why it is required | Bytes | Files |
|---|---|---|---:|---:|
| `base` | `odoo/addons/base` | ORM data model, users, groups, ACL, `ir.*` | 113,279,815 | 701 |
| `web` | `addons/web` | Web client, session/login routes; **forced** into `server_wide_modules` by `odoo/tools/config.py:31` (`REQUIRED_SERVER_WIDE_MODULES = ['base', 'web']`) | 80,257,375 | 2,336 |
| `rpc` | `addons/rpc` | `/json/2`, `/xmlrpc`, `/jsonrpc`; listed in the **default** `--load` (`DEFAULT_SERVER_WIDE_MODULES = ['base', 'rpc', 'web']`). Without it the default configuration logs `ERROR Failed to load server-wide module rpc` and there is no external API | 24,283 | 8 |

Plus 4 **generated placeholders** (one `__manifest__.py` each, `installable: False`, never installed):
`kernel_category_services_timesheets`, `kernel_category_services_project`,
`kernel_category_sales_sales`, `kernel_category_marketing_email_marketing` (§4.1).

A fresh database (`-i base`) ends up with exactly `base`, `web` and `rpc` installed (test-verified).

**Strict variant** (`base` + `web` only): also works and is test-verified, but only with
`--load base,web` (or `server_wide_modules = base,web` in the config file). In that variant
`/xmlrpc`, `/jsonrpc` and `/json/2` return 404.

**`base` alone** was also tried: the database initializes and the ORM works, but Odoo always tries to
load `web` server-wide (`CRITICAL Couldn't load module web`), and there is no HTTP interface. So `web`
is part of the framework core, not an optional application.

What is excluded, compared with a stock database that has no applications: upstream auto-installs **14**
modules on a fresh database. These 11 are physically absent from the kernel:

| Addon | Feature lost |
|---|---|
| `api_doc` | API documentation |
| `auth_passkey` | passkeys |
| `auth_totp` | two-factor authentication |
| `base_import` | CSV/XLSX import UI |
| `base_import_module` | zip module import |
| `base_setup` | general Settings page |
| `bus` | websocket and live notifications |
| `html_editor` | rich text editor |
| `iap` | in-app purchase services |
| `web_tour` | guided tours |
| `web_unsplash` | Unsplash images |

All of them can be supplied back from an external addons directory (§6).

## 4. Dependencies and couplings found

How they were found: static analysis (`scripts/analyze_deps.py`, `scripts/survey_undeclared_imports.py`),
then experiments (`tests/`).

### 4.1 Dynamic module categories: blocks database creation (handled)
`base/data/ir_module_module.xml` defines records for Enterprise upsell modules (for example
`timesheet_grid`, `sign`, `planning`). These records reference `base.module_category_*` XML IDs that
**no data file defines**. Odoo creates them during `odoo/modules/db.py:initialize()` →
`create_categories()`, from the `category` key of **every manifest found on disk**, installable or not.

With the business addons physically removed, `-i base` fails with
`ValueError: External ID not found in the system: base.module_category_services_timesheets`.
Four categories are affected:

| Category | Upstream providers |
|---|---|
| Services/Timesheets | `hr_timesheet` |
| Services/Project | `project`, … |
| Sales/Sales | `sale`, `product`, `uom`, … |
| Marketing/Email Marketing | `mass_mailing`, … |

Resolution, with no Odoo file touched: `scripts/category_shims.py` works out the missing categories
from the kept addons' data files and the upstream manifests. It then writes one manifest-only addon per
category with `installable: False`. Odoo creates the categories exactly as in a stock tree. The
placeholders appear in `ir_module_module` as *uninstallable* and can never be installed. If the real
providers are added later, they reuse the same categories, because the lookup is by XML ID.

### 4.2 Server-wide module defaults in the framework (config-level)
- `web` is mandatory and hard-coded (`REQUIRED_SERVER_WIDE_MODULES`). This is a framework-to-addon
  coupling that cannot be removed without a patch.
- `rpc` is in the default `--load`. Either ship it, which is what the inventory does, or override `--load`.

### 4.3 auto_install behaviour
- Stock tree, fresh DB: 14 modules install automatically (listed in §3).
- Kernel tree: `web` and `rpc`, because `auto_install` only considers modules present on disk.
- When addons are added back, auto_install applies again. Staging `mail` also made `iap` present (§4.4).
  `iap` is `auto_install` with `depends: ['web', 'base_setup']`, so installing `mail` (which pulls
  `base_setup`) **also installed `iap`**, although `mail` does not declare it. What ends up installed
  depends on what is on disk, not only on what was asked for.

### 4.4 Undeclared Python imports: breaks re-adding official addons (handled in tooling)
`html_editor/controllers/main.py:20-21` imports `odoo.addons.iap` and `odoo.addons.mail`, but its
manifest declares only `base, bus, web`. Staging only the manifest closure of `mail`
(`base_setup, bus, web_tour, html_editor`) fails with
`ModuleNotFoundError: No module named 'odoo.addons.iap'`. Upstream never hits this because every
addon is always on disk.

`scripts/stage_external.py` therefore follows Python imports as well as `depends`. The survey of all
674 manifests finds **9 addons** whose non-test code imports addons outside their dependency closure.
Some of these imports may be guarded; `html_editor` was confirmed to fail.

| Addon | Imports, not declared |
|---|---|
| `account` | `base_vat` |
| `crm` | `iap` |
| `html_editor` | `iap`, `mail` |
| `mass_mailing` | `base_import` |
| `microsoft_outlook` | `google_gmail` |
| `payment` | `payment_mercado_pago`, `payment_stripe` |
| `rating` | `portal` |
| `sale_loyalty_delivery` | `website_sale` |
| `website` | `iap` |

### 4.5 Soft (guarded) couplings: harmless, recorded
None of these needs an action.

| Location | Coupling | Effect in the kernel |
|---|---|---|
| `odoo/tests/common.py:2528` | imports `odoo.addons.bus` | only `if "bus.bus" in registry` |
| `base/models/assetsbundle.py:304` | bundle-change broadcast | only if `bus.bus` exists |
| `base/models/ir_module.py:335` | `has_iap` computed by name | `False` |
| `base/models/ir_http.py:236`, `res_users.py:398` | API key scope `'rpc'` | a string, not the addon |
| `base/data/ir_module_module.xml` | 21 Enterprise upsell records | shown as *uninstallable* |
| `web` vs `html_editor` | `fields.Html` | renders with web's basic `HtmlField` (a TextField); rich editing needs `html_editor` |
| `odoo/cli/deploy.py` | requires `base_import_module` on the target server | — |
| `odoo/upgrade_code/*` | mentions `account`, `l10n_*`, `hr`; only used by `odoo-bin upgrade_code` | — |

Static scan of the kept addons: the only non-test reference to an excluded addon is a docstring
example (`base/models/ir_ui_view.py:1429`, `account.group_account_secured`). Test files in `base` and
`web` reference `test_convert`, `sale_management`, `account`, `website` and `http_routing`. Those upstream
tests cannot run in the kernel (§8).

### 4.6 Explicit dependencies
Manifest `depends`: `web` → `base`, `rpc` → `base`. The closure is trivially satisfied, and
`extract.sh` checks it.

## 5. Size comparison

| | Upstream commit (tree) | Extracted | Ratio |
|---|---:|---:|---:|
| Bytes | 1,130,078,822 (1.05 GiB) | 196,717,555 (188 MiB) | 17.4 % |
| Files | 49,123 | 3,274 | 6.7 % |
| Addon manifests | 674 (650 `addons/` + 24 `odoo/addons/`) | 3 (+4 placeholders) | |
| `.tar.gz` (gzip -6) | 221,507,117 | 43,092,662 | 19.5 % |

What the extracted size is made of:

| Part | Bytes | Share |
|---|---:|---:|
| `base/i18n` | 107.5 MB | 55 % |
| `web/i18n` | 36.3 MB | 18 % |
| `web/static/lib` (third-party JS) | 14.3 MB | 7 % |
| `web/static/tests` + `base/tests` + `web/tests` | 9.6 MB | 5 % |
| Framework package `odoo/` without addons | 2.7 MB | 1.4 % |

Removing translations and tests would bring the distribution to about 43 MB, but that means modifying
the contents of an addon, so it was **not done**. It would be a separate, opt-in profile.

## 6. Verification (automated, `scripts/test.sh`: 19 tests, all passing)

Measured on the final run: 75 s total, peak child RSS 196 MB, one Odoo process at a time,
`workers=0`, no cron threads, no browser.

| Requirement | Test | Evidence |
|---|---|---|
| Identifiable commit, no modification | `test_01::test_provenance`, `test_files_are_verbatim_upstream`, `test_sha256sums` | git blob id of all 3,268 Odoo files equals `ls-tree` of the commit; kept addons are complete |
| Physically minimal | `test_physically_minimal`, `test_placeholders_are_not_installable` | only `base`, `web`, `rpc` + 4 placeholders; no `test_*`, `doc/`, `debian/` |
| No references to excluded addons | `test_no_references_to_excluded_addons` | static scan; only test files and one docstring |
| Fresh DB | `test_02::db`, `test_fresh_database_installs_exactly_the_inventory` | `-i base` exits 0; no WARNING/ERROR in the log; installed = {base, web, rpc} |
| Authentication | `test_authentication`, `test_external_api_xmlrpc`, `test_external_api_json2_with_api_key` | session login (admin uid 2, wrong password denied); XML-RPC; `/json/2` with bearer key (bad key → 401) |
| Permissions | `test_permissions` | internal user: partners allowed, creating users / reading `ir.config_parameter` → `AccessError`; after adding `group_system` → allowed; private methods refused over RPC |
| Web client renders | `test_web_client_renders_and_assets_compile` | `/odoo` 200 with session info; every `/web/assets/*` bundle 200; JS passes `node --check`; no SCSS error stylesheet; `load_menus` OK |
| ORM via web RPC | `test_orm_through_web_client_rpc` | `get_views`, `create`, `search_read` |
| Custom addon | `test_03::*` | `kernel_demo` (model, compute, constraint, groups, ACL, record rules, views, menu) installs; its own TransactionCase tests: 0 failed, 0 errors; usable through web RPC |
| Excluded official addon from an external dir | `test_04` | `mail` staged verbatim from the same commit with `bus`, `base_setup`, `web_tour`, `html_editor`, `iap`; `-i mail` on an existing kernel DB installs it; `message_post` works |
| Strict variant / coupling evidence | `test_05` | base + web with `--load base,web` works; default `--load` without `rpc` → ERROR |

Extraction is deterministic: two runs give identical `SHA256SUMS` (sha256 `f415a2d5…`).

## 7. Framework coupling that prevents further extraction

1. **`web` is mandatory.** `REQUIRED_SERVER_WIDE_MODULES` is hard-coded, and the HTTP session, login
   and web client live in `web`. A headless kernel (`base` only) would need a patch.
2. **Upsell data in `base`.** `ir_module_module.xml` ties `base` to the categories of business addons.
   It works around cleanly with placeholders, but `base` cannot be "clean" without a patch, and the
   placeholders appear as uninstallable entries in Apps.
3. **`base` and `web` cannot be split further.** `base` is one addon holding the whole technical data
   model (`ir.*`, `res.*`: partners, companies, countries, currencies, banks). Partners, countries and
   currencies cannot be removed without patching.
4. **Translations are inside the addons** (73 % of the size). Removing them modifies addon contents.
5. **Python requirements are not split per addon.** The distribution ships upstream's
   `requirements.txt`, which covers all 674 addons. A kernel-specific minimal set was not determined.
   `python-ldap` was left out of the venv because only `auth_ldap` needs it.

## 8. Limitations

- **No browser-level test.** No headless Chrome was run, both to keep RAM low and because none is
  installed. The web client is verified at the HTTP, asset-compilation and JS-syntax level, not by
  executing the JS. The next step would be one `HttpCase.browser_js('/odoo', …, 'odoo.isReady')` run
  on a machine with Chrome.
- **Upstream `base`/`web` test suites were not run in full** (heavy). Some of their tests import
  excluded test modules (`test_convert`, `account`, `website`, `http_routing`), so they are expected to
  fail or skip in the kernel. They are shipped unchanged.
- Only `mail` was exercised as an external addon. Other addons may hit the undeclared imports in §4.4;
  the staging tool covers those by following imports.
- `iap` gets auto-installed when re-adding `mail` (§4.3). If that is unwanted, it needs an explicit
  policy (for example `--skip-auto-install` or an uninstall step).
- Demo data was disabled (`--without-demo 1`); runs with demo data were not tested.
- Tested on one commit. `category_shims.py` derives the placeholders from the commit, so it should
  follow upstream changes automatically. The pinned expectations in the tests (for example the 4
  categories) would need updating.
- Rich text needs `html_editor`. Without it, `fields.Html` renders as plain text.

## 9. Isolation

Everything ran under `work/` in this project, which is git-ignored:

| Resource | Where |
|---|---|
| Shallow clone | `work/upstream` |
| Python venv | `work/venv` |
| PostgreSQL 18 cluster | `work/pg`, unix socket only, port 55432, `listen_addresses=''`, 32 MB shared buffers |
| Filestore | `work/data` and per-test temporary directories |

- Odoo always ran on random free ports.
- The existing Odoo listening on 8069 and the system PostgreSQL service were not touched.
- Test databases are dropped at the end of each session.

## 10. Reproduce

```
scripts/bootstrap.sh                 # fetch pinned commit, venv, private PostgreSQL
scripts/extract.sh --out /tmp/kernel # → KERNEL.json, SHA256SUMS
python3 scripts/verify_pristine.py /tmp/kernel work/upstream
scripts/test.sh                      # full suite;  scripts/test.sh -m "not slow"  skips the mail install
scripts/pg.sh stop                   # stop the private cluster
```

## 11. Proposed next steps (awaiting approval; none started)

1. Run one browser smoke test (`browser_js` → `odoo.isReady`) on a machine with Chrome.
2. Work out a minimal `requirements.txt` for the kernel, by trying imports with the optional packages absent.
3. Decide the `rpc` policy (ship it, as now, or provide the strict variant with a config template).
4. Optional "slim" profile without `i18n/` and `tests/`, clearly marked as modified content.
5. Then: versioned extraction per upstream commit, packaging, and CI. All were explicitly out of scope for now.
