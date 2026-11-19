"""Lambda cold starts (SnapStart off): force new execution environments and time the first requests.

    aws-sso exec -p AWSPartnerYCGS:AdministratorAccess -- uv run bench/cold.py --backend ogc --runs 3

Each run publishes a new version of every regional function with a changed
environment variable (BENCH_COLD) and points the `live` alias at it, so the
next request lands on a fresh environment. Then one request per deployment:
/healthz (init only) and, again after a fresh publish, a real tile. Init
durations come from the platform.initReport log records.

This drifts from OpenTofu's state (environment, alias version); the next
`just apply` of the stack puts it back.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import boto3
import httpx
from auth import Tokens, config
from targets import STACKS

# A tile each deployment renders itself (dispatcher) or a preset tile (dev tiler).
PROBES = {
    "ogc": {"nasa": "/xyz/viirs-nightlights/8/75/94.png", "noaa": "/xyz/goes-lst/5/9/11.png",
            "ecmwf": "/xyz/era5-t2m/6/18/23.png"},
    "dev-tiler": {"nasa": "/datasets/viirs-blackmarble/radiance/tiles/WebMercatorQuad/8/75/94.png?tilesize=512",
                  "noaa": "/datasets/goes19-lst/celsius/tiles/WebMercatorQuad/5/9/11.png?tilesize=512&datetime=2026-06-03T18:00:00Z",
                  "ecmwf": "/datasets/era5-land-t2m/celsius/tiles/WebMercatorQuad/6/18/23.png?tilesize=512"},
}
PROBES["hybrid"] = PROBES["ogc"]
PROBES["slim"] = PROBES["ogc"]
# Answered by the router alone (slim): OGC metadata, and an outside provider's redirect (noaa only).
ROUTER_ONLY = {"collections": "/collections/era5-t2m", "redirect": "/xyz/landsat-truecolor/11/604/765.png"}


def fresh_unpublished(fn: str, region: str) -> None:
    """New execution environments for a function invoked unqualified (the router)."""
    lam = boto3.client("lambda", region_name=region)
    cfg = lam.get_function_configuration(FunctionName=fn)
    env = cfg["Environment"]["Variables"] | {"BENCH_COLD": str(time.time())}
    lam.update_function_configuration(FunctionName=fn, Environment={"Variables": env})
    lam.get_waiter("function_updated_v2").wait(FunctionName=fn)


def fresh(fn: str, region: str) -> str:
    lam = boto3.client("lambda", region_name=region)
    cfg = lam.get_function_configuration(FunctionName=fn, Qualifier="live")
    env = cfg["Environment"]["Variables"] | {"BENCH_COLD": str(time.time())}
    lam.update_function_configuration(FunctionName=fn, Environment={"Variables": env})
    lam.get_waiter("function_updated_v2").wait(FunctionName=fn)
    v = lam.publish_version(FunctionName=fn)["Version"]
    lam.get_waiter("published_version_active").wait(FunctionName=fn, Qualifier=v)
    lam.update_alias(FunctionName=fn, Name="live", FunctionVersion=v)
    return v


def init_reports(fn: str, region: str, since_ms: int) -> list[dict]:
    logs = boto3.client("logs", region_name=region)
    out = []
    for _ in range(6):  # logs arrive with a delay
        ev = logs.filter_log_events(logGroupName=f"/aws/lambda/{fn}", startTime=since_ms,
                                    filterPattern='"platform.initReport"').get("events", [])
        out = [json.loads(e["message"])["record"] for e in ev]
        if out:
            break
        time.sleep(5)
    return [{"phase": r["phase"], "status": r["status"], "ms": round(r["metrics"]["durationMs"])} for r in out]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", default="ogc", choices=[k for k in STACKS if k != "pmtiles"])
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--out")
    a = ap.parse_args()
    tokens = Tokens()
    deps = config()[STACKS[a.backend]]["deployments"]
    rows = []
    for run in range(a.runs):
        for d, info in deps.items():
            router = info.get("router_function")
            probes = [("healthz", "/healthz")]
            if router:  # what the router answers alone, then a tile both functions start for
                probes += [("collections", ROUTER_ONLY["collections"])]
                if d == "noaa":
                    probes += [("redirect", ROUTER_ONLY["redirect"])]
            probes += [("tile", PROBES[a.backend][d])]
            for what, path in probes:
                fresh(info["function_name"], info["region"])
                if router:
                    fresh_unpublished(router, info["region"])
                since = int(time.time() * 1000)
                hdr = tokens.header()
                t0 = time.perf_counter()
                r = httpx.get(info["api_endpoint"] + path, headers=hdr, timeout=60)
                ms = (time.perf_counter() - t0) * 1000
                t1 = time.perf_counter()
                r2 = httpx.get(info["api_endpoint"] + path, headers=hdr, timeout=60)
                warm = (time.perf_counter() - t1) * 1000
                inits = init_reports(info["function_name"], info["region"], since)
                if router:
                    inits = [dict(i, function="router") for i in init_reports(router, info["region"], since)] + [
                        dict(i, function="tiler") for i in inits]
                row = {"backend": a.backend, "deployment": d, "run": run, "request": what, "status": r.status_code,
                       "cold_ms": round(ms), "warm_status": r2.status_code, "warm_ms": round(warm), "init": inits}
                rows.append(row)
                print(json.dumps(row), flush=True)
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(json.dumps(rows, indent=1))


if __name__ == "__main__":
    main()
