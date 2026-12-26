# Developing addons for odoo-kernel

A kernel distribution is Odoo itself, unchanged: you write ordinary Odoo 19 addons. The difference
is that only the profile's addons exist on disk, so an addon must not rely on anything it does not
declare.

## Rules

1. **Declare every dependency** in `depends`. That includes the addons you import in Python, the
   ones whose XML ids you reference, and the ones whose views or assets you extend. A stock Odoo
   tree hides missing declarations because everything is on disk; the kernel does not.
2. **Depend on profile addons explicitly**, even when they are installed anyway. Use `mail` for the
   chatter, `html_editor` for rich text, and `web_tour` and `bus` for browser tests. Then your addon
   also works on `kernel-core` once those are supplied, and the dependency is visible.
3. **Official addons** that the profile lacks (for example `contacts` or `product`) must be staged
   from the same commit ([external-addons.md](external-addons.md)).
4. **Do not name** an addon like a shipped or official one, and do not use the `kernel_category_`
   prefix.
5. **Python packages** your addon needs beyond Odoo's `requirements.txt` must be installed in the
   image or virtualenv. Build a derived image:
   ```
   FROM ghcr.io/rafageist/odoo-kernel:<tag>@sha256:<digest>
   USER root
   RUN pip install --no-cache-dir <package>==<version>
   USER odoo
   ```
   Odoo's own code in `/opt/odoo-kernel` must stay unchanged; check it with `sha256sum -c SHA256SUMS`.

## Skeleton

```
my_addon/
  __init__.py                 from . import models
  __manifest__.py             {'name': 'My Addon', 'version': '20.0.1.0.0', 'depends': ['mail'],
                               'data': ['security/ir.access.csv', 'views/my_views.xml'],
                               'license': 'LGPL-3'}
  models/__init__.py
  models/my_model.py          class MyModel(models.Model): _name = 'my.model'; _inherit = ['mail.thread']
  security/ir.access.csv      (19.0: ir.model.access.csv, plus ir.rule records)
  views/my_views.xml
  tests/__init__.py
  tests/test_my_model.py
```

The image provides `odoo scaffold`:
`docker run --rm -v "$PWD:/w" --entrypoint odoo <image> scaffold my_addon /w`.

Use the series prefix of the distribution you deploy in `version` (`20.0.x.y.z` on 20.0); a version
with another series' prefix marks the addon not installable. Odoo 20 changed several APIs that addons
and integrations use, such as access rights, attachments and binary values over RPC
([series.md](series.md#differences-found-between-190-and-200)).

The repository's fixtures `tests/fixtures/addons-19.0/kernel_demo` and `tests/fixtures/addons-20.0/kernel_demo`
are complete examples: a model, security groups, access rights with record rules (19.0) or domains
(20.0), views, a menu and tests. They are installed and tested on every CI run.

## Running your tests

In a throwaway database, in one command (the usual CI pattern):

```
docker compose run --rm odoo odoo -d test_my_addon -i mail,my_addon \
    --test-enable --test-tags /my_addon --stop-after-init --without-demo 1
```

- The output ends with `0 failed, 0 error(s) of N tests`.
- Put `mail` first for the `kernel` profile (`profile.init_modules`), so that the database is
  created like a production one.
- Drop the database afterwards:
  `docker compose exec db dropdb -U odoo test_my_addon`.

Browser tests (`HttpCase.browser_js`, tours) need a Chrome or Chromium binary, which the image does
not include, and the addon must depend on `web_tour` and `bus` ([compatibility.md](compatibility.md)).

## Upgrading your addon

Bump `version` in the manifest and add migration scripts under `migrations/<version>/`, as usual in
Odoo. Then follow [operations.md](operations.md): back up, then run
`-u my_addon` (or `-u all` when the distribution changed too).
