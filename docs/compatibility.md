# Addon compatibility contract

What a kernel distribution guarantees, and what an addon (custom or official) and an external addons
path must respect.

## Guarantees of a distribution

1. **Unmodified Odoo, except declared transformations.** Every upstream file is byte-identical to the
   commit in `BUILD-MANIFEST.json`, except the few files transformed to remove Odoo Enterprise
   commercial promotions ([enterprise-promotions.md](enterprise-promotions.md)) or to fix an upstream
   defect ([upstream-fixes.md](upstream-fixes.md)). Behaviour differences with stock Odoo come only from
   which addons are **on disk**, from those promotions being absent (no Enterprise app records
   in Apps except the preserved ones, no Upgrade buttons, no Enterprise-only setting), and from the
   fixed defects (on 20.0, tours also work over plain HTTP).
2. **Fresh database.** `-i base` installs exactly the profile's `addons` (kernel: `base`, `web`, `rpc`).
   Support addons and placeholders are not installed.
3. **Framework services available:**
   - ORM, security (groups, ACL, record rules), QWeb, actions, menus and views
   - assets pipeline and web client
   - session authentication; API keys and `/json/2` (kernel profile)
   - `odoo-bin shell`, `--test-enable` for TransactionCase/HttpCase tests
4. **Same commit for add-ons.** Official addons can be added from the **same upstream commit** through
   `--addons-path` and installed with their dependencies.

## Rules for addons that run on the kernel

- Declare **every** addon you use in `depends`, including the ones you import in Python, reference by
  XML id, or extend in assets. The kernel does not have the "everything is on disk" safety net of a
  stock tree.
- Do not rely on modules that a stock database auto-installs but the profile lacks (`auth_totp`,
  `base_import`, …; on `kernel-core` also `base_setup`, `bus`, `html_editor`, `web_tour`). Depend on
  them explicitly.
- On `kernel-core`/`kernel-strict`, `fields.Html` renders as plain text: depend on `html_editor` for
  rich text. The default `kernel` includes it.
- **HttpCase browser tests** (`browser_js`, `start_tour`) put Odoo in test mode, which loads
  `web.assets_tests`. The tours shipped in `web` and `base` import `bus` and `web_tour`, so a module
  with browser tests must depend on `web_tour` and `bus` (tours need `web_tour` anyway; the default
  `kernel` ships both). Without them
  the JS loader reports missing modules and the test fails.

## Rules for external addons paths

Odoo resolves an addon in the first directory of `odoo.addons.__path__` that contains it:
1. `odoo/addons` (base)
2. the data dir
3. each `--addons-path` entry, in order
4. the distribution's `addons/`, **last**

An external path therefore **wins** over `web`, `rpc`, `http_routing` and the placeholders.

- An external path **must not** contain addons named like a shipped addon (`web`, `rpc`,
  `http_routing`; `base` cannot be overridden). Shadowing them with another commit causes version skew.
- Names starting with `kernel_category_` are **reserved**.
- Official addons must come from the **same commit**. `odoo-kernel stage` guarantees this.
- Check with `odoo-kernel check-path DIST EXT...`. Errors: shadowing, reserved names, unreadable
  manifests. Warnings: duplicates, versions of another series.

### Staging official addons: what "dependencies" really means

`odoo-kernel stage DIST EXT <addons>` copies, verbatim:
1. the manifest `depends` closure;
2. addons **imported in Python** without being declared, recursively;
3. addons whose `base.module_<name>` records the staged data reference, **presence only**: the addon
   is copied so its module record exists, but its own dependencies are not followed and it is not
   installed.

Upstream addons with undeclared Python imports (survey of 19.0 at the start of its tracking; regenerate it for the lock of any series with the commands below and `--series`):

| Addon | Imports, not declared |
|---|---|
| `account` | `base_vat` |
| `crm` | `iap` |
| `html_editor` | `iap`, `mail` (verified: installing `mail` fails without `iap`) |
| `mass_mailing` | `base_import` |
| `microsoft_outlook` | `google_gmail` |
| `payment` | `payment_mercado_pago`, `payment_stripe` |
| `rating` | `portal` |
| `sale_loyalty_delivery` | `website_sale` |
| `website` | `iap` |

Upstream addons whose data reference `base.module_*` records of non-dependencies:

| Addon | Referenced module records |
|---|---|
| `payment` | 23 provider modules |
| `website` | `website_blog`, `website_event`, `website_forum`, `website_google_map`, `website_hr_recruitment`, `website_livechat`, `website_sale`, `website_slides` (verified: `website` fails to install without them) |
| `website_slides` | `survey` |

Regenerate both lists with `odoo-kernel survey-imports` and `odoo-kernel survey-module-refs`.

### Auto-install semantics (why installed sets can differ from stock)

Odoo has two rules (both implemented in `odoo_kernel.manifests`):
- **Fresh database** (`odoo/modules/db.py`): every `auto_install` module whose required
  dependencies are installed, transitively. On a stock tree that gives 14 modules; on the kernel,
  the profile's addons.
- **Existing database** (`ir.module.module.button_install`): an `auto_install` module is added only
  if all its required dependencies are installed or being installed **and at least one of them is
  being installed now**. Country-specific modules also need a company in one of their countries.

Consequence: a kernel database that later receives the full community addons path does **not**
retroactively install the stock technical modules (`auth_totp`, `base_import`, `base_setup`, …),
because their dependencies (`web`, `base`) were already installed. They appear only if something
being installed triggers them, or if you install them explicitly.

Applications can be auto-installed by upstream declaration too: installing `hr` with the full path
also installs `hr_skills` (`application: True`, `auto_install: True`, depends `hr`).

The integration tests compare the installed set with this prediction **exactly**, so a change of
behaviour upstream is noticed.

## Placeholders

Since 0.3.0 no profile needs a placeholder, and the generator emits none. The four placeholders below
existed only because of the Enterprise app records of `base/data/ir_module_module.xml`, which the
build now removes ([enterprise-promotions.md](enterprise-promotions.md)). The mechanism stays: if a future commit makes base reference a
category that no shipped addon creates, the generator emits a placeholder again.

Up to 0.2.0, `base/data/ir_module_module.xml` referenced four categories that, upstream, exist only because
business addons declare them:

| Category | Providers |
|---|---|
| Services/Timesheets | `hr_timesheet` |
| Services/Project | `project`, … |
| Sales/Sales | `sale`, `product`, `uom`, … |
| Marketing/Email Marketing | `mass_mailing`, … |

The generator writes `addons/kernel_category_<slug>/__manifest__.py`:
- manifest only, `installable: False`, `auto_install: False`, `application: False`, `license: LGPL-3`
- the exact upstream category string, so Odoo computes the same xmlid
  (`base.module_category_services_timesheets`, …)

Why they cannot conflict:
- **Names.** The prefix is reserved. The build fails if any upstream addon uses it, and `check-path`
  rejects external addons that use it.
- **Inertness.** They show up in `ir_module_module` as *uninstallable* and can never be installed,
  auto-installed or imported (there is no Python package).
- **Categories.** `create_categories` looks a category up by xmlid. When the real providers are
  added later they **reuse** the placeholder-created record: one record, no duplicate names. The
  integration tests check this for `project`, `hr_timesheet`, `product` and `mass_mailing`, and after
  `-u base`.
- **Removal.** If a future commit no longer needs a placeholder, the generator stops emitting it.
  A database that knew it keeps an *uninstallable* module row, which Odoo tolerates.
