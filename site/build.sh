#!/usr/bin/env bash
# Assemble the GitHub Pages site: the pages here, plus the console's styles, scripts and fonts,
# and the board's results. Usage: site/build.sh [out-dir] (default _site). The output is a
# build product and is recreated from scratch each time.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
out="${1:-$root/_site}"
rm -rf "$out"
mkdir -p "$out/static/js" "$out/static/fonts" "$out/data"
cp -R "$root/site/." "$out/"
rm -f "$out/build.sh"
console="$root/src/futu_algo/web/static"
cp "$console/app.css" "$console/favicon.svg" "$out/static/"
cp "$console/js/ui.js" "$console/js/charts.js" "$out/static/js/"
cp "$console/fonts/"*.woff2 "$console/fonts/OFL.txt" "$out/static/fonts/"
cp "${RESULTS:-$root/board/results.json}" "$out/data/board.json"
touch "$out/.nojekyll"
echo "$out"
