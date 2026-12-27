# Build process

## Commands

```
bin/odoo-kernel fetch                                   # locked commit into the git cache (work/upstream)
bin/odoo-kernel build --out DIST [--profile kernel-strict] [--archive-dir OUT] [--force]
bin/odoo-kernel verify DIST [--strict] [--offline]
bin/odoo-kernel compare DIST_A DIST_B [--archive-a A.json --archive-b B.json]
bin/odoo-kernel stage DIST EXT mail [more addons] | --all
bin/odoo-kernel check-path DIST EXT [EXT...]
bin/odoo-kernel analyze DIST | survey-imports | survey-module-refs | profiles
```

Global options:
- `--cache DIR` (env `ODOO_KERNEL_CACHE`, default `work/upstream`)
- `--series S` (env `ODOO_KERNEL_SERIES`): use `upstream/<S>.json`. The default is the newest locked
  series; `odoo-kernel series` lists them.
- `--lock FILE` (env `ODOO_KERNEL_LOCK`): an explicit lock file, which overrides `--series`.

`build` also accepts `--commit` and
`--repository` instead of the lock file. `bin/odoo-kernel` runs from a checkout; `pip install .`
installs the `odoo-kernel` command.

## Upstream lock

`upstream/<series>.json` pins repository, branch (equal to the series, checked) and commit, one file
per supported series ([series.md](series.md)). Moving to a new upstream commit is a validated change
of that file. Nothing ever floats on a branch name.

## Steps of `build`

1. **Resolve the commit** in the cache. A shallow `git fetch --depth 1 origin <sha>` runs if it is missing.
2. **Read all manifests** at the commit and **check the profile**: closure, licenses, server-wide modules.
   Also check that no upstream addon uses the reserved prefix `kernel_category_`.
3. **Export verbatim.** `git archive` of the root files, `odoo/` minus every `odoo/addons/*` entry that
   is not kept, and the kept `addons/*`, streamed into a temporary directory next to `--out`.
4. **Check the invariant.** Every expected upstream path is exported with the same git blob id. No
   extra file exists. Symlinks and submodules are rejected.
5. **Remove the Odoo Enterprise commercial promotions** with the declared transformations of the
   series (`transforms.py`, [enterprise-promotions.md](enterprise-promotions.md)). The build first
   searches every file of the commit for references to what is removed. It fails if the files no
   longer match what the transformations expect, or if anything depends on what they remove.
   The same step applies the declared fixes of upstream defects (exact text replacements,
   [upstream-fixes.md](upstream-fixes.md)); the build fails if the original text is gone.
6. **Generate the placeholders** required by the kept addons' data files (none since 0.3.0).
7. **Write the generated files** (`odoo-kernel.conf`, `KERNEL-NOTICE.md`) and **normalize metadata**:
   mode 0644/0755 from git, mtime = commit time.
8. **Write `BUILD-MANIFEST.json` and `SHA256SUMS`.**
9. **Finalize idempotently.** If `--out` exists, has the same manifest and passes a strict integrity
   check, it is left untouched (`"status": "unchanged"`). If it differs, the build stops unless
   `--force`, which swaps the directories atomically (`"replaced"`).
10. **Archive** (optional, `--archive-dir`):
   - `<name>.tar.gz` and `<name>.tar.gz.sha256`
   - `<name>.json`: tar and tar.gz digests, content digest
   - `<name>.BUILD-MANIFEST.json`

Distribution name: `odoo-kernel-<series>-<profile>-<commit date>-<sha12>`, for example
`odoo-kernel-<series>-kernel-<YYYYMMDD>-<first 12 hex digits of the commit>`.

## Build manifest (`BUILD-MANIFEST.json`, schema `odoo-kernel/build-manifest/v2`)

Schema v2 (0.3.0) adds `transformations[]` and the file origin `transformed`. `verify` still accepts
v1 manifests (0.1.0, 0.2.0), which have neither.

