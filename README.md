# odoo-kernel

A deterministic generator of **minimal Odoo Community distributions**: the Odoo framework plus a
small set of technical addons, taken from one exact upstream commit, with every other addon
physically absent. All retained upstream files are byte-identical to that commit, except for a few
documented, deterministic transformations that remove Odoo Enterprise commercial promotions
([enterprise-promotions.md](docs/enterprise-promotions.md)) or fix an upstream defect that breaks a
kernel feature ([upstream-fixes.md](docs/upstream-fixes.md)). Distributions are published as source
archives and as OCI images.

- **Odoo series:** every series with a lock in [`upstream/`](upstream) (`upstream/<series>.json`),
  built from this one branch ([series.md](docs/series.md)).
- **Upstream revision:** each lock is the single source of truth for its series: the exact commit.
  A daily workflow moves each lock to the new upstream head of its series once that head passes the
  full validation. Every archive and image records its commit in `BUILD-MANIFEST.json`.
- **Status:** see the [releases](https://github.com/rafageist/odoo-kernel/releases) and the
  [changelog](CHANGELOG.md).

## Profiles

| Profile | Status | New database | Installed |
|---|---|---|---|
| `kernel` (default) | stable | `-i mail` | `base`, `web`, `rpc`, `mail` (chatter, activities, Discuss), `html_editor`, `iap`, `bus`, `base_setup`, `web_tour` |
| `kernel-core` | experimental | `-i base` | `base`, `web`, `rpc` (login page CSS broken by an upstream coupling) |
| `kernel-strict` | experimental | `-i base`, `-c odoo-kernel.conf` | `base`, `web` |

All profiles also ship `http_routing` (not installed). On Odoo 20.0 they also install `base_report_wkhtmltox`, which holds PDF rendering since
20.0. Details: [docs/profiles.md](docs/profiles.md).

## Deploy

| You want to | Read |
|---|---|
| Run the container image (recommended) | [docs/container.md](docs/container.md) |
| Install from the source archive | [docs/install.md](docs/install.md) |
| Back up, upgrade, roll back, recover | [docs/operations.md](docs/operations.md) |
| Add official Odoo addons that the kernel leaves out | [docs/external-addons.md](docs/external-addons.md) |
| Develop your own addons | [docs/addon-development.md](docs/addon-development.md) |
| Understand versions, tags and digests | [docs/versioning.md](docs/versioning.md) |
| Review security and licensing | [docs/security.md](docs/security.md) |

Quick look with Docker Compose (see [docs/container.md](docs/container.md) for a real deployment):

```
curl -fsSLO https://github.com/rafageist/odoo-kernel/releases/download/v<version>/odoo-kernel-compose-<version>.tar.gz
tar -xzf odoo-kernel-compose-<version>.tar.gz && cd odoo-kernel-compose-<version>
cp .env.example .env            # set ODOO_KERNEL_IMAGE (pinned by digest) and DB_PASSWORD
docker compose up -d db
docker compose run --rm odoo odoo -d odoo -i mail --stop-after-init
docker compose up -d
```

## What a distribution guarantees

- **Verbatim upstream, except declared transformations.** `BUILD-MANIFEST.json` lists every file
  with its sha256, its origin and its git blob id. Upstream files are byte-identical to the commit.
  The only exceptions are the files transformed to remove Odoo Enterprise commercial promotions
  (Enterprise apps in Apps, their Upgrade buttons, an Enterprise-only setting), and the files of a
  few minimal fixes of upstream defects (on 20.0, the tours over plain HTTP). Each of those is
  recorded with its original and resulting hashes, what it affects and its purpose, and `verify`
  applies the transformation again to check it ([enterprise-promotions.md](docs/enterprise-promotions.md),
  [upstream-fixes.md](docs/upstream-fixes.md)). Only a few files are generated, and all
  are declared: `KERNEL-NOTICE.md`, `odoo-kernel.conf`, `BUILD-MANIFEST.json`, `SHA256SUMS` and a
  one-time migration script for databases created with an earlier distribution.
- **Deterministic and reproducible.** The same commit, profile and generator version give the same
  bytes; CI builds every archive twice on separate machines and compares them.
- **Validated before release.** Each upstream revision is checked by:
  - integration tests on PostgreSQL 16 and 17
  - an upgrade test from the previous revision, with real data and the rollback path
  - official addons from 10 domains
  - installation from the archive in a clean environment
  - a Compose deployment of the image
- **Upstream notices kept:** `LICENSE`, `COPYRIGHT` and third-party license files are unchanged.

For orientation, a `kernel` distribution is about 260 MB (5,500 files, about 52 MB compressed),
against 1.1 GB for the full upstream tree.

## Generator

```
bin/odoo-kernel series                                     # locked Odoo series, e.g. ["19.0", "20.0"]
bin/odoo-kernel --series 20.0 fetch                        # commit of upstream/20.0.json into work/upstream
bin/odoo-kernel build --out dist/kernel --archive-dir dist/out
bin/odoo-kernel verify dist/kernel                         # integrity + byte identity with upstream
```

- [Architecture](docs/architecture.md), [profiles](docs/profiles.md), [Odoo series](docs/series.md),
  [build process and CI](docs/build.md)
- [Addon compatibility contract](docs/compatibility.md), [limitations](docs/limitations.md)
- [Release process](docs/release.md)
- Reports: [01 feasibility](docs/reports/01-feasibility.md), [02 generator](docs/reports/02-generator.md),
  [03 release readiness](docs/reports/03-release-readiness.md)

Development: `scripts/test.sh` runs the offline unit tests. Integration, upgrade, container and
compatibility suites run in GitHub Actions (`.github/workflows/`).

## License

The generator is licensed under LGPL-3.0-only (see `LICENSE`). Generated distributions and images
contain Odoo, which is copyright Odoo S.A. and contributors and published under LGPL-3; its own
`LICENSE` and `COPYRIGHT` files are included unchanged. This project is not affiliated with Odoo S.A.
