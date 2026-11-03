#!/usr/bin/env python3
"""A stand-in for the ESDT Record's STAC API, for building the viewer before the Record exists.

It serves a handful of real NASA VEDA collections that cover Central Africa, with the parts
the ESDT profile adds on top (docs/architecture/02-vis-fe-interfaces.md §3.d, §4):

  * `esdt:` fields (domain, product, model, run, sensitivity, sources, ...),
  * a `render` spec where VEDA has none,
  * `cube:dimensions` time steps,
  * the gateway's `X-ESDT-Sensitivity` header on each collection.

Items and searches are passed through to VEDA, with the `esdt:` fields copied onto each item.
Tiles come from VEDA's own TiTiler, which reads the same pgSTAC:

    python3 web/mock-record.py 8766
    python3 web/serve-local.py 8765
    open 'http://localhost:8765/web/index.html?stac=http://localhost:8766/stac&titiler=https://openveda.cloud/api/raster'

The annotations below are made up for testing. They describe no real ESDT product.
"""
import json
import sys
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlencode, urlsplit

UPSTREAM = "https://openveda.cloud/api/stac"

# id -> what the ESDT profile would add. `_header` is the gateway's sensitivity header.
PATCH = {
    "nceo_africa_2017": {
        "esdt:domain": "what-now", "esdt:product": "agb", "esdt:model": "NCEO AGB (ALOS PALSAR + ICESat)",
        "esdt:version": "1.0.0", "esdt:sensitivity": "public", "esdt:processed": "2021-03-02T00:00:00Z",
        "esdt:source_datasets": ["alos-palsar-mosaic-2017", "icesat-glas-l2"],
        "_header": "public",
    },
    "lis-global-da-gpp": {
        "esdt:domain": "what-then", "esdt:product": "carbon_flux", "esdt:model": "LIS-DA (Noah-MP)",
        "esdt:version": "7.2.0", "esdt:sensitivity": "public",
        "esdt:source_datasets": ["MODIS_Terra_L3_NDVI_16Day", "GPM_3IMERGDF"],
        # A regular datacube step: the viewer walks it without enumerating 7,000 items.
        "cube:dimensions": {"time": {"type": "temporal", "step": "P1D",
                                     "extent": ["2002-08-02T00:00:00Z", "2021-12-01T00:00:00Z"]}},
        "_header": "public",
    },
    "climdex-tmaxxf-access-cm2-ssp245": {
        "title": "Days over 90 °F, SSP2-4.5 (ACCESS-CM2)",
        "esdt:domain": "what-next", "esdt:product": "heat_days", "esdt:model": "ACCESS-CM2 / CLIMDEX",
        "esdt:scenario": "ssp2-4.5", "esdt:horizon": "2100", "esdt:model_run_id": "wnx-2026-10-01-0007",
        "esdt:version": "0.3.0", "esdt:sensitivity": "public",
        "renders": {"default": {"title": "Days with Tmax over 90 °F", "assets": ["tmax_above_90"],
                                "rescale": [[0, 365]], "colormap_name": "inferno"}},
        "cube:dimensions": {
            "time": {"type": "temporal", "step": "P1Y", "extent": ["2015-01-01T00:00:00Z", "2100-12-31T00:00:00Z"]},
            "scenario": {"type": "other", "values": ["ssp2-4.5"]},
        },
        "_header": "public",
    },
    "grdi-v1-raster": {
        "esdt:domain": "what-now", "esdt:product": "driver_deprivation", "esdt:model": "CIESIN GRDI v1",
        "esdt:version": "1.0.0", "esdt:sensitivity": "restricted",
        "esdt:generalization": "aggregated to 1 km; village-level inputs withheld",
        "_header": "restricted",
    },
}
DROP_ITEM_KEYS = {"_header", "title", "renders", "cube:dimensions"}

_cols = {}


def get(url):
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "bddt-mock-record"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def collection(cid, base):
    if cid not in _cols:
        c = get(f"{UPSTREAM}/collections/{cid}")
        c.update({k: v for k, v in PATCH[cid].items() if k != "_header"})
        c["links"] = [{"rel": "self", "href": f"{base}/collections/{cid}", "type": "application/json"}]
        _cols[cid] = c
    return _cols[cid]


def patch_items(j, cid_of, base):
    for f in j.get("features", []):
        cid = cid_of(f)
        p = PATCH.get(cid)
        if p:
            f.setdefault("properties", {}).update({k: v for k, v in p.items() if k not in DROP_ITEM_KEYS})
        f["links"] = [{"rel": "self", "href": f"{base}/collections/{cid}/items/{f.get('id')}"}]
    for l in j.get("links", []):
        if isinstance(l.get("href"), str):
            l["href"] = l["href"].replace(UPSTREAM, base)
    return j


class H(BaseHTTPRequestHandler):
    def log_message(self, fmt, *a):
        sys.stderr.write("mock-record: " + fmt % a + "\n")

    def send(self, code, body, sens=None):
        b = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Expose-Headers", "X-ESDT-Sensitivity")
        if sens:
            self.send_header("X-ESDT-Sensitivity", sens)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.end_headers()

    def do_GET(self):
        u = urlsplit(self.path)
        base = f"http://{self.headers.get('Host')}/stac"
        parts = [p for p in u.path.split("/") if p]
        try:
            if parts[:1] != ["stac"]:
                return self.send(404, {"code": "NotFound"})
            parts = parts[1:]
            if not parts:
                return self.send(200, {"type": "Catalog", "id": "bddt-mock-record", "stac_version": "1.0.0",
                                       "description": "Mock ESDT Record (VEDA pass-through)",
                                       "links": [{"rel": "data", "href": f"{base}/collections"}]})
            if parts == ["collections"]:
                return self.send(200, {"collections": [collection(c, base) for c in PATCH], "links": []})
            if parts[0] == "collections" and len(parts) >= 2:
                cid = parts[1]
                if cid not in PATCH:
                    return self.send(404, {"code": "NotFound", "description": f"no collection {cid}"})
                if len(parts) == 2:
                    return self.send(200, collection(cid, base), PATCH[cid]["_header"])
                if parts[2] == "items":
                    rest = "/".join(parts[2:])
                    j = get(f"{UPSTREAM}/collections/{cid}/{rest}" + (f"?{u.query}" if u.query else ""))
                    if j.get("type") == "Feature":
                        return self.send(200, patch_items({"features": [j]}, lambda f: cid, base)["features"][0],
                                         PATCH[cid]["_header"])
                    return self.send(200, patch_items(j, lambda f: cid, base), PATCH[cid]["_header"])
            if parts == ["search"]:
                q = parse_qs(u.query)
                want = [c for c in ",".join(q.get("collections", [""])).split(",") if c in PATCH] or list(PATCH)
                q["collections"] = [",".join(want)]
                j = get(f"{UPSTREAM}/search?{urlencode({k: v[0] for k, v in q.items()})}")
                return self.send(200, patch_items(j, lambda f: f.get("collection"), base))
            return self.send(404, {"code": "NotFound"})
        except urllib.error.HTTPError as e:
            return self.send(e.code, {"code": "UpstreamError", "description": str(e)})
        except Exception as e:  # noqa: BLE001 — a dev server: say what broke
            return self.send(502, {"code": "UpstreamError", "description": str(e)})


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8766
    print(f"mock ESDT Record at http://localhost:{port}/stac (upstream {UPSTREAM})")
    ThreadingHTTPServer(("", port), H).serve_forever()
