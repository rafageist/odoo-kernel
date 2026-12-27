# syntax=docker/dockerfile:1.7
#
# OCI image of an odoo-kernel distribution.
#
# Build context: this directory plus the release artifacts of ONE distribution:
#   <DIST_NAME>.tar.gz  and  <DIST_NAME>.tar.gz.sha256
# The image is built only from that verified archive: no Odoo source is fetched here.
#
#   docker build --build-arg DIST_NAME=odoo-kernel-19.0-kernel-<date>-<sha12> -t odoo-kernel .
#
# Conventions follow the usual Odoo images: user odoo, /etc/odoo/odoo.conf (ODOO_RC),
# /var/lib/odoo (data dir, filestore), /mnt/extra-addons, ports 8069/8072, external PostgreSQL
# configured with HOST/PORT/USER/PASSWORD.

ARG PYTHON_IMAGE=python:3.12-slim-bookworm

# --- 1. verify the distribution archive and its contents ------------------------------------
FROM ${PYTHON_IMAGE} AS verify
ARG DIST_NAME
COPY ${DIST_NAME}.tar.gz ${DIST_NAME}.tar.gz.sha256 /in/
COPY odoo.conf /in/odoo.conf
RUN set -eu; cd /in; \
    test -n "${DIST_NAME}"; \
    sha256sum -c "${DIST_NAME}.tar.gz.sha256"; \
    mkdir /x; tar -xzf "${DIST_NAME}.tar.gz" -C /x; \
    cd "/x/${DIST_NAME}"; \
    sha256sum --quiet -c SHA256SUMS; \
    test "$(find . -type f ! -name SHA256SUMS | wc -l)" -eq "$(wc -l < SHA256SUMS)"; \
    test -f BUILD-MANIFEST.json -a -f LICENSE -a -f COPYRIGHT -a -f odoo-bin; \
    mv "/x/${DIST_NAME}" /odoo-kernel; \
    # server-wide modules of the profile (generated odoo-kernel.conf) go into the default config
    grep '^server_wide_modules' /odoo-kernel/odoo-kernel.conf >> /in/odoo.conf

# --- 2. wheels for Odoo's Python requirements (unchanged upstream requirements.txt) ----------
FROM ${PYTHON_IMAGE} AS wheels
RUN apt-get update \
 && apt-get install -y --no-install-recommends build-essential libpq-dev libldap2-dev libsasl2-dev \
 && rm -rf /var/lib/apt/lists/*
COPY --from=verify /odoo-kernel/requirements.txt /tmp/requirements.txt
RUN pip wheel --no-cache-dir --wheel-dir /wheels -r /tmp/requirements.txt

# --- 3. runtime ----------------------------------------------------------------------------------
FROM ${PYTHON_IMAGE}
ARG DIST_NAME
ARG WKHTMLTOX_URL=https://github.com/wkhtmltopdf/packaging/releases/download/0.12.6.1-3/wkhtmltox_0.12.6.1-3.bookworm_amd64.deb
ARG WKHTMLTOX_SHA256=98ba0d157b50d36f23bd0dedf4c0aa28c7b0c50fcdcdc54aa5b6bbba81a3941d

ENV LANG=C.UTF-8 \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    ODOO_RC=/etc/odoo/odoo.conf

ADD --checksum=sha256:${WKHTMLTOX_SHA256} ${WKHTMLTOX_URL} /tmp/wkhtmltox.deb
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
        libpq5 libldap-2.5-0 libsasl2-2 postgresql-client \
        fonts-noto-cjk fonts-dejavu-core \
        /tmp/wkhtmltox.deb \
 && rm -rf /var/lib/apt/lists/* /tmp/wkhtmltox.deb \
 && groupadd --system --gid 101 odoo \
 && useradd --system --uid 101 --gid odoo --home-dir /var/lib/odoo --shell /usr/sbin/nologin odoo

COPY --from=wheels /wheels /wheels
COPY --from=verify /odoo-kernel/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir --no-index --find-links /wheels -r /tmp/requirements.txt \
 && rm -rf /wheels /tmp/requirements.txt

COPY --from=verify /odoo-kernel /opt/odoo-kernel
COPY --from=verify /in/odoo.conf /etc/odoo/odoo.conf
COPY --chmod=0755 entrypoint.sh /entrypoint.sh
COPY --chmod=0755 wait-for-postgres.py /usr/local/bin/wait-for-postgres
COPY --chmod=0755 odoo.sh /usr/local/bin/odoo
RUN mkdir -p /var/lib/odoo /mnt/extra-addons \
 && chown odoo:odoo /var/lib/odoo /mnt/extra-addons \
 && chown odoo:odoo /etc/odoo/odoo.conf

LABEL org.opencontainers.image.title="odoo-kernel" \
      org.opencontainers.image.description="Minimal Odoo Community distribution built by odoo-kernel (upstream files byte-identical except declared removals of Enterprise promotions and upstream fixes)" \
      org.opencontainers.image.licenses="LGPL-3.0-only" \
      org.opencontainers.image.source="https://github.com/rafageist/odoo-kernel" \
      io.github.odoo-kernel.distribution="${DIST_NAME}"

VOLUME ["/var/lib/odoo", "/mnt/extra-addons"]
EXPOSE 8069 8072
USER odoo
ENTRYPOINT ["/entrypoint.sh"]
CMD ["odoo"]
