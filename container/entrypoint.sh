#!/bin/sh
# Entrypoint of the odoo-kernel image.
#
# Database settings: a value set in the configuration file ($ODOO_RC) wins; otherwise the
# environment variables HOST (default db), PORT (5432), USER (odoo) and PASSWORD (odoo) or
# PASSWORD_FILE are used. They are passed to libpq as PGHOST/PGPORT/PGUSER/PGPASSWORD, so the
# password never appears on the command line.
set -eu

conf_value() {
    [ -f "$ODOO_RC" ] || return 0
    sed -n "s/^[[:space:]]*$1[[:space:]]*=[[:space:]]*//p" "$ODOO_RC" | tail -n 1
}

if [ -n "${PASSWORD_FILE:-}" ]; then
    PASSWORD="$(cat "$PASSWORD_FILE")"
fi

[ -n "$(conf_value db_host)" ] || export PGHOST="${HOST:-db}"
[ -n "$(conf_value db_port)" ] || export PGPORT="${PORT:-5432}"
[ -n "$(conf_value db_user)" ] || export PGUSER="${USER:-odoo}"
[ -n "$(conf_value db_password)" ] || export PGPASSWORD="${PASSWORD:-odoo}"

case "${1:-odoo}" in
    odoo)
        shift || true
        case "${1:-}" in
            scaffold|--version|--help|-h) exec odoo "$@" ;;
        esac
        wait-for-postgres "${WAIT_FOR_POSTGRES_TIMEOUT:-60}"
        exec odoo "$@"
        ;;
    -*)
        wait-for-postgres "${WAIT_FOR_POSTGRES_TIMEOUT:-60}"
        exec odoo "$@"
        ;;
    *)
        exec "$@"
        ;;
esac
