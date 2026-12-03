#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# Pulls the vendored JS and CSS into src/static from their npm releases on jsDelivr.
# Every download must match its pinned SHA-256, or nothing is written.
# ---------------------------------------------------------------------------
set -euo pipefail

cd "$(dirname "$0")/../src/static"

# Local path, source, SHA-256 of the source.
FILES=(
  "js/htmx.min.js       https://cdn.jsdelivr.net/npm/htmx.org@2.0.11/dist/htmx.min.js      d6fdc75f204e6bdefa99b69bf1e6d4ac69b8a364f77929f45c13476b4000f717"
  "js/alpine-csp.min.js https://cdn.jsdelivr.net/npm/@alpinejs/csp@3.17.6/dist/cdn.min.js  4f1fac7f289fcd8ef4d00f8d0d99a002afe0bcc98c8807bc585b0992bf7fc892"
  "js/leaflet.js        https://cdn.jsdelivr.net/npm/leaflet@1.9.4/dist/leaflet.js         db49d009c841f5ca34a888c96511ae936fd9f5533e90d8b2c4d57596f4e5641a"
  "css/leaflet.css      https://cdn.jsdelivr.net/npm/leaflet@1.9.4/dist/leaflet.css        a7837102824184820dfa198d1ebcd109ff6d0ff9a2672a074b9a1b4d147d04c6"
  "js/jsQR.js           https://cdn.jsdelivr.net/npm/jsqr@1.4.0/dist/jsQR.js               bc40c8a15196236b2314db0856f72ca0b49980cd5413b8c852a7349f5fee0859"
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
  sed 's/\r$//' "$tmp/${dest##*/}" > "$dest"
done
echo "Vendored ${#FILES[@]} files."
