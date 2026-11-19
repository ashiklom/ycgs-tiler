#!/usr/bin/env bash
# The whole benchmark suite, results in bench/results/<date>/ (see docs/benchmarks.md).
# Each step gets fresh aws-sso credentials (they last an hour). Serve the front-end first
# (`just serve` or the preview server on :8090).
set -uo pipefail
cd "$(dirname "$0")/.."
D=bench/results/${1:-$(date +%Y-%m-%d)}
mkdir -p "$D"
AWS=(aws-sso exec -p AWSPartnerYCGS:AdministratorAccess --)
log() { echo "== $(date +%H:%M:%S) $*"; }

# One back-end per aws-sso session (credentials last an hour; invalidations need them).
for b in dev-tiler ogc hybrid; do
  log "API benchmark: $b"
  "${AWS[@]}" uv run bench/api.py --backends "$b" --variants direct,cloudfront,direct+proxy,cloudfront+proxy \
    --products core --runs 1 --warmup --out "$D/api-$b.json"
done
log "PMTiles API benchmark"
"${AWS[@]}" uv run bench/pmtiles_api.py --variants s3,cloudfront --products core --runs 1 --out "$D/pmtiles.json"

log "browser benchmark"
node bench/browser/browser.mjs --runs 1 \
  --products landsat-truecolor,3dep-hillshade,nisar-balanced,goes-lst,viirs-lst \
  --backends dev-tiler:direct,dev-tiler:cloudfront,ogc:direct,ogc:cloudfront,pmtiles:s3,pmtiles:cloudfront,hybrid:direct,hybrid:cloudfront \
  --out "$D/browser.json"

for b in dev-tiler ogc hybrid; do
  log "cold starts: $b"
  "${AWS[@]}" uv run bench/cold.py --backend "$b" --runs 3 --out "$D/cold-$b.json"
done
log "done: $D"
