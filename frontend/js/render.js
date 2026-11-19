// Raw tiles colored in the browser (back-end 1, Bowerbird's way): NPY and
// float-TIFF decoding, hillshade and colorize, ported from
// multi-resolution-new-haven website/js/tiles.js (c063ccf), simplified to the
// render specs in products.json (`render`).

import { GeoTIFF } from "../vendor/deck-gl-raster.js";

const R = 6378137;

/** A NumPy .npy file: {shape, data}. */
export function parseNpy(buf) {
  const b = new Uint8Array(buf);
  if (b[0] !== 0x93 || String.fromCharCode(...b.subarray(1, 6)) !== "NUMPY") throw new Error("not an NPY file");
  const v1 = b[6] === 1;
  const hlen = v1 ? b[8] | (b[9] << 8) : new DataView(buf).getUint32(8, true);
  const off = (v1 ? 10 : 12) + hlen;
  const header = new TextDecoder().decode(b.subarray(v1 ? 10 : 12, off));
  const descr = /'descr':\s*'([^']+)'/.exec(header)[1];
  const shape = /'shape':\s*\(([^)]*)\)/.exec(header)[1].split(",").filter((x) => x.trim()).map(Number);
  const types = { "|u1": Uint8Array, "<u1": Uint8Array, "|i1": Int8Array, "<u2": Uint16Array, "<i2": Int16Array, "<u4": Uint32Array, "<i4": Int32Array, "<f4": Float32Array, "<f8": Float64Array };
  const T = types[descr];
  if (!T) throw new Error(`NPY: unsupported dtype ${descr}`);
  const n = shape.reduce((a, c) => a * c, 1);
  const data = off % T.BYTES_PER_ELEMENT ? new T(buf.slice(off, off + n * T.BYTES_PER_ELEMENT)) : new T(buf, off, n);
  return { shape, data };
}

/** Bands of an NPY tile (bands + mask, h, w) as Float32Arrays: scaled, NaN where masked / nodata. */
export function npyBands({ shape, data }, r) {
  const [nb, h, w] = shape;
  const n = h * w;
  const mask = data.subarray((nb - 1) * n, nb * n);
  const sc = r.scale ?? 1;
  const of = r.offset ?? 0;
  const bands = [];
  for (let i = 0; i < nb - 1; i++) {
    const src = data.subarray(i * n, (i + 1) * n);
    const v = new Float32Array(n);
    for (let k = 0; k < n; k++) {
      const x = src[k];
      v[k] = !mask[k] || x === r.nodata || !Number.isFinite(x) ? NaN : x * sc + of;
    }
    bands.push(v);
  }
  return { bands, width: w, height: h };
}

/** Band 1 of a tiled float32 TIFF from ArcGIS exportImage (NaN where tiles are sparse or nodata). */
export async function tiffBand(buf, r, signal) {
  const tiff = await GeoTIFF.fromArrayBuffer(buf);
  const { width: W, height: H, tileWidth: tw, tileHeight: th } = tiff;
  const out = new Float32Array(W * H).fill(NaN);
  const jobs = [];
  for (let ty = 0; ty * th < H; ty++)
    for (let tx = 0; tx * tw < W; tx++)
      jobs.push(
        tiff.fetchTile(tx, ty, { boundless: false, signal }).then(
          ({ array }) => {
            const d = array.layout === "band-separate" ? array.bands[0] : array.data;
            const step = array.layout === "band-separate" ? 1 : array.count;
            for (let i = 0; i < array.height; i++)
              for (let j = 0; j < array.width; j++) out[(ty * th + i) * W + tx * tw + j] = d[(i * array.width + j) * step];
          },
          (err) => {
            if (!/not found/.test(err.message)) throw err;
          },
        ),
      );
  await Promise.all(jobs);
  const sc = r.scale ?? 1;
  const nd = r.nodata ?? -Infinity;
  for (let k = 0; k < out.length; k++) {
    const v = out[k];
    out[k] = Number.isFinite(v) && v > nd && v > -1e30 ? v * sc : NaN;
  }
  return { bands: [out], width: W, height: H };
}

const lat = (y) => (2 * Math.atan(Math.exp(y / R)) - Math.PI / 2) * (180 / Math.PI);

