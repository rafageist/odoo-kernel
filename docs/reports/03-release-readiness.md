# Report 03: release readiness of v0.1.0

Status: **released on 2026-12-24** after review: tag `v0.1.0`, GitHub release
`github.com/rafageist/odoo-kernel/releases/tag/v0.1.0`.
- The tag run (release run 51619622502) passed validation, the compatibility suite, the image pushes
  and the draft creation.
- Publishing set the moving tags (release-publish run 51621222195).
- Image digests (also in the release's `images.json`):
  - `kernel`: `sha256:788bc943…180f6a00`
  - `kernel-core`: `sha256:d555c96f…d1773361`
  - `kernel-strict`: `sha256:77e00542…1307dcaa6`
- Anonymous pulls by tag and by digest return the same digests. The GHCR package is public.

The rest of this report is the state at review time; §6 A–C are met, and D is the pending
independent validation.

Scope of this phase: stabilization, distribution and lifecycle validation. The profiles and the
architecture are unchanged; Odoo is not modified.

Upstream revision at the time of writing: the one in `upstream.lock.json` (19.0, daily tracking). The
evidence below refers to that revision.

## 1. Evidence

All runs are in the public repository's Actions (`github.com/rafageist/odoo-kernel/actions`).

| Run | What it proves | Result |
|---|---|---|
| CI on `main`, push (run 51598601034) | full CI on the release candidate code: see the job list in §2 | all green |
| CI, manual, `upgrade_from` = a 19.0 commit three months older (run 51598627638) | upgrade across 2,088 upstream commits, with data, custom and official addons, and rollback | green |
| release, manual, `dry_run` (run 51598483565) | the release workflow end to end, except the push and draft steps: version checks, full CI, compatibility suite, asset assembly | green; images and draft skipped by design |
| track-upstream (runs of 2026-12-23 and 2026-12-24) | daily tracking: validation, then automatic lock bump by `github-actions[bot]` | 2 bumps |

Reproducibility of the `kernel` archive at the current revision: replicas a and b of the dry run, plus
replicas a and b of the push CI, are four independent fetches and builds on separate runners. All four
give `.tar.gz` sha256 `61564bda…77cd4326a`. A local build at an earlier revision matched CI byte for
byte as well (report 02).

Release assets of the dry run, downloaded and reviewed:
- `SHA256SUMS` verifies all 16 assets.
- `RELEASE-NOTES.md` is generated from the manifests.
- The Compose bundle is a deterministic archive: two local assemblies were identical.
- The generator wheel installs into a clean virtualenv, and its `image-tags` and `check-path` work
  from the release's `BUILD-MANIFEST.json` alone, detecting a shadowing addon.

## 2. Requirements

| # | Requirement | Result | Evidence |
|---|---|---|---|
| 1 | Audit against the architectural invariants; no upstream modification | Passed (§3) | static audit, `verify --strict` in every build job, `SHA256SUMS` checks inside the image |
| 2 | Upgrade tests between two upstream revisions with an existing database | Implemented. The database holds: users (one created on A logs in after the upgrade), records with computed fields and record rules, a chatter message, a binary filestore attachment, the custom addon `kernel_demo`, and official `contacts`, `project` and `calendar` staged from each revision. Steps: `-u all`, then full re-check, then rollback (previous distribution + backup) re-checked | `tests/integration/test_upgrade.py`; CI job *Upgrade* |
| 3 | Upgrade validation in the upstream tracking | `track-upstream` passes the locked commit as the baseline and the candidate as the target; the lock moves only if it passes | `track-upstream.yml` → `ci.yml` input `upgrade_from` |
| 4 | Installation from release artifacts in a clean environment | A `python:3.12-slim-bookworm` container with only the archive (no checkout, no generator, no Odoo repository) runs the commands of `docs/install.md`: checksum, `SHA256SUMS`, venv, requirements, database, server, login | CI job *Install from the release archive* |
| 5 | Documentation | container, install, operations (backup, upgrade, rollback, recovery), external addons, addon development, configuration (in container/install) | `docs/` |
| 6 | Versioning scheme | Generator SemVer, upstream revision (lock), and profile as separate coordinates; distribution id; image tags for stable (immutable and moving) and rolling (immutable and moving) builds, implemented in code and unit-tested | `docs/versioning.md`, `odoo_kernel.versioning`, `odoo-kernel image-tags` |
| 7 | Release workflows with deterministic artifacts, SHA-256 and manifests | `release.yml` (tag → validation → assets → images with immutable tags → **draft** release; manual dry run), `release-publish.yml` (moving tags at publication, by digest, after re-verifying assets) | dry run above |
| 8 | No stale revision information in the README | The README points to `upstream.lock.json`. A unit test fails if the README or `docs/*.md` contain a commit-like hash or the locked commit | `tests/unit/test_versioning.py` |
| 9 | Security, licensing, placeholder isolation, dependency-discovery limits | Reviewed (§4) | `docs/security.md`, `SECURITY.md` |
| A | OCI image on GHCR as primary artifact, built only from the verified distribution | `container/Dockerfile`: its first stage checks the archive's sha256, every file against `SHA256SUMS`, and that there are no extra files; Odoo is copied from that stage only | CI job *OCI image* (3 profiles) |
| A | Odoo container conventions | user `odoo` (uid 101), `/etc/odoo/odoo.conf` (`ODOO_RC`), `/var/lib/odoo`, `/mnt/extra-addons`, ports 8069/8072, `HOST`/`PORT`/`USER`/`PASSWORD`, external PostgreSQL, `odoo` command | `docs/container.md` |
| A | Compose example | `container/compose.yaml`; release asset `odoo-kernel-compose-<version>.tar.gz` | the image test drives it: create the database, start, login, frontend CSS, install a custom addon, filestore persistence across re-creation, PDF via wkhtmltopdf, backup and restore |
| A | Immutable tags (Odoo version, upstream commit, profile; rolling vs stable) and digest pinning | §2 row 6; immutable tags refuse overwrite; `images.json` with pinned references | `image-publish.yml`, `docs/versioning.md` |
| A | Source tarballs, checksums and manifests alongside the images | release assets | dry run |
| A | Backup, upgrade and recovery procedures | `docs/operations.md`; backup and restore are exercised by the image test, upgrade and rollback by the upgrade test | CI |

Jobs of the push CI run: unit (Python 3.10, 3.12, 3.13); build of 3 profiles × 2 replicas;
reproducibility × 3; integration on PostgreSQL 16 and 17 (27 tests); upgrade; installation from the
archive; image × 3; Chromium smoke test; package.

The compatibility suite runs in the dry run and weekly: 10 official addons, including `account`,
`stock` and `website`, plus the full community addons path.

## 3. Invariant audit

| Invariant | Finding |
|---|---|
| Upstream files byte-identical | Checked at build time (git blob of every file), by `verify --strict` in every CI build job, and inside the image (`sha256sum -c SHA256SUMS`, plus a count check against extra files) |
| Only declared files are generated | Six non-upstream files in `kernel`: `KERNEL-NOTICE.md`, `odoo-kernel.conf` and four placeholders, plus `BUILD-MANIFEST.json` and `SHA256SUMS` |
| No Odoo code in this repository | `git ls-files` contains no `odoo/`, `addons/` or `odoo-bin` |
| No patching in packaging | The image adds files only outside `/opt/odoo-kernel`: entrypoint, `odoo` wrapper, wait script, `/etc/odoo/odoo.conf`. `PYTHONDONTWRITEBYTECODE` keeps the tree free of bytecode |
| Profiles closed and licensed | Build-time checks; all 10 shipped addons `LGPL-3` |
| Determinism | Four independent builds identical (§1) |
| Single source of the upstream revision | `upstream.lock.json`; the README guard test |

Defects found and fixed during this phase:
- **CI concurrency.** A release validation could be cancelled by a CI run on the same ref (and the
  other way round). Groups now include the calling workflow, and only push and PR runs cancel older
  runs.
- **The upgrade test itself.** Its first versions lacked group membership and record ownership, and
  Odoo correctly denied access. The test now exercises record rules across the upgrade.

## 4. Security and licensing review

- **Image:**
  - Non-root (uid 101).
  - The database password goes through libpq environment variables, never through argv;
    `PASSWORD_FILE` supports Docker secrets.
  - No secrets baked in.
  - wkhtmltopdf is checksum-pinned.
  - Provenance (`mode=max`) and an SBOM are attached at push time.
- **Deployment defaults:**
  - The Compose example publishes 8069 on 127.0.0.1 only.
  - PostgreSQL is not published.
  - Addons are mounted read-only.
  - The configuration template sets `list_db = False`, `proxy_mode = True` and a mandatory
    `admin_passwd` placeholder.
  - Odoo's own defaults (`admin`/`admin`, master password `admin`) are documented as the first thing
    to change.
- **Workflows:**
  - Read-only token by default.
  - `packages: write` only for image publication, `contents: write` only for the draft release and
    the lock bump, `issues: write` only for tracking failures.
  - Third-party actions by major tag, not by commit SHA (residual risk, §5).
- **Licensing:**
  - Odoo `LICENSE`/`COPYRIGHT` and third-party license files are shipped unchanged.
  - Generated files and the generator are LGPL-3.0-only.
  - The image's extra components keep their licenses, listed in the SBOM.
  - Not-affiliated statement in the README and docs.
- **Placeholders:**
  - Not installable and without code.
  - Reserved prefix enforced at build and by `check-path`.
  - Category reuse by official providers is tested.
- **Dependency discovery:** `stage` sees declared dependencies, Python imports and `base.module_*`
  references. It does not see JavaScript, QWeb or SCSS couplings, dynamic imports, or
  presence-dependent behaviour. That is how the `web` ↔ `html_editor` SCSS coupling was found: by
  tests, not by the scanner. Mitigation: exact install-set tests on 10 domains, plus the full path.

## 5. Remaining limitations and risks

- **Not executed, by instruction:** the pushing paths:
  - image push to GHCR
  - draft release creation
  - `release-publish` retagging
  - rolling image publication

  They are linted, and share their build and test steps with the executed paths, but their first real
  execution will be the release itself. A failure there leaves no partial stable state: the moving
  tags are set only at publication.
- **GHCR package visibility.** On first push the package may be created private. It must be made
  public and linked to the repository (a manual setting).
- **Supply chain:**
  - Actions are pinned by major tag, not by SHA.
  - The base image is not pinned by digest.
  - Images are not bit-for-bit reproducible (only the distribution inside them is).
- **Platform:** `linux/amd64` only. The image is about 950 MB; no `rtlcss`, no Chrome.
- **Upgrades:** tested within 19.0, up to about three months of upstream changes. There is no data
  migration across series.
- **Rolling vs stable:** rolling images are validated automatically but not reviewed. Stable images
  get the upstream security fixes of later commits only when re-released.
- **Odoo defaults:** the first database is created with `admin`/`admin`; operators must change it,
  which is documented but not enforced.
- **Inherited from report 02:**
  - Upstream couplings may appear with new commits; this is mitigated by validation before every lock
    move.
  - The browser coverage is a single smoke test.
  - Demo data is not tested.

## 6. Acceptance criteria for v0.1.0

**A. Before tagging (maintainer):**
1. This report is reviewed and accepted.
2. Private vulnerability reporting is enabled on the repository (referenced by `SECURITY.md`). Done
   on 2026-12-24.
3. A decision is made on `PUBLISH_ROLLING_IMAGES` (rolling images on or off). Decided on 2026-12-24:
   on. The first rolling push happens on the first tracking run that moves the lock, and it is the
   first real execution of the GHCR push path.
4. `CHANGELOG.md` has a dated `## 0.1.0 (YYYY-MM-DD)` entry; the release workflow refuses otherwise. Done:
   dated 2026-12-24.
5. A release dry run on the final `main` commit is green.

**B. Release workflow (automatic, all must pass, or no draft exists):**
1. Tag, `pyproject.toml` and package versions agree; no existing release.
2. `ci.yml` and `compat.yml` are green on the tag.
3. Three images are pushed with new immutable tags; their digests are recorded in `images.json`.
4. The draft contains the 3 distributions (archive, `.sha256`, manifest, descriptor), the Compose
   bundle, the generator sdist and wheel, `images.json`, `RELEASE-NOTES.md` and `SHA256SUMS`, and
   `sha256sum -c SHA256SUMS` passes.

**C. Before publishing the draft (maintainer):**
1. The GHCR package is public; `docker pull` by the digest in `images.json` works anonymously.
2. Release notes, assets and digests are reviewed.

**D. Independent black-box validation (separate infrastructure, public documentation only):** the
release is accepted when an administrator with no access to the development environment can:
1. Verify the downloaded assets with `SHA256SUMS`, and the image contents with `sha256sum -c
   SHA256SUMS` in `/opt/odoo-kernel`.
2. Deploy with the Compose bundle, pinned by digest, against the included PostgreSQL, following
   `docs/container.md`. Then create the database with the documented `-i` list, log in, and see a
   styled login page.
3. Install a custom addon from `/mnt/extra-addons`, and an official addon staged with
   `odoo-kernel stage` from the release manifest (`docs/external-addons.md`).
4. Attach a file, re-create the containers, and find the file again.
5. Take a backup and restore it under another name (`docs/operations.md`), finding the same data.
6. Upgrade to a newer image digest with `-u all`, then roll back to the backup and previous digest,
   both without errors in the log.
7. Install from the source archive on a clean Debian 12 / Python 3.12 host following
   `docs/install.md`.
8. Confirm the security defaults of `docs/security.md`: non-root process, 8069 not publicly exposed,
   database manager listing disabled.

Any step that requires information not in the public documentation is a documentation defect, and
blocks the release.
