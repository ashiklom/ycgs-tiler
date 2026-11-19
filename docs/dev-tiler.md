# Back-end 1: dev tiler

The existing tiler (TiTiler + titiler-cmr + titiler.xarray with dataset presets), vendored from
multi-resolution-new-haven ([vendor.md](vendor.md)), deployed as `terraform/modules/titiler`. Everything is
as in production, except:

| | Production (newhaven-satellite-viewer) | Dev tiler |
|---|---|---|
| SnapStart | on (nasa, noaa), off (ecmwf) | off everywhere (`snap_start` default) |
| Who may call it | anyone, from the site's origin (CORS) | holders of a Cognito JWT for the `test` user ([auth.md](auth.md)) |
| Direct endpoint | API Gateway, rejects requests without CloudFront's secret header | API Gateway with a JWT authorizer: usable directly |
| CloudFront origin | API Gateway + `X-Origin-Verify` secret | Lambda function URL (IAM) behind OAC; JWT checked by Lambda@Edge |

Three regional deployments, each next to its data (`deployment` in `tiler/src/ycgs_titiler/datasets.yaml`):

| Deployment | Region | Datasets |
|---|---|---|
| nasa | us-west-2 | NISAR GCOV, SMAP L4, HLS, VIIRS Black Marble, VIIRS LST, ASTER GDEM (Earthdata Cloud, direct S3) |
| noaa | us-east-1 | GOES-19 ABI and LST (NOAA Open Data), CHIRPS |
| ecmwf | eu-central-1 | ERA5-Land (CDS ARCO Zarr) |

Endpoints (outputs of the `ycgs-tiler/02-dev-tiler` stack):

- `deployments.<name>.api_endpoint`: direct, uncached. Send each dataset to its deployment.
- `url`: CloudFront, one URL; `/datasets/<id>/*` is routed to the dataset's deployment and cached
  (settled tiles a year, "latest" 60 s, as set by the tiler's `Cache-Control`).

Both need `Authorization: Bearer <JWT>`. Example:

```bash
curl -H "Authorization: Bearer $(uv run bench/token.py)" "$URL/datasets/goes19-lst/celsius/tiles/WebMercatorQuad/8/75/94.png"
```
