# Report 02: from proof of concept to generator

Date: 2026-12-23. Upstream: odoo/odoo `19.0` @ `ee4370acb7cb176e6149db8e4eef7463ea151049`, then moved to
`6183d097e3437c8b3fd768c266732a6b09a39d6e` (see §8).
Nothing has been published, pushed or released.

## 1. Results against the requirements

| # | Requirement | Result |
|---|---|---|
| 1 | Byte-identical upstream files | Checked **during the build** (git blob id of every exported file, exact expected set) and again by `verify` (blob ids, per-addon tree ids, completeness). Tamper tests pass. |
| 2 | `base, web, rpc` default; `base + web` experimental | Profiles `kernel` (stable, default) and `kernel-strict` (experimental, generated `odoo-kernel.conf` with `server_wide_modules = base,web`). |
| 3 | Placeholders cannot shadow or conflict | Reserved prefix enforced at build (fails if upstream uses it) and by `check-path`. Manifest-only and never installable. Category xmlids identical to upstream, so official providers reuse the record. Tested with `project`, `hr_timesheet`, `product`, `mass_mailing`, and after `-u base`. Unit tests cover the guards. |
| 4 | Deterministic, idempotent, machine-readable manifest | `BUILD-MANIFEST.json` (commit, tree, addons and roles, placeholders, generated files, every file's sha256, size, mode, origin and git blob), `SHA256SUMS`, `content_digest`. A second build into an existing identical output is a no-op; a different one needs `--force`. |
| 5 | Independent double generation + comparison | Locally: two builds into different directories, and builds hours apart, gave identical manifests and identical `.tar.gz` (see §3). Fully independent fetches: `scripts/repro_check.sh` and the CI `build` (replicas a/b on separate runners) → `reproducibility` jobs. These have **not run yet**: no CI, and the local VM was not used for two extra 250 MB fetches. |
| 6 | Representative official addons; no unrelated business addon | 10 targets: `mail`, `contacts`, `hr`, `project`, `hr_timesheet`, `product`, `mass_mailing`, `account`, `stock`, `website`. Each must match Odoo's install rule **exactly** (implemented in `manifests.install_closure`). Every installed module must be justified by a declared dependency or a triggered `auto_install`. The full community path is tested with `hr`. |
| 7 | GitHub Actions | `ci.yml`: unit on 3 Pythons; build ×2 profiles ×2 replicas; reproducibility; integration on PostgreSQL 16 and 17; Chromium browser; package artifact (no release). `compat.yml`: heavy addons and the full path, weekly or on demand. Lint-clean (`actionlint` 1.7.7); **not executed**. |
| 8 | Licensing and copyright | Upstream `LICENSE`, `COPYRIGHT` and third-party license files shipped unchanged (tested). Licenses of shipped addons must be `LGPL-3` (build guard). `KERNEL-NOTICE.md` states provenance and lists the generated files. Generator: LGPL-3.0-only (confirmed by the owner). |
| 9 | Documentation | `docs/architecture.md`, `profiles.md`, `build.md`, `compatibility.md` (contract), `limitations.md`; README; CHANGELOG. |

## 2. Test status (honest account)

- **Unit tests (15, offline, synthetic upstream): pass.** They cover the build, determinism,
  idempotency, tampering, archive metadata, the prefix and unproducible-category guards, profile
  guards, staging (imports and module refs), path checks, both auto-install rules, and bytecode
  handling.
- **Integration tests, earlier in this phase on this VM: pass.**
  - The light suite (24 tests) passed, before the `http_routing` and browser changes. It covered
    distribution identity, the core flows (login, ACL, web client assets, XML-RPC, `/json/2`), the
    custom addon, the strict profile, the 6 light official addons and the full community path.
  - The heavy targets passed one by one: `mass_mailing`, `account`, `stock`, `website` (the last
    after the module-ref fix).
- **Verified manually after the last changes:** fresh-database `-i kernel_demo --test-enable` with
  `http_routing` shipped: 0 failed of 4 tests; `http_routing` stays uninstalled.
- **Not run since the last changes**, because of your request not to run intensive tests on this VM and
  because the VM was saturated by other workloads (load ≈ 12):
  - the updated integration suite (new `http_routing` expectations, login-page and dark/report CSS scan)
  - the redesigned browser tests: the bare-kernel DevTools test, and HttpCase with `web_tour` + `bus`
  - the CI workflows

  These are the first things CI must turn green.

## 3. Measured

| Profile | Files | Bytes | `.tar.gz` | `content_digest` | `.tar.gz` sha256 |
|---|---:|---:|---:|---|---|
| `kernel` | 3,346 | 197,984,225 | 42,849,265 | `bb657dc3…41d94bc8` | `e5116b5c…ce30fc0b92` |
| `kernel-strict` | 3,338 | 197,956,940 | 42,869,711 | `cb78557d…62137ceab` | `b2957c99…6abf69bd122` |

At commit `6183d097`. Full values are in `work/final/out/*.json`; `kernel` `tar_sha256` `32cd7f3ad29fcccf44f2c10534bc8dd325c7f80f3dd659dd375b67891e564cad`.

- **Upstream tree:** 1,130,078,822 bytes, 49,123 files, 674 addon manifests. `kernel` is 17.5 % of
  the bytes and 6.8 % of the files.
- **Same digest at different times:** at `ee4370ac`, the `kernel` content digest was the same for two
  builds made hours apart into different directories. At `6183d097`, a rebuild into the existing
  output reports `unchanged`.
- **Build cost:** under 140 MB RSS. 18 s on an idle machine; 130–190 s with the VM saturated.

## 4. New findings in this phase

1. **Fresh-database `--test-enable` failed on the PoC distribution.** `web/tests/test_reports.py`
   imports `http_routing`. Fixed by the new *support addon* concept: shipped, not installed.
2. **Hidden `base.module_*` coupling.** Odoo creates `base.module_<name>` records only for addons on
   disk. `website` (8 refs), `payment` (23) and `website_slides` (1) reference module records of
   addons they do not depend on, so installing `website` from its dependency closure fails. Staging
   now copies referenced addons "presence only".
3. **HttpCase browser tests on the bare kernel fail by design of upstream.** Test mode loads
   `web.assets_tests`, which contains tours from `web` and `base` importing `@bus/...` and
   `@web_tour/...`. The production web client does not load that bundle. Contract: modules with
   browser tests depend on `web_tour` and `bus`. The bare kernel gets its own real-browser test
   through DevTools.
4. **Two auto-install rules.** On an existing database Odoo only auto-installs a module when one of
   its required dependencies is being installed in the same operation. Kernel databases that later
   receive the full addons path therefore lack stock technical modules (`auth_totp`, `base_import`, …)
   unless they are installed explicitly. Upstream also auto-installs *applications* in some cases
   (`hr` → `hr_skills`).
5. **Without `rpc`, `/json/2/...` is not 404.** `web`'s `/json/<path>` route catches it and redirects
   to login.
6. **Running Odoo from a distribution writes `__pycache__`.** `verify` ignores bytecode unless `--strict`.
7. **Odoo's browser tests need `websocket-client`**, which is not in upstream `requirements.txt`. It
   is added to `tests/requirements.txt`.

## 5. Remaining architectural risks

| Risk | Impact | Mitigation now | Further mitigation |
|---|---|---|---|
| Upstream adds new dynamic xmlid couplings (categories, `module_*`, assets) | Database creation or addon installs break after a lock bump | Placeholders worked out per commit; surveys; integration tests | Make the lock bump a CI-gated PR running `compat.yml` |
| External path shadows `web`/`rpc`/`http_routing` (first match wins, kernel `addons/` is last) | Version skew, subtle breakage | `check-path` errors; documented contract | A launcher that refuses shadowing (would be a generated script, not a patch) |
| Undeclared Python imports in upstream addons | Staging only the manifest closure fails | `stage` follows imports | Report upstream (9 addons) |
| Placeholder rows visible in Apps as uninstallable | Cosmetic and possibly confusing | Clear name and summary | None without patching `base` |
| `web` hard-coded as required server-wide module; upsell data in `base` | Kernel cannot shrink further | Documented | Out of scope (would need patches) |
| Test-mode coupling to `bus`/`web_tour` | Browser tests of addons need extra deps | Contract and CI test | — |
| Different auto-install rule on existing databases | Installed sets differ from stock | Exact prediction in tests; documented | Optional "stock parity" helper that installs the stock technical set explicitly |
| zlib differences between toolchains | `.tar.gz` digests differ across platforms | `tar_sha256` + `content_digest` are canonical | Pin the CI runner image for release artifacts |
| Python dependency set inherited from all 674 addons | Heavier runtime than necessary | Kept unchanged on purpose | Minimal requirements per profile, later, as an opt-in |

## 6. Proposed release criteria (for a first tagged distribution)

1. `ci.yml` green on `main`: unit (3 Pythons), both profiles × both replicas, reproducibility (byte-equal
   `.tar.gz` and manifests), integration on PostgreSQL 16 and 17, browser.
2. `compat.yml` green: all 10 official targets including the heavy ones, plus the full community path.
3. `verify --strict` passes on the released archives after download; the published sha256 matches
   the CI artifact.
4. Release notes generated from `BUILD-MANIFEST.json`: commit, profile, addons and roles, placeholders,
   generated files, digests.
5. Licensing reviewed: generator license (LGPL-3.0-only, confirmed); NOTICE text reviewed; no Odoo trademark use beyond
   factual attribution; "not affiliated" statement present.
6. Known open items closed or explicitly accepted: the SCSS warning (§ limitations); confirmation that
   the redesigned browser tests pass in CI.
7. The upstream lock is on a deliberately chosen `19.0` commit (today `6183d097`), and the bump passed
   criteria 1 and 2.
8. Versioning decided, for example `odoo-kernel <generator version>` + `19.0-<date>-<sha12>` per distribution.

## 7. Repository

- Local git repository initialized on branch `main`, with commits; no remote, nothing pushed.
- `work/` (upstream cache, venv, PostgreSQL, builds) is ignored.

## 8. Upstream lock bump: `ee4370ac` → `6183d097` (2026-12-23)

- Upstream change: 1 commit, 5 files, all in `l10n_din5008` (report XML) and `stock` (JS and test).
  None of them is shipped in the kernel.
- Both profiles were rebuilt and pass `verify --strict`. Comparison with the `ee4370ac` builds:
  - all 3,343 upstream files have the same sha256 and git blob
  - addon tree ids, the 4 placeholders and the profile are identical
  - the only differing file is the generated `KERNEL-NOTICE.md`, which names the commit
  - the manifest's `upstream` block and the distribution name and date change accordingly
- No Python file or manifest changed upstream, so the dependency, import and module-reference surveys
  and the install predictions of the integration tests stay valid. The integration and browser suites
  were not rerun locally; they run in CI against this commit.
