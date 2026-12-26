# Release process (maintainers)

Releases are cut from `main`, with every locked series at the commit of its lock
(`upstream/<series>.json`) at that moment. One tag releases all series: three profiles per series,
each as an archive and an image.

## 1. Dry run

Actions → *release* → *Run workflow* on `main`, with *dry_run* checked. It runs:
- the full CI: builds twice and compares, integration, upgrade test, installation from the archive,
  image build and Compose deployment test
- the compatibility suite
- the assembly of every asset

It pushes nothing. The assets are in the run's `release-assets` artifact.

## 2. Review

- Read `RELEASE-NOTES.md` and check `SHA256SUMS` in the artifact.
- Review the release-readiness report (`docs/reports/`) and its acceptance criteria.
- Update `CHANGELOG.md`: replace `(unreleased)` with the date, `## 0.1.0 (YYYY-MM-DD)`. Make sure
  `pyproject.toml` and `src/odoo_kernel/__init__.py` carry the version.

## 3. Tag

```
git tag -a v0.1.0 -m "odoo-kernel 0.1.0"
git push origin v0.1.0
```

The *release* workflow then:
1. checks the tag, the versions and the dated CHANGELOG entry, and that no release exists yet
2. runs the full validation again
3. pushes the images with their **immutable** tags only (an existing tag makes it fail)
4. creates a **draft** GitHub release with every asset, `images.json` (digests) and `SHA256SUMS`

Nothing is announced yet. `latest` and the other moving tags still point at the previous release.

## 4. Publish

Review the draft, then publish it in the GitHub UI. *release-publish* then:
- checks the assets against `SHA256SUMS`
- checks that every digest in `images.json` exists
- points the moving tags at those digests: `<version>-<series>-<profile>`, `<series>-<profile>`,
  `<series>`, and `latest` for the default profile of the newest series

## If something fails

- **Before publishing:** delete the draft and the tag (`git push --delete origin v0.1.0`), fix, and
  release a new patch version. Immutable image tags already pushed stay in the registry unused.
  Never reuse them; the workflow refuses anyway.
- **After publishing:** release a new patch version. Do not edit published assets.

## Rolling images

The daily *track-upstream* workflow pushes rolling images only when the repository variable
`PUBLISH_ROLLING_IMAGES` is `true` (Settings → Secrets and variables → Actions → Variables).

GHCR creates the package on the first push. Check its visibility (public) and its link to this
repository under the repository's *Packages*.
