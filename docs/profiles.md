# Profiles

A profile is a JSON file (`src/odoo_kernel/profiles/<name>.json`, or any path given to `--profile`).

```json
{
  "name": "kernel",
  "status": "stable",                  // stable | experimental
  "default": true,
  "description": "...",
  "addons": ["base", "web", "rpc"],    // installed on a fresh database (via auto_install)
  "support_addons": ["http_routing"],  // shipped verbatim, NOT installed by default
  "support_reason": {"http_routing": "..."},
  "server_wide_modules": ["base", "rpc", "web"]
}
```

Build-time rules:
- `addons` must be closed under manifest `depends`.
- `addons` ∪ `support_addons` must be closed too.
- Support addons may not be `auto_install`: they would be installed.
- `server_wide_modules` ⊆ `addons`.
- Every license must be `LGPL-3`.

## `kernel` (stable, default)

| | |
|---|---|
| Installed on a fresh database | `base`, `web`, `rpc` |
| Support addon | `http_routing` |
| Server-wide modules | `base,rpc,web`, which is Odoo's default, so no configuration is needed |
| External API | `/json/2` (API keys), `/xmlrpc/2`, `/jsonrpc` (the last two deprecated upstream) |

## `kernel-strict` (experimental)

| | |
|---|---|
| Installed on a fresh database | `base`, `web` |
| Support addon | `http_routing` |
| Server-wide modules | `base,web`. You **must** run with `-c odoo-kernel.conf` (or `--load base,web`). Otherwise Odoo logs `ERROR Failed to load server-wide module rpc`, because `rpc` is in its built-in default list. |
| External API | none: `/xmlrpc*` return 404 |

Without `rpc`, `/json/2/...` is caught by `web`'s generic `/json/<path>` route (the web client's
JSON views). That route needs a web session and redirects to `/web/login` (303).

Why experimental: it depends on a non-default configuration, and it removes the only external API.

## Support addons

Support addons exist for compatibility, not features. Today there is one:

**`http_routing`** (334 KB): `web/tests/test_reports.py` imports `odoo.addons.http_routing` at module
level. With `--test-enable`, Odoo imports the tests of every module installed during the run. A
fresh database created in the same command as the tests (`odoo-bin -d new -i my_addon --test-enable`,
the usual CI pattern) would therefore fail to load the registry without it.

It appears in Apps as an uninstalled official module and can be installed normally.

## Not part of any profile

These are installed automatically on a stock fresh database, but are absent from the kernel:

| Addon | Feature |
|---|---|
| `api_doc` | API documentation |
| `auth_passkey` | passkeys |
| `auth_totp` | two-factor authentication |
| `base_import` | CSV/XLSX import UI |
| `base_import_module` | zip module import |
| `base_setup` | general Settings |
| `bus` | websocket, live notifications |
| `html_editor` | rich text editor |
| `iap` | in-app purchase services |
| `web_tour` | tours |
| `web_unsplash` | Unsplash images |

Supply them from an external addons path when needed (`odoo-kernel stage`). See [compatibility.md](compatibility.md).
