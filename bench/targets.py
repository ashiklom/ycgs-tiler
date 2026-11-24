"""Tile requests per back-end: what a map viewer using that back-end asks for.

    dev-tiler   Bowerbird's own paths (back-end 1): raw values colored in the
                browser. Tiler products (SMAP, CHIRPS, VIIRS, GOES, Black
                Marble) from the dev tiler as NPY; Landsat and NAIP straight
                from Planetary Computer (NPY / PNG); 3DEP and CT from Esri
                (float TIFF / JPEG-PNG); NISAR from VEDA's titiler-cmr. ERA5
                (zarrita, not tiled) is left out of the API benchmark.
                Variants: direct (regional API Gateway) or cloudfront; only
                the tiler requests change.
    ogc         The dispatcher (back-end 2): /xyz/{id}/{z}/{x}/{y}.png, server
                rendered. Variants: direct / cloudfront x redirect / proxy.
    hybrid      The hybrid dispatcher (back-end 4): same URLs, PMTiles first.
    pmtiles     Static PMTiles (back-end 3): see pmtiles_bench.py (not HTTP
                tiles; byte ranges of one archive).

Cold CloudFront runs come from invalidating the distribution first (the
tiler rejects unknown query parameters, so no cache-buster): api.py.
"""

from __future__ import annotations

import datetime as dt
import json
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlencode

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tiler" / "src"))
from auth import Tokens, config
from ycgs_titiler.ogc import products as P

STACKS = {"dev-tiler": "02-dev-tiler", "ogc": "03-ogc", "hybrid": "05-hybrid", "pmtiles": "04-pmtiles",
          "slim": "06-slim"}


@dataclass
class Target:
    backend: str
    variant: str
    product: P.Product
    url_for: object  # (z, x, y) -> (url, headers) | None
    note: str = ""


def endpoints(backend: str, variant: str) -> dict[str, str]:
    """Base URL per deployment (direct) or the one CloudFront URL for every deployment."""
    out = config()[STACKS[backend]]
    if variant.startswith("cloudfront"):
        return {d: out["url"] for d in ("nasa", "noaa", "ecmwf")}
    return {d: v["api_endpoint"] for d, v in out["deployments"].items()}


def _q(params: dict) -> str:
    return urlencode([(k, x) for k, v in params.items() for x in (v if isinstance(v, list) else [v])])


# region dev-tiler (Bowerbird's native paths)
def _pc_register(native: dict, prod: P.Product) -> str:
    cfg = dict(prod.providers.get("pc") or {"collection": native["collection"], "query": []})
    body = P.pc_search_body(cfg, P.period(prod, None))
    r = httpx.post(f"{P.catalog()['pc_api']}/mosaic/register", json=body, timeout=30)
    r.raise_for_status()
    return r.json().get("id") or r.json()["searchid"]


def native_target(prod: P.Product, variant: str, tokens: Tokens) -> Target | None:
    n = prod.raw["native"]
    per = P.period(prod, None)
    if n["type"] == "tiler":
        base = endpoints("dev-tiler", variant)[prod.deployment]
        params = {"tilesize": "512", "reproject": "nearest"}
        if (t := P.tiler_datetime(prod, per)) is not None:
            params["datetime"] = t

        def url_for(z, x, y):
            return (f"{base}/datasets/{n['preset']}/{n['render']}/tiles/WebMercatorQuad/{z}/{x}/{y}.npy?{_q(params)}",
                    tokens.header())

        return Target("dev-tiler", variant, prod, url_for, "tiler NPY")
    if n["type"] == "pc-mosaic":
        sid = _pc_register(n, prod)
        params = {"assets": n["assets"], "collection": n["collection"], "pixel_selection": "first"}
        if n.get("asset_bidx"):
            params["asset_bidx"] = n["asset_bidx"]
        api = P.catalog()["pc_api"]

        def url_for(z, x, y):
            if not P.intersects(prod, P.tile_bbox(z, x, y)):
                return None
            return f"{api}/mosaic/{sid}/tiles/WebMercatorQuad/{z}/{x}/{y}@2x.{n['format']}?{_q(params)}", {}

        return Target("dev-tiler", variant, prod, url_for, f"Planetary Computer {n['format']}")
    if n["type"] == "arcgis":
        def url_for(z, x, y):
            bbox = P.tile_bbox(z, x, y)
            if not P.intersects(prod, bbox):
                return None
            params = {"bbox": ",".join(f"{v:.3f}" for v in bbox), "bboxSR": "3857", "imageSR": "3857",
                      "size": "512,512", "f": "image", **n["params"]}
            return f"{n['url']}/exportImage?{_q(params)}", {}

        return Target("dev-tiler", variant, prod, url_for, "Esri raw" if n.get("raw") else "Esri image")
    if n["type"] == "titiler-cmr":
        params = dict(n["params"])
        params["temporal"] = f"{P.iso(per.start)}/{P.iso(per.end - dt.timedelta(seconds=1))}"

        def url_for(z, x, y):
            return f"{n['url']}/xarray/tiles/WebMercatorQuad/{z}/{x}/{y}.npy?{_q(params)}", {}

        return Target("dev-tiler", variant, prod, url_for, "VEDA titiler-cmr NPY")
    return None  # zarr: not tiled


# endregion dev-tiler


def ogc_target(backend: str, prod: P.Product, variant: str, tokens: Tokens,
               provider: str | None = None, when: str | None = None) -> Target:
    """variant: direct | cloudfront, optionally +proxy (outside providers fetched by the Lambda)."""
    base = endpoints(backend, variant.split("+")[0])[prod.deployment]
    params: dict[str, str] = {}
    if "+proxy" in variant:
        params["upstream"] = "proxy"
    if provider:
        params["provider"] = provider
    if when:
        params["datetime"] = when

    def url_for(z, x, y):
        return f"{base}/xyz/{prod.id}/{z}/{x}/{y}.png" + (f"?{_q(params)}" if params else ""), tokens.header()

    return Target(backend, variant, prod, url_for, provider or prod.default_provider)


def describe() -> str:
    return json.dumps({k: list(v["deployments"]) for k, v in config().items() if "deployments" in v})


def invalidate(backend: str) -> None:
    """Empty the back-end's CloudFront cache (edges and Origin Shield) and wait for it."""
    import boto3

    dist = config()[STACKS[backend]]["distribution_id"]
    cf = boto3.client("cloudfront", region_name="us-east-1")
    inv = cf.create_invalidation(DistributionId=dist, InvalidationBatch={
        "Paths": {"Quantity": 1, "Items": ["/*"]}, "CallerReference": str(time.time())})
    cf.get_waiter("invalidation_completed").wait(DistributionId=dist, Id=inv["Invalidation"]["Id"],
                                                 WaiterConfig={"Delay": 10, "MaxAttempts": 60})
