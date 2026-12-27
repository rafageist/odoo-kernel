# Security and licensing

## What you can verify yourself

| Claim | How to check it |
|---|---|
| The archive is the published one | `sha256sum -c <id>.tar.gz.sha256`; release `SHA256SUMS` |
| Every file of the distribution is intact | `sha256sum -c SHA256SUMS` inside the distribution (or `/opt/odoo-kernel` in the image) |
| Upstream files are Odoo's, unchanged | `odoo-kernel verify <dist>` compares the git blob of every file with the commit in `BUILD-MANIFEST.json` |
| The image runs the verified distribution | the image build checks the archive checksum and `SHA256SUMS`, and fails otherwise; the `io.github.odoo-kernel.distribution` label names the distribution; the image carries BuildKit provenance and an SBOM |
| The image is the released one | pull by digest (`images.json`) |

## Hardening a deployment

- **Change the default credentials.** The first database has `admin` / `admin`: change it at once.
  Also set `admin_passwd`, whose default upstream is `admin`.
- **Database manager.** Set `list_db = False`, and use `dbfilter` when serving several databases.
- **Transport.** Serve only through a TLS reverse proxy, with `proxy_mode = True`. The Compose example
  publishes 8069 on `127.0.0.1` only.
- **PostgreSQL** is not published by the Compose example. Use a dedicated role (not a superuser), a
  long password, or `PASSWORD_FILE` with Docker secrets.
- **The container runs as uid 101**, not root. Mount addons read-only (the Compose example does).
- **Updates.** Odoo security fixes arrive through upstream commits. Rolling images follow them daily
  after validation, and stable releases follow them when re-released. Watch the repository's
  releases and plan upgrades ([operations.md](operations.md)).
- **External API.** The `kernel` profile exposes `/json/2` (API keys) and the deprecated
  `/xmlrpc/2` and `/jsonrpc` endpoints. Use per-user API keys and restrict the users' rights.
  `kernel-strict` has no external API.

## Supply chain of the build

- **Upstream:** one commit, fetched by its SHA from `github.com/odoo/odoo`. The generator checks the
  git blob of every exported file.
- **Image:**
  - Base image `python:3.12-slim-bookworm`, by tag (not pinned by digest; the digest of each
    published image pins the result).
  - Python packages exactly as pinned by Odoo's `requirements.txt`, from PyPI.
  - wkhtmltopdf from its GitHub release, checked against a SHA-256 written in the Dockerfile.
- **Images are not bit-for-bit reproducible.** They depend on the base image and on PyPI at build
  time. The distribution inside them is.
- **Workflows:**
  - Minimal `GITHUB_TOKEN` permissions per job; `packages: write` only in the publishing workflows;
    `contents: write` only for the draft release and the lock bump.
  - Third-party actions are referenced by major version tag.
  - No secrets other than the workflow token are used.

## Licensing

- **Odoo Community** is LGPL-3, copyright Odoo S.A. and contributors. Every distribution and image
  contains Odoo's `LICENSE` and `COPYRIGHT` unchanged, plus the third-party license files inside the
  shipped addons. The build refuses addons whose manifest license is not `LGPL-3`.
- **Generated files** (`KERNEL-NOTICE.md`, `odoo-kernel.conf`, placeholders, `BUILD-MANIFEST.json`,
  `SHA256SUMS`) are LGPL-3.0-only, like the generator.
- **Transformed files** ([enterprise-promotions.md](enterprise-promotions.md)) are Odoo files with Enterprise promotions removed. They
  remain Odoo's, under LGPL-3, and the manifest records their original and resulting hashes.
- **Image extras:**
  - Debian packages (fonts, PostgreSQL client, libraries) under their own licenses
  - wkhtmltopdf (LGPL-3)
  - Python packages from Odoo's requirements, each under its own license

  The image SBOM lists them.
- **Trademarks.** "Odoo" is a trademark of Odoo S.A. It is used here only to say what the software
  contains. odoo-kernel is not affiliated with Odoo S.A.

## Category placeholders: isolation

Since 0.3.0 no profile needs one ([enterprise-promotions.md](enterprise-promotions.md)). When the generator emits them, the
`kernel_category_*` addons are generated manifests. `base`'s data refers to categories
that otherwise only business addons create.

They cannot interfere:
- **Never installable:** they have `installable: False`, no Python package and no data.
- **Reserved prefix:** the build fails if an upstream addon uses the prefix, and `check-path` rejects
  external addons that use it.
- **No duplicates:** they create the same category records as the official addons would, so the
  official addons reuse them when added later. The tests check this for `project`, `hr_timesheet`,
  `product` and `mass_mailing`.
- **Removable:** if a future upstream commit no longer needs one, it disappears from the
  distribution and stays as an inert, uninstallable row in existing databases.

## Limits of dependency discovery

`odoo-kernel stage` finds dependencies in three ways:
- the manifest `depends`
- Python imports of `odoo.addons.<name>`
- `base.module_<name>` references in data files

It cannot see:
- imports built dynamically, or resolved through `importlib` with computed names
- references inside JavaScript, QWeb or SCSS to assets or functions of undeclared addons; the
  `increase-contrast()` coupling between `web` and `html_editor` was found by the tests, not by the
  scanner
- behaviour that depends on an addon only being present on disk (without a reference)

The mitigation is testing. CI installs official addons from 10 domains and the full community
addons path, and compares the installed set with Odoo's rules exactly. When you add an official
addon that CI does not cover, test the installation on a copy of your database first.

## Reporting a vulnerability

See [`SECURITY.md`](../SECURITY.md). Vulnerabilities in Odoo itself go to Odoo S.A.
