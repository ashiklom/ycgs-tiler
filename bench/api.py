"""API-level benchmark: replay the pan + zoom path (path.py) against each back-end.

    uv run bench/api.py --backends dev-tiler,ogc --variants direct,cloudfront \\
        --products core --runs 2 --out bench/results/api-2026-11-19.json

Each run starts by invalidating the CloudFront distributions it uses (needs
AWS credentials: run under aws-sso exec), then per product a cold pass
(CloudFront misses, the origin renders) and a warm pass (the same requests
again: CloudFront hits). A token is minted or refreshed before each pass,
outside the timing. Lambda cold starts are not forced (see cold.py): the
first run after a deploy has them.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import time
from pathlib import Path

import path as bench_path
import replay
import targets as T
from auth import Tokens

CORE = [
    "landsat-truecolor", "naip-truecolor", "3dep-hillshade", "ct-ortho-truecolor", "ct-lidar-elevation",
    "nisar-balanced", "smap-rootzone", "chirps-precip", "viirs-lst", "goes-lst", "viirs-nightlights", "era5-t2m",
]


def build_targets(backend: str, variant: str, pids: list[str], tokens: Tokens, when: str | None = None) -> list[T.Target]:
    out = []
    for pid in pids:
        prod = T.P.get(pid)
        if backend == "dev-tiler":
            # Only the tiler's requests go through CloudFront; outside sources are the same in both variants.
            if "+proxy" in variant or (variant == "cloudfront" and prod.raw["native"]["type"] not in ("tiler", "zarr")):
                continue
            t = T.native_target(prod, variant, tokens)
            if t is not None:
                out.append(t)
        else:
            # Proxying only changes products from outside providers.
            if "+proxy" in variant and prod.default_provider == "tiler":
                continue
            out.append(T.ogc_target(backend, prod, variant, tokens, when=when))
            # Products with an outside default and our tiler as an alternative: both.
            if "tiler" in prod.providers and prod.default_provider != "tiler" and "+proxy" not in variant:
                out.append(T.ogc_target(backend, prod, variant, tokens, provider="tiler", when=when))
    return out


async def run_target(t: T.Target, tokens: Tokens, run: int) -> list[dict]:
    steps = bench_path.steps(t.product.min_zoom, t.product.max_zoom)
    rows = []
    for pass_ in ("cold", "warm"):
        tokens.access()  # mint / refresh outside the timing
        async with replay.new_client() as client:
            t0 = time.time()
            results = await replay.run_path(steps, t.url_for, client)
        s = replay.summarize(results)
        rows.append({
            "backend": t.backend, "variant": t.variant, "product": t.product.id, "provider": t.note,
            "run": run, "pass": pass_, "started": t0, "summary": s, "steps": replay.as_json(results),
        })
        print(f"{t.backend:9s} {t.variant:18s} {t.product.id:20s} {t.note:22s} {pass_} "
              f"{s['path_ms']:8.0f} ms  {s['ok']:3d}/{s['requests']:<3d} ok  p50 {s['total_p50']:6.0f} ms  "
              f"{s['bytes'] / 1e6:6.2f} MB  hits {s['cache_hits']}", flush=True)
    return rows


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--backends", default="dev-tiler,ogc")
    ap.add_argument("--variants", default="direct,cloudfront")
    ap.add_argument("--products", default="core", help="core | all | comma-separated ids")
    ap.add_argument("--runs", type=int, default=2)
    ap.add_argument("--out", required=True)
    ap.add_argument("--datetime", help="dispatchers only: this time step for every product (default: each one's own)")
    ap.add_argument("--warmup", action="store_true",
                    help="first one unrecorded path per deployment and variant (Lambdas scaled up and initialized)")
    a = ap.parse_args()

    pids = CORE if a.products == "core" else list(T.P.products()) if a.products == "all" else a.products.split(",")
    tokens = Tokens()
    rows: list[dict] = []
    if a.warmup:
        one_per_deployment = list({T.P.get(p).deployment: p for p in pids}.values())
        for backend in a.backends.split(","):
            for variant in a.variants.split(","):
                for t in build_targets(backend, variant, one_per_deployment, tokens):
                    print(f"warm-up {backend} {variant} {t.product.id}", flush=True)
                    await run_target(t, tokens, -1)
    for run in range(a.runs):
        for backend in a.backends.split(","):
            if any(v.startswith("cloudfront") for v in a.variants.split(",")) and backend in T.STACKS and backend != "pmtiles":
                print(f"invalidating {backend}'s CloudFront cache", flush=True)
                T.invalidate(backend)
            for variant in a.variants.split(","):
                for t in build_targets(backend, variant, pids, tokens, a.datetime):
                    rows += await run_target(t, tokens, run)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    raw = out.parent / "raw" / out.name
    raw.parent.mkdir(parents=True, exist_ok=True)
    raw.write_text(json.dumps(rows))
    out.write_text(json.dumps([{k: v for k, v in r.items() if k != "steps"} for r in rows], indent=1))
    print(f"wrote {out} ({len(rows)} passes; per-request detail in {raw})")


if __name__ == "__main__":
    asyncio.run(main())
