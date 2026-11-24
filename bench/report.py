"""Markdown tables from a benchmark run (bench/run_all.sh): docs/benchmarks/<date>.md.

    uv run bench/report.py bench/results/2026-11-19
"""

from __future__ import annotations

import json
import math
import statistics
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(p: Path):
    return json.loads(p.read_text()) if p.exists() else []


def ms(v) -> str:
    if v is None or math.isnan(v):
        return "–"
    return f"{v / 1000:.1f} s" if v >= 1000 else f"{v:.0f} ms"


def mb(b) -> str:
    return "–" if b is None else f"{b / 1e6:.1f}" if b >= 1e5 else f"{b / 1e6:.2f}"


def med(xs):
    xs = [x for x in xs if x is not None and not math.isnan(x)]
    return statistics.median(xs) if xs else None


def table(rows: list[list], head: list[str]) -> list[str]:
    return ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)] + ["| " + " | ".join(map(str, r)) + " |" for r in rows]


API_COLS = [
    ("dev-tiler", "direct", "1 direct"), ("dev-tiler", "cloudfront", "1 CF"),
    ("ogc", "direct", "2 direct"), ("ogc", "cloudfront", "2 CF"),
    ("ogc", "direct+proxy", "2 direct proxy"), ("ogc", "cloudfront+proxy", "2 CF proxy"),
    ("pmtiles", "s3", "3 S3"), ("pmtiles", "cloudfront", "3 CF"),
    ("hybrid", "direct", "4 direct"), ("hybrid", "cloudfront", "4 CF"),
    ("slim", "direct", "2b direct"), ("slim", "cloudfront", "2b CF"),
]


def partial_section(d: Path) -> list[str]:
    """Hybrid with partial PMTiles coverage (api-partial-<product>.json) against full coverage (api-full.json)
    and the dispatcher rendering everything."""
    files = sorted(d.glob("api-partial-*.json"))
    if not files:
        return []
    full = {(r["product"], r["variant"], r["pass"]): r["summary"] for r in load(d / "api-full.json")
            if r.get("run", 0) >= 0}
    body = []
    for f in files:
        rows = [r for r in load(f) if r.get("run", 0) >= 0]
        by = {(r["backend"], r["variant"], r["pass"]): r["summary"] for r in rows}
        pid = rows[0]["product"]
        for variant in ("direct", "cloudfront"):
            for pass_ in ("cold", "warm"):
                h, o, fu = by.get(("hybrid", variant, pass_)), by.get(("ogc", variant, pass_)), full.get((pid, variant, pass_))
                body.append([pid, variant, pass_, ms(fu["path_ms"]) if fu else "–", ms(h["path_ms"]) if h else "–",
                             ms(o["path_ms"]) if o else "–"])
    return table(body, ["Product", "Variant", "Pass", "Hybrid, full coverage", "Hybrid, partial coverage",
                        "Dispatcher, no PMTiles"]) + [""]


def api_section(d: Path) -> list[str]:
    rows = [r for f in sorted(d.glob("api-*.json")) if not f.name.startswith(("api-partial-", "api-full"))
            for r in load(f) if r.get("run", 0) >= 0] + [
        {"backend": "pmtiles", "variant": r["variant"], "product": r["product"], "provider": "pmtiles",
         "pass": r["pass"], "summary": {"path_ms": r["path_ms"], "bytes": r["bytes"], "errors": 0, "requests": r["requests"],
                                        "total_p50": None, "cache_hits": 0}}
        for r in load(d / "pmtiles.json")]
    if not rows:
        return []
    # Default provider only in the main table; provider=tiler alternatives listed apart.
    cell = defaultdict(dict)
    alt = []
    for r in rows:
        key = (r["backend"], r["variant"])
        if r["backend"] in ("ogc", "hybrid", "slim") and r["provider"] == "tiler" and r["product"] in ("smap-rootzone", "viirs-lst"):
            alt.append(r)
            continue
        cell[r["product"]][(key, r["pass"])] = r["summary"]
    products = list(dict.fromkeys(r["product"] for r in rows))
    out = []
    for pass_, title in (("cold", "CloudFront cold (invalidated)"), ("warm", "repeated (CloudFront warm)")):
        body = []
        for p in products:
            line = [p]
            for b, v, _ in API_COLS:
                s = cell[p].get(((b, v), pass_))
                if s is None:
                    line.append("")
                else:
                    err = f" ({s['errors']} err)" if s.get("errors") else ""
                    line.append(ms(s["path_ms"]) + err)
            body.append(line)
        out += [f"#### Whole path, {title}", ""] + table(body, ["Product"] + [c for *_, c in API_COLS]) + [""]
    body = []
    for p in products:
        line = [p]
        for b, v, _ in API_COLS:
            s = cell[p].get(((b, v), "cold"))
            line.append("" if s is None else mb(s["bytes"]))
        body.append(line)
    out += ["#### Data transferred over the path (MB)", ""] + table(body, ["Product"] + [c for *_, c in API_COLS]) + [""]
    if alt:
        body = [[r["product"], r["backend"], r["variant"], r["pass"], ms(r["summary"]["path_ms"])] for r in alt]
        out += ["#### Our tiler instead of GIBS (`provider=tiler`)", ""] + table(body, ["Product", "Back-end", "Variant", "Pass", "Path"]) + [""]
    return out


