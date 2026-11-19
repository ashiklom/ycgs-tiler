# Front-end

A static site (`frontend/`) with Bowerbird's look (its stylesheet, header and deck.gl bundle are copied from
multi-resolution-new-haven) and the same products, drawn by any of the back-ends:

- **Viewer** (`index.html`): one map; product, back-end (and variant) and provider from drop-downs. A readout shows
  how long the last view took to load, its requests and bytes; *Run path* plays the benchmark's pan + zoom path and
  times every step.
- **Grid** (`compare.html`): one map per checked back-end, in one canvas with synced views (as Bowerbird's grid);
  each cell shows its own load time. *Run path* plays the path on all of them at once and tabulates the steps.

State is in the URL hash (`#product=...&backend=...`).

## Back-ends in the browser

| Back-end | Variants | What the page does |
|---|---|---|
| 1. Dev tiler | direct, cloudfront | Bowerbird's paths: raw tiles colored in the browser (`js/render.js`, ported from Bowerbird): NPY from the dev tiler and Planetary Computer, float TIFF from Esri, NPY from VEDA's titiler-cmr. ERA5 (zarrita in Bowerbird) uses the dev tiler's raw NPY. |
| 2. OGC dispatcher | direct, cloudfront, +proxy | `/xyz/{id}/{z}/{x}/{y}.png`; images only. |
| 3. Static PMTiles | cloudfront, s3 | `pmtiles` JS; CloudFront with the bearer token, or S3 directly with identity pool credentials and SigV4. |
| 4. Hybrid | direct, cloudfront | as 2. |

Tiles are 512 px, as in Bowerbird; device pixel ratio is not used to pick finer tiles here.

## Running locally

```bash
just config          # stack outputs (aws-sso)
just set-password    # once
just serve           # products.json, config.json, dev-tokens.json; Caddy on http://localhost:8090/
```

`dev-tokens.json` signs the page in as the test user when it is served from localhost (gitignored, tokens last an
hour; `just dev-tokens` again). Elsewhere the page asks for the user and password (`.secrets/test.env`) and keeps
only the tokens, in session storage.

`frontend/config.json` (endpoints and Cognito ids) is generated and gitignored; `frontend/products.json` is generated
from `products.yaml` and committed. `frontend/vendor/pmtiles-aws4fetch.js` is built from `frontend/vendor-src`
(`just vendor`).

For publishing on GitHub Pages: [github-pages.md](github-pages.md).
