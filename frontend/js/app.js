// Shared by both pages: configuration, sign-in, map slots (one back-end each),
// load timing, and the benchmark path (the same as bench/ and
// ycgs_titiler/ogc/path.py).

import { BitmapLayer, TileLayer } from "../vendor/deck-gl-raster.js";
import * as auth from "./auth.js";
import { BACKENDS, Meter, source } from "./sources.js";

export const NEW_HAVEN = { longitude: -72.925, latitude: 41.31 };

export async function loadAll() {
  const [catalog, cfg] = await Promise.all([
    fetch("products.json").then((r) => r.json()),
    fetch("config.json").then((r) => {
      if (!r.ok) throw new Error("config.json is missing: run `just frontend-data` (needs `just config`)");
      return r.json();
    }),
  ]);
  auth.configure(cfg.cognito);
  // Local runs: tokens minted by `just dev-tokens` (gitignored; never on a deployed site).
  if (!auth.signedIn() && ["localhost", "127.0.0.1"].includes(location.hostname)) {
    const r = await fetch("dev-tokens.json").catch(() => null);
    if (r?.ok) auth.setTokens(await r.json());
  }
  catalog.byId = Object.fromEntries(catalog.products.map((p) => [p.id, p]));
  return { catalog, cfg };
}

/** Back-end choices this deployment has (config.json), as {key, backend, variant, label}. */
export function choices(cfg) {
  const out = [];
  for (const [backend, b] of Object.entries(BACKENDS)) {
    if (!cfg.backends[backend]) continue;
    for (const variant of b.variants) out.push({ key: `${backend}:${variant}`, backend, variant, label: `${b.label} · ${variant}` });
  }
  return out;
}

// #region sign-in
export function signInBox(el, onChange) {
  const render = () => {
    el.innerHTML = "";
    if (auth.signedIn()) {
      const b = document.createElement("button");
      b.className = "pill";
      b.textContent = "Signed in · sign out";
      b.onclick = () => {
        auth.signOut();
        render();
        onChange();
      };
      el.append(b);
      return;
    }
    const f = document.createElement("form");
    f.className = "signin";
    f.innerHTML = `<input name="u" placeholder="user" value="test" autocomplete="username" size="6" aria-label="User">
      <input name="p" type="password" placeholder="password (.secrets/test.env)" autocomplete="current-password" size="22" aria-label="Password">
      <button class="pill" type="submit">Sign in</button><span class="err" role="alert"></span>`;
    f.onsubmit = async (e) => {
      e.preventDefault();
      try {
        await auth.signIn(f.u.value, f.p.value);
        render();
        onChange();
      } catch (err) {
        f.querySelector(".err").textContent = err.message;
      }
    };
    el.append(f);
  };
  render();
}
// #endregion sign-in

// #region slot
let layerSerial = 0;

/** One map's back-end: its tile layer, its request meter and its load timing. */
export class Slot {
  constructor({ backend, variant, provider = null, label }) {
    Object.assign(this, { backend, variant, provider, label });
    this.meter = new Meter();
    this.loadedAt = 0;
    this.layerId = null;
  }

  setProduct(product, cfg, catalog) {
    this.product = product;
    this.meter.reset();
    this.layerId = `slot-${++layerSerial}`;
    this.error = null;
    try {
      this.load = source(this.backend, this.variant, product, cfg, catalog, this.meter, this.provider);
    } catch (e) {
      this.load = null;
      this.error = e.message;
    }
  }

  layer(extra = {}) {
    if (!this.load) return null;
    const p = this.product;
    const load = this.load;
    return new TileLayer({
      id: this.layerId,
      tileSize: 512,
      minZoom: Math.max(0, p.min_zoom - 2),
      maxZoom: p.max_zoom,
      maxRequests: 8,
      refinementStrategy: "best-available",
      getTileData: async ({ index: { x, y, z }, signal }) => {
        const img = await load(z, x, y, signal);
        return img instanceof ImageData ? createImageBitmap(img) : img;
      },
      onViewportLoad: () => {
        this.loadedAt = performance.now();
      },
      onTileError: (e) => console.warn(`${this.backend}:${this.variant} tile error:`, e?.message || e),
      renderSubLayers: (props) => {
        const { west, south, east, north } = props.tile.bbox;
        return props.data ? new BitmapLayer(props, { data: null, image: props.data, bounds: [west, south, east, north] }) : null;
      },
      ...extra,
    });
  }

  /** Resolves when this slot's tiles for the current view are in (ms since t0), or after a timeout. */
  async settled(t0, timeout = 90000) {
    const start = performance.now();
    await new Promise((r) => setTimeout(r, 50));
    while (performance.now() - start < timeout) {
      if (!this.load) return { ms: NaN, error: this.error };
      if (this.loadedAt > t0 && this.meter.pending === 0) {
        await new Promise((r) => setTimeout(r, 150));
        if (this.meter.pending === 0) return { ms: this.loadedAt - t0 };
      }
      await new Promise((r) => setTimeout(r, 25));
    }
    return { ms: NaN, timeout: true };
  }
}
// #endregion slot

// #region path
const TILE = 512;
const worldPx = (lon, lat, z) => {
  const size = TILE * 2 ** z;
  const s = Math.sin((lat * Math.PI) / 180);
  return [((lon + 180) / 360) * size, (0.5 - Math.log((1 + s) / (1 - s)) / (4 * Math.PI)) * size];
};
const lonLat = (x, y, z) => {
  const size = TILE * 2 ** z;
  return [(x / size) * 360 - 180, (Math.atan(Math.sinh(Math.PI * (1 - (2 * y) / size))) * 180) / Math.PI];
};

/** The benchmark path for a product: load at max_zoom-4, zoom in to max_zoom, pan 6 x 350 px, zoom out 2. */
export function pathViews(p) {
  const top = p.max_zoom;
  const zf = (z) => Math.max(z, p.min_zoom, 0);
  const { longitude: lon, latitude: lat } = NEW_HAVEN;
  const out = [{ name: "load", longitude: lon, latitude: lat, zoom: zf(top - 4) }];
  for (let i = 1; i <= 4; i++) out.push({ name: `zoom-in-${i}`, longitude: lon, latitude: lat, zoom: zf(top - 4 + i) });
  const [x, y] = worldPx(lon, lat, top);
  for (let i = 1; i <= 6; i++) {
    const [plon, plat] = lonLat(x + 350 * i, y, top);
    out.push({ name: `pan-${i}`, longitude: plon, latitude: plat, zoom: top });
  }
  const [flon, flat] = lonLat(x + 2100, y, top);
  out.push({ name: "zoom-out", longitude: flon, latitude: flat, zoom: zf(top - 2) });
  return out;
}
// #endregion path

export const fmtMs = (ms) => (Number.isFinite(ms) ? (ms < 1000 ? `${ms.toFixed(0)} ms` : `${(ms / 1000).toFixed(2)} s`) : "–");
export const fmtMB = (b) => `${(b / 1e6).toFixed(2)} MB`;

export function productOptions(select, catalog) {
  select.innerHTML = "";
  const groups = new Map();
  for (const p of catalog.products) {
    if (!groups.has(p.dataset)) groups.set(p.dataset, []);
    groups.get(p.dataset).push(p);
  }
  for (const [ds, ps] of groups) {
    const g = document.createElement("optgroup");
    g.label = ds;
    for (const p of ps) g.append(new Option(`${p.title}${p.time.default ? ` (${p.time.default})` : ""}`, p.id));
    select.append(g);
  }
}

export { auth };