def browser_section(d: Path) -> list[str]:
    rows = load(d / "browser.json")
    if not rows:
        return []
    agg = defaultdict(list)
    for r in rows:
        agg[(r["product"], r["backend"], r["pass"], r["run"])].append(r)
    backends = list(dict.fromkeys(r["backend"] for r in rows))
    products = list(dict.fromkeys(r["product"] for r in rows))
    out = []
    for run in sorted({r["run"] for r in rows}):
        for pass_ in ("cold", "warm"):
            body = []
            for p in products:
                line = [p]
                for b in backends:
                    rs = agg.get((p, b, pass_, run), [])
                    t = med([x.get("total_ms") for x in rs])
                    e = sum(x.get("errors") or 0 for x in rs)
                    line.append(ms(t) + (f" ({e} err)" if e else ""))
                body.append(line)
            out += [f"#### Run {run + 1}, {pass_}", ""] + table(body, ["Product"] + backends) + [""]
    return out


def cold_section(d: Path) -> list[str]:
    body = []
    for f in sorted(d.glob("cold-*.json")):
        rows = load(f)
        groups = defaultdict(list)
        label = f.stem.removeprefix("cold-")  # e.g. slim-fresh / slim-used: the same back-end in two states
        for r in rows:
            groups[(label, r["deployment"], r["request"])].append(r)
        for (b, dep, req), rs in sorted(groups.items()):
            ok = [r for r in rs if 200 <= r["status"] < 400]
            inits = [i["ms"] for r in rs for i in r["init"] if i["phase"] == "init"]
            timeouts = sum(1 for r in rs for i in r["init"] if i["status"] == "timeout")
            body.append([b, dep, req, f"{len(ok)}/{len(rs)}", ms(med([r["cold_ms"] for r in rs])),
                         ms(max((r["cold_ms"] for r in rs), default=None)), ms(med([r["warm_ms"] for r in rs])),
                         ms(med(inits)), timeouts])
    if not body:
        return []
    return table(body, ["Back-end", "Deployment", "Request", "OK", "Cold (median)", "Cold (max)", "Next request",
                        "Init phase", "Init timeouts"]) + [""]


def main() -> None:
    d = Path(sys.argv[1]).resolve()
    out = [f"# Benchmark results, {d.name}", "",
           "Generated by `bench/report.py` from `bench/" + str(d.relative_to(ROOT / "bench")) + "` "
           "(method: [../benchmarks.md](../benchmarks.md)). Times are for the whole pan + zoom path "
           "(13 views), summed over its steps; columns are back-end and variant (1 dev tiler, 2 OGC dispatcher, "
           "3 static PMTiles, 4 hybrid, 2b the dispatcher as zip packages with a router; CF = through CloudFront).", ""]
    sec = api_section(d)
    if sec:
        out += ["## API level (Lambdas warmed up first)", "",
                ("Empty cells: the variant is the same as another for that product (back-end 1's CloudFront variant only "
                "changes the tiler's products; proxying only changes products from outside providers)."), ""] + sec
    pt = partial_section(d)
    if pt:
        out += ["## Hybrid with partial PMTiles coverage", "",
                ("Archives without the finest zoom level, at another time step than the full samples: the hybrid "
                 "reads the coarser tiles from PMTiles and renders the finest ones. Full coverage: the benchmark "
                 "samples at the representative time, run in the same session."), ""] + pt
    b = browser_section(d)
    if b:
        out += ["## Browser (front-end, Playwright, software WebGL)", "",
                ("Time for every view of the path to finish loading in the page (tiles fetched, decoded, colored where "
                 "the back-end sends raw values, and drawn)."), ""] + b
    c = cold_section(d)
    if c:
        out += ["## Lambda cold starts (SnapStart off)", "",
                ("A new version per deployment, then one request: `/healthz` (initialization only) or one tile. "
                 "*Init phase* is Lambda's initialization report; a timeout there (10 s limit) makes Lambda initialize "
                 "again inside the request."), ""] + c
    dest = ROOT / "docs" / "benchmarks" / f"{d.name}.md"
    dest.parent.mkdir(exist_ok=True)
    dest.write_text("\n".join(out))
    print(dest.relative_to(ROOT))


if __name__ == "__main__":
    main()
