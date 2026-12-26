# Versioning

Three independent coordinates identify what you run:

| Coordinate | Example | Where it is defined |
|---|---|---|
| **Generator version** | `0.1.0` | SemVer of odoo-kernel (`pyproject.toml`); git tag `v0.1.0` |
| **Upstream revision** | Odoo series (`19.0`, `20.0`) at one exact commit | `upstream/<series>.json`, one lock per supported series (never a branch name); see [series.md](series.md) |
| **Profile** | `kernel`, `kernel-core`, `kernel-strict` | `src/odoo_kernel/profiles/*.json` |

The generator version changes when the tool, the profiles or the packaging change. The upstream
revision changes when the daily tracking workflow validates a new Odoo commit. Neither implies the
other.

## Distribution id

Each archive and image carries one id, recorded in its `BUILD-MANIFEST.json`
(`distribution.name`):

```
odoo-kernel-<series>-<profile>-<upstream commit date YYYYMMDD>-<first 12 hex digits of the commit>
odoo-kernel-20.0-kernel-20261226-<sha12>
```

The same id always means the same upstream content and the same generated files. The generator
version that produced it is in `generator.version`.

In a GitHub release, the archive and its companion files are named with the generator version right
after the series, the same order as the image tags. The archive inside is unchanged:

```
odoo-kernel-<series>-<version>-<profile>-<date YYYYMMDD>-<sha12>.tar.gz
odoo-kernel-20.0-0.2.0-kernel-20261226-<sha12>.tar.gz
```

## Generator versions (SemVer)

- **MAJOR**: incompatible changes for operators, for example the image layout, the configuration
  conventions, the manifest schema (`odoo-kernel/build-manifest/v1`) or a removed profile.
- **MINOR**: compatible additions, for example a new profile, a new Odoo series or new assets.
- **PATCH**: fixes without new behaviour.

Before 1.0.0, minor versions may also contain incompatible changes; they are listed in `CHANGELOG.md`.

## Container image tags

Image: `ghcr.io/rafageist/odoo-kernel`

| Kind | Tag | Mutable? |
|---|---|---|
| Stable release | `<series>-<version>-<profile>-<date>-<sha12>`, e.g. `20.0-0.2.0-kernel-20261226-<sha12>` | **never** |
| Stable, latest revision of a release line | `<series>-<version>-<profile>`, e.g. `20.0-0.2.0-kernel` | moves on re-release of that version line |
| Stable, latest release | `<series>-<profile>`, e.g. `20.0-kernel`; default profile also `<series>` (`19.0`, `20.0`); `latest` only for the default profile of the **newest** series | moves with every release |
| Rolling validated build | `rolling-<series>-<profile>-<date>-<sha12>-g<generator commit>` | **never** |
| Rolling, latest validated build | `rolling-<series>-<profile>`, e.g. `rolling-20.0-kernel` | moves daily |

- **Stable** images come from a reviewed GitHub release of the generator (tag `v<version>`).
- **Rolling** images come from the daily upstream tracking: the upstream commit passed the full
  validation, but no release review took place. They never carry a SemVer prefix or `latest`.
- Immutable tags are never overwritten: the publishing workflow refuses to push a tag that exists.
- The moving stable tags are set only when a maintainer publishes the reviewed release.

## Pin deployments to a digest

A tag is a name; a digest (`sha256:…`) is the content. For production, pin the digest, which the
registry can never change. Keep the immutable tag next to it, because it is readable:

```
ghcr.io/rafageist/odoo-kernel:20.0-0.2.0-kernel-20261226-<sha12>@sha256:<digest>
```

When both are given, Docker pulls by digest and ignores the tag.

Where to find the digest:
- **Release assets:** `images.json` lists, per profile, `image`, `tag`, `digest` and `pinned` (the
  line above). It is covered by the release's `SHA256SUMS`.
- **Registry:** `docker buildx imagetools inspect ghcr.io/rafageist/odoo-kernel:<tag>` prints
  `Digest:`.
- **Running image:** `docker image inspect --format '{{index .RepoDigests 0}}' <image>`.

In Compose, set `ODOO_KERNEL_IMAGE=<image>:<tag>@sha256:<digest>` in `.env`. To upgrade, change that
line on purpose (docs/operations.md).

What the image contains can be checked offline:

```
docker run --rm --entrypoint sh <image> -c 'cd /opt/odoo-kernel && sha256sum --quiet -c SHA256SUMS && cat BUILD-MANIFEST.json' | head
```

The images also carry an SBOM and build provenance attestations, created by BuildKit at push time.

## Release assets

A GitHub release `v<version>` contains:

| Asset | Content |
|---|---|
| `odoo-kernel-<id>.tar.gz` | the distribution, per profile (deterministic archive) |
| `odoo-kernel-<id>.tar.gz.sha256` | its checksum |
| `odoo-kernel-<id>.BUILD-MANIFEST.json` | its build manifest: commit, addons, every file's sha256 |
| `odoo-kernel-<id>.json` | archive descriptor: tar and tar.gz digests, content digest |
| `odoo-kernel-compose-<version>.tar.gz` | the Compose example (deterministic archive) |
| `odoo_kernel-<version>.tar.gz`, `odoo_kernel-<version>-py3-none-any.whl` | the generator itself |
| `images.json` | image references and digests, per profile |
| `RELEASE-NOTES.md`, `SHA256SUMS` | notes; checksums of every asset |

Rolling builds have no GitHub release. Their archives are kept as workflow artifacts for 30 days, and
their images are in GHCR under `rolling-*` tags.
