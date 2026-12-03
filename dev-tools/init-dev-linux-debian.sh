#!/usr/bin/env bash
# Starts or refreshes the dev stack on Ubuntu/Debian: installs Docker if needed, puts docker-compose.yml and .env from
# deploy-examples/dev/docker into the repo root, builds and runs.
# Safe to run again at any time: docker-compose.yml is refreshed from the example, an existing .env is left as it is.
# Run:  bash dev-tools/init-dev-linux-debian.sh
set -euo pipefail

cd "$(dirname "$0")/.."

# 1. Docker Engine and the compose plugin, by Docker's own install script, and this user in the docker
#    group so future logins need no sudo.
if command -v docker >/dev/null 2>&1; then
  echo "Docker already installed: $(docker --version)"
else
  curl -fsSL https://get.docker.com | sudo sh
  sudo usermod -aG docker "$USER"
fi

# The docker group added above is not active in this shell yet, so use sudo when the socket is not reachable.
if docker info >/dev/null 2>&1; then
  DOCKER="docker"
else
  DOCKER="sudo docker"
fi

# 2. docker-compose.yml, always the example's current one.
cp deploy-examples/dev/docker/docker-compose.yml docker-compose.yml

# 3. Build first: the image just built generates the secrets below.
$DOCKER compose build

# 4. .env from the example, with fresh secrets.
if [ ! -f .env ]; then
  cp deploy-examples/dev/docker/.env.example .env
  $DOCKER compose run --rm --no-deps web keygen | while IFS= read -r line; do
    sed -i "s|^${line%%=*}=.*|$line|" .env
  done
  echo ".env created. Setup token: $(sed -n 's/^SETUP_TOKEN=//p' .env)"
fi

# 5. Run in the background.
$DOCKER compose up -d
echo "Running -> http://localhost:8000/setup/  (sign in with SETUP_TOKEN from .env)"
echo "Logs: $DOCKER compose logs -f    Stop: $DOCKER compose down"
