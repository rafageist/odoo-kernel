# Adding official Odoo addons

The kernel physically leaves out most official addons, for example `contacts`, `project`, `hr`,
`account`, `stock` and `website`. You can add any of them later, through the addons path, under one
condition: **they must come from exactly the same upstream commit as your distribution.** The
commit is in the distribution's `BUILD-MANIFEST.json` (`upstream.commit`), also published as the
release asset `odoo-kernel-<id>.BUILD-MANIFEST.json`.

## Recommended: `odoo-kernel stage`

The generator copies the requested addons from that commit, verbatim. It includes everything they
need, which the manifests do not always declare (see [compatibility.md](compatibility.md)):
- their declared dependencies
- addons they import in Python without declaring them
- addons whose module records their data refers to (copied, not installed)

Requirements: Python 3.10+, `git`, network access to github.com. The first run downloads one Odoo
commit, about 250 MB, into the cache directory.

```
python3 -m venv ~/odoo-kernel-tool
~/odoo-kernel-tool/bin/pip install odoo_kernel-<version>-py3-none-any.whl     # release asset

# layout for the Compose example: one subdirectory per source, addons_path = /mnt/extra-addons/*
~/odoo-kernel-tool/bin/odoo-kernel --cache ~/.cache/odoo-kernel \
    stage odoo-kernel-<id>.BUILD-MANIFEST.json addons/official project contacts
~/odoo-kernel-tool/bin/odoo-kernel check-path odoo-kernel-<id>.BUILD-MANIFEST.json addons/official addons/custom
```

`stage` prints what it copied and why. `check-path` must report `"ok": true`.

Then, in `config/odoo.conf`, set:

```
addons_path = /mnt/extra-addons/*
```

and install:

```
docker compose run --rm odoo odoo -d odoo -i project,contacts --stop-after-init
docker compose restart odoo
```

## Rules

- **Same commit.** When the distribution changes (upgrade or rollback), stage the addons again for
  the new manifest: `rm -rf addons/official`, then the `stage` command above with the new
  `BUILD-MANIFEST.json`. Running official addons from another commit is unsupported and can break
  data in subtle ways.
- **No shadowing.** Never put an addon named like a shipped one (`base`, `web`, `rpc`, `mail`,
  `html_editor`, …, see the manifest's `addons`) into the addons path: Odoo would load your copy
  instead of the kernel's. `check-path` reports this as an error.
- **Reserved names.** Addon names starting with `kernel_category_` belong to the generator.
- **Licenses.** Odoo Community addons are LGPL-3. Enterprise addons are not part of the Community
  repository; they are outside the scope of odoo-kernel.

## Without the generator

You can copy addons from a checkout of `https://github.com/odoo/odoo` **at the distribution's
commit**:

```
git clone --filter=blob:none --no-checkout https://github.com/odoo/odoo.git
cd odoo
git sparse-checkout set addons/project
git checkout <commit>
```

You then have to resolve the dependencies yourself, including the undeclared ones listed in
[compatibility.md](compatibility.md). This is error-prone, which is why `stage` exists.

## What gets installed

Installing an official addon into an existing kernel database installs its dependencies, plus the
auto-install modules that it triggers (Odoo's rule for existing databases). Stock technical modules
such as `auth_totp` or `base_import` are **not** installed by this rule, because their dependencies
were already installed. Install them explicitly if you want them:

```
docker compose run --rm odoo odoo -d odoo -i auth_totp,base_import --stop-after-init
```

Stage them first: they are official addons like any other.
