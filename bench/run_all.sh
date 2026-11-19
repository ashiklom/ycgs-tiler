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

for run in 1 2; do
  log "API benchmark, run $run"
  "${AWS[@]}" uv run bench/api.py --backends dev-tiler,ogc,hybrid \
    --variants direct,cloudfront,direct+proxy,cloudfront+proxy --products core --runs 1 --out "$D/api-run$run.json"
  log "PMTiles API benchmark, run $run"
  "${AWS[@]}" uv run bench/pmtiles_api.py --variants s3,cloudfront --products core --runs 1 --out "$D/pmtiles-run$run.json"
done

log "browser benchmark"
node bench/browser/browser.mjs --runs 2 \
  --products landsat-truecolor,3dep-hillshade,nisar-balanced,goes-lst,viirs-lst \
  --backends dev-tiler:direct,dev-tiler:cloudfront,ogc:direct,ogc:cloudfront,pmtiles:s3,pmtiles:cloudfront,hybrid:direct,hybrid:cloudfront \
  --out "$D/browser.json"

for b in dev-tiler ogc hybrid; do
  log "cold starts: $b"
  "${AWS[@]}" uv run bench/cold.py --backend "$b" --runs 3 --out "$D/cold-$b.json"
done
log "done: $D"