| Key | Content |
|---|---|
| `generator` | name, version |
| `distribution` | name, series, `content_digest`, `source_date_epoch` (commit time) |
| `upstream` | repository, branch, commit, commit date, root tree id |
| `profile` | the profile as used |
| `addons[]` | name, path, version, license, author, `role` (installed/support), upstream tree id |
| `placeholders[]` | addon, category, xmlid, `referenced_by`, `upstream_providers` (empty since 0.3.0) |
| `transformations[]` | per transformed file: path, addon, kind, category (`enterprise-promotion` or `upstream-fix`, since 0.3.1), purpose, original and resulting `git_blob`/`sha256`, removed and preserved XML ids or removed elements and affected views ([enterprise-promotions.md](enterprise-promotions.md#recorded-in-the-build-manifest)) |
| `excluded` | upstream addon count, excluded count, excluded `odoo/addons` entries |
| `generated_files[]` | path, sha256, purpose |
| `files[]` | **every** file: path, size, mode, sha256, `origin` (upstream/transformed/generated), `git_blob` for upstream and transformed files, `upstream_git_blob` for transformed files |

`content_digest` = sha256 over the sorted `"<mode> <sha256> <path>\n"` lines of all files except the
manifest and `SHA256SUMS`. It identifies the tree content independently of the archive format.
`SHA256SUMS` covers every file except itself, the manifest included, and works with `sha256sum -c`.

## Determinism

- **Inputs:** commit, profile, generator version. There are no timestamps, host names or absolute
  paths in the output.
- **Tree:** file contents come from git blobs; modes are normalized; mtimes equal the commit time; the
  manifest is written with a stable key order.
- **Archive:**
  - GNU tar, entries sorted bytewise, owner 0:0 with empty user and group names, mtime = commit time
  - gzip level 9 with mtime 0 and no file name in the header
- **Caveat:** the `.tar.gz` bytes also depend on the zlib implementation (zlib and zlib-ng produce
  different streams). The canonical identity is therefore `tar_sha256` (uncompressed) plus
  `content_digest`; `sha256` of the `.tar.gz` is stable for a given toolchain.

## Verification

- `verify DIST` checks integrity (manifest ↔ disk ↔ `SHA256SUMS`, placeholders, generated files,
  transformed files against `transformations[]`, addon set). With the git cache it also checks
  upstream identity: blob ids against `ls-tree`, tree ids of every kept addon, completeness, and
  LICENSE/COPYRIGHT presence. For each transformed file it checks the original blob and applies the
  transformation again, requiring the exact bytes of the distribution.
- Python writes `__pycache__/*.pyc` next to the sources when Odoo runs from the tree. Those are
  ignored unless `--strict`.

## Reproducibility check

- `scripts/repro_check.sh [profile]` makes two independent shallow fetches into separate caches, two
  builds and two archives, then compares them byte for byte.
- In CI, the `build` job runs the same thing as two replicas on separate runners, and the
  `reproducibility` job compares their artifacts.

## Continuous integration (`.github/workflows/`)

Every job after `unit` runs once per locked series. The `series` job takes the list from
`odoo-kernel series`, or from the `series` input when one series is asked for. Artifacts are named
by series (`build-<series>-<profile>-<replica>`).

| Workflow / job | What it does |
|---|---|
| `ci.yml` › `unit` | offline unit tests on Python 3.10, 3.12, 3.13 |
| `ci.yml` › `build` | series × {kernel, kernel-core, kernel-strict} × {replica a, b}: independent fetch, build, idempotency, `verify --strict`, archive artifact |
| `ci.yml` › `reproducibility` | byte comparison of replica a/b archives and manifests |
| `ci.yml` › `integration` | PostgreSQL 16 and 17 services; upstream `requirements.txt` (with python-ldap); light integration suite against the built artifacts |
| `ci.yml` › `browser` | Chrome via `browser-actions/setup-chrome`; one bare-kernel smoke test through DevTools (login, list, form, save, no JS errors); a missing browser fails the job. The HttpCase test (`kernel_smoke`) is kept for manual runs only. |
| `ci.yml` › `upgrade` | upgrade test from the previous upstream revision of the same series (input `upgrade_from`, else the previous lock of that series in the history): users, records, filestore, chatter, `kernel_demo`, official `contacts`/`project`/`calendar`, `-u all`, then the rollback path |
| `ci.yml` › `artifact-install` | installs the `kernel` archive in a clean `python:3.12-slim-bookworm` container with only the archive, following [install.md](install.md) |
| `ci.yml` › `image` (`image.yml`) | builds the image of every profile from its verified archive; content checks for all; full Compose deployment for `kernel` (custom addon, filestore persistence, PDF, backup and restore) |
| `ci.yml` › `package` | collects the archives, digests and manifests as one artifact (30 days); **no release is created** |
| `compat.yml` | weekly, on demand, and on changes to the lock/src/tests: heavy official addons and the full community addons path |
| `track-upstream.yml` › `track-series.yml` | daily: follows the upstream branch of every series, each separately (see below) |
| `release.yml` | on a `v<version>` tag: validation, assets, images (immutable tags), **draft** release; manual dry run ([release.md](release.md)) |
| `release-publish.yml` | when a release is published: verifies assets and digests, sets the stable moving tags |
| `image-publish.yml` | reusable: pushes images (rolling or release tags) with SBOM and provenance |

`ci.yml` and `compat.yml` are also reusable (`workflow_call` with optional `series` and `commit`
inputs; a commit needs a series). The `apply-lock` action then writes that commit into the
workspace's lock of the series before anything reads it.

## Tracking upstream

`track-upstream.yml` runs every day at 04:23 UTC. It can also be started by hand, for one series and
optionally one commit. It runs `track-series.yml` once per locked series, one series at a time, and
each series is isolated from the others:

1. `detect`: `git ls-remote` of the series branch (nothing is downloaded). If the head equals the
   lock, the run ends.
2. `ci` and `compat`: the full CI and the compatibility suite run against the candidate commit;
   the upgrade test upgrades a database from the locked commit to the candidate.
3. `promote` (only if both are green): commits the new `upstream/<series>.json` to `main` as
   `github-actions[bot]`, with the upstream compare link and the validating run in the message.
4. `report-failure` (if anything failed): opens, or comments on, the issue *Upstream tracking is
   blocked (<series>)*. The lock stays on the last good commit and the next day's run tries the new
   head again.

An upstream change to the files of the Enterprise-promotion transformations fails the build in
step 2 and blocks the lock the same way: a new, removed or changed Enterprise app record, a changed
view fragment, or a new reference to something removed. The `ci` logs show the reason. Fixing it
means reviewing the change and updating `transforms.py`
([enterprise-promotions.md](enterprise-promotions.md)). An upstream fix fails the same way when its
original text changes or upstream fixes the defect: then the fix is removed from `SPECS`
([upstream-fixes.md](upstream-fixes.md)).

Pushes made with the workflow token do not trigger other workflows; that is intended, because the
commit was validated before it was pushed. The run's `package` job holds the distribution archives
for the new commit (30 days). No release is created.

## Local development

```
scripts/test.sh                       # unit tests only (cheap, offline)
scripts/bootstrap.sh                  # work/venv, private PostgreSQL, upstream cache
scripts/test.sh tests/integration -m "not heavy and not browser"
```

Heavy and browser suites are intended for CI.
