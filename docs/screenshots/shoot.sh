#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# Retakes the docs' screenshots in docs/pages/assets/screenshots from a throwaway JAI Tool holding the demo data.
# Needs Docker and git: the demo's backup and key are cloned from its repo into a temp folder, gone after the run.
# Runs the newest release, or JAITOOL_TAG. Nothing is kept afterwards but the screenshots.
# Shoots the setup wizard on the empty app first, then everything else as the backup's first admin,
# in English and SHOT_THEME (an app theme, default carbon), the one theme of every shot.
# A shot that fails is reported and skipped; the run then ends with exit code 1 after taking the rest.
# Usage from the repo root: bash docs/screenshots/shoot.sh, or with shot names from shots.py to retake only those.
# ---------------------------------------------------------------------------
set -euo pipefail

cd "$(dirname "$0")"
command -v git >/dev/null || { echo "Git is not installed: shoot.sh clones the demo repo with it." >&2; exit 1; }
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
demo=$work/demo
git clone -q --depth 1 https://github.com/DotaPie/jaitool-demo.git "$demo"
backups=("$demo"/demo/*.jtbak)
[ -f "${backups[0]}" ] || { echo "No demo backup in $demo/demo." >&2; exit 1; }
[ ${#backups[@]} -eq 1 ] || { echo "More than one .jtbak in $demo/demo." >&2; exit 1; }

secret() { head -c 32 /dev/urandom | od -An -tx1 | tr -d ' \n'; }
export SECRET_KEY="$(secret)$(secret)" SETUP_TOKEN=$(secret) SHOT_PASSWORD=$(secret)
export BACKUP_KEY=$(grep -m1 '^AGE-SECRET-KEY-' "$demo/BACKUP_KEY.txt")
export HOST_UID=$(id -u) HOST_GID=$(id -g)
export SHOT_THEME=${SHOT_THEME:-carbon}
mkdir -p ../pages/assets/screenshots

# A full run starts clean, so a shot taken out of shots.py leaves no stale file behind.
[ $# -gt 0 ] || rm -f ../pages/assets/screenshots/*.png

# down first as well: a leftover stack would already be set up and hold other data.
trap 'docker compose --profile shoot down -v --remove-orphans >/dev/null 2>&1; rm -rf "$work"' EXIT
docker compose --profile shoot down -v --remove-orphans >/dev/null 2>&1
docker compose pull -q db web
docker compose up -d --wait web
failed=0
docker compose --profile shoot run --rm shooter --setup "$@" || failed=1

# The app's own upload and restore, as the demo's convert-backup.sh runs them.
docker compose cp "${backups[0]}" web:/tmp/import.jtbak
name=$(docker compose exec -T web python src/manage.py shell -c '
from django.core.files import File
from core import backups as store
with store.lock() as got, open("/tmp/import.jtbak", "rb") as fh:
    if not got:
        raise SystemExit("Another backup or restore is running.")
    print(store.store_upload(File(fh, name="import.jtbak")).name)
' | tail -n 1)
docker compose exec -T web python src/manage.py backups --restore "$name" --noinput </dev/null

# The password comes through stdin, so it shows in no process list.
export SHOT_EMAIL=$(printf '%s' "$SHOT_PASSWORD" | docker compose exec -T -e SHOT_THEME web python src/manage.py shell -c '
import os, sys
from accounts.models import User
user = User.objects.filter(is_superuser=True, is_active=True).order_by("pk").first()
user.set_password(sys.stdin.read())
user.two_factor_secret = ""
user.preferred_language = "en"
user.theme = os.environ["SHOT_THEME"]
user.compact_sidebar = "off"
user.save()
print(user.email)
' | tail -n 1)

docker compose --profile shoot run --rm shooter "$@" || failed=1
exit $failed
