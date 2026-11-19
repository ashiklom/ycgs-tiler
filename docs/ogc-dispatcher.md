# Back-end 2: OGC API dispatcher

One API for every product, rendered server side. The browser no longer reads raw values and colors them
(Bowerbird's deck.gl-raster / NPY / zarrita paths); it just draws images.

Code: `tiler/src/ycgs_titiler/ogc/` (a feature of the tiler image, `YCGS_FEATURES=ogc`). Products and their
providers: [`products.yaml`](../tiler/src/ycgs_titiler/ogc/products.yaml). Deployment: `terraform/modules/titiler`
with `ogc = true` (stack `ycgs-tiler/03-ogc`).

## API

| Path | Standard |
|---|---|
| `/collections`, `/collections/{id}` | OGC API Common (with `deployment`, `providers`, zoom range, default time) |
| `/collections/{id}/map?bbox=…&width=…&height=…[&bbox-crs=…]` | OGC API Maps (bbox in CRS84 or EPSG:3857) |
| `/collections/{id}/map/tiles`, `…/WebMercatorQuad` | OGC API Tiles: tileset list and metadata |
| `/collections/{id}/map/tiles/WebMercatorQuad/{z}/{row}/{col}` | OGC API Tiles: a 512 × 512 map tile |
| `/xyz/{id}/{z}/{x}/{y}.png` | XYZ, the same tile |
| `/conformance` | conformance classes |

Query parameters on tiles and maps:

- `datetime`: OGC datetime, a time step of the product (`2024-08-27`, `2025`, `2026-06-03T18:00:00Z`) or an
  interval; default: the product's representative time (`time.default` in `products.yaml`).
- `provider`: one of the product's providers; default the first.
- `upstream=redirect|proxy`: for outside providers, a 302 to the provider's URL or the bytes fetched by the Lambda;
  default from `YCGS_UPSTREAM_MODE` (`upstream_mode`, default redirect).

Responses carry `x-ycgs-provider` (`pc`, `esri`, `gibs`, `tiler`, `pmtiles`, `none`). Tiles outside a product's
coverage are `204 No Content`.

## Providers

| Provider | Products | How |
|---|---|---|
| Planetary Computer (`pc`) | Landsat (5), NAIP (2) | the search is registered once per product and time (cached in memory and in the lookup cache), then `/mosaic/{id}/tiles/WebMercatorQuad/{z}/{x}/{y}@2x.png` with `assets`, `rescale`, `color_formula`/`colormap_name` |
| Esri ImageServer (`esri`) | 3DEP (2), CT ortho (2), CT lidar (3) | `exportImage` for the tile's box at 512 × 512; elevation and hillshade with dynamic raster functions (`ShadedRelief`, `Hillshade`) |
| NASA GIBS (`gibs`) | SMAP root zone, VIIRS LST (default; `provider=tiler` for ours) | WMS `GetMap`, 512 × 512, `TIME=` day |
| this tiler (`tiler`) | NISAR (6), SMAP, CHIRPS, VIIRS LST, GOES-19 LST, Black Marble, ERA5-Land | the dev tiler's preset path, in-process (`/datasets/{preset}/{render}/tiles/…`) |

## Regions

The dispatcher is deployed like the tiler: one Lambda per region, next to its data (nasa us-west-2, noaa us-east-1,
ecmwf eu-central-1). Each product names its `deployment`; a tiler-rendered product requested from another region
gets `421 Misdirected Request` naming the right one, so data is only read in its own region and only rendered tiles
travel. Products from outside providers are on noaa (any region could redirect or proxy them).

- Direct: one URL per region, same interface; the client sends a product to its `deployment`
  (`/collections/{id}` says which).
- CloudFront: one URL; `/collections/{dataset}-*` and `/xyz/{dataset}-*` go to the dataset's region, everything else
  to noaa.

## Differences from Bowerbird's rendering

- Landsat: PC renders with the same stretches (DN equivalents of 0–0.3 etc. reflectance) and gamma, but its gamma
  is applied after the stretch by `rio-color`, so midtones differ slightly; no pixel-selection options (median /
  mean window).
- Elevation and hillshade: Esri's `ShadedRelief` with its `Elevation #1` ramp, not Bowerbird's
  `terrain_land` 0–160 m with a 0.5 hillshade blend.
- GOES-19 LST: the tiler preset doesn't mask `DQF > 1` (Bowerbird does).
- SMAP and VIIRS LST from GIBS: GIBS's own palettes and daily (not 3-hourly) SMAP.
- NISAR HH/HV: rio-tiler's `greys_r`; matplotlib `gray` in Bowerbird (same ramp).
- The CT ECO image server sometimes answers 503 under load; the proxy passes it on as 502 (not cached).
