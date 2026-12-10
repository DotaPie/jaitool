#!/bin/sh
# ---------------------------------------------------------------------------
# Runs zensical or mike in docs/, after copying in the app's icons, logo and favicon from this repo.
# The theme loads icons only as .svg, so each icon is the app's file byte for byte under a .svg name.
# Usage from the repo root: sh docs/build.sh zensical build --clean, sh docs/build.sh zensical serve,
# or sh docs/build.sh mike deploy ..., which builds through zensical itself (see pages.yml).
# ---------------------------------------------------------------------------
set -eu

cd "$(dirname "$0")"

# generated/ is the theme's custom_dir and holds nothing else, so it is rebuilt from scratch each run.
rm -rf generated
mkdir -p generated/.icons/brand generated/assets
for file in ../src/templates/icons/*/*.html; do
  set_dir="generated/.icons/app/$(basename "$(dirname "$file")")"
  mkdir -p "$set_dir"
  cp "$file" "$set_dir/$(basename "$file" .html).svg"
done
cp ../logo/jai-tool-logo-on-dark.svg generated/.icons/brand/logo.svg
cp ../logo/jai-tool-icon.svg generated/assets/favicon.svg

exec "$@"
