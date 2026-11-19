"""API-level benchmark of static PMTiles (back-end 3): no server, just byte ranges.

    aws-sso exec -p AWSPartnerYCGS:AdministratorAccess -- uv run bench/pmtiles_api.py \\
        --variants s3,cloudfront --products core --out bench/results/pmtiles-<date>.json

For each step of the pan + zoom path: read the step's tiles from the
product's archive (header and root directory once per archive, leaf
directories as needed, then one range request per tile; at most 8 in flight)
and stitch them into the view's mosaic (decode + paste, as a map does), timed
separately. Variants:

    s3          straight from the regional bucket with local AWS credentials (aws-sso): "no server"
    cloudfront  through CloudFront (JWT checked at the edge; cached)
"""

from __future__ import annotations

import argparse
import asyncio
import io
import json
import time
from collections import OrderedDict
from pathlib import Path

import path as bench_path
import replay
from api import CORE
from auth import Tokens, config
from targets import P

TILE = 512


class Reader:
    """A PMTiles archive read with range requests (header + root, leaf LRU), every request timed."""

    def __init__(self, get_range):
        self.get_range = get_range
        self.header = self.root = None
        self.leaves: OrderedDict = OrderedDict()
        self.requests = 0
        self.bytes = 0

    async def _range(self, start: int, length: int) -> bytes:
        self.requests += 1
        data = await self.get_range(start, length)
        self.bytes += len(data)
        return data

    async def tile(self, z, x, y) -> bytes | None:
        from pmtiles.tile import deserialize_directory, deserialize_header, find_tile, zxy_to_tileid

        if self.header is None:
            head = await self._range(0, 16384)
            h = deserialize_header(head[:127])
            self.root = deserialize_directory(head[h["root_offset"]:h["root_offset"] + h["root_length"]])
            self.header = h
        tid, d = zxy_to_tileid(z, x, y), self.root
        for _ in range(4):
            e = find_tile(d, tid)
            if e is None:
                return None
            if e.run_length > 0:
                return await self._range(self.header["tile_data_offset"] + e.offset, e.length)
            k = (e.offset, e.length)
            if k not in self.leaves:
                self.leaves[k] = deserialize_directory(await self._range(self.header["leaf_directory_offset"] + e.offset, e.length))
            d = self.leaves[k]
        return None


def stitch(tiles: dict[tuple[int, int, int], bytes]) -> float:
    """Decode the step's tiles and paste them into one mosaic (ms)."""
    from PIL import Image

    t0 = time.perf_counter()
    if tiles:
        xs = [t[1] for t in tiles]
        ys = [t[2] for t in tiles]
        mosaic = Image.new("RGBA", ((max(xs) - min(xs) + 1) * TILE, (max(ys) - min(ys) + 1) * TILE))
        for (z, x, y), data in tiles.items():
            mosaic.paste(Image.open(io.BytesIO(data)).convert("RGBA"), ((x - min(xs)) * TILE, (y - min(ys)) * TILE))
    return (time.perf_counter() - t0) * 1000


async def run(pid: str, variant: str, tokens: Tokens) -> dict:
    p = P.get(pid)
    cfg = config()["04-pmtiles"]
    per = P.period(p, None)
    key = f"{pid}/{per.start.strftime('%Y%m%dT%H%M') if per else 'static'}.webp.pmtiles"
    async with replay.new_client() as client:
        if variant == "s3":
            import obstore
            from obstore.store import S3Store

            b = cfg["buckets"][p.deployment]
            store = S3Store(b["bucket"], region=b["region"])

            async def get_range(start, length):
                return bytes(await obstore.get_range_async(store, key, start=start, length=length))
        else:
            url = f"{cfg['url']}/{key}"
            hdr = tokens.header()

            async def get_range(start, length):
                r = await client.get(url, headers={**hdr, "Range": f"bytes={start}-{start + length - 1}"})
                r.raise_for_status()
                return r.content

        reader = Reader(get_range)
        sem = asyncio.Semaphore(replay.CONCURRENCY)
        steps = []
        for s in bench_path.steps(p.min_zoom, p.max_zoom):
            async def one(t):
                async with sem:
                    t0 = time.perf_counter()
                    data = await reader.tile(*t)
                    return t, data, (time.perf_counter() - t0) * 1000

            r0, b0 = reader.requests, reader.bytes
            t0 = time.perf_counter()
            got = await asyncio.gather(*(one(t) for t in s.tiles))
            fetch_ms = (time.perf_counter() - t0) * 1000
            tiles = {t: d for t, d, _ in got if d}
            stitch_ms = await asyncio.to_thread(stitch, tiles)
            steps.append({"name": s.name, "zoom": s.view.zoom, "tiles": len(s.tiles), "found": len(tiles),
                          "fetch_ms": fetch_ms, "stitch_ms": stitch_ms, "requests": reader.requests - r0,
                          "bytes": reader.bytes - b0, "tile_ms_p50": replay.pct([m for *_, m in got], 0.5)})
    return {"backend": "pmtiles", "variant": variant, "product": pid,
            "path_ms": sum(s["fetch_ms"] + s["stitch_ms"] for s in steps),
            "fetch_ms": sum(s["fetch_ms"] for s in steps), "stitch_ms": sum(s["stitch_ms"] for s in steps),
            "requests": sum(s["requests"] for s in steps), "bytes": sum(s["bytes"] for s in steps),
            "tiles": sum(s["tiles"] for s in steps), "found": sum(s["found"] for s in steps), "steps": steps}


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--variants", default="s3,cloudfront")
    ap.add_argument("--products", default="core")
    ap.add_argument("--runs", type=int, default=2)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    pids = CORE if a.products == "core" else list(P.products()) if a.products == "all" else a.products.split(",")
    tokens = Tokens()
    rows = []
    for run in range(a.runs):
        if "cloudfront" in a.variants:
            from targets import invalidate

            print("invalidating the PMTiles CloudFront cache", flush=True)
            invalidate("pmtiles")
        for variant in a.variants.split(","):
            for pid in pids:
                for pass_ in ("cold", "warm"):
                    tokens.access()
                    try:
                        r = await run(pid, variant, tokens)
                    except Exception as e:  # noqa: BLE001 - e.g. no archive for this product
                        print(f"pmtiles {variant} {pid}: {type(e).__name__}: {e}")
                        continue
                    r.update(run=run, **{"pass": pass_})
                    rows.append(r)
                    print(f"pmtiles   {variant:11s} {pid:20s} {pass_} {r['path_ms']:8.0f} ms (fetch {r['fetch_ms']:.0f}, "
                          f"stitch {r['stitch_ms']:.0f})  {r['found']}/{r['tiles']} tiles  {r['requests']} req  "
                          f"{r['bytes'] / 1e6:.2f} MB", flush=True)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(rows, indent=1))


if __name__ == "__main__":
    asyncio.run(main())
