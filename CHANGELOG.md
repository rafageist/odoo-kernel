# Changelog

## 0.3.1 (2026-12-27)

- **Fix of an Odoo 20.0 defect: tours over plain HTTP.**
  - The cause is upstream: `web_tour/static/src/tour_helpers/tour_helpers_clipboard.js` reads
    `navigator.clipboard.writeText` when the module loads. Browsers define `navigator.clipboard` only
    in secure contexts (HTTPS or localhost), so on `http://<address>` the module throws.
    `TourInteractive` is then never defined and the first tour after login fails with
    "Cannot destructure property 'TourInteractive'".
  - The build replaces that one line with `navigator.clipboard?.writeText`: a declared, deterministic
    transformation of category `upstream-fix` ([docs/upstream-fixes.md](docs/upstream-fixes.md)).
  - 19.0 does not have the file and is unchanged.
- New transformation kind `replace-text`. It requires the exact original text the expected number of
  times, so the build fails when upstream changes or fixes it. Every manifest `transformations[]`
  record now has a `category`, `enterprise-promotion` or `upstream-fix`, and the notice and docs say
  that the retained upstream files are byte-identical except these two documented kinds.
- No database step is needed: the fix is in a static asset, and the web client loads it on the next
  page load after the update.

## 0.3.0 (2026-12-27)

- **Odoo Enterprise commercial promotions are removed at build time**, on 19.0 and 20.0, by
  deterministic transformations of three upstream files
  ([docs/enterprise-promotions.md](docs/enterprise-promotions.md)):
  - the Enterprise app records of `base/data/ir_module_module.xml`, removed by explicit XML id (19 per
    series). `base.module_payment_sepa_direct_debit` is preserved because the Community addon `payment`
    references it, and on 19.0 `base.module_accountant` too, because a Community test references it.
  - the two Upgrade buttons (links to odoo.com/pricing) of `base/views/ir_module_views.xml`
  - the Enterprise-only setting "Inter-Company Transactions" (`upgrade_boolean`) of
    `base_setup/views/res_config_settings_views.xml`
- All other upstream files stay byte-identical. There is no extra addon, runtime hook, CSS or database
  cleanup.
- The build fails if a transformation no longer matches upstream, if an unknown series is built, or if
  any file of the commit (all Community addons, tests included) references what is removed.
- Build manifest schema **v2**:
  - file origin `transformed`, with the original and resulting blob ids
  - a `transformations[]` section: original and resulting hashes, removed and preserved XML ids,
    affected views, purpose
  - `KERNEL-NOTICE.md` lists the transformed files
  - `verify` checks the declarations and applies each transformation again to the upstream blob. It
    still accepts v1 manifests.
- **No category placeholders any more.** The four `kernel_category_*` placeholders existed only for the
  removed Enterprise app records.
- **Existing databases need a one-time migration.** Odoo gives module records `noupdate` XML ids, so
  `-u all` updates the views but keeps the Enterprise app records. Every distribution ships
  `odoo-kernel-migrations/remove-enterprise-promotions.py`, run once by hand after `-u all`. It removes
  exactly the manifest's `removed_xml_ids`, never an installed module, and running it again changes
  nothing. It is tested separately, from an untransformed build of the same commit. The old
  placeholders stay as uninstallable module rows.
- Tests:
  - fresh database
  - language load
  - upgrade and one-time migration of an existing database
  - installing the official `payment` addon afterwards (SEPA provider linked to the preserved record)
  - unit tests for every failure mode of the transformations

## 0.2.0 (2026-12-26)

- **Odoo 20.0**, next to 19.0, from the same `main` branch. Each series has its own lock,
  `upstream/<series>.json` (19.0 moved there from `upstream.lock.json`). The set of locks is the set of
  supported series ([docs/series.md](docs/series.md)).
- CLI: `--series` (env `ODOO_KERNEL_SERIES`; default: the newest locked series) and
  `odoo-kernel series`, which lists the locked series.
- CI, the compatibility suite, the daily tracking, the images and the release run once per series.
  Tracking is isolated per series, and the upgrade test stays within one series.
- Series first in release names. Image tags are now `<series>-<version>-<profile>-<date>-<sha12>`
  (immutable) and `<series>-<version>-<profile>` (moving); 0.1.0 used `<version>-<series>-...`.
  Release archives are named `odoo-kernel-<series>-<version>-<profile>-<date>-<sha12>.tar.gz`; the
  distribution id inside them is unchanged.
- Image tags: every series gets `<series>-<profile>` and `<series>`; `latest` goes to the default
  profile of the newest series only (from this release on: 20.0).
- One release contains every series: 3 profiles per series, as archives and images, with per-series
  release notes.
- Profiles: `series_addons` (with `series_reason`), installed addons that only some series have.
  Every profile installs `base_report_wkhtmltox` on 20.0, because Odoo 20 moved PDF rendering out of
  `base`; without it a 20.0 kernel cannot render any PDF.
- Container: `http_interface = 0.0.0.0` in the image's default configuration and in the Compose
  example. Odoo 20 listens on 127.0.0.1 by default, which a published port cannot reach.
- Tests: the test addon `kernel_demo` is maintained per series (Odoo 20 replaced `ir.model.access`
  and `ir.rule` with `ir.access`). Other tests follow Odoo 20's attachment, binary-value and API-key
  changes, and to the typed system-parameter methods. These changes are listed for addon developers in
  docs/series.md.

## 0.1.0 (2026-12-24)

- Generator package `odoo_kernel` (standard library only) and the `odoo-kernel` CLI: fetch, build,
  verify, compare, stage, check-path, analyze, survey-imports, survey-module-refs, profiles.
- Profiles `kernel` (base, web, rpc, mail, iap, html_editor + bus, base_setup, web_tour; stable,
  default), `kernel-core` (base, web, rpc; experimental) and `kernel-strict` (base, web;
  experimental), all shipping `http_routing` as a support addon.
- `profile.init_modules` in the manifest: the `-i` list that creates a database with exactly the
  profile's addons (`-i mail` for `kernel`).
- Verbatim export with a build-time byte-identity check against git blob ids.
- Category placeholders worked out from the commit; reserved prefix `kernel_category_`.
- Build manifest (`odoo-kernel/build-manifest/v1`), `SHA256SUMS`, `KERNEL-NOTICE.md`, `odoo-kernel.conf`.
- Deterministic tree and archive; idempotent output (`unchanged` / `--force` replace).
- Staging of official addons following declared dependencies, undeclared Python imports, and
  `base.module_*` references (presence only).
- Unit tests (synthetic upstream), integration tests (PostgreSQL, official addons from 10 domains,
  full community path, strict profile, real Chromium), GitHub Actions workflows.
- Release engineering: OCI image built only from the verified archive (GHCR, Odoo container
  conventions), Compose example, versioning scheme and image tags (`odoo-kernel image-tags`),
  release workflow with draft releases, deterministic assets, `SHA256SUMS`, `images.json`.
- Upgrade test between two upstream revisions with an existing database, and the rollback path;
  run on every candidate revision by the upstream tracking.
- Installation from the release archive validated in a clean environment.
- Documentation for operators: container, installation, operations (backup, upgrade, rollback,
  recovery), external addons, addon development, versioning, security.
- `stage` and `check-path` accept a `BUILD-MANIFEST.json` file instead of a distribution directory.
- Daily upstream tracking: a new 19.0 head is validated by CI and the compatibility suite before the
  lock moves; failures open an issue.
