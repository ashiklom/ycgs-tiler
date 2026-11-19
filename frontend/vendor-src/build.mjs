import { build } from "esbuild";
import { readFileSync, writeFileSync } from "node:fs";

await build({
  entryPoints: ["entry.js"],
  bundle: true,
  format: "esm",
  minify: true,
  legalComments: "external",
  outfile: "../vendor/pmtiles-aws4fetch.js",
});
const lock = JSON.parse(readFileSync("package-lock.json", "utf8"));
const versions = Object.fromEntries(
  Object.entries(lock.packages).filter(([k]) => k.startsWith("node_modules/") && !k.includes("esbuild"))
    .map(([k, v]) => [k.slice("node_modules/".length), v.version]),
);
writeFileSync("../vendor/pmtiles-aws4fetch.versions.json", JSON.stringify(versions, null, 1) + "\n");
