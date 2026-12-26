"""Version identifiers (see docs/versioning.md).

Three independent coordinates:
- generator version: SemVer of this tool (pyproject / __version__), git tag v<version>
- upstream revision: Odoo series + commit (upstream/<series>.json, one lock per supported series)
- profile: kernel, kernel-core, kernel-strict

distribution id  odoo-kernel-<series>-<profile>-<upstream date>-<sha12>       (BUILD-MANIFEST.json)

image tags (ghcr.io/<owner>/odoo-kernel)
  stable, immutable   <version>-<series>-<profile>-<date>-<sha12>
  stable, moving      <version>-<series>-<profile>, <series>-<profile>; default profile also <series>,
                      and 'latest' for the default profile of the newest series only
  rolling, immutable  rolling-<series>-<profile>-<date>-<sha12>-g<generator commit 7>
  rolling, moving     rolling-<series>-<profile>
"""
from __future__ import annotations

import re

SEMVER = re.compile(r'(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)')
DIST = re.compile(r'odoo-kernel-(?P<series>\d+\.\d+)-(?P<profile>[a-z][a-z0-9-]*)-(?P<date>\d{8})-(?P<sha>[0-9a-f]{12})')


def parse_distribution(name: str) -> dict:
    m = DIST.fullmatch(name)
    if not m:
        raise ValueError(f'not a distribution id: {name!r}')
    return m.groupdict()


def image_tags(dist_name: str, mode: str, *, version: str | None = None, generator_commit: str | None = None,
               default_profile: bool = False, newest_series: bool = True) -> dict:
    """{'immutable': tag, 'moving': [tags]} for one distribution."""
    d = parse_distribution(dist_name)
    core = dist_name.removeprefix('odoo-kernel-')
    sp = f"{d['series']}-{d['profile']}"
    if mode == 'release':
        if not version or not SEMVER.fullmatch(version):
            raise ValueError(f'release needs a SemVer version, got {version!r}')
        moving = [f'{version}-{sp}', sp]
        if default_profile:
            moving += [d['series']] + (['latest'] if newest_series else [])
        return {'immutable': f'{version}-{core}', 'moving': moving}
    if mode == 'rolling':
        if not generator_commit or not re.fullmatch(r'[0-9a-f]{7,40}', generator_commit):
            raise ValueError(f'rolling needs the generator commit, got {generator_commit!r}')
        return {'immutable': f'rolling-{core}-g{generator_commit[:7]}', 'moving': [f'rolling-{sp}']}
    raise ValueError(f'unknown mode {mode!r}')
