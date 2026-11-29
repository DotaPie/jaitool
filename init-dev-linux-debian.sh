#!/usr/bin/env bash
# One-shot dev init for Ubuntu/Debian: installs Docker if needed, then builds and runs the stack.
# Run from the repo root:  bash init-dev-linux-debian.sh
set -euo pipefail

# 1. Docker Engine and the compose plugin, by Docker's own install script, and this user in the docker
#    group so future logins need no sudo. An existing install is left exactly as it is.
if command -v docker >/dev/null 2>&1; then
  echo "Docker already installed: $(docker --version)"
else
  curl -fsSL https://get.docker.com | sudo sh
  sudo usermod -aG docker "$USER"
fi

# 2. Config: create .env from the example if it isn't there (leaves an existing one alone). The app
#    uses the compose `db` service, and the first admin and the settings are asked for in the browser
#    on first run. SECRET_KEY, SETUP_TOKEN and DATABASE_PASSWORD get real random values here rather
#    than the example's placeholders: the app will not start without the first, the wizard will not
#    open without the second, and the third is the database password.
if [ ! -f .env ]; then
  cp .env.example.dev .env
  SECRET_KEY=$(openssl rand -hex 48)
  SETUP_TOKEN=$(openssl rand -base64 24 | tr -d '/+=' | cut -c1-32)
  sed -i "s|^SECRET_KEY=.*|SECRET_KEY=$SECRET_KEY|" .env
  sed -i "s|^SETUP_TOKEN=.*|SETUP_TOKEN=$SETUP_TOKEN|" .env
  sed -i "s|^DATABASE_PASSWORD=.*|DATABASE_PASSWORD=$(openssl rand -hex 24)|" .env
  echo ".env created from .env.example.dev."
  echo "Setup token: $SETUP_TOKEN"
fi

# 3. Build. The docker group added above is not active in this shell yet, so if the socket is not
#    reachable, use sudo for this first run only.
if docker info >/dev/null 2>&1; then
  DOCKER="docker"
else
  DOCKER="sudo docker"
fi
$DOCKER compose build

# 4. BACKUP_KEY is an age key, which openssl cannot make, so the image just built makes it.
if grep -q '^BACKUP_KEY=change-me' .env; then
  BACKUP_KEY=$($DOCKER compose run --rm --no-deps --entrypoint python web \
    -c "import pyrage; print(pyrage.x25519.Identity.generate())")
  sed -i "s|^BACKUP_KEY=.*|BACKUP_KEY=$BACKUP_KEY|" .env
  echo ""
  echo "BACKUP KEY - SAVE A COPY OUTSIDE THIS MACHINE NOW (a password manager):"
  echo "  $BACKUP_KEY"
  echo "Every backup, stored or downloaded, opens only with this key. Lose it and every backup is gone for good."
  echo ""
fi

# 5. Run in the background.
$DOCKER compose up -d
echo "Running -> http://localhost:8000/setup/  (sign in with SETUP_TOKEN from .env)"
echo "Logs: $DOCKER compose logs -f    Stop: $DOCKER compose down"
