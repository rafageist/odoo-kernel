# Changelog

## 0.1.0 (unreleased)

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
