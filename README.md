# ycgs-tiler

Tile server experiments for the Yale Center for Geospatial Solutions (YCGS). The tiler used to live inside
[multi-resolution-new-haven](https://github.com/ycgs-lab/multi-resolution-new-haven) next to its front-end
(Bowerbird). This repository splits it out so it can be developed, benchmarked and evaluated on its own, and so
many front-ends can share one tiler and its cloud infrastructure.

The first round compares four designs on what a map user waits for: loading every tile of a pan + zoom session,
directly and behind CloudFront.

1. **Dev tiler**: the existing tiler (vendored), SnapStart off, Cognito JWT instead of CloudFront-only access;
   the browser colors raw tiles, as Bowerbird does.
2. **OGC API dispatcher**: one API (OGC API Maps, Tiles, XYZ) for every product, rendered server side by
   Planetary Computer, Esri, NASA GIBS (redirected or proxied) or the tiler.
3. **Static PMTiles**: pre-rendered archives read with byte ranges (S3 with signed requests, or CloudFront), built
   on AWS Batch; with build costs and extrapolations to Landsat at CONUS, global and full-record scale.
4. **Hybrid**: the dispatcher, serving pre-generated PMTiles first.

Plus a static front-end (Bowerbird's look) with a back-end drop-down and a synced grid of back-ends.

This repository holds OpenTofu modules and code. Deployments are stacks in
[ycgs-aws-infra](https://github.com/ycgs-lab/ycgs-aws-infra) (`stacks/ycgs-tiler/01-shared` ... `05-hybrid`) that
call these modules.

**Results: [docs/results.md](docs/results.md).** The benchmark stacks were destroyed on 2026-11-24 after the
benchmarks; `stacks/ycgs-tiler/README.md` in ycgs-aws-infra says how to re-create them.

## Layout

| Path | |
|---|---|
| `tiler/` | the tiler (vendored), the OGC dispatcher (`ogc/`), the hybrid source, the PMTiles builder; one image |
| `terraform/modules/` | `auth`, `budget`, `cdn`, `titiler` (back-ends 1, 2, 4), `pmtiles` (3) |
| `frontend/` | static site: `index.html` (viewer), `compare.html` (grid) |
| `bench/` | API, PMTiles, browser and cold-start benchmarks, report |
| `scripts/` | config from the stacks, test user password, front-end data, PMTiles jobs and cost report |
| `docs/` | documentation |

## Quick start

```bash
just config            # outputs of the deployed stacks -> .secrets/config.json (aws-sso)
just set-password      # the Cognito test user's password -> .secrets/test.env (once)
just token             # an access token, for curl
just serve             # the front-end at http://localhost:8090/, signed in as the test user
just test              # tiler tests
```

## Documentation

- [architecture.md](docs/architecture.md): the four back-ends, regions, modules and stacks
- [auth.md](docs/auth.md): Cognito JWTs, the edge check, identity pool credentials
- [dev-tiler.md](docs/dev-tiler.md), [ogc-dispatcher.md](docs/ogc-dispatcher.md), [pmtiles.md](docs/pmtiles.md),
  [hybrid.md](docs/hybrid.md): the back-ends
- [frontend.md](docs/frontend.md), [github-pages.md](docs/github-pages.md): the front-end and publishing it
- [benchmarks.md](docs/benchmarks.md): how the benchmarks work; [benchmarks/](docs/benchmarks/): results per run
- [pmtiles-results.md](docs/pmtiles-results.md): PMTiles build costs, sizes and extrapolations
- [vendor.md](docs/vendor.md): what was copied from multi-resolution-new-haven