/** Hillshade 0..1 (azimuth 315, altitude 45) of z on a tile of the given Web Mercator box. */
function hillshade(z, w, h, box) {
  const res = (box[2] - box[0]) / w;
  const d = res * Math.cos((lat((box[1] + box[3]) / 2) * Math.PI) / 180);
  const az = (315 * Math.PI) / 180;
  const alt = (45 * Math.PI) / 180;
  const out = new Float32Array(w * h);
  for (let i = 0; i < h; i++) {
    const iu = i > 0 ? i - 1 : i;
    const id = i < h - 1 ? i + 1 : i;
    for (let j = 0; j < w; j++) {
      const jl = j > 0 ? j - 1 : j;
      const jr = j < w - 1 ? j + 1 : j;
      const gx = (z[i * w + jr] - z[i * w + jl]) / ((jr - jl) * d);
      const gy = (z[id * w + j] - z[iu * w + j]) / ((id - iu) * d);
      const slope = Math.atan(Math.hypot(gx, gy));
      const aspect = Math.atan2(-gx, gy);
      const hs = Math.sin(alt) * Math.cos(slope) + Math.cos(alt) * Math.sin(slope) * Math.cos(az - aspect);
      out[i * w + j] = hs < 0 ? 0 : hs > 1 ? 1 : hs;
    }
  }
  return out;
}

const exprCache = new Map();
function compile(expr) {
  if (!exprCache.has(expr)) exprCache.set(expr, new Function("b", `return ${expr};`));
  return exprCache.get(expr);
}

function evaluate(expr, bands, n) {
  const f = compile(expr);
  const out = new Float32Array(n);
  const b = new Array(bands.length);
  for (let k = 0; k < n; k++) {
    for (let i = 0; i < bands.length; i++) b[i] = bands[i][k];
    const v = f(b);
    out[k] = Number.isFinite(v) ? v : NaN;
  }
  return out;
}

function normalizer(r) {
  const g = 1 / (r.gamma ?? 1);
  const pow = (t) => (g === 1 || t <= 0 || t >= 1 ? t : t ** g);
  if (r.log) {
    const l0 = Math.log(r.vmin);
    const span = Math.log(r.vmax) - l0;
    return (v) => (v <= 0 ? -1 : pow((Math.log(v) - l0) / span));
  }
  const lo = r.vmin ?? r.min;
  const span = (r.vmax ?? r.max) - lo;
  return (v) => pow((v - lo) / span);
}

const hex = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16)).concat(255);

/** RGBA (Uint8ClampedArray) of decoded bands under a render spec; null if nothing visible. */
export function colorize(r, { bands, width: w, height: h }, box) {
  const n = w * h;
  const out = new Uint8ClampedArray(n * 4);
  if (r.type === "rgb") {
    const chans = r.channels.map((c) => ({ v: evaluate(c.expr, bands, n), f: normalizer(c) }));
    for (let k = 0; k < n; k++) {
      let ok = true;
      for (let c = 0; c < 3; c++) {
        const v = chans[c].v[k];
        if (Number.isNaN(v)) ok = false;
        const t = chans[c].f(v);
        out[k * 4 + c] = 255 * (t < 0 ? 0 : t > 1 ? 1 : t) + 0.5;
      }
      out[k * 4 + 3] = ok ? 255 : 0;
    }
  } else {
    let v = evaluate(r.expr, bands, n);
    let shade = null;
    if (r.hillshade || r.shade) {
      const hs = hillshade(v, w, h, box);
      if (r.hillshade) {
        for (let k = 0; k < n; k++) if (Number.isNaN(v[k])) hs[k] = NaN;
        v = hs;
      } else shade = hs;
    }
    const f = normalizer(r);
    const colors = r.colors.map(hex);
    const under = hex(r.under);
    const over = hex(r.over);
    const N = colors.length;
    for (let k = 0; k < n; k++) {
      if (Number.isNaN(v[k])) continue;
      const t = f(v[k]);
      out.set(t < 0 ? under : t > 1 ? over : colors[Math.min(N - 1, Math.floor(t * N))], k * 4);
      if (shade) {
        const m = 1 - r.shade + r.shade * (Number.isNaN(shade[k]) ? 1 : shade[k]);
        out[k * 4] *= m;
        out[k * 4 + 1] *= m;
        out[k * 4 + 2] *= m;
      }
    }
  }
  for (let k = 3; k < out.length; k += 4) if (out[k]) return new ImageData(out, w, h);
  return null;
}
