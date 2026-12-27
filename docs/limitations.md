# Limitations

- **Series:** every series with a lock in `upstream/` ([series.md](series.md)). Each upstream commit is
  validated by CI before the lock of its series moves to it (docs/build.md, *Tracking upstream*). The generator derives placeholders,
  exclusions and checks from the commit. The integration tests pin some expectations, such as no
  placeholder and the `hr_skills` auto-install, and must be reviewed when the lock moves. The lists of
  Enterprise promotions removed at build time are explicit per series, so an upstream change to them
  fails the build until it is reviewed ([enterprise-promotions.md](enterprise-promotions.md)).
- **Upstream tests of `base` and `web` are shipped but not supported as a suite.** Several reference
  test modules or addons that are not shipped (`test_convert`, `account`, `website`, …). They can be
  imported (thanks to the `http_routing` support addon), but running them unfiltered is not meaningful.
- **Browser tests need `web_tour` and `bus`.** HttpCase loads `web.assets_tests`, whose upstream tours
  import those addons. The bare kernel web client itself does not load that bundle.
- **`kernel-core` and `kernel-strict`:** the login page and public pages use Odoo's fallback CSS,
  because `web`'s frontend SCSS needs a Sass function defined in `html_editor` (upstream coupling).
  There is also no rich text editor: `fields.Html` uses `web`'s plain `HtmlField`. The default
  `kernel` has neither problem.
- **Behaviour differs from a stock database** when addons are added later: technical auto-install
  modules are not installed retroactively (see [compatibility.md](compatibility.md#auto-install-semantics-why-installed-sets-can-differ-from-stock)).
- **`kernel-strict`** needs `-c odoo-kernel.conf` and has no external API.
- **Size:** translations (≈ 73 %) and upstream tests are kept on purpose; the original
  `requirements.txt` (all 674 addons) is kept unchanged.
- **Archive bytes** depend on the zlib implementation. `tar_sha256` and `content_digest` are the
  canonical identities.
- **Demo data** is not covered by the tests (`--without-demo`).
- **Container image:**
  - `linux/amd64` only.
  - About 950 MB, because all of Odoo's Python requirements and the CJK fonts are installed.
  - Not bit-for-bit reproducible: the base image and PyPI packages are resolved at build time. The
    distribution inside it is reproducible, and each published image is pinned by its digest.
  - No `rtlcss`, so right-to-left languages get left-to-right stylesheets.
  - No Chrome, so browser tests (`HttpCase`) cannot run inside the image.
- **Upgrades** are tested within each series only:
  - between consecutive validated revisions on every tracking run
  - on demand, across longer ranges: about three months of 19.0 commits, and one month of 20.0
    commits (20.0 was added later)

  Series migrations (19.0 to 20.0) are out of scope.
- **20.0 warns about `markdown2`** at startup: `mail` imports it as optional, and upstream does not
  list it as a requirement. Install it in a derived image or virtualenv if you need markdown
  rendering in Discuss ([series.md](series.md)).
- **Not covered:** platforms other than Linux; Python versions other than 3.12 for running Odoo
  (the generator itself runs on 3.10+); PostgreSQL versions other than 16, 17 (CI) and 18 (local).
- **Resolved item:** the SCSS warning (`rgba($color, $alpha)` must be a color) came from
  `web.assets_frontend` without `html_editor`; see [profiles.md](profiles.md#kernel-stable-default).
