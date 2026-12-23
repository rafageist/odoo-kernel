# Profiles

A profile is a JSON file (`src/odoo_kernel/profiles/<name>.json`, or any path given to `--profile`).

```json
{
  "name": "kernel",
  "status": "stable",                  // stable | experimental
  "default": true,
  "description": "...",
  "addons": ["base", "web", "rpc", "..."],  // installed on a fresh database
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

The build also works out **`init_modules`**: the smallest `-i` list that makes a fresh database
install exactly `addons`, with auto-install doing the rest. It then checks that the shipped set would
not auto-install anything else. The list is recorded in `BUILD-MANIFEST.json` (`profile.init_modules`)
and in `KERNEL-NOTICE.md`.

| Profile | Status | Create a database with | Installed |
|---|---|---|---|
| `kernel` | stable, default | `-i mail` | `base`, `web`, `rpc`, `bus`, `base_setup`, `web_tour`, `iap`, `html_editor`, `mail` |
| `kernel-core` | experimental | `-i base` | `base`, `web`, `rpc` |
| `kernel-strict` | experimental | `-i base`, run with `-c odoo-kernel.conf` | `base`, `web` |

All three ship `http_routing` as a support addon, plus the four category placeholders.

## `kernel` (stable, default)

The framework plus the generic services that most applications built on Odoo use:

- **`mail`**: chatter (`mail.thread`), followers, activities, Discuss, email templates and the mail gateway
- **`html_editor`**: the rich-text editor behind `fields.Html`
- **`iap`**: in-app purchase services; `html_editor` imports it in Python
- **`bus`**: websocket and live notifications
- **`base_setup`**: general Settings
- **`web_tour`**: tours
- **`rpc`**: external API: `/json/2` (API keys), `/xmlrpc/2`, `/jsonrpc` (the last two deprecated upstream)

Server-wide modules are `base,rpc,web`, Odoo's default, so no configuration is needed. A fresh
database installs 8 of the 9 modules through auto-install; `mail` is not auto-install, hence `-i mail`.

Why these addons and not only `base, web, rpc`: `web`'s frontend SCSS
(`web/static/src/scss/bootstrap_review_frontend.scss`) calls the Sass function `increase-contrast()`.
That function is defined only in `html_editor` (`html_editor.variables.scss`). Without `html_editor`,
the `web.assets_frontend` bundle (login page, public pages) fails to compile. `html_editor` imports
`mail` and `iap` at module level, so the smallest correct set that includes it is this profile.
Stock Odoo hides the coupling because `html_editor` is auto-installed there.

## `kernel-core` (experimental)

`base`, `web`, `rpc`: the smallest set with the external API. It is experimental because of the
upstream defect above: the login page and public pages get Odoo's fallback "CSS error" stylesheet.
The backend web client, the report bundles and the API work.

## `kernel-strict` (experimental)

`base`, `web`, with server-wide modules `base,web`. You **must** run with `-c odoo-kernel.conf` (or
`--load base,web`). Otherwise Odoo logs `ERROR Failed to load server-wide module rpc`, because `rpc`
is in its built-in default list.

- No external API: `/xmlrpc*` return 404.
- `/json/2/...` is caught by `web`'s generic `/json/<path>` route, which needs a web session and
  redirects to `/web/login` (303).
- Same frontend CSS defect as `kernel-core`.

## Support addons

Support addons exist for compatibility, not features. Today there is one:

**`http_routing`** (334 KB): `web/tests/test_reports.py` imports `odoo.addons.http_routing` at module
level. With `--test-enable`, Odoo imports the tests of every module installed during the run. A
fresh database created in the same command as the tests (`odoo-bin -d new -i my_addon --test-enable`,
the usual CI pattern) would therefore fail to load the registry without it.

It appears in Apps as an uninstalled official module and can be installed normally.

## Not part of any profile

These are installed automatically on a stock fresh database, but are absent from every profile:
`api_doc`, `auth_passkey`, `auth_totp` (two-factor authentication), `base_import` (CSV/XLSX import),
`base_import_module`, `web_unsplash`. In `kernel-core` and `kernel-strict` the `kernel` extras are
missing too.

Supply them from an external addons path when needed (`odoo-kernel stage`). See [compatibility.md](compatibility.md).
