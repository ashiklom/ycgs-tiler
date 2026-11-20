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

Forced cold starts (`bench/cold.py --backend slim`: a new version of each function, then one request), three runs,
three regions, all 30 requests successful:

| Request (both functions cold) | ecmwf | nasa | noaa |
|---|---|---|---|
| `/healthz` (router only) | 1.3-1.4 s | 1.1-1.4 s | 1.1-1.6 s |
| `/collections/{id}` (router only) | 1.1-1.4 s | 1.1-1.3 s | 0.9-1.3 s |
| outside provider's tile (302 from the router) | | | 1.6-1.7 s |
| tiler-rendered tile (router + tiler + first data reads) | 6.7-7.6 s | 13.3-13.7 s | 9.8-10.5 s |

Tiler init in the zip package (from its own log line): unpack 1.4-2.7 s, import 1.5-2.7 s, so 3-5 s, always inside
the 10 s limit. With container images, the init phase timed out at 10 s on every cold start in the logs we looked
at (the dispatcher's noaa function over three hours) and forced cold starts gave 10-19 s (noaa), 12 s to a 503 at
30 s (nasa) and 4 s (ecmwf): [benchmarks/2026-11-19.md](benchmarks/2026-11-19.md), "Lambda cold starts".

Locally (Apple M-series, Docker), the same zip unpacks in 0.45 s and imports in 0.5 s; Lambda's CPU at 2-3 GB is
slower and its disk is network-backed.

## Further steps not taken

- One package per region: the ecmwf deployment needs no titiler-cmr or h5py, noaa no titiler-cmr.
- Lazy imports of titiler-cmr, xarray and rioxarray (which pulls in pandas and dask) on first use.
- Deduplicating the native libraries bundled several times (PROJ in rasterio and pyproj, HDF5 in rasterio and h5py,
  GEOS in rasterio and shapely) by building against one copy: the step that could bring the unpacked size under
  250 MB and skip the `/tmp` unpacking.
