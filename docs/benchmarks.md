# Benchmarks: method

What a map user waits for: loading every tile of a map session with pan and zoom, for each product and back-end.
Results: [benchmarks/](benchmarks/) (one file per run); summary in [results.md](results.md).

## The path

`tiler/src/ycgs_titiler/ogc/path.py` (Python) and `frontend/js/app.js` (`pathViews`, the same in JavaScript): a
1400 x 900 view over New Haven at device pixel ratio 1, 512-pixel Web Mercator tiles (as Bowerbird). Relative to the
product's finest zoom T (its `max_zoom`):

| Step | View |
|---|---|
| load | T-4 |
| zoom-in-1..4 | T-3, T-2, T-1, T (centred) |
| pan-1..6 | 350 px east each at T (1.5 view widths) |
| zoom-out | T-2 at the final centre |

A step fetches only tiles not seen before (a map keeps its tiles); 30-72 tiles per product over the 13 steps.

## Back-ends and variants

| # | Back-end | Variants |
|---|---|---|
| 1 | Dev tiler, Bowerbird's paths (raw tiles colored in the browser; outside sources fetched directly) | direct, CloudFront (only the tiler's requests change) |
| 2 | OGC dispatcher (server-rendered) | direct, CloudFront, each with outside providers redirected (default) or proxied |
| 3 | Static PMTiles | S3 (identity pool credentials in the browser; aws-sso credentials at API level), CloudFront |
| 4 | Hybrid (PMTiles first) | direct, CloudFront |

Products: 12 "core" products covering every provider type and region (Landsat and NAIP from Planetary Computer,
3DEP and CT from Esri, NISAR, SMAP, CHIRPS, VIIRS LST, GOES-19 LST, Black Marble, ERA5-Land). For SMAP and VIIRS LST
the dispatchers default to GIBS and are also run with `provider=tiler`.

## Levels

- **API** (`bench/api.py`, `bench/pmtiles_api.py`): the path's tile requests replayed with HTTP/2, at most 8 in flight
  (Bowerbird's `maxRequests`), steps one after another. Per step: time from its first request to its last byte. Per
  request: time to first byte, total, bytes, redirects, `x-cache`. PMTiles at API level read the archive with byte
  ranges and stitch each step's tiles into one image (timed separately).
- **Browser** (`bench/browser/browser.mjs`, Playwright, headless Chromium, software WebGL): the front-end plays the
  path; per step, the time until the map's tile layer has every tile of the view loaded (fetched, decoded, colored
  if raw, uploaded) and no request is in flight. A fresh browser context per pass (empty browser cache).
- **Cold starts** (`bench/cold.py`): a new Lambda version per deployment, then one request (`/healthz`, then a tile).

## Cache states

Each run invalidates the back-ends' CloudFront distributions (edges and Origin Shield), then per product a **cold**
pass (CloudFront misses; the origin renders) and a **warm** pass (the same requests again; hits). Direct variants
have no shared cache: their "warm" pass shows warm Lambdas and the tiler's own caches (granule lookups in DynamoDB,
open datasets in memory). Run 1 comes right after deploys and includes Lambda cold starts; run 2 is the steady state.

Tokens are minted and refreshed before each pass (`bench/auth.py`), never inside the timing.

## Running

```bash
just serve &                       # the front-end on :8090 (browser level)
bench/run_all.sh 2026-11-19        # everything (~2-3 h); results in bench/results/2026-11-19/
uv run bench/report.py bench/results/2026-11-19   # -> docs/benchmarks/2026-11-19.md
```

Single pieces: `aws-sso exec -p AWSPartnerYCGS:AdministratorAccess -- uv run bench/api.py --backends ogc --variants
direct --products goes-lst --runs 1 --out /tmp/x.json`, and so on (`--help`).

## Caveats

- Measured from one laptop on the US East Coast; latencies to us-west-2 and eu-central-1 include ~70 and ~90 ms of
  network round trip.
- Outside providers (Planetary Computer, Esri, GIBS, VEDA) are shared public services with their own caches and load.
- Software WebGL in the browser runs makes drawing slower than on real hardware; the differences between back-ends
  are mostly network and decoding, which it doesn't change.
- Cold starts depend on how long the image has been unused: the first start after a deploy pulls the image and is
  far slower than later ones.
