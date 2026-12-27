# Operations: backup, upgrade, rollback, recovery

An Odoo database consists of **two parts that must always be saved and restored together**:
1. the PostgreSQL database
2. its filestore, `<data_dir>/filestore/<database>`, which holds attachments and images

The examples use the Compose deployment of [container.md](container.md), with database `odoo`. With
the source archive ([install.md](install.md)), run the same `pg_dump`, `pg_restore` and `tar`
commands on the host.

## Backup

```
mkdir -p backups && cd backups
docker compose exec -T db pg_dump -U odoo -Fc odoo > odoo-$(date +%F).dump
docker compose run --rm -T --entrypoint tar odoo -C /var/lib/odoo/filestore/odoo -czf - . > odoo-$(date +%F)-filestore.tgz
```

- Run it while Odoo is running: `pg_dump` takes a consistent snapshot. A file attached during the
  dump may be in the filestore but not in the database, which is harmless.
- Copy the files off the host, and test restores regularly (below).
- Also keep `config/odoo.conf`, `.env` (image reference with digest) and your `addons/`.
- The database manager (`/web/database/manager`) can also create a zip containing both parts. It is
  disabled with `list_db = False`, and the command-line method is preferred for large databases.

## Restore (recovery)

To restore a backup as database `odoo_restored` (or as `odoo` after dropping it):

```
docker compose exec -T db createdb -U odoo odoo_restored
docker compose exec -T db pg_restore -U odoo --no-owner -d odoo_restored < odoo-<date>.dump
docker compose run --rm -T --entrypoint sh odoo -c \
  'mkdir -p /var/lib/odoo/filestore/odoo_restored && tar -xzf - -C /var/lib/odoo/filestore/odoo_restored' \
  < odoo-<date>-filestore.tgz
```

Then point `dbfilter` (or the users' URL) at the restored database. When restoring a copy next to
production, neutralize it before starting it: disable outgoing mail servers and scheduled actions.

To recover from a lost host:
1. Deploy the same image digest and configuration.
2. Restore the latest backup as above.
3. Start Odoo.

## Upgrade

An upgrade replaces the distribution (a new image digest, or a new archive) and then updates the
database schema and data with `-u all`. Upgrades are supported **within one Odoo series** (for
example 20.0 to a newer 20.0):
- to a newer upstream revision (rolling or stable image)
- to a newer generator version of the same series

Moving to another Odoo series (for example 19.0 to 20.0) is a database migration, which neither
Odoo Community nor odoo-kernel provides.

A database created with 0.2.0 or earlier needs a **one-time migration** after its first `-u all` with
0.3.0 or later. The migration removes the Odoo Enterprise app records that newer distributions no
longer ship, because Odoo's update does not delete module records. Run the script that every
distribution ships, `odoo-kernel-migrations/remove-enterprise-promotions.py`, once, as described in
[enterprise-promotions.md](enterprise-promotions.md#existing-databases-one-time-migration).

Every upstream revision accepted by the tracking workflow passed an automated upgrade test. It starts
from the previous revision, with users, records, a filestore attachment, a chatter message, a custom
addon and official addons (`contacts`, `project`, `calendar`). After `-u all` everything is checked
again, and the rollback below is exercised as well.

Procedure:

1. **Read the release notes** of the target, and update your external official addons to the target's
   upstream commit ([external-addons.md](external-addons.md)). Official addons must always match the
   distribution's commit.
2. **Back up** (above). Do not skip this: it is your rollback.
3. **Stop Odoo**, keeping the database running:
   ```
   docker compose stop odoo
   ```
4. **Change the image** in `.env`: `ODOO_KERNEL_IMAGE=<new tag>@sha256:<new digest>`.
5. **Update the database:**
   ```
   docker compose run --rm odoo odoo -d odoo -u all --stop-after-init
   ```
   It must end without `ERROR` lines and with exit code 0.
6. **Start and check:**
   ```
   docker compose up -d
   ```
   Then check `docker compose ps` (healthy), log in, and open a few records.

With the source archive, the procedure is the same: install the new archive next to the old one in
its own virtualenv ([install.md](install.md)), stop the service, run `odoo-bin -c <conf> -d <db>
-u all --stop-after-init` with the new tree, and start the service on the new tree.

## Rollback

`-u all` changes the database, so after an upgrade the old distribution must not be pointed at the
upgraded database. A rollback always goes back to the backup:

1. `docker compose stop odoo`
2. Put the previous `ODOO_KERNEL_IMAGE` (digest) back into `.env`.
3. Restore the backup taken in step 2 of the upgrade (above), into the original database name. Drop
   the upgraded one first, or restore under a new name and switch `dbfilter`:
   ```
   docker compose exec -T db dropdb -U odoo odoo
   ```
   Remove the upgraded filestore:
   ```
   docker compose run --rm --entrypoint rm odoo -rf /var/lib/odoo/filestore/odoo
   ```
   Then restore as described in *Restore*, using the name `odoo` instead of `odoo_restored`.
4. `docker compose up -d`

Data entered between the backup and the rollback is lost. Keep the upgrade window short, or keep the
system read-only during it.

## Routine checks

- `docker compose ps`: both services healthy
- `docker compose logs --since 24h odoo | grep -E ' (ERROR|CRITICAL) '`
- Disk usage of the `odoo-data` and `db-data` volumes
- A restore test, at least monthly
