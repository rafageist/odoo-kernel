# odoo-kernel

A deterministic generator of **minimal, unmodified Odoo Community distributions**: the Odoo framework
plus a small set of technical addons, taken byte for byte from one exact upstream commit, with every
other addon physically absent.

> Status: 0.1.0, unreleased. Upstream pinned to odoo/odoo `19.0` @ `6183d097` (see `upstream.lock.json`).

## Profiles

| Profile | Status | New database | Installed |
|---|---|---|---|
| `kernel` (default) | stable | `-i mail` | `base`, `web`, `rpc`, `mail` (chatter, activities, Discuss), `html_editor`, `iap`, `bus`, `base_setup`, `web_tour` |
| `kernel-core` | experimental | `-i base` | `base`, `web`, `rpc` (login page CSS broken by an upstream coupling) |
| `kernel-strict` | experimental | `-i base`, `-c odoo-kernel.conf` | `base`, `web` |

All profiles also ship `http_routing` (not installed) and four generated, never-installable category
placeholders. Details: [docs/profiles.md](docs/profiles.md).

## Quick start

```
bin/odoo-kernel fetch                                      # locked upstream commit into work/upstream
bin/odoo-kernel build --out dist/kernel --archive-dir dist/out
bin/odoo-kernel verify dist/kernel                         # integrity + byte identity with upstream
python dist/kernel/odoo-bin -d mydb -i mail                # needs Odoo's Python requirements
```

To add an official addon that the kernel leaves out, take it from the same commit:

```
bin/odoo-kernel stage dist/kernel ext-addons project        # project + dependencies (declared and implicit)
bin/odoo-kernel check-path dist/kernel ext-addons           # compatibility contract
python dist/kernel/odoo-bin --addons-path ext-addons -d mydb -i project
```

## What you get

- **Verbatim upstream.** `BUILD-MANIFEST.json` lists every file with its sha256, its origin and, for
  upstream files, its git blob id. `verify` re-checks them against the commit.
- **Few generated files, all declared:** `KERNEL-NOTICE.md`, `odoo-kernel.conf`, the category
  placeholders, `BUILD-MANIFEST.json` and `SHA256SUMS`.
- **Deterministic, idempotent builds and archives:** same commit, profile and generator version give
  the same bytes.
- **Upstream notices kept:** `LICENSE`, `COPYRIGHT` and third-party license files are unchanged.

Sizes at `6183d097`:

| | Upstream tree | `kernel` | `kernel-core` |
|---|---:|---:|---:|
| Size | 1.13 GB | 258 MB | 198 MB |
| Files | 49,123 | 5,552 | 3,346 |
| `.tar.gz` | | 52.3 MB | 42.9 MB |

## Documentation

- [Architecture](docs/architecture.md)
- [Profiles](docs/profiles.md)
- [Build process, manifest, reproducibility, CI](docs/build.md)
- [Addon compatibility contract](docs/compatibility.md)
- [Limitations](docs/limitations.md)
- Reports: [01 feasibility](docs/reports/01-feasibility.md), [02 generator](docs/reports/02-generator.md)

## Development

```
scripts/test.sh                        # offline unit tests (synthetic upstream repo, seconds)
scripts/bootstrap.sh                   # work/venv (Python 3.12), private PostgreSQL, upstream cache
scripts/test.sh tests/integration -m "not heavy and not browser"
scripts/repro_check.sh                 # two independent fetches + builds, byte comparison
```

CI workflows are in `.github/workflows/`: `ci.yml` and `compat.yml`, plus `track-upstream.yml`, which
moves the lock to each new upstream `19.0` head once it passes both. See [docs/build.md](docs/build.md#tracking-upstream).

## License

The generator is licensed under LGPL-3.0-only (see `LICENSE`). Generated distributions contain Odoo,
which is copyright Odoo S.A. and contributors and published under LGPL-3; its own `LICENSE` and
`COPYRIGHT` files are included unchanged in every distribution. This project is not affiliated with
Odoo S.A.
