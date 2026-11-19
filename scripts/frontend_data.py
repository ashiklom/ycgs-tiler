"""Write the front-end's data files:

    frontend/products.json   products (tiler/src/ycgs_titiler/ogc/products.yaml) with colormap tables;
                             committed (no secrets)
    frontend/config.json     endpoints and Cognito ids from .secrets/config.json (`just config`);
                             gitignored (deployment-specific)

Run in the tiler's environment (rio-tiler colormaps): `just frontend-data`.
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

from rio_tiler.colormap import cmap

from ycgs_titiler.ogc import products as P

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"


def lut(name: str) -> list[str]:
    if name == "terrain_land":  # Bowerbird: matplotlib terrain from 0.25 to 1.0
        t = cmap.get("terrain")
        idx = [round(64 + i * (255 - 64) / 255) for i in range(256)]
        return ["#%02x%02x%02x" % t[i][:3] for i in idx]
    c = cmap.get(name)
    return ["#%02x%02x%02x" % c[i][:3] for i in range(256)]


def products_json() -> dict:
    out = []
    for p in P.products().values():
        per = P.period(p, None)
        render = dict(p.raw["render"])
        if "colormap" in render:
            render["colors"] = lut(render["colormap"])
            render.setdefault("under", render["colors"][0])
            render.setdefault("over", render["colors"][-1])
        native = dict(p.raw["native"])
        if native["type"] == "pc-mosaic":
            cfg = p.providers.get("pc") or {"collection": native["collection"], "query": []}
            native["search"] = P.pc_search_body(cfg, per)
        out.append({
            "id": p.id,
            "title": p.title,
            "dataset": p.dataset,
            "deployment": p.deployment,
            "min_zoom": p.min_zoom,
            "max_zoom": p.max_zoom,
            "bounds": p.bounds,
            "time": {**p.time, "period": per.key if per else None,
                     "tiler_datetime": P.tiler_datetime(p, per),
                     "temporal": f"{P.iso(per.start)}/{P.iso(per.end - dt.timedelta(seconds=1))}" if per else None},
            "providers": list(p.providers),
            "default_provider": p.default_provider,
            "pmtiles_key": f"{p.id}/{per.start.strftime('%Y%m%dT%H%M') if per else 'static'}.webp.pmtiles",
            "native": native,
            "render": render,
        })
    return {"pc_api": P.catalog()["pc_api"], "products": out}


def config_json() -> dict:
    cfg = json.loads((ROOT / ".secrets" / "config.json").read_text())
    shared = cfg["01-shared"]
    out = {
        "cognito": {k: shared[k] for k in ("region", "user_pool_id", "client_id", "identity_pool_id")},
        "backends": {},
    }
    for name, stack in (("dev-tiler", "02-dev-tiler"), ("ogc", "03-ogc"), ("hybrid", "05-hybrid"), ("slim", "06-slim")):
        if stack in cfg:
            s = cfg[stack]
            out["backends"][name] = {
                "direct": {d: v["api_endpoint"] for d, v in s["deployments"].items()},
                "cloudfront": s["url"],
            }
    if "04-pmtiles" in cfg:
        s = cfg["04-pmtiles"]
        out["backends"]["pmtiles"] = {"cloudfront": s["url"], "buckets": s["buckets"]}
    return out


def main() -> None:
    (FRONTEND / "products.json").write_text(json.dumps(products_json(), indent=1) + "\n")
    print("frontend/products.json")
    if (ROOT / ".secrets" / "config.json").exists():
        (FRONTEND / "config.json").write_text(json.dumps(config_json(), indent=1) + "\n")
        print("frontend/config.json")


if __name__ == "__main__":
    main()
