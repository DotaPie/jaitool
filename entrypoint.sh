#!/bin/sh
set -e

# A container can start before its database does. See the command.
echo "Waiting for the database..."
python src/manage.py wait_for_db

# Fatal under set -e: an upgrade with no backup to go back to must not migrate.
echo "Backing up first if migrations are pending..."
python src/manage.py backups --before-migrate

echo "Applying database migrations..."
python src/manage.py migrate --noinput

# A no-op once it has run: the default location is only created when the setting is unset.
echo "Bootstrapping the default location (if missing)..."
python src/manage.py bootstrap_default_location

echo "Collecting static files..."
python src/manage.py collectstatic --noinput

echo "Compiling translations..."
python src/manage.py compilemessages

exec "$@"
