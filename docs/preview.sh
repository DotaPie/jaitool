#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# Serves the whole site at http://localhost:8001 in Zensical's own image, so nothing is installed locally.
# The main page is docs/home/, the docs are under /documentation/, as on jaitool.com.
# The site's logo and favicon and the docs' icons come from this repo's logo/ and src/templates/icons/.
# The docs are built once at start: run it again to see a change.
# Usage from the repo root: bash docs/preview.sh
# ---------------------------------------------------------------------------
set -euo pipefail

cd "$(dirname "$0")/.."
version=$(sed -n 's/^zensical==//p' docs/requirements.txt)

docker run --rm -it -p 8001:8000 -v "$PWD":/work -w /work --user "$(id -u):$(id -g)" \
  --entrypoint sh "zensical/zensical:$version" -c '
    sh docs/build.sh build --clean
    rm -rf docs/_site && cp -r docs/home docs/_site && cp -r docs/site docs/_site/documentation
    cp docs/site/404.html docs/_site/404.html
    cp logo/jai-tool-logo-on-dark.svg docs/_site/logo.svg && cp logo/jai-tool-icon.svg docs/_site/favicon.svg
    echo "Serving http://localhost:8001"
    python -m http.server 8000 -d docs/_site'
