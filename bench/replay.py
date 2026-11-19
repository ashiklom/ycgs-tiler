"""Replay the pan + zoom path's tile requests against one back-end, the way a
map viewer would: each step's new tiles in parallel (at most CONCURRENCY in
flight, like Bowerbird's TileLayer maxRequests = 8), steps one after another.

Per request: status, time to first byte, total time, bytes, redirect hops,
CloudFront cache status (x-cache) and server timing. Per step: wall time
from its first request to its last byte (what the user waits for).
"""

from __future__ import annotations

import asyncio
import statistics
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field

import httpx
from path import Step

CONCURRENCY = 8


@dataclass
class Request:
    tile: tuple[int, int, int]
    url: str
    status: int = 0
    ttfb_ms: float = 0.0
    total_ms: float = 0.0
    bytes: int = 0
    hops: int = 0
    x_cache: str | None = None
    server_timing: str | None = None
    provider: str | None = None
    error: str | None = None


@dataclass
class StepResult:
    name: str
    zoom: int
    wall_ms: float
    requests: list[Request] = field(default_factory=list)


# A tile request: (url, headers). Returning None skips the tile (outside the product's coverage).
UrlFor = Callable[[int, int, int], "tuple[str, dict[str, str]] | None"]


async def fetch(client: httpx.AsyncClient, sem: asyncio.Semaphore, tile, url: str, headers: dict) -> Request:
    r = Request(tile=tile, url=url)
    async with sem:
        t0 = time.perf_counter()
        try:
            hops = 0
            req_url, req_headers = url, headers
            while True:
                async with client.stream("GET", req_url, headers=req_headers) as resp:
                    if resp.is_redirect and hops < 5:
                        hops += 1
                        nxt = resp.headers["location"]
                        nxt = str(httpx.URL(req_url).join(nxt))
                        # Browsers drop Authorization when a redirect leaves the origin.
                        if httpx.URL(nxt).host != httpx.URL(req_url).host:
                            req_headers = {k: v for k, v in req_headers.items() if k.lower() != "authorization"}
                        req_url = nxt
                        continue
                    r.ttfb_ms = (time.perf_counter() - t0) * 1000
                    n = 0
                    async for chunk in resp.aiter_raw():
                        n += len(chunk)
                    r.status, r.bytes, r.hops = resp.status_code, n, hops
                    r.x_cache = resp.headers.get("x-cache")
                    r.server_timing = resp.headers.get("server-timing")
                    r.provider = resp.headers.get("x-ycgs-provider")
                    break
        except Exception as e:  # noqa: BLE001 - recorded, not raised
            r.error = f"{type(e).__name__}: {e}"[:300]
        r.total_ms = (time.perf_counter() - t0) * 1000
    return r


async def run_path(steps: list[Step], url_for: UrlFor, client: httpx.AsyncClient) -> list[StepResult]:
    sem = asyncio.Semaphore(CONCURRENCY)
    results = []
    for s in steps:
        jobs = [(t, *u) for t in s.tiles if (u := url_for(*t)) is not None]
        t0 = time.perf_counter()
        reqs = await asyncio.gather(*(fetch(client, sem, t, url, h) for t, url, h in jobs))
        results.append(StepResult(s.name, s.view.zoom, (time.perf_counter() - t0) * 1000, list(reqs)))
    return results


def new_client(http2: bool = True) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        http2=http2,
        timeout=httpx.Timeout(60.0, connect=10.0),
        limits=httpx.Limits(max_connections=32, max_keepalive_connections=32),
        follow_redirects=False,  # followed by hand, to time and count hops
    )


def pct(values: list[float], p: float) -> float:
    if not values:
        return float("nan")
    v = sorted(values)
    k = (len(v) - 1) * p
    lo, hi = int(k), min(int(k) + 1, len(v) - 1)
    return v[lo] + (v[hi] - v[lo]) * (k - lo)


def summarize(results: list[StepResult]) -> dict:
    reqs = [r for s in results for r in s.requests]
    # 404 is the tiler's "outside the data", 204 the dispatcher's: empty tiles, not failures.
    ok = [r for r in reqs if r.error is None and (200 <= r.status < 300 or r.status == 404)]
    return {
        "path_ms": sum(s.wall_ms for s in results),
        "steps_ms": {s.name: round(s.wall_ms, 1) for s in results},
        "requests": len(reqs),
        "ok": len(ok),
        "errors": len(reqs) - len(ok),
        "error_samples": sorted({(r.error or str(r.status)) for r in reqs if r not in ok})[:5],
        "bytes": sum(r.bytes for r in ok),
        "ttfb_p50": pct([r.ttfb_ms for r in ok], 0.5),
        "ttfb_p95": pct([r.ttfb_ms for r in ok], 0.95),
        "total_p50": pct([r.total_ms for r in ok], 0.5),
        "total_p95": pct([r.total_ms for r in ok], 0.95),
        "total_max": max((r.total_ms for r in ok), default=float("nan")),
        "cache_hits": sum(1 for r in ok if r.x_cache and "Hit" in r.x_cache),
        "redirects": sum(r.hops for r in ok),
        "mean_tile_kb": statistics.mean([r.bytes / 1024 for r in ok]) if ok else float("nan"),
    }


def as_json(results: list[StepResult]) -> list[dict]:
    return [asdict(s) for s in results]
