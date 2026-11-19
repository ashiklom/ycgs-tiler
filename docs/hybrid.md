# Back-end 4: hybrid dispatcher

The OGC API dispatcher ([ogc-dispatcher.md](ogc-dispatcher.md)), same URLs and regions, with one step first: if the
region's PMTiles bucket has an archive for the requested product and time step that contains the tile, the tile is
read from it and returned (`x-ycgs-provider: pmtiles`); otherwise the request is rendered or redirected as in the
dispatcher.

- Code: `tiler/src/ycgs_titiler/ogc/hybrid.py`, enabled by `YCGS_PMTILES_INDEX=s3://<bucket>/index.json`
  (module variable `pmtiles`). Stack `ycgs-tiler/05-hybrid`.
- `index.json` (written by `just pmtiles index`): product -> archives with their time step, bounds and zoom range.
  Re-read every 60 s, so new archives are picked up without a deploy.
- Archives are read in-region with byte ranges (obstore): header and root directory once per execution
  environment, leaf directories in an LRU, then one range per tile. No rendering, no outside request.
- A tile missing from an archive (outside the sample, or empty) falls through to the providers. An explicit
  `provider=` skips the archives.
- The Lambda's role may read only its region's bucket.

Which tiles are pre-generated is a data decision, not a code one: today, the benchmark samples (New Haven, one time
step per product). The intended use is pre-generating what is viewed most (recent time steps, low zooms,
popular areas) and rendering the long tail on demand.
