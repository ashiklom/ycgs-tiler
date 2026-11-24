# Results: which tiler design

First round, 2026-11-19, with idle cold starts and partial coverage added 2026-11-24. Full tables:
[benchmarks/2026-11-19.md](benchmarks/2026-11-19.md) (API, browser and cold starts),
[benchmarks/2026-11-24.md](benchmarks/2026-11-24.md) (idle cold starts, hybrid with partial coverage), [pmtiles-results.md](pmtiles-results.md) (building PMTiles), [slim.md](slim.md) (smaller Lambdas).
Method: [benchmarks.md](benchmarks.md). Every number is the time to load all the tiles of a 13-view pan + zoom
session over New Haven (30-72 tiles per product), from a laptop on the US East Coast.

## Headline numbers

Whole session, API level, CloudFront cache empty / warm (ranges over the 12 core products; NISAR, with its large
tiles, at the top of each range):

| Back-end | Cold cache | Warm cache | Data per session |
|---|---|---|---|
| 1. Dev tiler, Bowerbird's paths (raw values, colored in the browser) | 5-160 s | 5-140 s (direct); 4-18 s for tiler products behind CloudFront | 34-193 MB |
| 2. OGC dispatcher (server-rendered), direct | 1.7-70 s | 1.4-77 s | 1.5-43 MB |
| 2. OGC dispatcher, CloudFront, outside providers proxied | 1.5-47 s | 0.6-7 s | 1.5-43 MB |
| 3. Static PMTiles, CloudFront (S3 directly: up to 9 s for NISAR) | 0.5-4.5 s | 0.4-3.2 s | 0.4-34 MB |
| 4. Hybrid (PMTiles first; samples pre-generated for every product) | 1-11 s | 0.6-9 s | 0.7-34 MB |

In the browser (Playwright, software WebGL; 5 products) the order is the same: PMTiles and the hybrid load a
session in 1-15 s; the dispatcher behind CloudFront in 1-6 s once warm, except outside providers in redirect mode
(Landsat 15 s); Bowerbird's own paths in 4-46 s.

## What we learned

1. **Rendering on the server pays for itself.** Raw tiles colored in the browser move 5-100x the bytes of rendered
   ones: 115 MB of Landsat NPY from Planetary Computer for one session, against 21 MB of PNG; 190 MB of Black Marble
   NPY against 5 MB. The dispatcher was faster for 8 of the 11 comparable products even uncached (not for Landsat
   and CT orthoimagery, where Planetary Computer and Esri render either way).
2. **CloudFront only helps what it can cache.** Tiler-rendered products drop from tens of seconds to under one
   second warm. Outside providers do not, in the default *redirect* mode: CloudFront caches the 302, but the browser
   still waits for Planetary Computer or Esri on every tile (Landsat 18-19 s warm). *Proxy* mode (`?upstream=proxy`)
   caches the provider's tiles too (Landsat 2.8 s warm), at the cost of Lambda time and transfer on misses.
3. **Static PMTiles are the fastest thing a viewer can read** (0.4-1.6 s per session for most products, with no
   server and no cold start), and cheap to keep for a sample, but expensive to build for everything: Landsat over
   CONUS for 2024 is ~240 GB and ~$55 of Batch time; the whole Landsat record ~88 TB, ~$20k once and ~$2k/month
   to store ([pmtiles-results.md](pmtiles-results.md)). They suit settled, often-viewed layers and time steps.
4. **The hybrid gets PMTiles speed where it has them** and falls back to rendering; with only the benchmark samples
   pre-generated it served 2,888 of the 3,040 tiles of the sessions from them (the rest: tiles left out of the
   archives as empty, which it renders or redirects). With partial coverage (archives without the finest zoom),
   a session costs in proportion to what is rendered: Black Marble 20.5 s cold, against 3.8 s fully pre-generated
   and 31 s rendered ([benchmarks/2026-11-24.md](benchmarks/2026-11-24.md)); products that render fast (GOES,
   ERA5) gain little. It is the natural production shape:
   pre-generate the popular, render the long tail, one API.
5. **SnapStart off makes cold starts the main risk.** Container images initialize for over 10 s when Lambda hasn't
   cached them (right after a deploy, or after a quiet spell: after five idle days the first request to each
   function took 5-31 s and three of nine were 503s): Lambda then initializes again inside the request and
   API Gateway's 30 s limit produces 503s. After use, an image cold start is 3.5-4.5 s. Zip packages on the managed
   runtime take a predictable 3-5 s, and a small router Lambda answers everything that needs no rendering in ~1.3 s
   cold ([slim.md](slim.md); ported to Bowerbird as
   [YCGS-lab/multi-resolution-new-haven#6](https://github.com/YCGS-lab/multi-resolution-new-haven/pull/6)).
6. **The JWT costs little.** Lambda@Edge checks the token on every request including cache hits; warm CloudFront
   sessions still complete in 0.6-1 s for most products. Direct endpoints answer CORS preflights (a separate unauthenticated route).
7. **Outside providers are a dependency.** Esri's raw float tiles from USGS took a median 4.4 s per tile on a cold
   cache; the CT ECO server answered 503 under load; Planetary Computer's registered searches expire (fixed:
   re-registered every 10 minutes). Proxying with a CDN in front insulates the viewer from all three.

## Recommendation

One API (the OGC dispatcher: Maps, Tiles and XYZ under one prefix, dataset as an argument) as the contract for every
front-end, deployed per region next to the data, with:

- CloudFront in front and outside providers **proxied**, so every tile is cacheable;
- the **hybrid** store behind it: PMTiles for settled, popular products and time steps (built on Batch next to
  the data), rendering for the rest;
- **zip packages and a router** for start-up without SnapStart (or SnapStart on the rendering functions only, if
  their 3-5 s init matters more than the snapshot's cost);
- Bowerbird's raw-value paths kept only where a viewer needs values (pixel inspection, client-side restyling),
  not for display.

## Not covered yet

- Real GPUs and slower networks in the browser runs; users far from us-east-1.
- Concurrency: many users at once (Lambda scaling, reserved concurrency, provider rate limits).
- The `scripts/aws-tests/tiler.sh` end-to-end run for the Bowerbird PR.
