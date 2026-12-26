# Installing from the source archive

Use this when you cannot run containers. You need only the release archive of one distribution: no
Odoo repository, no generator. The commands below are the ones the CI job *Install from the release
archive* runs in a clean `python:3.12-slim-bookworm` container.

## Requirements

- Linux; tested on Debian 12 with Python 3.12, which is what CI tests
- PostgreSQL reachable from the host (13 or later for 19.0, 16 or later for 20.0; CI tests 16 and 17), and a role
  allowed to create databases
- Build tools and headers to compile some of Odoo's Python requirements
- For PDF reports: wkhtmltopdf 0.12.6.1 with patched Qt (packages at
  `github.com/wkhtmltopdf/packaging/releases`)

## 1. Download and verify

From the GitHub release `v<version>`, download for your series and profile:
- `odoo-kernel-<series>-<version>-<profile>-<date>-<sha12>.tar.gz`
- the same name with `.tar.gz.sha256`
- optionally `SHA256SUMS`

The archive unpacks into a directory named after its distribution id,
`odoo-kernel-<series>-<profile>-<date>-<sha12>` ([versioning.md](versioning.md)).

```
sha256sum -c odoo-kernel-*.tar.gz.sha256
```

## 2. Install

As root (Debian/Ubuntu package names):

```
apt-get install -y --no-install-recommends build-essential libpq-dev libldap2-dev libsasl2-dev postgresql-client
tar -xzf odoo-kernel-*.tar.gz -C /opt
DIST="$(ls -d /opt/odoo-kernel-*/)"
(cd "$DIST" && sha256sum --quiet -c SHA256SUMS)       # every file of the distribution is intact
python3 -m venv /opt/odoo-venv
/opt/odoo-venv/bin/pip install --no-cache-dir -r "$DIST/requirements.txt"
useradd --system --create-home --home-dir /var/lib/odoo odoo
```

`requirements.txt` is Odoo's own, unchanged; it covers every official addon, not only the kernel's.

## 3. Configure

Create `/etc/odoo.conf`, owned by the `odoo` user and not readable by others:

```
[options]
db_host = <postgres host>
db_user = odoo
db_password = <password>
data_dir = /var/lib/odoo
admin_passwd = <long random master password>
list_db = False
; addons_path = /srv/odoo-addons        ; your addons and external official addons
; proxy_mode = True                     ; behind a reverse proxy
```

For `kernel-strict`, also add the line `server_wide_modules = base,web` (it is in the distribution's
`odoo-kernel.conf`).

## 4. Create the database

The modules to install are listed in the distribution's manifest (`profile.init_modules`): `mail`
for `kernel`, `base` for the two experimental profiles.

```
INIT="$(python3 -c "import json,sys; print(','.join(json.load(open(sys.argv[1]))['profile']['init_modules']))" "$DIST/BUILD-MANIFEST.json")"
runuser -u odoo -- /opt/odoo-venv/bin/python "$DIST/odoo-bin" -c /etc/odoo.conf -d odoo -i "$INIT" --stop-after-init --without-demo 1
```

## 5. Run

```
runuser -u odoo -- /opt/odoo-venv/bin/python "$DIST/odoo-bin" -c /etc/odoo.conf -d odoo --db-filter '^odoo$'
```

Check `curl -fsS http://127.0.0.1:8069/web/health`, then log in as `admin` / `admin` and change
that password at once.

For a service, create a systemd unit with `User=odoo` and the `ExecStart` line above, behind a TLS
reverse proxy (see [container.md](container.md#reverse-proxy-and-tls) for the proxy settings, which
are the same).

Backups, upgrades and rollback: [operations.md](operations.md). Keep each distribution in its own
directory and virtualenv, so that a rollback only means switching back.
