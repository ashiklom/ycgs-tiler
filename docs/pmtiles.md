# Back-end 3: static PMTiles

Pre-rendered map tiles in [PMTiles](https://github.com/protomaps/PMTiles) archives: one file per product and time
step, read with HTTP range requests (header and root directory, leaf directories as needed, then one range per
tile). No server renders anything; the client finds tiles in the archive and stitches them into the map.

Results (build costs, sizes, Landsat extrapolations): [pmtiles-results.md](pmtiles-results.md).

## Building

`tiler/src/ycgs_titiler/pmtiles_build.py`, the tiler image's `batch` target:

- 512 x 512 Web Mercator tiles, one format per archive: WebP (lossy, quality 85, for imagery; lossless for
  colormapped science layers) or PNG. Empty tiles are left out.
- Landsat: rendered with rio-tiler from the Collection 2 Level-2 COGs (a day mosaic, first valid pixel, Bowerbird's
  stretches), read from the USGS requester-pays bucket in us-west-2 (`--landsat-source aws`; Planetary Computer for
  local runs). Scenes and tiles are filtered by footprint, so empty ocean or off-swath tiles cost nothing.
- Everything else: the OGC dispatcher in process (`/xyz/...?upstream=proxy`), i.e. the tiler's presets for our
  products (provider `tiler` where there is one) and fetched tiles for outside providers (NAIP from Planetary
  Computer, Esri), whose cost is then mostly network and the provider's.
- A JSON report per archive: wall time, CPU time, peak memory, tiles and bytes per zoom, median render time per tile.

```bash
just pmtiles-local build --product landsat-truecolor --bbox=-73.05,41.2,-72.75,41.45 --zooms 7-11 --out ../pmtiles/out/l.pmtiles
just pmtiles sample                 # every product's benchmark sample on Batch, in its data's region
just pmtiles build --product landsat-truecolor --bbox=-125,24.4,-66.9,49.5 --zooms 7-11 \
    --datetime 2024-08-27 --vcpus 8 --memory 16384 --concurrency 32 --name conus-day
just pmtiles wait                   # until the submitted jobs finish
just pmtiles index                  # index.json in each bucket (read by the hybrid)
cd tiler && aws-sso exec -p AWSPartnerYCGS:AdministratorAccess -- uv run python ../scripts/pmtiles_report.py
```

The benchmark sample of a product is every tile of the pan + zoom path plus a one-tile margin around each view
(`ycgs_titiler.ogc.path.sample_tiles`): what a session over New Haven needs, 50-170 tiles per product.

## Infrastructure

`terraform/modules/pmtiles` (stack `ycgs-tiler/04-pmtiles`):

- Three private buckets, `ycgs-tiler-pmtiles-<region>`; archives at `<product>/<YYYYMMDDTHHMM|static>.<format>.pmtiles`
  in the bucket of the product's deployment. CORS for signed browser reads.
- CloudFront in front of all three (OAC; the edge JWT check; `/<dataset>-*` routed to its region; Managed
  CachingOptimized, so range responses are cached).
- The identity pool's role may read the buckets: browsers exchange the Cognito ID token for one hour of S3
  credentials and sign range requests themselves (aws4fetch), with no server at all.
- AWS Batch on Fargate (Graviton) per region: compute environment (max 32 vCPU), queue, job definition (4 vCPU,
  16 GB, 50 GB disk by default; per-job overrides), job role (write the buckets, read `usgs-landsat`, the data
  secrets of 02-dev-tiler).

## Reading

- Browser, CloudFront: `pmtiles` JS with a fetch source that adds the bearer token (`frontend/js/sources.js`).
- Browser, S3: the same with a SigV4-signing source (identity pool credentials).
- Scripts, S3 with local credentials (aws-sso): `bench/pmtiles_api.py --variants s3` (the "no server" baseline,
  including stitching each view's tiles into one image).
