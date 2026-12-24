#!/usr/bin/env bash
# Assemble the GitHub Pages site: the pages here, plus the console's styles, scripts and fonts,
# the board's results and the price tables. Usage: site/build.sh [out-dir] (default _site), with
# PRICES=dir holding prices-YEAR.bin and names-hk.json from scripts/price_tables.py. The output
# is a build product and is recreated from scratch each time.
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
cp "$root/tests/fixtures/review/futu-annual-2025.xlsx" "$root/tests/fixtures/review/prices-2025.bin" "$out/samples/"
cp "$root/src/futu_algo/nothing/odds.json" "$out/data/"
results="${RESULTS:-$root/board/results.json}"
if [ -f "$results" ]; then cp "$results" "$out/data/board.json"; else echo "no board results at $results; run futu-algo board first" >&2; fi
years=()
if [ -n "${PRICES:-}" ]; then
  cp "$PRICES"/names-hk.json "$out/data/"
  # For futu-algo score; the first months have none.
  cp "$PRICES"/closes-20[0-9][0-9]-[0-9][0-9].bin "$out/data/" 2>/dev/null || true
  for f in "$PRICES"/prices-20[0-9][0-9].bin; do
    cp "$f" "$out/data/"
    y="${f##*prices-}"; years+=("${y%.bin}")
  done
fi
# The race: RACE and PLAYERS are clones of the branches ``race`` and ``players``, and the package has to be installed.
if [ -n "${RACE:-}" ]; then
  "${PYTHON:-python}" -m futu_algo.race.standing "$RACE" ${PLAYERS:+--players "$PLAYERS"} --tables "$PRICES" --out "$out/race/data"
fi
(IFS=,; echo "{\"years\":[${years[*]:-}]}") > "$out/data/years.json"
echo "$out"
