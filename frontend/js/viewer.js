// Viewer: one map, the back-end chosen from a drop-down, with load timings.

import { Deck, MapView } from "../vendor/deck-gl-raster.js";
import { auth, choices, fmtMB, fmtMs, loadAll, NEW_HAVEN, pathViews, productOptions, signInBox, Slot } from "./app.js";

const $ = (id) => document.getElementById(id);
const params = new URLSearchParams(location.hash.slice(1));

const { catalog, cfg } = await loadAll();
const opts = choices(cfg);
productOptions($("product"), catalog);
for (const c of opts) $("backend").append(new Option(c.label, c.key));
$("product").value = params.get("product") || "landsat-truecolor";
$("backend").value = params.get("backend") || opts[0].key;

let slot = null;
let viewState = { ...NEW_HAVEN, zoom: 9 };
let viewChangedAt = performance.now();
const session = { views: 0, ms: 0 };

const deck = new Deck({
  parent: $("map"),
  views: new MapView({ repeat: true }),
  initialViewState: viewState,
  controller: true,
  onViewStateChange: ({ viewState: vs }) => {
    viewState = vs;
    viewChangedAt = performance.now();
    watch();
    return vs;
  },
  getTooltip: null,
});

function providers(p) {
  const sel = $("provider");
  sel.innerHTML = "";
  const [backend] = $("backend").value.split(":");
  const usable = backend === "ogc" || backend === "hybrid";
  $("provider-label").hidden = !usable || p.providers.length < 2;
  sel.append(new Option(`default (${p.default_provider})`, ""));
  for (const pr of p.providers.slice(1)) sel.append(new Option(pr, pr));
}

function rebuild() {
  const p = catalog.byId[$("product").value];
  const c = opts.find((o) => o.key === $("backend").value);
  if (document.activeElement !== $("provider")) providers(p);
  slot = new Slot({ ...c, provider: $("provider").value || null });
  slot.deck = deck;
  slot.setProduct(p, cfg, catalog);
  location.hash = new URLSearchParams({ product: p.id, backend: c.key }).toString();
  render();
  viewChangedAt = performance.now();
  watch();
}

function render() {
  deck.setProps({ layers: auth.signedIn() ? [slot.layer()].filter(Boolean) : [] });
}

let watching = 0;
async function watch() {
  const id = ++watching;
  const t0 = viewChangedAt;
  const before = { requests: slot.meter.requests, bytes: slot.meter.bytes };
  const r = await slot.settled(t0);
  if (id !== watching) return; // the view moved on
  const reqs = slot.meter.requests - before.requests;
  const bytes = slot.meter.bytes - before.bytes;
  $("last").innerHTML = `<dt>Loaded in</dt><dd>${fmtMs(r.ms)}</dd><dt>Requests</dt><dd>${reqs}</dd><dt>Bytes</dt><dd>${fmtMB(bytes)}</dd>`;
  session.views++;
  if (Number.isFinite(r.ms)) session.ms += r.ms;
  const m = slot.meter;
  const sorted = [...m.ms].sort((a, b) => a - b);
  const p50 = sorted[Math.floor(sorted.length / 2)];
  $("session").innerHTML = `<dt>Requests</dt><dd>${m.requests} (${m.errors} failed)</dd><dt>Bytes</dt><dd>${fmtMB(m.bytes)}</dd>
    <dt>Request p50</dt><dd>${fmtMs(p50)}</dd>${slot.error ? `<dt>Error</dt><dd>${slot.error}</dd>` : ""}`;
}

async function goto(v) {
  viewState = { longitude: v.longitude, latitude: v.latitude, zoom: v.zoom, pitch: 0, bearing: 0, transitionDuration: 0 };
  viewChangedAt = performance.now();
  deck.setProps({ initialViewState: { ...viewState } });
  return slot.settled(viewChangedAt);
}

async function runPath() {
  await auth.valid();
  const p = catalog.byId[$("product").value];
  rebuild();
  const rows = [];
  for (const v of pathViews(p)) {
    const b = { requests: slot.meter.requests, bytes: slot.meter.bytes };
    const r = await goto(v);
    rows.push({ step: v.name, zoom: v.zoom, ms: r.ms, requests: slot.meter.requests - b.requests, bytes: slot.meter.bytes - b.bytes });
  }
  const total = rows.reduce((a, r) => a + (Number.isFinite(r.ms) ? r.ms : 0), 0);
  $("path-table").innerHTML = `<tr><th>Step</th><th>z</th><th>Time</th><th>Req.</th></tr>` +
    rows.map((r) => `<tr><td>${r.step}</td><td>${r.zoom}</td><td>${fmtMs(r.ms)}</td><td>${r.requests}</td></tr>`).join("") +
    `<tr><th>Total</th><td></td><th>${fmtMs(total)}</th><th>${rows.reduce((a, r) => a + r.requests, 0)}</th></tr>`;
  return { rows, total_ms: total, bytes: slot.meter.bytes, requests: slot.meter.requests, errors: slot.meter.errors };
}

$("product").onchange = rebuild;
$("backend").onchange = rebuild;
$("provider").onchange = rebuild;
$("run-path").onclick = () => runPath();
$("home").onclick = () => goto({ ...NEW_HAVEN, zoom: catalog.byId[$("product").value].max_zoom - 2 });
signInBox($("signin"), rebuild);
rebuild();

// For the browser benchmark (bench/browser.mjs).
window.bench = {
  choices: opts.map((o) => o.key),
  setTokens: (t) => {
    auth.setTokens(t);
    signInBox($("signin"), rebuild);
    rebuild();
  },
  select: (product, backend, provider = "") => {
    $("product").value = product;
    $("backend").value = backend;
    providers(catalog.byId[product]);
    $("provider").value = provider;
    rebuild();
  },
  runPath,
  state: () => ({ error: slot?.error, layers: deck.props.layers.map((l) => l.id), viewState, meter: { ...slot.meter, ms: slot.meter.ms.length } }),
  ready: true,
};
