#!/bin/sh
# `odoo` command of the image: the distribution's own odoo-bin.
exec python3 /opt/odoo-kernel/odoo-bin "$@"
