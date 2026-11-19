# Architecture

Four tile back-ends for the same products, each deployed twice: **direct** (no CDN) and behind **CloudFront**
(cached). All of them check one Cognito JWT ([auth.md](auth.md)); every Lambda runs with SnapStart off.

```mermaid
flowchart LR
  subgraph browser [Browser / benchmark]
    FE[front-end<br/>frontend/]
  end
  subgraph edge [CloudFront x4]
    LE[Lambda@Edge<br/>JWT check]
  end
  subgraph regions [Three regions, next to the data]
    direction TB
    AG[API Gateway<br/>JWT authorizer] --> L[Lambda<br/>tiler image]
    FU[function URL<br/>IAM / OAC] --> L
    S3[(PMTiles<br/>bucket)]
  end
  FE -- direct --> AG
  FE -- cached --> LE --> FU
  LE --> S3
  FE -- signed range requests<br/>identity pool --> S3
  L -- hybrid --> S3
  L -- redirect / proxy --> EXT[Planetary Computer<br/>Esri ImageServer<br/>NASA GIBS]
  L -- in-region reads --> DATA[(NASA Earthdata · NOAA<br/>CHIRPS · ECMWF)]
```

| # | Back-end | Rendering | Code | Module | Stack (ycgs-aws-infra) |
|---|---|---|---|---|---|
| 1 | Dev tiler | raw values (NPY, float TIFF) colored in the browser, as Bowerbird does | `tiler/` (vendored) | `terraform/modules/titiler` | `ycgs-tiler/02-dev-tiler` |
| 2 | OGC API dispatcher | server side: outside services or the tiler's presets | `tiler/src/ycgs_titiler/ogc/` | `titiler` with `ogc = true` | `ycgs-tiler/03-ogc` |
| 3 | Static PMTiles | pre-rendered, read with byte ranges, stitched in the browser | `tiler/src/ycgs_titiler/pmtiles_build.py` | `terraform/modules/pmtiles` | `ycgs-tiler/04-pmtiles` |
| 4 | Hybrid | PMTiles where they exist, else as 2 | `tiler/src/ycgs_titiler/ogc/hybrid.py` | `titiler` with `ogc` and `pmtiles` | `ycgs-tiler/05-hybrid` |

Shared: `terraform/modules/auth` (Cognito user and identity pools), `terraform/modules/budget` ($50/month over
everything tagged `Name = ycgs-tiler-bench`), `terraform/modules/cdn` (CloudFront with the Lambda@Edge JWT check, OAC
origins); stack `ycgs-tiler/01-shared`.

## Regions

Data is read in its own region; only rendered tiles travel.

| Deployment | Region | Reads |
|---|---|---|
| nasa | us-west-2 | NASA Earthdata Cloud (direct S3): NISAR, SMAP, VIIRS LST, Black Marble; Landsat COGs (USGS requester pays) for PMTiles builds |
| noaa | us-east-1 | NOAA GOES (S3), CHIRPS (HTTPS); outside providers (PC, Esri, GIBS) |
| ecmwf | eu-central-1 | ECMWF ARCO ERA5-Land (HTTPS, nearest AWS region) |

Every back-end has one URL per region directly (same interface; the client sends a product to its `deployment`)
and one CloudFront URL that routes each dataset to its region. PMTiles archives are stored in the bucket of the
region that serves the product; Batch builds run in the data's region and may write to another region's bucket.

## One image, three roles

The tiler image (`tiler/Dockerfile`) is the Lambda for back-ends 1, 2 and 4 (features: `cmr` in nasa, `ogc` for the
dispatchers, `YCGS_PMTILES_INDEX` for the hybrid) and, as its `batch` target, the PMTiles builder. The dispatcher
renders our products by rewriting OGC requests into the tiler's preset requests in the same process, so back-ends 1,
2 and 4 share the rendering code exactly.

## Products

[`products.yaml`](../tiler/src/ycgs_titiler/ogc/products.yaml): the 26 remote products of Bowerbird (the
pre-extracted New Haven COGs, basemaps and Planet left out), each with its deployment, zoom range, representative
time, Bowerbird's own loading path and browser render spec (back-end 1) and its server-side providers (2-4).
