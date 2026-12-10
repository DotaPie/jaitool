#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# Serves the whole site at http://localhost:8001 as jaitool.com lays it out, in a python image, so nothing is installed locally.
# The main page is docs/home/, the docs are under /documentation/, published by mike as on a release.
# The working copy's docs, uncommitted changes included, become the version "dev", which latest points to.
# The released versions from origin's gh-pages join them in the version menu when origin can be fetched without a login.
# All of it happens in a throwaway copy of the repo inside the container: the repo itself is mounted read-only.
# The site's logo and favicon and the docs' icons come from this repo's logo/ and src/templates/icons/.
# The docs are built once at start: run it again to see a change.
# Usage from the repo root: bash docs/preview.sh
# ---------------------------------------------------------------------------
set -euo pipefail

cd "$(dirname "$0")/.."

docker run --rm -it -p 8001:8000 -v "$PWD":/src:ro python:3.14 sh -c '
    set -e
    pip install -q --root-user-action=ignore --disable-pip-version-check -r /src/docs/requirements.txt
    git config --global --add safe.directory "*"
    export GIT_AUTHOR_NAME=preview GIT_AUTHOR_EMAIL=preview@localhost
    export GIT_COMMITTER_NAME=preview GIT_COMMITTER_EMAIL=preview@localhost
    mkdir /tmp/repo /tmp/site
    cd /src && git ls-files -z --cached --others --exclude-standard \
      | tar --null --ignore-failed-read -T - -cf - | tar -xf - -C /tmp/repo
    cd /tmp/repo && git init -q && git add -A && git commit -qm preview
    git remote add origin "$(git -C /src remote get-url origin)"
    git fetch -q --depth=1 origin gh-pages:refs/remotes/origin/gh-pages 2>/dev/null || true
    sh docs/build.sh mike deploy --deploy-prefix documentation --update-aliases dev latest
    sh docs/build.sh mike set-default --deploy-prefix documentation latest
    git archive gh-pages | tar -x -C /tmp/site
    cp -r docs/home/. /tmp/site/
    cp logo/jai-tool-logo-on-dark.svg /tmp/site/logo.svg && cp logo/jai-tool-icon.svg /tmp/site/favicon.svg
    cp /tmp/site/documentation/latest/404.html /tmp/site/404.html
    echo "Serving http://localhost:8001"
    python -m http.server 8000 -d /tmp/site'
