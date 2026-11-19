// Tile sources per back-end: load(z, x, y, signal) -> ImageBitmap | ImageData | null.
//
//   dev-tiler  Bowerbird's paths: raw values colored here (render.js): the dev
//              tiler (NPY), Planetary Computer (NPY / PNG), Esri (float TIFF /
//              images), VEDA titiler-cmr (NPY). ERA5 (zarrita in Bowerbird) uses
//              the dev tiler's raw NPY instead.
//   ogc        the OGC dispatcher's /xyz tiles (rendered server side)
//   hybrid     the hybrid dispatcher (PMTiles first)
//   pmtiles    static PMTiles: CloudFront (JWT) or S3 directly (identity pool credentials, SigV4)
//
// Every request is counted by the meter (requests, bytes, time) for the readouts and benchmarks.

import { AwsClient, PMTiles } from "../vendor/pmtiles-aws4fetch.js";
import { authHeader, awsCredentials } from "./auth.js";
import { colorize, npyBands, parseNpy, tiffBand } from "./render.js";

export const BACKENDS = {
  "dev-tiler": { label: "1. Dev tiler (Bowerbird paths)", variants: ["direct", "cloudfront"] },
  ogc: { label: "2. OGC dispatcher", variants: ["direct", "cloudfront", "direct+proxy", "cloudfront+proxy"] },
  pmtiles: { label: "3. Static PMTiles", variants: ["cloudfront", "s3"] },
  hybrid: { label: "4. Hybrid", variants: ["direct", "cloudfront"] },
  slim: { label: "2b. OGC dispatcher, slim (zip + router)", variants: ["direct", "cloudfront", "direct+proxy", "cloudfront+proxy"] },
};

const R = 20037508.342789244;
export const tileBox = (z, x, y) => {
  const s = (2 * R) / 2 ** z;
  return [-R + x * s, R - (y + 1) * s, -R + (x + 1) * s, R - y * s];
};

/** Counts requests, bytes and time; `pending` drives "settled" detection. */
export class Meter {
  constructor() {
    this.reset();
  }
  reset() {
    this.pending = 0;
    this.requests = 0;
    this.bytes = 0;
    this.errors = 0;
    this.ms = [];
  }
  async fetch(url, opts = {}) {
    this.pending++;
    this.requests++;
    const t0 = performance.now();
    try {
      const r = await fetch(url, opts);
      const buf = r.status === 204 ? new ArrayBuffer(0) : await r.arrayBuffer();
      this.bytes += buf.byteLength;
      if (!r.ok && r.status !== 404) this.errors++; // 404: the tiler's "outside the data" (empty tile)
      return { status: r.status, ok: r.ok, buf, type: r.headers.get("content-type") || "" };
    } catch (e) {
      if (e.name !== "AbortError") this.errors++;
      throw e;
    } finally {
      this.ms.push(performance.now() - t0);
      this.pending--;
    }
  }
}

async function bitmap(buf, type) {
  return createImageBitmap(new Blob([buf], { type }));
}

const q = (params) =>
  new URLSearchParams(Object.entries(params).flatMap(([k, v]) => (Array.isArray(v) ? v.map((x) => [k, x]) : [[k, v]]))).toString();

function inBounds(p, z, x, y) {
  if (!p.bounds) return true;
  const n = 2 ** z;
  const w = (x / n) * 360 - 180;
  const e = ((x + 1) / n) * 360 - 180;
  const lat = (yy) => (Math.atan(Math.sinh(Math.PI * (1 - (2 * yy) / n))) * 180) / Math.PI;
  return !(e <= p.bounds[0] || w >= p.bounds[2] || lat(y) <= p.bounds[1] || lat(y + 1) >= p.bounds[3]);
}

const pcSearches = new Map();
async function pcSearch(api, body) {
  const k = JSON.stringify(body);
  if (!pcSearches.has(k))
    pcSearches.set(k, fetch(`${api}/mosaic/register`, { method: "POST", headers: { "Content-Type": "application/json" }, body: k })
      .then((r) => r.json()).then((j) => j.id || j.searchid));
  return pcSearches.get(k);
}

