#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# Pulls the vendored JS, CSS and fonts into src/static from their npm releases on jsDelivr.
# Every download must match its pinned SHA-256, or nothing is written.
# ---------------------------------------------------------------------------
set -euo pipefail

cd "$(dirname "$0")/src/static"

# Local path, source, SHA-256 of the source.
FILES=(
  "js/htmx.min.js       https://cdn.jsdelivr.net/npm/htmx.org@2.0.4/dist/htmx.min.js       e209dda5c8235479f3166defc7750e1dbcd5a5c1808b7792fc2e6733768fb447"
  "js/alpine-csp.min.js https://cdn.jsdelivr.net/npm/@alpinejs/csp@3.17.5/dist/cdn.min.js  48c170c92032e527cbae71b8ce75cf1f96ca06fa869a6120ef0fe438d8e92c36"
  "js/leaflet.js        https://cdn.jsdelivr.net/npm/leaflet@1.9.4/dist/leaflet.js         db49d009c841f5ca34a888c96511ae936fd9f5533e90d8b2c4d57596f4e5641a"
  "css/leaflet.css      https://cdn.jsdelivr.net/npm/leaflet@1.9.4/dist/leaflet.css        a7837102824184820dfa198d1ebcd109ff6d0ff9a2672a074b9a1b4d147d04c6"
  "js/jsQR.js           https://cdn.jsdelivr.net/npm/jsqr@1.4.0/dist/jsQR.js               bc40c8a15196236b2314db0856f72ca0b49980cd5413b8c852a7349f5fee0859"
  "fonts/shantell-sans-latin.woff2     https://cdn.jsdelivr.net/npm/@fontsource/shantell-sans@5.3.0/files/shantell-sans-latin-500-normal.woff2     d01c5c33a683611117b381c8be7b96edc35f93a6d12bf3a12d994ee44cf197d2"
  "fonts/shantell-sans-latin-ext.woff2 https://cdn.jsdelivr.net/npm/@fontsource/shantell-sans@5.3.0/files/shantell-sans-latin-ext-500-normal.woff2 6b353bfff3c6b15d33f26cd34371df7d6377b9b98ef14eed58583abef68805de"
  "fonts/shantell-sans-OFL.txt         https://cdn.jsdelivr.net/npm/@fontsource/shantell-sans@5.3.0/LICENSE                                        cde8ad5bfbaa0f4b916daff2b107d45dd7a84706c627fd3f669f6cc2af563843"
)

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

failed=0
for entry in "${FILES[@]}"; do
  read -r dest url sha <<<"$entry"
  curl -fsSL --proto '=https' -o "$tmp/${dest##*/}" "$url"
  got=$(sha256sum "$tmp/${dest##*/}" | cut -d' ' -f1)
  if [ "$got" = "$sha" ]; then
    echo "ok        $dest"
  else
    echo "MISMATCH  $dest  got $got"
    failed=1
  fi
done
if [ "$failed" = 1 ]; then
  echo "Nothing written."
  exit 1
fi

# Upstream leaflet.css is CRLF and the repo stores LF, so git would rewrite it on add anyway.
for entry in "${FILES[@]}"; do
  read -r dest url sha <<<"$entry"
  mkdir -p "$(dirname "$dest")"
  case "$dest" in
    # A font is binary: stripping its 0x0D bytes would corrupt it.
    *.woff2) cp "$tmp/${dest##*/}" "$dest" ;;
    *) sed 's/\r$//' "$tmp/${dest##*/}" > "$dest" ;;
  esac
done
echo "Vendored ${#FILES[@]} files."
