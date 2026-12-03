# The digest: upstream rebuilds a tag in place, so without it the image could change with no PR to test it.
FROM python:3.14.10-slim@sha256:f57c4c23b985d95deea5bc5249e2f9c8a512b4cc9d5d3fd31900cbd2f5f0a604

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src

WORKDIR /app

# PG_MAJOR must match the server's major version: pg_dump refuses a newer server; a restore into an older one can fail.
# Security: apt trusts whatever the PGDG key signs, so the key must match its published fingerprint.
# fonts-dejavu-core: the QR labels' Slovak accents. gettext: the translations, compiled at every start.
ARG PG_MAJOR=18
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
