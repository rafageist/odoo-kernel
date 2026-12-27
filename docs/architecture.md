# Architecture

odoo-kernel is a **generator**. It takes one exact upstream commit of Odoo Community and produces a
distribution directory (and a deterministic archive) that contains only the framework and the addons
of a profile. It never edits an upstream file.

```
upstream/<series>.json ──► GitSource (git cache, shallow fetch by SHA, no checkout needed)
                            │
profile (JSON) ─────────────┤
                            ▼
                   build_tree()  ── git archive (verbatim) ──► staging dir
                            │      invariant check: every exported file == upstream blob
                            │      transforms: remove Enterprise promotions (declared files only)
                            │      placeholders: generated category manifests (if any)
                            │      generated: KERNEL-NOTICE.md, odoo-kernel.conf
                            │      BUILD-MANIFEST.json + SHA256SUMS
                            ▼
                   build()  ── idempotent swap into --out ──► distribution directory
                            └─ write_archive() ──► <name>.tar.gz (+ .sha256, .json, manifest copy)
```

## Modules (`src/odoo_kernel/`, standard library only, Python ≥ 3.10)

| Module | Responsibility |
|---|---|
| `gitsrc.py` | Read-only access to one commit through the git CLI: `ls-tree`, `cat-file --batch`, `archive`, `grep`. Fetches by SHA when the commit is missing. |
| `manifests.py` | Addon manifests at the commit; dependency closure; Odoo's two auto-install rules (fresh database and existing database) |
| `profiles.py` + `profiles/*.json` | Profile definitions (§ [profiles.md](profiles.md)) |
| `transforms.py` | Deterministic transformations of upstream files: removal of Odoo Enterprise commercial promotions and minimal fixes of upstream defects; their per-series lists and safety checks (§ [enterprise-promotions.md](enterprise-promotions.md), [upstream-fixes.md](upstream-fixes.md)) |
| `placeholders.py` | Works out and validates the category placeholders |
| `build.py` | Export, invariant checks, generated files, manifest, idempotent output |
| `archive.py` | Deterministic tar/tar.gz |
| `verify.py` | Integrity (offline) and upstream identity (with the git cache) of a distribution |
| `stage.py` | Copies excluded official addons, verbatim, into an external addons directory |
| `check.py` | Checks external addons paths against the compatibility contract (shadowing, reserved names) |
| `analyze.py` | Static scans: references to excluded addons, undeclared imports, undeclared `base.module_*` references |
| `compare.py` | Byte comparison of two builds and their archives |
| `cli.py` | `odoo-kernel` command line |

## Distribution layout

```
odoo-bin  setup.py  setup.cfg  setup/odoo  requirements.txt  README.md  MANIFEST.in  SECURITY.md
LICENSE  COPYRIGHT                      # upstream notices, unchanged
odoo/                                   # framework package, unchanged
odoo/addons/base/                       # the only entry kept in odoo/addons (test_* removed)
addons/web/  addons/rpc/  addons/mail/ …   # installed addons of the profile
addons/http_routing/                    # support addon (shipped, not installed)
addons/kernel_category_*/__manifest__.py   # generated placeholders, if a commit needs any (none since 0.3.0)
KERNEL-NOTICE.md  odoo-kernel.conf      # generated
odoo-kernel-migrations/                 # generated: one-time migration of databases from earlier distributions
BUILD-MANIFEST.json  SHA256SUMS         # generated
```

Odoo always adds `odoo/addons` and `<root>/addons` to `odoo.addons.__path__`, so
`python odoo-bin -d DB -i base` works without `--addons-path`.

## Why generated files exist

| File | Reason |
|---|---|
| Category placeholders | `base` data references `base.module_category_*` records that Odoo only creates from the `category` key of manifests found on disk. With the providing addons excluded, database creation fails. See [compatibility.md](compatibility.md#placeholders). |
| `odoo-kernel.conf` | The profile's `server_wide_modules`. Required for `kernel-strict`, where `rpc` is absent but present in Odoo's default `--load`. |
| `KERNEL-NOTICE.md` | Provenance and license notice |
| `odoo-kernel-migrations/remove-enterprise-promotions.py` | One-time migration, run by hand: removes from a database created with an earlier distribution the Enterprise app records the build no longer ships ([enterprise-promotions.md](enterprise-promotions.md#existing-databases-one-time-migration)) |
| `BUILD-MANIFEST.json` | Machine-readable record |
| `SHA256SUMS` | Standard checksum list |

## Invariants (enforced at build time and by `verify`)

1. Every file with `origin: upstream` has the git blob id it has at the commit (byte identity).
2. Every kept addon and every kept root file is complete. The exported set equals the expected set
   exactly: nothing missing, nothing extra.
3. The only non-upstream files are the declared generated files.
4. The profile is closed under dependencies; every shipped addon's license is `LGPL-3`.
5. The output is a pure function of (commit, profile, generator version).