// #region dev-tiler
function nativeSource(p, variant, cfg, catalog, meter) {
  const n = p.native;
  const r = p.render;
  const be = cfg.backends["dev-tiler"];
  const decodeNpy = (res, z, x, y) => colorize(r, npyBands(parseNpy(res.buf), r), tileBox(z, x, y));
  if (n.type === "tiler" || n.type === "zarr") {
    // ERA5: the dev tiler's raw preset (Bowerbird reads the Zarr store with zarrita).
    const preset = n.type === "zarr" ? "era5-land-t2m" : n.preset;
    const base = variant === "cloudfront" ? be.cloudfront : be.direct[p.deployment];
    const params = { tilesize: 512, reproject: "nearest" };
    if (p.time.tiler_datetime) params.datetime = p.time.tiler_datetime;
    return async (z, x, y, signal) => {
      const res = await meter.fetch(`${base}/datasets/${preset}/raw/tiles/WebMercatorQuad/${z}/${x}/${y}.npy?${q(params)}`, { headers: authHeader(), signal });
      return res.ok ? decodeNpy(res, z, x, y) : null;
    };
  }
  if (n.type === "pc-mosaic") {
    const params = { assets: n.assets, collection: n.collection, pixel_selection: "first" };
    if (n.asset_bidx) params.asset_bidx = n.asset_bidx;
    return async (z, x, y, signal) => {
      if (!inBounds(p, z, x, y)) return null;
      const id = await pcSearch(catalog.pc_api, n.search);
      const res = await meter.fetch(`${catalog.pc_api}/mosaic/${id}/tiles/WebMercatorQuad/${z}/${x}/${y}@2x.${n.format}?${q(params)}`, { signal });
      if (!res.ok) return null;
      return n.format === "npy" ? decodeNpy(res, z, x, y) : bitmap(res.buf, res.type);
    };
  }
  if (n.type === "arcgis") {
    return async (z, x, y, signal) => {
      if (!inBounds(p, z, x, y)) return null;
      const box = tileBox(z, x, y);
      const params = { bbox: box.map((v) => v.toFixed(3)).join(","), bboxSR: 3857, imageSR: 3857, size: "512,512", f: "image", ...n.params };
      const res = await meter.fetch(`${n.url}/exportImage?${q(params)}`, { signal });
      if (!res.ok || res.type.startsWith("application/json") || res.type.startsWith("text/")) return null;
      if (!n.raw) return bitmap(res.buf, res.type);
      return colorize(r, await tiffBand(res.buf, r, signal), box);
    };
  }
  if (n.type === "titiler-cmr") {
    const params = { ...n.params, temporal: p.time.temporal };
    return async (z, x, y, signal) => {
      const res = await meter.fetch(`${n.url}/xarray/tiles/WebMercatorQuad/${z}/${x}/${y}.npy?${q(params)}`, { signal });
      return res.ok ? decodeNpy(res, z, x, y) : null;
    };
  }
  throw new Error(`no native path for ${p.id}`);
}
// #endregion dev-tiler

function dispatcherSource(backend, p, variant, cfg, meter, provider) {
  const be = cfg.backends[backend];
  const [kind, mode] = variant.split("+");
  const base = kind === "cloudfront" ? be.cloudfront : be.direct[p.deployment];
  const params = {};
  if (mode === "proxy") params.upstream = "proxy";
  if (provider) params.provider = provider;
  const qs = Object.keys(params).length ? `?${q(params)}` : "";
  return async (z, x, y, signal) => {
    // Redirects to outside providers drop Authorization (the browser does that on cross-origin redirects).
    const res = await meter.fetch(`${base}/xyz/${p.id}/${z}/${x}/${y}.png${qs}`, { headers: authHeader(), signal });
    return res.ok && res.buf.byteLength ? bitmap(res.buf, res.type) : null;
  };
}

// #region pmtiles
/** A PMTiles Source reading an S3 object with SigV4-signed range requests (identity pool credentials). */
class S3Source {
  constructor(url, meter) {
    this.url = url;
    this.meter = meter;
  }
  getKey() {
    return this.url;
  }
  async getBytes(offset, length, signal) {
    const c = await awsCredentials();
    const aws = new AwsClient({ accessKeyId: c.accessKeyId, secretAccessKey: c.secretAccessKey, sessionToken: c.sessionToken, service: "s3" });
    const req = await aws.sign(this.url, { headers: { Range: `bytes=${offset}-${offset + length - 1}` } });
    const res = await this.meter.fetch(req.url, { headers: req.headers, signal });
    if (!res.ok) throw new Error(`S3 ${res.status}`);
    return { data: res.buf };
  }
}

class MeteredFetchSource {
  constructor(url, meter) {
    this.url = url;
    this.meter = meter;
  }
  getKey() {
    return this.url;
  }
  async getBytes(offset, length, signal) {
    const res = await this.meter.fetch(this.url, { headers: { ...authHeader(), Range: `bytes=${offset}-${offset + length - 1}` }, signal });
    if (!res.ok) throw new Error(`PMTiles ${res.status}`);
    return { data: res.buf };
  }
}

function pmtilesSource(p, variant, cfg, meter) {
  const be = cfg.backends.pmtiles;
  const b = be.buckets[p.deployment];
  const url = variant === "s3" ? `https://${b.bucket}.s3.${b.region}.amazonaws.com/${p.pmtiles_key}` : `${be.cloudfront}/${p.pmtiles_key}`;
  // One archive per layer: its header and directories are cached in it.
  const archive = new PMTiles(variant === "s3" ? new S3Source(url, meter) : new MeteredFetchSource(url, meter));
  return async (z, x, y, signal) => {
    const t = await archive.getZxy(z, x, y, signal);
    return t ? bitmap(t.data, "image/webp") : null;
  };
}
// #endregion pmtiles

export function source(backend, variant, p, cfg, catalog, meter, provider) {
  if (backend === "dev-tiler") return nativeSource(p, variant, cfg, catalog, meter);
  if (backend === "pmtiles") return pmtilesSource(p, variant, cfg, meter);
  return dispatcherSource(backend, p, variant, cfg, meter, provider);
}
