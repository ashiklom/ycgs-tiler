The overall goal is to more cleanly separate the tiler in `multi-resolution-new-haven` from the front-end, so that we can develop / benchmark / evaluate the tiler independently from the front-end, and so that we can build lots of different front-ends (for different users) that use the same underlying tiler (and associated cloud infrastructure).

Here, we begin by running some benchmarking experiments to settle on the right design for the tiler.

For all lambda-based tilers, turn off SnapStart cache unless I explicitly say otherwise. For testing purposes, all tilers will authenticate via JWT. Create a single "user" for this (create a "test" user; set a random password that is only stored locally and gitignored); mint a JWT as needed from that user (be sure to skip this step in the benchmarks), refreshing periodically; authenticate all deployments against this JWT.

For initial tests, just benchmark the lambdas (or other such deplyoments) directly. Then, for each one, also add a version with cloudflare (with caching enabled) in front of it.

In all cases, skip the pre-extracted datasets for New Haven. Focus exclusively on 

Work proceeds as terraform modules in the `ycgs-tiler` directory. Deployment(s) go in the `ycgs-aws-infra` repo, but they will generally just be calls for the associated modules defined here. Follow the existing deployment pattern for the existing tiler in `ycgs-aws-infra`.

The relevant benchmark is loading all the tiles for a map, with pan + zoom --- i.e., what a user would experience if these were the backend for a map viewer like the existing Bowerbird. For the PMTiles example below, there is no server --- we are benchmarking network performance + stitching the tiles into a map locally.

I want to try the following:

1. A dev version of the existing tiler. Keep everything the same, except snapstart is off and no CORS blocking (JWT auth instead). Vendor the existing tiler into this repo.

2. A single OGC API dispatcher that redirects to different providers. Common URL prefix; dataset as one argument; and from there, it can do OGC API Maps (successor to WMS); OGC API Tiles (successor to WMTS); and XYZ tiles. Depending on dataset, it redirects to either different upstream providers --- existing image services (Planetary Computer; Esri image servers; GIBS) or to our own tiler. The key difference to evaluate here is eliminating the local rendering path (COG in S3 --> deckgl-raster; ARCO Zarr --> Zarrita); instead, rendering is done server side.

3. Build a representative sample of static PMTiles (at different relevant zoom levels) for each of the datasets in our current list. Report how expensive (in time, RAM, CPU,and cost) these are to generate and how big the tile files are (extrapolate several estimates of both for larger subsets of the data; e.g., one full year of Landsat for CONUS; one full year of Landsat, globally; and the entire Landsat record). Develop locally first; for larger processing, use one or more AWS Batch jobs.

4. A hybrid approach: A single API endpoint (like #2), but for specific date + time slices of the data, we have pre-generated PMTiles, so the Lambda just fetches those, and for regions we don't have, the API does the tiling itself.

When all APIs are deployed and working, build a simple static front-end website (wire it for GitHub pages, but for now, just run locally, since the repo has no GitHub presence; provide instructions for setting up GH pages at the end) that has the same UI but with different back-ends. One page selects backends from a drop-down. Another page uses a synced grid view (like bowerbird grid view) so I can compare the performance of each tiler more directly.

One git commit per logical change. Short README.md in the ycgs-tiler root describing the work; more detailed documentation as appropriate in docs/ (in GH-flavored markdown format).
