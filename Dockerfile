FROM python:3.14.10-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src

WORKDIR /app

# pg_dump / pg_restore, for Backup and restore (see `core.backups`).
#
# PG_MAJOR must match the server: pg_restore 17 opens every restore with `SET transaction_timeout = 0`,
# which does not exist before 17, so against a 16 server it fails on the first statement. An older
# client against a newer server refuses outright.
#
# Change this in step with the `db` image in docker-compose.yml. Debian carries one version only, so the
# pinned one comes from PGDG.
# `fonts-dejavu-core` is for the QR labels only: reportlab's built-in faces are WinAnsi and cannot spell
# a Slovak name. Without it `inventory.labels.fonts` falls back and the accents come out wrong.
# `gettext` is for makemessages and compilemessages only: the app itself reads the committed .mo.
# Security: apt trusts whatever the PGDG key signs, so the download must match its published fingerprint.
ARG PG_MAJOR=16
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl gnupg \
    && install -d /etc/apt/keyrings \
    && curl -fsSL https://www.postgresql.org/media/keys/ACCC4CF8.asc -o /etc/apt/keyrings/pgdg.asc \
    && gpg --show-keys --with-colons /etc/apt/keyrings/pgdg.asc \
       | grep -q '^fpr:::::::::B97B0AFCAA1A47F044F244A07FCC7D46ACCC4CF8:' \
    && echo "deb [signed-by=/etc/apt/keyrings/pgdg.asc] https://apt.postgresql.org/pub/repos/apt \
$(. /etc/os-release && echo $VERSION_CODENAME)-pgdg main" > /etc/apt/sources.list.d/pgdg.list \
    && apt-get update \
    && apt-get install -y --no-install-recommends postgresql-client-${PG_MAJOR} fonts-dejavu-core gettext \
    && apt-get purge -y curl gnupg && apt-get autoremove -y \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir --require-hashes -r requirements.txt

COPY src ./src
COPY entrypoint.sh gunicorn.conf.py healthcheck.py ./
RUN chmod +x entrypoint.sh

# Set by the build workflow: dev-<sha> on a branch, the tag on a release. Late, so a new version reuses the layers above.
ARG APP_VERSION=dev
ENV APP_VERSION=$APP_VERSION

EXPOSE 8000

# The start period covers the entrypoint's backup and migrations, which can take minutes on a big database.
HEALTHCHECK --interval=30s --timeout=5s --start-period=120s --retries=3 CMD ["python", "healthcheck.py"]

# Entrypoint runs migrations, the bootstraps and collectstatic, then execs CMD.
ENTRYPOINT ["./entrypoint.sh"]

# No flags here: gunicorn.conf.py holds them, where GUNICORN_CMD_ARGS can still override each one.
CMD ["gunicorn", "config.wsgi:application"]
