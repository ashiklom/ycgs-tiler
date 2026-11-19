// Grid: one map per back-end, views kept in sync (one canvas, one MapView per
// cell, as Bowerbird's grid), each with its own load time.

import { Deck, MapView } from "../vendor/deck-gl-raster.js";
import { auth, choices, fmtMB, fmtMs, loadAll, NEW_HAVEN, pathViews, productOptions, signInBox, Slot } from "./app.js";

const $ = (id) => document.getElementById(id);
const params = new URLSearchParams(location.hash.slice(1));

const { catalog, cfg } = await loadAll();
const opts = choices(cfg);
productOptions($("product"), catalog);
$("product").value = params.get("product") || "landsat-truecolor";
const defaults = ["dev-tiler:direct", "ogc:direct", "pmtiles:cloudfront", "hybrid:direct"];
const chosen = new Set((params.get("slots") || defaults.join(",")).split(",").filter((k) => opts.some((o) => o.key === k)));
for (const o of opts) {
  const l = document.createElement("label");
  l.innerHTML = `<input type="checkbox" value="${o.key}" ${chosen.has(o.key) ? "checked" : ""}> ${o.label}`;
  l.querySelector("input").onchange = (e) => {
    e.target.checked ? chosen.add(o.key) : chosen.delete(o.key);
    rebuild();
  };
  $("slots").append(l);
}

let slots = [];
let viewState = { ...NEW_HAVEN, zoom: 9 };
let viewChangedAt = performance.now();
const deck = new Deck({
  parent: $("map"),
  controller: true,
  layerFilter: ({ layer, viewport }) => layer.id.startsWith(`${viewport.id}|`),
  onViewStateChange: ({ viewState: vs }) => {
    viewState = vs;
    viewChangedAt = performance.now();
    sync();
    watch();
  },
});

function layout(n) {
  const cols = Math.ceil(Math.sqrt(n));
  const rows = Math.ceil(n / cols);
  return Array.from({ length: n }, (_, i) => ({ x: (i % cols) / cols, y: Math.floor(i / cols) / rows, w: 1 / cols, h: 1 / rows }));
}

function sync() {
  const vs = Object.fromEntries(slots.map((_, i) => [`v${i}`, { ...viewState }]));
  deck.setProps({ viewState: vs });
}

function rebuild() {
  const p = catalog.byId[$("product").value];
  slots = opts.filter((o) => chosen.has(o.key)).map((o) => new Slot(o));
  for (const s of slots) {
    s.setProduct(p, cfg, catalog);
    s.deck = deck;
  }
  const cells = layout(slots.length);
  deck.setProps({
    views: cells.map((c, i) => new MapView({ id: `v${i}`, x: `${c.x * 100}%`, y: `${c.y * 100}%`, width: `${c.w * 100}%`, height: `${c.h * 100}%`, controller: true, repeat: true })),
    layers: auth.signedIn() ? slots.map((s, i) => s.layer({ id: `v${i}|${s.layerId}` })).filter(Boolean) : [],
  });
  $("labels").innerHTML = cells
    .map((c, i) => `<div class="grid-label" style="left:${c.x * 100}%;top:${c.y * 100}%"><div>${slots[i].label}</div><div class="t" id="t${i}">–</div></div>`)
    .join("");
  location.hash = new URLSearchParams({ product: p.id, slots: [...chosen].join(",") }).toString();
  sync();
  viewChangedAt = performance.now();
  watch();
}

let watching = 0;
async function watch() {
  const id = ++watching;
  const t0 = viewChangedAt;
  const before = slots.map((s) => ({ requests: s.meter.requests, bytes: s.meter.bytes }));
  await Promise.all(
    slots.map(async (s, i) => {
      const r = await s.settled(t0);
      if (id !== watching) return;
      const el = $(`t${i}`);
      if (el) el.textContent = `${fmtMs(r.ms)} · ${s.meter.requests - before[i].requests} req · ${fmtMB(s.meter.bytes - before[i].bytes)}${s.error ? ` · ${s.error}` : ""}`;
    }),
  );
}

async function runPath() {
  await auth.valid();
  rebuild();
  const p = catalog.byId[$("product").value];
  const results = slots.map((s) => ({ backend: `${s.backend}:${s.variant}`, steps: [] }));
  for (const v of pathViews(p)) {
    viewState = { longitude: v.longitude, latitude: v.latitude, zoom: v.zoom, pitch: 0, bearing: 0 };
    viewChangedAt = performance.now();
    const before = slots.map((s) => ({ requests: s.meter.requests, bytes: s.meter.bytes }));
    sync();
    const rs = await Promise.all(slots.map((s) => s.settled(viewChangedAt)));
    rs.forEach((r, i) => results[i].steps.push({ step: v.name, zoom: v.zoom, ms: r.ms, requests: slots[i].meter.requests - before[i].requests, bytes: slots[i].meter.bytes - before[i].bytes }));
  }
  for (const [i, r] of results.entries()) {
    r.total_ms = r.steps.reduce((a, s) => a + (Number.isFinite(s.ms) ? s.ms : 0), 0);
    r.requests = slots[i].meter.requests;
    r.bytes = slots[i].meter.bytes;
    r.errors = slots[i].meter.errors;
  }
  const names = results[0]?.steps.map((s) => s.step) ?? [];
  $("results").hidden = false;
  $("results").innerHTML = `<table><tr><th>Back-end</th>${names.map((n) => `<th>${n}</th>`).join("")}<th>Total</th><th>Data</th></tr>` +
    results.map((r) => `<tr><td>${r.backend}</td>${r.steps.map((s) => `<td>${fmtMs(s.ms)}</td>`).join("")}<th>${fmtMs(r.total_ms)}</th><td>${fmtMB(r.bytes)}</td></tr>`).join("") +
    `</table>`;
  return results;
}

$("product").onchange = rebuild;
$("run-path").onclick = () => runPath();
$("home").onclick = () => {
  viewState = { ...NEW_HAVEN, zoom: catalog.byId[$("product").value].max_zoom - 2 };
  viewChangedAt = performance.now();
  sync();
  watch();
};
signInBox($("signin"), rebuild);
rebuild();

window.bench = {
  choices: opts.map((o) => o.key),
  setTokens: (t) => {
    auth.setTokens(t);
    signInBox($("signin"), rebuild);
    rebuild();
  },
  select: (product, keys) => {
    $("product").value = product;
    chosen.clear();
    for (const k of keys) chosen.add(k);
    for (const el of $("slots").querySelectorAll("input")) el.checked = chosen.has(el.value);
    rebuild();
  },
  runPath,
  ready: true,
};
