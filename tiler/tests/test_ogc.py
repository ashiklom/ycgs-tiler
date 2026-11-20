"""OGC API dispatcher (ycgs_titiler.ogc): routing to providers, redirect vs proxy, regions."""

from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from fastapi.testclient import TestClient

from ycgs_titiler.main import create_app
from ycgs_titiler.ogc import products as P
from ycgs_titiler.ogc import router as R
from ycgs_titiler.settings import settings

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 32


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(settings, "features", "ogc")
    monkeypatch.setattr(settings, "origin_verify", None)
    monkeypatch.setattr(settings, "pmtiles_index", None)
    monkeypatch.setattr(R, "pc_search", lambda body: "search123")
    monkeypatch.delenv("YCGS_DEPLOYMENT", raising=False)
    monkeypatch.delenv("YCGS_UPSTREAM_MODE", raising=False)
    return TestClient(create_app(), follow_redirects=False)


def test_collections_list_every_product(client):
    r = client.get("/collections")
    assert r.status_code == 200
    ids = {c["id"] for c in r.json()["collections"]}
    assert len(ids) == 26
    assert {"landsat-truecolor", "naip-cir", "3dep-hillshade", "era5-t2m", "viirs-nightlights"} <= ids
    c = client.get("/collections/smap-rootzone").json()
    assert c["deployment"] == "nasa" and c["providers"] == ["gibs", "tiler"]
    assert client.get("/collections/nope").status_code == 404


def test_landsat_redirects_to_planetary_computer(client):
    r = client.get("/xyz/landsat-truecolor/12/1218/1531.png")
    assert r.status_code == 302
    assert r.headers["x-ycgs-provider"] == "pc"
    u = urlparse(r.headers["location"])
    assert u.path.endswith("/mosaic/search123/tiles/WebMercatorQuad/12/1218/1531@2x.png")
    q = parse_qs(u.query)
    assert q["assets"] == ["red", "green", "blue"] and q["nodata"] == ["0"]
    assert q["rescale"] == ["7273,18182"] * 3


def test_ogc_tiles_path_is_row_then_col(client):
    a = client.get("/collections/3dep-hillshade/map/tiles/WebMercatorQuad/12/1531/1218").headers["location"]
    b = client.get("/xyz/3dep-hillshade/12/1218/1531.png").headers["location"]
    assert a == b and "exportImage" in a and "Hillshade" in a


def test_proxy_returns_the_upstream_bytes(client, monkeypatch):
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        return httpx.Response(200, content=PNG, headers={"content-type": "image/png"})

    monkeypatch.setattr(R, "_client", httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    r = client.get("/xyz/ct-ortho-truecolor/16/19490/24506.png?upstream=proxy")
    assert r.status_code == 200 and r.content == PNG
    assert r.headers["x-ycgs-provider"] == "esri" and "s-maxage" in r.headers["cache-control"]
    assert seen and "Ortho_2023" in seen[0]


def test_upstream_mode_default_from_env(client, monkeypatch):
    monkeypatch.setenv("YCGS_UPSTREAM_MODE", "proxy")
    monkeypatch.setattr(R, "_client", httpx.AsyncClient(transport=httpx.MockTransport(
        lambda req: httpx.Response(200, content=PNG, headers={"content-type": "image/png"}))))
    assert client.get("/xyz/smap-rootzone/3/2/2.png").status_code == 200
    assert client.get("/xyz/smap-rootzone/3/2/2.png?upstream=redirect").status_code == 302


def test_tiler_products_only_in_their_region(client, monkeypatch):
    monkeypatch.setenv("YCGS_DEPLOYMENT", "noaa")
    r = client.get("/xyz/viirs-nightlights/8/75/94.png")
    assert r.status_code == 421 and "nasa" in r.json()["detail"]
    # outside providers work from any region
    assert client.get("/xyz/smap-rootzone/3/2/2.png").status_code == 302


def test_tiler_target_is_the_preset_tile():
    t = R.resolve("viirs-lst", "tile", 6, 18, 23, {"provider": "tiler"})
    assert t.path == "/datasets/viirs-lst-daily/celsius/tiles/WebMercatorQuad/6/18/23.png"
    q = dict(t.params)
    assert q["datetime"] == "2026-06-03T00:00:00Z/2026-06-03T23:59:59Z" and q["tilesize"] == "512"
    t = R.resolve("goes-lst", "tile", 5, 9, 11, {"datetime": "2026-06-03T18:20:00Z"})
    assert dict(t.params)["datetime"] == "2026-06-03T18:00:00Z"
    t = R.resolve("viirs-nightlights", "tile", 8, 75, 94, {})
    assert dict(t.params)["rescale"] == "-0.30103,2.30103"


def test_outside_coverage_is_an_empty_tile(client):
    r = client.get("/xyz/goes-lst/3/0/0.png")  # far outside the GOES-East CONUS sector
    assert r.status_code == 204 and r.headers["x-ycgs-provider"] == "none"


def test_maps(client):
    r = client.get("/collections/3dep-elevation/map?bbox=-72.95,41.29,-72.9,41.33&width=800&height=600")
    assert r.status_code == 302
    q = parse_qs(urlparse(r.headers["location"]).query)
    assert q["size"] == ["800,600"] and q["bboxSR"] == ["3857"]
    assert client.get("/collections/landsat-truecolor/map?bbox=-73,41,-72,42").status_code == 501
    assert client.get("/collections/3dep-elevation/map").status_code == 400


def test_periods():
    p = P.get("landsat-truecolor")
    per = P.period(p, None)
    assert P.iso(per.start) == "2024-08-27T00:00:00Z" and P.iso(per.end) == "2024-08-28T00:00:00Z"
    assert P.period(P.get("viirs-nightlights"), "2025").end.year == 2026
    assert P.period(P.get("3dep-elevation"), None) is None
    with pytest.raises(P.ProductError):
        P.period(p, "yesterday")


def test_pc_search_body_filters():
    body = P.pc_search_body(P.get("landsat-lst").providers["pc"], P.period(P.get("landsat-lst"), None))
    ops = [a["op"] for a in body["filter"]["args"]]
    assert ops == ["anyinteracts", "in", "<="]
    assert body["filter"]["args"][2]["args"] == [{"property": "eo:cloud_cover"}, 20]


def test_cors_preflight_allows_the_token(client):
    r = client.options("/xyz/goes-lst/5/9/11.png", headers={
        "Origin": "http://localhost:8090", "Access-Control-Request-Method": "GET",
        "Access-Control-Request-Headers": "authorization"})
    assert r.status_code == 200 and "authorization" in r.headers["access-control-allow-headers"].lower()


def test_pc_search_ids_are_renewed(monkeypatch):
    calls = []
    monkeypatch.setattr(R, "_register", lambda body: calls.append(1) or f"id{len(calls)}")
    R._pc_search.cache_clear()
    t = [1000.0]
    monkeypatch.setattr(R.time, "time", lambda: t[0])
    assert R.pc_search('{"a": 1}') == "id1"
    assert R.pc_search('{"a": 1}') == "id1"
    t[0] += R.PC_SEARCH_TTL_S
    assert R.pc_search('{"a": 1}') == "id2"
