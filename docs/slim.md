# Experiment: smaller, faster-starting Lambdas without SnapStart

Stack `ycgs-tiler/06-slim`: the OGC dispatcher of back-end 2 with `packaging = "zip"` and `router = true`
(`terraform/modules/titiler`). Ported to Bowerbird (without the router):
[YCGS-lab/multi-resolution-new-haven#6](https://github.com/YCGS-lab/multi-resolution-new-haven/pull/6).

## Why the image Lambdas were slow

With SnapStart off, every cold start of the container-image Lambdas ran past Lambda's 10 s init limit; Lambda then
initializes again inside the request, and API Gateway's 30 s limit made many first requests 503s. Yet importing the
app takes 0.5 s on a warm disk, also with the function's environment and no network. The time went to reading the
image: ~1 GB (490 MB of Python base image, 500 MB of app and dependencies in 10,600 files), of which init reads
~3,400 Python files and ~190 shared libraries (~220 MB of them from our layer). Lambda loads image chunks lazily;
a layer that is rarely used, and rebuilt differently on every deploy, is seldom cached.

## What changed

1. **Dependencies:** titiler.xarray without its `fs` extra (s3fs, gcsfs, Google Cloud, grpc, aiohttp: 65 MB,
   never imported; our readers use obstore).
2. **Zip packages on the managed Python 3.14 runtime** (`tiler/Dockerfile` target `zip`, `tiler/package/slim.py`):
   - bytecode only (hash-based `.pyc`), no tests, stubs or C sources; boto3/botocore from the runtime;
   - `libexpat` (needed by rasterio, missing from the runtime) in `lib/`;
   - Lambda allows 250 MB unpacked and the tiler's dependencies are ~340 MB, so they ship as `deps.tar.zst`
     (88 MB) and `ycgs_titiler.lambda_entry` unpacks them to `/tmp` once per execution environment;
   - byte-identical across builds (fixed timestamps, sorted entries): verified by two clean builds;
   - uploaded per region to `<name>-code-<region>` under a content-hash key.
3. **Router Lambda** (`ycgs_titiler.router_handler`, router.zip, 28 MB: FastAPI, httpx, mangum, PyYAML, obstore,
   pmtiles): API Gateway, the function URL and CloudFront call it. It answers the OGC metadata, redirects or
   proxies outside providers and (hybrid) reads PMTiles itself; tiler-rendered tiles and every other path are a
   direct Lambda Invoke of the tiler function (an API Gateway v2 event, no public endpoint, no token).

## Results

Forced cold starts (`bench/cold.py`: a new version of each function, then one request), measured in three cache
states: right after a deploy ("fresh"), after an hour or two of benchmark traffic ("used", both 2026-11-19), and
after five days without a request ("idle", 2026-11-24). Image numbers are the dev tiler, dispatcher and hybrid stacks
(one image); slim numbers are `06-slim`.

| Cold request | Image, fresh | Image, used | Image, idle | Zip + router, fresh | Zip + router, used | Zip + router, idle |
|---|---|---|---|---|---|---|
| Needs no rendering (`/healthz`, `/collections`, an outside provider's redirect) | 4 s to a 503 at 30 s | 3.5-4.5 s | first request 5-31 s, 3 of 9 503s | 1.1-1.7 s | 1.3-1.7 s | 1.3-2.3 s |
| Rendered tile, ecmwf | 4.5 s | 3.6-5.1 s | 4.2-7.4 s* | 6.7-7.6 s | 7.4-7.9 s | 7.3-7.6 s |
| Rendered tile, noaa | 10-19 s | 0.5-6.9 s | 3.9-12 s* | 9.8-10.5 s | 9.5-10.2 s | 9.5-9.6 s |
| Rendered tile, nasa | 12 s to a 503 | 4.4-11 s | 4.6-11.5 s* | 13.3-13.7 s | 14.9-15.5 s | 15.4-20.6 s |
| Init phase | over 10 s (Lambda's limit) every time | within the limit | 10 s init timeouts in 5 of the 9 functions | tiler 3-5 s (unpack 1.4-2.7 s, import 1.5-2.7 s) | same | 2.9-4.7 s |

\*Measured right after the `/healthz` probe of the same function, which had already loaded much of the image.

So:

- **After five idle days, images behaved like a fresh deploy:** the first cold request to each function took
  5-31 s, three of nine ended in a 503, and init timed out at 10 s. The router answered in 1.3-2.3 s and the zip
  tiler initialized in 2.9-4.7 s, as before.
- **The image's cold start depends on Lambda's image cache.** A freshly deployed or rarely used image initializes
  for over 10 s (Lambda then initializes again inside the request, and API Gateway's 30 s limit turns some first
  requests into 503s); once Lambda has cached it, a cold start is 3.5-4.5 s. Production Bowerbird is lightly used
  and redeployed with every change, so it mostly lives in the first state.
- **The zip package is predictable:** 3-5 s of tiler init whatever the cache state, never near the limit. It is
  not faster than a warm image cache: unpacking 340 MB to /tmp costs 1.4-2.7 s.
- **The router is the clear gain:** requests that need no rendering (metadata, outside providers, PMTiles) start in
  about 1.3 s instead of 3.5-30 s, and only rendering requests pay for the tiler. A rendered tile pays both cold
  starts in a row (router about 1 s, then the tiler) plus an Invoke hop.

Locally (Apple M-series, Docker) the same zip unpacks in 0.45 s and imports in 0.5 s; Lambda's CPU at 2-3 GB is
slower and its disk is network-backed.

## Further steps not taken

- One package per region: the ecmwf deployment needs no titiler-cmr or h5py, noaa no titiler-cmr.
- Lazy imports of titiler-cmr, xarray and rioxarray (which pulls in pandas and dask) on first use.
- Skipping the unpack: if the unpacked size fits 250 MB (next point), the zip can be imported in place; that is
  the 1.4-2.7 s that makes the zip slower than a warm image.
- Deduplicating the native libraries bundled several times (PROJ in rasterio and pyproj, HDF5 in rasterio and h5py,
  GEOS in rasterio and shapely) by building against one copy: the step that could bring the unpacked size under
  250 MB and skip the `/tmp` unpacking.
