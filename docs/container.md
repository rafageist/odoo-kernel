# Running the container image

The OCI image is the primary way to deploy odoo-kernel. It is built only from a verified
distribution archive, and follows the usual conventions of Odoo container images.

## The image

`ghcr.io/rafageist/odoo-kernel`. Choose a tag as explained in [versioning.md](versioning.md) and, in
production, pin its digest.

| Item | Value |
|---|---|
| Platform | `linux/amd64` |
| Base | `python:3.12-slim-bookworm` (Debian 12) |
| Odoo | `/opt/odoo-kernel`: the distribution, unchanged, with its `BUILD-MANIFEST.json` and `SHA256SUMS` |
| Command | `odoo` (the distribution's `odoo-bin`); default command `odoo` |
| User | `odoo`, uid/gid **101**, not root |
| Configuration | `/etc/odoo/odoo.conf` (`ODOO_RC`) |
| Data directory | `/var/lib/odoo` (volume): filestore, sessions |
| Your addons | `/mnt/extra-addons` (volume), in `addons_path` |
| Ports | `8069` (HTTP), `8072` (websocket / longpolling, only with `workers > 0`) |
| Health | `GET /web/health` returns 200 when the server is up |
| PDF reports | wkhtmltopdf 0.12.6.1 (patched Qt), checksum-pinned |
| Database | external PostgreSQL (the image contains only the client tools) |

The image's own `odoo.conf` sets `addons_path = /mnt/extra-addons`, `data_dir = /var/lib/odoo` and
`http_interface = 0.0.0.0`, plus the profile's `server_wide_modules`. An empty `/mnt/extra-addons`
only produces a warning (`invalid addons directory ... skipped`).

**If you mount your own configuration file, keep `http_interface = 0.0.0.0`.** Odoo 20 listens on
`127.0.0.1` by default, which a published port cannot reach. The server then looks healthy from
inside the container (its health check passes) but does not answer from outside. 19.0 listens on
every interface by default, so the line is harmless there.

Images exist for every supported series ([series.md](series.md)): choose the series in the tag
(`20.0-kernel`, `19.0-kernel`, …) and pin the digest ([versioning.md](versioning.md)).

## Database connection

The entrypoint reads these environment variables, unless the configuration file sets the matching
`db_*` option:

| Variable | Default | Option that overrides it |
|---|---|---|
| `HOST` | `db` | `db_host` |
| `PORT` | `5432` | `db_port` |
| `USER` | `odoo` | `db_user` |
| `PASSWORD` or `PASSWORD_FILE` (Docker secret) | `odoo` | `db_password` |
| `WAIT_FOR_POSTGRES_TIMEOUT` | `60` seconds | |

They are handed to libpq as `PGHOST`/`PGPORT`/`PGUSER`/`PGPASSWORD`, so the password is not visible
in the process list. Before starting Odoo, the entrypoint waits for PostgreSQL. The PostgreSQL role
needs `CREATEDB` if Odoo has to create databases; the role created by the official `postgres` image
has it.

Supported PostgreSQL versions: those supported by Odoo 19. CI tests 16 and 17.

## Deploy with Docker Compose

The release asset `odoo-kernel-compose-<version>.tar.gz` contains:
- `compose.yaml`: the `odoo` and `db` services, two volumes and a health check
- `.env.example`
- `config/odoo.conf`
- `addons/`

The same files are under `container/` in the source tree.

```
tar -xzf odoo-kernel-compose-<version>.tar.gz
cd odoo-kernel-compose-<version>
cp .env.example .env
```

Edit `.env`:

```
ODOO_KERNEL_IMAGE=ghcr.io/rafageist/odoo-kernel:<immutable tag>@sha256:<digest>   # from images.json
DB_PASSWORD=<a long random password>
```

Edit `config/odoo.conf`:
- Set `admin_passwd` (the master password of the database manager) to a long random value.
- Keep `list_db = False` and `proxy_mode = True` behind a reverse proxy.
- The file must be writable by uid 101 if you want Odoo to store a changed master password in it:
  `sudo chown 101:101 config/odoo.conf`, or `chmod 666` for a test setup.

Create the database once, then start:

```
docker compose up -d db
docker compose run --rm odoo odoo -d odoo -i mail --stop-after-init --without-demo 1
docker compose up -d
docker compose ps                       # odoo becomes "healthy"
```

`-i mail` is the default profile's list (`profile.init_modules` in `BUILD-MANIFEST.json`; it is
`-i base` for `kernel-core` and `kernel-strict`). Open `http://127.0.0.1:8069` and log in as
`admin` / `admin`, then **change the admin password immediately** (Settings, Users).

To serve several databases, create each one the same way and use `dbfilter`.

### Reverse proxy and TLS

Compose publishes port 8069 on `127.0.0.1` only. Put a TLS reverse proxy (nginx, Caddy, Traefik) in
front, with `proxy_mode = True`, and forward:
- `/` to `odoo:8069`
- `/websocket` to `odoo:8072` when you set `workers > 0`

Set the system parameter `web.base.url` to your public URL, and freeze it with
`web.base.url.freeze = True`. If PDF reports miss their styles, set `report.url` to
`http://127.0.0.1:8069`, so that wkhtmltopdf fetches the assets from inside the container.

### Prefork workers

For production traffic, set `workers = N` (roughly 2 × CPU + 1) and `max_cron_threads = 1` in
`odoo.conf`, publish/route port 8072 for `/websocket`, and size memory with Odoo's `limit_memory_*`
options.

## Custom and external addons

Every directory under `/mnt/extra-addons` that contains `__manifest__.py` and `__init__.py` is an
addon. In Compose, `./addons` is mounted read-only. Several repositories can be combined with a glob,
for example `addons_path = /mnt/extra-addons/*`, where each subdirectory is one repository.

After adding or changing addons:

```
docker compose run --rm odoo odoo -d odoo -i <new_addon> --stop-after-init   # install
docker compose run --rm odoo odoo -d odoo -u <addon> --stop-after-init       # update
docker compose restart odoo
```

Rules for official addons that the kernel leaves out: [external-addons.md](external-addons.md).
Writing your own: [addon-development.md](addon-development.md).

## Configuration reference

Any Odoo option can go into `odoo.conf` or be appended to the command:
`docker compose run --rm odoo odoo --help`. Useful ones:

| Option | Purpose |
|---|---|
| `admin_passwd` | master password of the database manager (required in production) |
| `list_db = False`, `dbfilter` | hide or restrict databases |
| `proxy_mode = True` | trust `X-Forwarded-*` from the reverse proxy |
| `workers`, `max_cron_threads`, `limit_*` | process model and limits |
| `smtp_server`, `smtp_port`, `smtp_user`, `smtp_password`, `smtp_ssl`, `email_from` | outgoing mail (chatter notifications) |
| `log_level`, `logfile` | logging (default: stdout, which `docker compose logs` shows) |

`server_wide_modules` is preset by the image for the profile. Do not remove `rpc` on the `kernel`
profile, or the external API stops working.

## Operations

Backups, upgrades, rollback and recovery: [operations.md](operations.md).

To check the image contents, without starting Odoo:

```
docker run --rm --entrypoint sh <image> -c 'cd /opt/odoo-kernel && sha256sum --quiet -c SHA256SUMS && echo OK'
```
