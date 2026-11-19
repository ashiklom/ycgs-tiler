// Browser benchmark: the front-end (frontend/index.html) runs the pan + zoom
// path with each back-end; this records how long each step takes to load.
//
//   node bench/browser/browser.mjs --url http://localhost:8090 \
//     --products landsat-truecolor,goes-lst --backends ogc:direct,ogc:cloudfront --runs 1 --out bench/results/browser.json
//
// Each pass is a fresh browser context (empty browser cache), viewport 1400 x
// 900 at device pixel ratio 1, software WebGL (SwiftShader). Per run, every
// CloudFront distribution used is invalidated first (bench/invalidate.py; needs
// aws-sso), then per product and back-end a cold pass (CloudFront misses) and a
// warm pass (hits). Tokens come from frontend/dev-tokens.json (`just dev-tokens`,
// refreshed here before each run).

import { execFileSync } from "node:child_process";
import { mkdirSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "../..");
const args = process.argv.slice(2);
const opt = (name, dflt) => {
  const i = args.indexOf(`--${name}`);
  return i >= 0 ? args[i + 1] : dflt;
};
const url = opt("url", "http://localhost:8090");
const products = opt("products", "landsat-truecolor").split(",");
const backends = opt("backends", "dev-tiler:direct,ogc:direct,pmtiles:cloudfront,hybrid:direct").split(",");
const runs = Number(opt("runs", "1"));
const out = opt("out", "bench/results/browser.json");
const invalidate = opt("invalidate", "yes") === "yes";

const sh = (cmd, a) => execFileSync(cmd, a, { cwd: ROOT, stdio: ["ignore", "pipe", "inherit"] }).toString();

const browser = await chromium.launch({ args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] });
const rows = [];
for (let run = 0; run < runs; run++) {
  sh("uv", ["run", "scripts/dev_tokens.py"]);
  if (invalidate) {
    const families = [...new Set(backends.filter((b) => b.includes("cloudfront")).map((b) => b.split(":")[0]))];
    if (families.length) {
      console.log(`invalidating ${families.join(", ")}`);
      sh("aws-sso", ["exec", "-p", "AWSPartnerYCGS:AdministratorAccess", "--", "uv", "run", "bench/invalidate.py", ...families]);
    }
  }
  for (const product of products)
    for (const backend of backends)
      for (const pass of ["cold", "warm"]) {
        const ctx = await browser.newContext({ viewport: { width: 1400, height: 900 }, deviceScaleFactor: 1 });
        const page = await ctx.newPage();
        const errors = [];
        page.on("pageerror", (e) => errors.push(e.message));
        await page.goto(`${url}/index.html#product=${product}&backend=${backend}`);
        await page.waitForFunction(() => window.bench?.ready, null, { timeout: 30000 });
        // The map's own panel is 1400 x 900 minus the controls and readout: make it the full viewport.
        await page.addStyleTag({ content: ".app-header,.bench-controls,.bench-readout{display:none!important} body{height:900px}" });
        const t0 = Date.now();
        let r;
        try {
          r = await page.evaluate(() => window.bench.runPath());
        } catch (e) {
          r = { error: e.message };
        }
        const row = { run, pass, product, backend, wall_ms: Date.now() - t0, ...r, page_errors: errors.slice(0, 3) };
        rows.push(row);
        console.log(`${backend.padEnd(20)} ${product.padEnd(20)} ${pass} ${Math.round(r.total_ms ?? NaN)} ms  ${r.requests ?? "?"} req  ${((r.bytes ?? 0) / 1e6).toFixed(2)} MB  ${r.errors ?? "?"} failed${r.error ? `  ${r.error}` : ""}`);
        await ctx.close();
      }
}
await browser.close();
mkdirSync(dirname(resolve(ROOT, out)), { recursive: true });
writeFileSync(resolve(ROOT, out), JSON.stringify(rows, null, 1));
console.log(`wrote ${out}`);
