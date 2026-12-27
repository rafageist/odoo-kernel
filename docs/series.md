# Odoo series

odoo-kernel builds every supported Odoo series from one `main` branch. The generator is the same for
all of them; only the upstream lock differs.

## Supported series

A series is supported when it has a lock in [`upstream/`](../upstream): `upstream/<series>.json`, with
the upstream repository, the branch (equal to the series) and the exact commit. That directory is the
single source of truth:

- `odoo-kernel series` lists the locked series, oldest first. CI, the compatibility suite, the daily
  tracking and the release all take their series list from it.
- The newest locked series is the default of the command line (`--series`, env
  `ODOO_KERNEL_SERIES`) and the one that receives the `latest` image tag.

Every series ships the same three profiles. The build checks each profile against the series it
builds (closure, licenses, server-wide modules) and fails with a clear message if Odoo moved
something.

**Policy:** a series is supported as long as Odoo supports it, which is the three most recent major
versions. When a series leaves Odoo's support, its lock is removed in a minor release. Its published
archives and images stay available, unchanged, but they receive no new builds.

## What is validated, per series

Everything in [build.md](build.md) runs once per series:
- builds and reproducibility
- integration on PostgreSQL 16 and 17
- the browser smoke test
- the upgrade test from the previous lock **of the same series**
- installation from the archive
- the images
- the compatibility suite

Each series is tracked separately, and a failing candidate in one series never blocks the others.

Upgrades between series (19.0 to 20.0) are database migrations. odoo-kernel does not provide them
([operations.md](operations.md)).

## Adding or retiring a series

To add a series:
1. Add `upstream/<series>.json` with the head commit of the upstream branch.
2. Add the series to `SPECS` in `src/odoo_kernel/transforms.py`: the explicit list of Enterprise app
   records to remove and to preserve, after checking references across all Community addons of the
   series ([enterprise-promotions.md](enterprise-promotions.md)), and the fixes of upstream defects
   the series needs ([upstream-fixes.md](upstream-fixes.md)). Without it the build refuses the series.
3. Push. CI validates the new series with everything above.
4. If something fails, adapt the tests, never Odoo (beyond the declared promotion removals and upstream fixes). Test addons that use APIs that changed between
   series live in `tests/fixtures/addons-<series>/`; the series-independent ones live in
   `tests/fixtures/addons/`.

To retire a series, delete its lock, its `tests/fixtures/addons-<series>/` directory and its entry in
`transforms.SPECS`.

## Differences found between 19.0 and 20.0

These are Odoo changes, shipped unchanged. They affect custom addons, integrations and configuration
files written for 19.0:

| Topic | 19.0 | 20.0 |
|---|---|---|
| PDF rendering | in `base` | in the `auto_install` addon `base_report_wkhtmltox`, which every profile installs on 20.0 (`series_addons`, [profiles.md](profiles.md#series-addons)) |
| Default `http_interface` | `0.0.0.0` | `127.0.0.1`. Containers must set `http_interface = 0.0.0.0`, as the image's default configuration and the Compose example do. |
| Access rights | `ir.model.access` (CSV) plus `ir.rule` (record rules) | a single `ir.access` model: `ir.access.csv` with `operation` (for example `cru`) and an optional `domain` |
| Attachment content over RPC | field `datas` (base64) | `datas` removed; use `raw` (base64 on write) |
| Binary field values read over RPC | base64 string | `{'content': <base64>, 'size': n, 'filename'?: name}` |
| `attachment.raw` in server code | `bytes` | a `BinaryValue` (bytes in `.content`) |
| System parameters in code and over RPC | `ir.config_parameter.set_param` / `get_param` | typed methods: `set_str`, `get_str`, `set_int`, `get_int`, `set_bool`, `get_bool`, `set_float`, `get_float` |
| API keys for JSON-2 and RPC | a key without scope works everywhere | the key needs the scope `rpc` |
| Python | 3.10 to 3.14 | 3.12 to 3.14 |
| PostgreSQL | 13 or later | 16 or later |
| Optional `markdown2` | not used | `mail` warns at startup when it is missing; upstream lists it neither in `requirements.txt` nor in `debian/control` |

Module versions without a series prefix (`1.0.0`) are accepted by every series: Odoo adds its own
prefix. A version with another series' prefix (`19.0.1.0.0` on 20.0) marks the module not installable.
