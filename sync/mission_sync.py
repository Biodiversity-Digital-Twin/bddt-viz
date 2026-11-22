#!/usr/bin/env python3
"""
MMGIS mission mirror — read an MMGIS mission config and write it down
=====================================================================
`https://iss.czdt.smce.nasa.gov/?mission=CoastalZone` is the JPL team's MMGIS
instance. Its `/api/configure/get` response is the authoritative list of what
that instance shows: which layers, in which groups, with which colormap and
range. This script mirrors it into `data/mission/coastalzone.json` so both
readers in this repo — the console (`index.html`) and the MCP server
(`czdt_mcp_server.py`) — can stop hand-transcribing it.

    python3 sync/mission_sync.py                 # one pass: fetch, validate, write, diff
    python3 sync/mission_sync.py --dry-run       # classify and report, write nothing
    python3 sync/mission_sync.py --no-validate   # skip the per-origin network checks
    python3 sync/mission_sync.py --instance https://host --mission Name   # another mission

The defaults are the CZDT CoastalZone mission, and the output lands at
`data/mission/<mission>.json` relative to the CURRENT directory, so a host repo that
carries MMGIS-Lite as a submodule runs it from its own root and gets its own mirror.

Why a mirror at all, when the console could just fetch the config live (and
does — this file is its fallback): the MCP server has no browser, cannot rely on
the instance being up, and needs the same table the console draws with. The
console's `VIZ` and the server's `_VIZ` are two hand copies of this config, and
czdt_mcp_server.py records that they had already drifted apart — four precip
keys missing on the server, rendering a flat sheet. One mirror, two readers.

It is a READ-ONLY mirror in both directions that matter: nothing is published
back to the MMGIS config, and no pixel data is copied to disk. What lands on
disk is a description plus, for the two categorical OPERA layers, the published
palette table needed to turn a tile colour back into a class.

The other half of the job is the drift report. Every pass diffs against the
committed mirror and prints added / removed / restyled / newly-dead /
newly-stale. That report distinguishes *the site added a layer we cannot serve*
from *pgSTAC lost a collection we used to serve* — different owners, different
fixes. `.github/workflows/keepup.yml` is where this runs on a schedule; there is
deliberately no `--watch` here.

One third-party import, `defusedxml` (sync/requirements.txt): the GIBS capabilities
and colormap XML come off the network, and the stdlib parsers will expand entity
declarations in it. defusedxml refuses DTDs, entities and external references.
Everything else is the standard library.
"""
from __future__ import annotations
import argparse, datetime as dt, json, re, sys, urllib.error, urllib.parse, urllib.request
from pathlib import Path

try:
    # Not the stdlib parser: these documents are fetched, so parse them with entity
    # expansion and external references refused (XXE / billion laughs).
    import defusedxml.ElementTree as ET
    from defusedxml import DefusedXmlException
except ImportError:  # pragma: no cover
    sys.exit("mission_sync needs defusedxml: pip install -r sync/requirements.txt")


ISS = "https://iss.czdt.smce.nasa.gov"
MISSION = "CoastalZone"
CONFIG_URL = f"{ISS}/api/configure/get?mission={MISSION}"
STAC = f"{ISS}/stac"
GEOSERVER = f"{ISS}/geoserver/czdt"
GIBS = "https://gibs.earthdata.nasa.gov"
GIBS_CAPS = f"{GIBS}/wmts/epsg3857/best/1.0.0/WMTSCapabilities.xml"

UA = {"User-Agent": "mmgis-lite-mission-sync/1.0 (+https://github.com/nasa/czdt)"}
TIMEOUT = 90

# Every row lands in exactly one of these. A kind outside the set is a bug, not a
# new category, so it is asserted rather than tolerated.
KINDS = {"stac", "gibs", "wms", "basemap", "dead", "unreachable"}

# ---------------------------------------------------------------------------
# OVERRIDES — every point where we knowingly disagree with the site.
#
# One table, so a human can read every divergence in one place instead of
# discovering it as a surprise in two hand copies. Same shape as
# czdt_ephemeral.EPH_SOURCES: each entry carries the date it was `measured`
# (asserted at import) and, usually, a `reason`. The key is a regex matched against the
# whole id, because index.html's VIZ is keyed by VARIABLE and the config is keyed
# by node — ChesROMS ships a dozen `…-temp` nodes that all need the same range.
#
# Only the deviations index.html already documents at its VIZ table are here. A
# config value we agree with is not an override, and restating it would be a
# third copy to keep in sync.
# ---------------------------------------------------------------------------
OVERRIDES = {
    r"^chesroms_.*-temp$": {
        "rescale": [0.0, 30.0],
        "reason": "config says 0-100 degC; ChesROMS water temperature in the bay never leaves "
                  "0-30, so the config range puts every real value in the bottom third of the ramp",
        "measured": "2026-09-19",
    },
    r"-impacted_population$": {
        "rescale": [0.0, 4500.0],
        "reason": "MMGIS carries two impacted_population nodes, one a 0-1 fraction and one a "
                  "head count whose cogMax is the run's own 4499.108 max. These collections are "
                  "counts; 0-4500 renders both the same way and keeps the legend readable",
        "measured": "2026-09-19",
    },
    r"^2016_hurricane_matthew-PRECCON$": {
        "rescale": [0.0, 0.0005],
        "reason": "config floor 1e-4 kg m-2 s-1 (0.36 mm/h) hides the field: MERRA-2's "
                  "convective share of Matthew's rain is small, and at landfall "
                  "(2016-10-08 12:30) only 3.6% of the East Coast box exceeds it, max 9e-4. "
                  "0-5e-4 on the zero-anchored ramp shows the rain bands",
        "measured": "2026-09-25",
    },
    # --- upstream bug, fixed here rather than worked around at three call sites ---
    r"^joshua_d_rodriguez_jpl_nasa_gov-FloodedFrac_tavg$": {
        "clears_config_bug": True,
        "reason": "site config bug: the 'Josh Flood' node's url is missing the "
                  "'stac-collection:' prefix, so MMGIS treats a real pgSTAC id as a raw URL. "
                  "The collection does exist, so we read it as the STAC id it is",
        "measured": "2026-09-19",
    },
    r"^C3233942278-POCLOUD-ssh_karin_2$": {
        "rescale": [-35.0, -20.0],
        "measured": "2026-09-29",
    },
}
for _k, _v in OVERRIDES.items():
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", _v.get("measured", "")), f"override {_k}: measured date"
    re.compile(_k)

# Site layers we deliberately leave off our map: the SWOT pair the site shows twice,
# kept here as the '… (SWOT Level 2 KaRIn Low Rate)' twins (ssh_karin_2, ssha_karin_2).
# Written into the mirror as `hidden`, which the console and the MCP server both honour —
# the collections stay in pgSTAC, so without that list they would come back as catalog rows.
HIDE = {"C3233942278-POCLOUD-ssh_karin", "C3233942278-POCLOUD-ssha_karin"}

# Exactly the ramps index.html's CMAP_STOPS can draw. Anything else in the config
# is reported, not silently swapped for viridis.
CMAPS = {"jet", "turbo", "rdbu_r", "bwr", "viridis", "haline", "blues", "reds", "greys"}

# GIBS layers are pictures. The way to a NUMBER is the float source carrying the
# same geophysical quantity — already in pgSTAC for SST and chlorophyll, reachable
# through ingest_ephemeral's CMR escape hatch for salinity. DSWx is the one layer
# with no float equivalent, and the one where inverting the palette is exact.
EQUIVALENTS = {
    # SST: MUR. The pgSTAC collection is corrupted on scattered days, every day since
    # 2026-07-02 among them (czdt_mcp_server._implausible), so the pointer names the
    # on-demand 1 km pull first and keeps the collection for the days it is good on.
    **{k: {"tool": "ingest_ephemeral", "args": {"source": "mur_sst"},
           "collection": "C2036880657-POCLOUD-analysed_sst",
           "note": "the collection is corrupted on scattered days (every day since "
                   "2026-07-02 among them) — 8-bit-wrapped integers, which the read "
                   "tools refuse"}
       for k in ("MODIS_Aqua_L3_SST_Thermal_4km_Night_Daily",
                 "MODIS_Aqua_L3_SST_MidIR_4km_Night_Daily",
                 "MODIS_Aqua_L3_SST_MidIR_9km_Night_Daily")},
    # Chlorophyll: ingest_chlorophyll reads each picture's own product from OB.DAAC as
    # floats. The pgSTAC PACE chlor_a collection this used to point at stops 2026-03-25.
    "OCI_PACE_Chlorophyll_a": {"tool": "ingest_chlorophyll", "args": {"sensor": "pace"},
                               "collection": "C3620139643-OB_CLOUD-chlor_a",
                               "note": "PACE is daily-only when recent; the pgSTAC "
                                       "collection ends 2026-03-25"},
    "MODIS_Aqua_L2_Chlorophyll_A": {"tool": "ingest_chlorophyll", "args": {"sensor": "modis"}},
    "MODIS_Terra_L2_Chlorophyll_A": {"tool": "ingest_chlorophyll", "args": {"sensor": "modis"},
                                     "note": "Aqua's product — same instrument, the "
                                             "afternoon orbit; Terra's own L3m is not wired"},
    "SMAP_L3_Sea_Surface_Salinity_CAP_8Day_RunningMean": {
        "cmr_collection": "SMAP_RSS_L3_SSS_SMI_8DAY-RUNNINGMEAN_V6", "variable": "sss_smap"},
    "SMAP_L3_Sea_Surface_Salinity_CAP_Monthly": {
        "cmr_collection": "SMAP_RSS_L3_SSS_SMI_MONTHLY_V6", "variable": "sss_smap"},
    "SMAP_L3_Sea_Surface_Salinity_REMSS_8Day_RunningMean": {
        "cmr_collection": "SMAP_RSS_L3_SSS_SMI_8DAY-RUNNINGMEAN_V6", "variable": "sss_smap"},
    "SMAP_L3_Sea_Surface_Salinity_REMSS_Monthly": {
        "cmr_collection": "SMAP_RSS_L3_SSS_SMI_MONTHLY_V6", "variable": "sss_smap"},
    # DSWx: deliberately null. There is no float collection of these classes, which
    # is why the palette inversion exists for it and only for it.
    "OPERA_L3_Dynamic_Surface_Water_Extent-HLS": None,
    "OPERA_L3_Dynamic_Surface_Water_Extent-Sentinel-1": None,
}

# A layer whose newest day is older than this is called out as stale. Two SMAP
# REMSS layers stopped in 2022 and are still on the site's tree.
STALE_DAYS = 400


def log(*a):
    print(*a, flush=True)


def get(url: str, *, binary=False, timeout=TIMEOUT):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read()
    return raw if binary else raw.decode("utf-8", "replace")


def get_json(url: str, **kw):
    return json.loads(get(url, **kw))


def slug(s: str) -> str:
    """Namespaced ids must survive index.html's lid() and varOf().

    `varOf` splits on '-' and takes the tail, so a '-' inside a mirrored id would
    make the row's variable a fragment of a WMTS layer name. Collapse to
    underscores; the real upstream name is kept in its own field.
    """
    return re.sub(r"_+", "_", re.sub(r"[^A-Za-z0-9_]", "_", s)).strip("_")


# ---------------------------------------------------------------------------
# 1. the config tree -> a flat list, keeping the header path as the group
# ---------------------------------------------------------------------------
def walk(node, path=()):
    yield node, path
    kids = node.get("sublayers") or []
    name = node.get("display_name") or node.get("name")
    for k in kids:
        yield from walk(k, path + (name,))


def flatten(cfg):
    rows = []
    for top in cfg.get("layers") or []:
        for n, path in walk(top):
            if n.get("type") == "header":
                continue
            rows.append((n, [p for p in path if p]))
    return rows


# ---------------------------------------------------------------------------
# 2. classify
# ---------------------------------------------------------------------------
def classify(node, group):
    """-> a mirror row, or None for a node we deliberately do not mirror."""
    url = node.get("url") or ""
    name = node.get("display_name") or node.get("name") or ""
    ntype = node.get("type")
    common = {
        "label": name,
        "group": group,
        "visible_upstream": bool(node.get("visibility")),
        "opacity": node.get("initialOpacity", 1),
    }

    if ntype == "vectortile" or "arcgisonline.com" in url or "mt1.google.com" in url \
            or "openfreemap.org" in url:
        return {**common, "kind": "basemap", "id": "bm_" + slug(name), "url": url}

    if ntype == "vector":
        q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        tn = (q.get("typeName") or [""])[0]
        short = tn.split(":")[-1]
        return {**common, "kind": "wms", "id": "wms_" + slug(short),
                "type_name": tn, "geoserver": GEOSERVER,
                "style": {k: node.get("style", {}).get(k)
                          for k in ("color", "fillColor", "fillOpacity", "weight")},
                "wfs_max_features": int((q.get("maxFeatures") or [10000])[0])}

    if url.startswith(f"{GIBS}/wmts/"):
        m = re.match(r".*/best/([^/]+)/default/\{time\}/([^/]+)/", url)
        layer, tms = (m.group(1), m.group(2)) if m else ("", "")
        return {**common, "kind": "gibs", "id": "gibs_" + slug(layer),
                "wmts_layer": layer, "matrix_set": tms, "tiles": url,
                "minzoom": node.get("minZoom", 0),
                "maxzoom_config": node.get("maxNativeZoom"),
                "legend": node.get("legend"),
                "time_format": (node.get("time") or {}).get("format", "%Y-%m-%d")}

    # The GWC row: a GeoServer tile cache on a bare IP over plain HTTP. It answers
    # (measured 2026-09-20: GetCapabilities returns 200 in 1.4 s), so "unreachable"
    # is the wrong reason to skip it — the right one is that an HTTPS console cannot
    # load http:// tiles at all, and the same counties are already available over
    # HTTPS as the `czdt:tl_2024_us_county` feature type.
    if url.startswith("http://"):
        return {**common, "kind": "unreachable", "id": "dead_" + slug(name), "url": url,
                "why": "plain HTTP on a bare IP — blocked as mixed content on an HTTPS console. "
                       "The same layer is served over HTTPS as czdt:tl_2024_us_county"}

    # A STAC row, whether or not the config remembered the prefix.
    #
    # Note these ids are NOT namespaced, unlike the gibs_/wms_/dead_ rows. A STAC id
    # the site lists but pgSTAC does not have becomes kind `dead` while keeping its
    # true id, deliberately: the console needs the greyed placeholder to sit at the
    # id a deep link would ask for, and a dead id reaching a catalog tool gets a
    # TiTiler 404, which is the honest answer for a collection that does not exist.
    # The namespaced kinds are the ones where a 404 would be a misleading answer.
    cid = url.split("stac-collection:", 1)[1] if "stac-collection:" in url else url
    row = {**common, "kind": "stac", "id": cid}
    if "stac-collection:" not in url:
        row["config_bug"] = "url is missing the 'stac-collection:' prefix"
    cmap = (node.get("cogColormap") or "viridis").lower()
    row["cmap"] = cmap if cmap in CMAPS else None
    row["cmap_upstream"] = node.get("cogColormap")
    lo, hi = node.get("cogMin"), node.get("cogMax")
    row["rescale"] = [lo, hi] if isinstance(lo, (int, float)) and isinstance(hi, (int, float)) else None
    row["unit"] = node.get("cogUnits") or None
    row["minzoom"] = node.get("minZoom", 0)
    row["maxzoom"] = node.get("maxZoom", 20)
    row["time_enabled"] = bool((node.get("time") or {}).get("enabled"))
    return row


def apply_overrides(rows, notes):
    for r in rows:
        for pat, ov in OVERRIDES.items():
            if not re.search(pat, r["id"]):
                continue
            for k, v in ov.items():
                if k in ("reason", "measured", "clears_config_bug"):
                    continue
                if r.get(k) != v:
                    why = f" — {ov['reason']}" if ov.get("reason") else ""
                    notes.append(f"OVERRIDE  {r['id']}: {k} {r.get(k)} -> {v}{why}")
                    r[k] = v
            if ov.get("clears_config_bug") and r.pop("config_bug", None):
                notes.append(f"OVERRIDE  {r['id']}: {ov['reason']}")
            r.setdefault("override", []).append({"reason": ov.get("reason"), "measured": ov["measured"]})


# ---------------------------------------------------------------------------
# 3. validate against each origin
# ---------------------------------------------------------------------------
def validate_stac(rows, notes):
    live = {c["id"] for c in get_json(f"{STAC}/collections?limit=500")["collections"]}
    for r in rows:
        if r["kind"] != "stac":
            continue
        if r["id"] not in live:
            r["kind"] = "dead"
            r["why"] = "the site's config lists this collection; pgSTAC does not have it"
            notes.append(f"DEAD  {r['id']} — in the mission config, absent from pgSTAC")
    return len(live)


W = "{http://www.opengis.net/wmts/1.0}"
O = "{http://www.opengis.net/ows/1.1}"
X = "{http://www.w3.org/1999/xlink}"


def gibs_capabilities():
    root = ET.fromstring(get(GIBS_CAPS, timeout=240))
    matrices = {}
    for tms in root.iter(W + "TileMatrixSet"):
        i = tms.find(O + "Identifier")
        if i is not None and i.text:
            n = len(tms.findall(W + "TileMatrix"))
            if n:
                matrices[i.text] = n - 1        # _Level12 -> matrices 0..12 -> maxzoom 12
    layers = {}
    for L in root.iter(W + "Layer"):
        i = L.find(O + "Identifier")
        if i is None or not i.text:
            continue
        dim = L.find(W + "Dimension")
        legs = [u.get(X + "href") for u in L.iter(W + "LegendURL")]
        metas = [m.get(X + "href") for m in L.findall(O + "Metadata") if m.get(X + "href")]
        cm = [m for m in metas if "/colormaps/" in m]
        layers[i.text] = {
            "format": L.findtext(W + "Format"),
            "matrix_sets": [t.findtext(W + "TileMatrixSet") for t in L.findall(W + "TileMatrixSetLink")],
            "default": dim.findtext(W + "Default") if dim is not None else None,
            "values": [v.text for v in dim.findall(W + "Value")] if dim is not None else [],
            "legend_h": next((l for l in legs if l and l.endswith("_H.svg")), legs[0] if legs else None),
            "colormap": sorted(cm)[-1] if cm else None,
        }
    return matrices, layers


def validate_gibs(rows, notes):
    matrices, caps = gibs_capabilities()
    overzoom: list[str] = []
    for r in rows:
        if r["kind"] != "gibs":
            continue
        c = caps.get(r["wmts_layer"])
        if not c:
            r["kind"] = "dead"
            r["why"] = "not present in the GIBS epsg3857/best capabilities"
            notes.append(f"DEAD  {r['id']} — absent from GIBS capabilities")
            continue
        if r["matrix_set"] not in (c["matrix_sets"] or []):
            notes.append(f"WARN  {r['id']} — config matrix set {r['matrix_set']} is not one of "
                         f"{c['matrix_sets']}")
        r["format"] = c["format"]
        # Ranges are [first, last, period]; the list has real GAPS (MODIS SST has 20
        # of them), and a date inside a gap is a 404 with an HTML body, not a blank
        # tile. Keeping the whole list is what lets both readers say "no data on
        # this date" instead of asking and failing.
        r["ranges"] = [p.split("/") for p in c["values"] if p and p.count("/") == 2]
        r["t0"] = r["ranges"][0][0] if r["ranges"] else None
        r["t1"] = r["ranges"][-1][1] if r["ranges"] else None
        r["default_day"] = c["default"]
        r["legend"] = c["legend_h"] or r.get("legend")
        r["colormap_xml"] = c["colormap"]
        # The config's maxNativeZoom is off by one for the DSWx layers: it says 13
        # for a GoogleMapsCompatible_Level12 set, and z13 really does return
        # HTTP 400 (measured 2026-09-20). Capabilities wins.
        mz = matrices.get(r["matrix_set"])
        if mz is not None:
            if r.get("maxzoom_config") not in (None, mz):
                overzoom.append(f"{r['id']} ({r['matrix_set']}: config z{r['maxzoom_config']} -> z{mz})")
            r["maxzoom"] = mz
        else:
            r["maxzoom"] = r.get("maxzoom_config") or 6
            notes.append(f"WARN  {r['id']} — matrix set {r['matrix_set']} not in capabilities; "
                         f"falling back to the config's z{r['maxzoom']}")
        r["equivalent"] = EQUIVALENTS.get(r["wmts_layer"], "unknown")
        if r["equivalent"] == "unknown":
            r["equivalent"] = None
            notes.append(f"WARN  {r['id']} — no float equivalent declared; the number tools will "
                         f"refuse it with nowhere to send the caller")
        if r["t1"]:
            age = (dt.date.today() - dt.date.fromisoformat(r["t1"])).days
            r["age_days"] = age
            if age > STALE_DAYS:
                r["stale"] = True
                notes.append(f"STALE     {r['id']} — newest day {r['t1']} ({age} days old); still "
                             f"on the site's tree")
    if overzoom:
        # The site sets maxNativeZoom: 13 on every GIBS node regardless of the matrix
        # set. Requesting one level past the set really does fail — z13 on a
        # GoogleMapsCompatible_Level12 layer returns HTTP 400 (measured 2026-09-20) —
        # so capabilities wins, for all of them, and it is one finding not twelve.
        notes.append(f"UPSTREAM  all {len(overzoom)} GIBS nodes carry the site's blanket "
                     f"maxNativeZoom=13; the matrix set is the real cap and one level past it "
                     f"returns HTTP 400. Using capabilities: " + ", ".join(overzoom))


def validate_wms(rows, notes):
    for r in rows:
        if r["kind"] != "wms":
            continue
        try:
            xml = get(f"{GEOSERVER}/ows?service=WFS&version=2.0.0&request=DescribeFeatureType"
                      f"&typeName={urllib.parse.quote(r['type_name'])}")
        except (urllib.error.URLError, OSError) as e:
            r["kind"] = "unreachable"
            r["why"] = f"GeoServer DescribeFeatureType failed: {e}"
            notes.append(f"DEAD  {r['id']} — {r['why']}")
            continue
        attrs, geom = [], None
        for m in re.finditer(r'name="(\w+)"[^>]*?type="([\w:]+)"', xml):
            n, t = m.group(1), m.group(2)
            if t.startswith("gml:"):
                geom = n
            elif t.endswith("Type") and not t.startswith("xsd:"):
                continue          # the <element> declaring the feature type itself, not a field
            else:
                attrs.append({"name": n, "type": t.split(":")[-1]})
        if not attrs and not geom:
            r["kind"] = "dead"
            r["why"] = "DescribeFeatureType returned no attributes — the type name is gone"
            notes.append(f"DEAD  {r['id']} — {r['why']}")
            continue
        r["geometry_field"] = geom
        r["attrs"] = attrs
        # What a click should show, and what mission_features selects by default.
        names = [a["name"] for a in attrs]
        r["label_field"] = next((n for n in ("NAMELSAD", "NAME", "AREA_NAME", "classification") if n in names), None)
        r["value_fields"] = [n for n in names
                             if n in ("population", "impacted_fraction", "mean_value", "ALAND")]
        r["wms"] = f"{GEOSERVER}/wms"
        r["wfs"] = f"{GEOSERVER}/ows"


# ---------------------------------------------------------------------------
# 4. the palettes — a table, not a guess
# ---------------------------------------------------------------------------
def data_colormap(cms):
    """The <ColorMap> that holds the data colours: the one with the most OPAQUE entries.
    Counting all entries picks the wrong one when the "No Data" map lists more transparent
    colours than the data map has classes (Mangrove_Forest_Distribution_2000: 2 nodata
    entries vs 1 class)."""
    return max(cms, key=lambda c: sum(e.get("transparent") != "true"
                                      for e in c.findall(".//ColorMapEntry")))


def build_palettes(rows, notes):
    """Fetch each distinct GIBS colormap XML and keep the ones we can invert.

    A palette is only written down when it is CATEGORICAL, i.e. the XML declares
    `<Legend type="classification">` and every entry has an exact sourceValue.
    That is the only case where reading a tile pixel gives back the number the
    producer wrote. A continuous ramp gives back a bin, which is strictly worse
    than the float collection the row's `equivalent` already points at — so the
    ramp is recorded as continuous and no LUT is built.
    """
    palettes = {}
    for r in rows:
        url = r.get("colormap_xml")
        if r["kind"] != "gibs" or not url:
            continue
        key = url.rsplit("/", 1)[-1].removesuffix(".xml")
        r["palette"] = key
        if key in palettes:
            r["categorical"] = palettes[key]["categorical"]
            continue
        try:
            root = ET.fromstring(get(url))
        except (urllib.error.URLError, ET.ParseError, DefusedXmlException, OSError) as e:
            notes.append(f"WARN  {r['id']} — colormap {url} unreadable ({e}); no pixel reads")
            r["palette"] = None
            continue
        # A v1.3 file holds more than one <ColorMap>: the chlorophyll palette leads
        # with a 1-entry "No Data" map whose Legend type is `classification`, then
        # the real 255-entry ramp whose type is `continuous`. Reading the first one
        # calls every ramp categorical. The data map is the one with the entries.
        cms = root.findall("ColorMap")
        if not cms:
            notes.append(f"WARN  {r['id']} — colormap {url} has no ColorMap element")
            r["palette"] = None
            continue
        cm = data_colormap(cms)
        legend = cm.find("Legend")
        categorical = legend is not None and legend.get("type") == "classification"
        entry = {"url": url, "categorical": categorical,
                 "title": (cm.get("title") if cm is not None else None)}
        if categorical:
            labels = {e.get("id"): e.get("tooltip") for e in legend.findall("LegendEntry")}
            lut, classes, collide = {}, {}, []
            for e in cm.iter("ColorMapEntry"):
                rgb = e.get("rgb")
                if e.get("transparent") == "true" or e.get("nodata") == "true":
                    continue                      # alpha is the nodata channel, not a colour
                code = e.get("sourceValue")
                if code is None or rgb is None:
                    continue
                # One entry can list several codes for one class: MODIS IGBP's water is
                # sourceValue="0,17". The colour names the class, so the first code stands.
                code = int(float(code.strip("[]() ").split(",")[0]))   # "0,17" or "[1]"
                if rgb in lut and lut[rgb] != code:
                    collide.append(rgb)
                lut[rgb] = code
                classes[str(code)] = labels.get(e.get("ref")) or labels.get(str(code)) or f"class {code}"
            # Two class codes sharing one colour would make a pixel read ambiguous.
            # Recorded, and the readers abstain on a colliding colour.
            if collide:
                entry["ambiguous_rgb"] = sorted(set(collide))
                notes.append(f"WARN  palette {key} — {len(set(collide))} colours map to more than "
                             f"one class; pixel reads abstain on those")
            entry["lut"] = lut
            entry["classes"] = classes
            entry["codes"] = sorted(int(c) for c in classes)
        else:
            # Keep the declared span so a refusal can say what the picture covers,
            # even though no pixel will be inverted.
            bins = [e.get("value") or "" for e in cm.iter("ColorMapEntry")]
            nums = [float(x) for b in bins for x in re.findall(r"-?\d+\.?\d*", b)]
            entry["value_range"] = [min(nums), max(nums)] if nums else None
            entry["bins"] = len(bins)
            notes.append(f"NOTE      palette {key} is a continuous ramp ({len(bins)} bins over "
                         f"{entry['value_range']}) — no pixel inversion; numbers come from each "
                         f"row's `equivalent` float collection")
        if r.get("format") != "image/png":
            entry["categorical"] = False
            entry.pop("lut", None)
            notes.append(f"WARN  {r['id']} — tile format {r.get('format')} is not PNG; a lossy "
                         f"codec does not preserve palette colours, so no pixel reads")
        palettes[key] = entry
        r["categorical"] = entry["categorical"]
    return palettes


# ---------------------------------------------------------------------------
# 5. the drift report
# ---------------------------------------------------------------------------
STYLE_KEYS = ("cmap", "rescale", "unit", "maxzoom", "label", "group", "tiles", "type_name")


def diff(old: dict | None, new: dict) -> list[str]:
    if not old:
        return ["first pass — no previous mirror to compare against"]
    o = {r["id"]: r for r in old.get("rows", [])}
    n = {r["id"]: r for r in new["rows"]}
    out, fresher = [], []
    try:
        age = dt.datetime.strptime(old["generated"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)
        stalled = (dt.datetime.now(dt.timezone.utc) - age).days
    except (KeyError, ValueError):
        stalled = 0
    for i in sorted(n.keys() - o.keys()):
        out.append(f"ADDED     {i} ({n[i]['kind']}) — the site added a layer we did not mirror")
    for i in sorted(o.keys() - n.keys()):
        out.append(f"REMOVED   {i} ({o[i]['kind']}) — the site dropped it; our links to it die")
    for i in sorted(o.keys() & n.keys()):
        a, b = o[i], n[i]
        if a["kind"] != b["kind"]:
            # Whose bug it is depends on the direction, and the two have different owners.
            if b["kind"] == "dead" and a["kind"] == "stac":
                out.append(f"NEWLY-DEAD {i} — pgSTAC no longer has a collection the site still "
                           f"lists; ours to chase upstream")
            elif a["kind"] == "dead" and b["kind"] == "stac":
                out.append(f"REVIVED   {i} — pgSTAC has it again; drop the placeholder row")
            else:
                out.append(f"RECLASSED {i} — {a['kind']} -> {b['kind']}")
        for k in STYLE_KEYS:
            if a.get(k) != b.get(k):
                out.append(f"RESTYLED  {i}.{k}: {a.get(k)!r} -> {b.get(k)!r}")
        if b.get("stale") and not a.get("stale"):
            out.append(f"NEWLY-STALE {i} — newest day {b.get('t1')} has stopped moving")
        # Only meaningful if a day has actually gone by — two passes an hour apart
        # finding the same newest day is not a finding.
        if stalled and a.get("t1") and b.get("t1") and a["t1"] == b["t1"] \
                and b["kind"] == "gibs" and not b.get("stale"):
            out.append(f"NO-NEW-DATA {i} — newest day still {b['t1']} after {stalled} days")
        if a.get("t1") and b.get("t1") and str(b["t1"]) > str(a["t1"]):
            fresher.append(f"{i} {a['t1']}->{b['t1']}")
    # Aggregated, not one line per row: on a normal day most of the 52 dated rows
    # advance, and 52 lines of good news would bury the one line that isn't. This
    # is also what keeps a days-only pass from reporting "no drift" while still
    # rewriting the mirror — the commit message would then explain nothing.
    if fresher:
        out.append(f"NEW-DATA  {len(fresher)} layer(s) advanced: " + ", ".join(fresher[:8])
                   + (f", +{len(fresher) - 8} more" if len(fresher) > 8 else ""))
    return out


def main(argv=None):
    global ISS, MISSION, CONFIG_URL, STAC, GEOSERVER
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true", help="classify and report; write nothing")
    ap.add_argument("--no-validate", action="store_true",
                    help="skip the per-origin checks (offline / fast path)")
    ap.add_argument("--instance", default=ISS, help="MMGIS base URL (default: %(default)s)")
    ap.add_argument("--mission", default=MISSION, help="mission name (default: %(default)s)")
    ap.add_argument("--geoserver-workspace", default="czdt",
                    help="GeoServer workspace under <instance>/geoserver (default: %(default)s)")
    ap.add_argument("--out", type=Path,
                    help="default: data/mission/<mission lowercased>.json under the current directory")
    a = ap.parse_args(argv)

    # The validators read these module globals; rebinding them here keeps every
    # function signature as it was.
    ISS, MISSION = a.instance.rstrip("/"), a.mission
    CONFIG_URL = f"{ISS}/api/configure/get?mission={urllib.parse.quote(MISSION)}"
    STAC = f"{ISS}/stac"
    GEOSERVER = f"{ISS}/geoserver/{a.geoserver_workspace}"
    a.out = a.out or Path("data") / "mission" / f"{MISSION.lower()}.json"

    log(f"mission config  {CONFIG_URL}")
    cfg = get_json(CONFIG_URL)
    nodes = flatten(cfg)
    from collections import Counter
    log("  nodes:", dict(Counter(n.get("type") for n, _ in nodes)),
        f"(+{sum(1 for t in cfg.get('layers') or [] for n, _ in walk(t) if n.get('type') == 'header')} header)")

    notes: list[str] = []
    rows = [classify(n, g) for n, g in nodes]
    rows = [r for r in rows if r]
    for r in rows:
        if r["id"] in HIDE:
            notes.append(f"HIDDEN    {r['id']} — on the site's tree, left off ours (HIDE)")
    rows = [r for r in rows if r["id"] not in HIDE]
    apply_overrides(rows, notes)

    for r in rows:
        if r.get("config_bug"):
            notes.append(f"UPSTREAM  {r['id']} — {r['config_bug']}")
        if r["kind"] == "unreachable":
            notes.append(f"SKIPPED   {r['id']} — {r['why']}")
        if r["kind"] == "stac" and r.get("cmap") is None:
            notes.append(f"WARN  {r['id']} — colormap {r.get('cmap_upstream')!r} is not one this "
                         f"console can draw; left unset rather than silently swapped")

    palettes = {}
    if a.no_validate:
        log("  --no-validate: skipping pgSTAC / GIBS / GeoServer checks")
    else:
        n_live = validate_stac(rows, notes)
        log(f"  pgSTAC          {n_live} collections live")
        validate_gibs(rows, notes)
        log(f"  GIBS            capabilities read")
        validate_wms(rows, notes)
        log(f"  GeoServer       {sum(1 for r in rows if r['kind'] == 'wms')} feature types described")
        palettes = build_palettes(rows, notes)
        log(f"  palettes        {len(palettes)} distinct "
            f"({sum(1 for p in palettes.values() if p['categorical'])} categorical)")

    for r in rows:
        assert r["kind"] in KINDS, f"{r['id']}: kind {r['kind']!r} is not one of {sorted(KINDS)}"

    counts = Counter(r["kind"] for r in rows)
    log("  rows:", dict(counts))

    mirror = {
        "mission": MISSION,
        "source": CONFIG_URL,
        "generated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "counts": dict(counts),
        "palettes": palettes,
        "hidden": sorted(HIDE),
        "rows": sorted(rows, key=lambda r: (r["kind"], r["id"])),
        "notes": notes,
    }

    # The previous mirror is only a DRIFT BASELINE, so an unreadable one must not stop us
    # writing the new one. It used to: a merge-conflicted coastalzone.json (markers in it,
    # from the daily bot and a hand refresh both touching the file) raised JSONDecodeError
    # here, AFTER the whole crawl had succeeded, and the fresh mirror was thrown away. On the
    # runner that is self-perpetuating — every later run re-reads the same bad file and dies
    # at the same line, so the mirror can never repair itself. Lose the drift report instead.
    old = None
    if a.out.exists():
        try:
            old = json.loads(a.out.read_text())
        except (json.JSONDecodeError, OSError) as ex:
            log(f"  NOTE      previous mirror unreadable ({ex}) — writing a fresh one, no drift report")
    drift = diff(old, mirror)

    log("\n--- findings " + "-" * 52)
    for n in notes:
        log("  " + n)
    log("\n--- drift " + "-" * 55)
    if drift:
        for d in drift:
            log("  " + d)
    else:
        log("  no drift")

    if a.dry_run:
        log("\n--dry-run: nothing written")
        return 0

    # Compare on everything but the timestamp, so an unchanged upstream does not
    # produce a commit. keepup.yml gates on what actually changed, not on git diff.
    def stable(m):
        return json.dumps({k: v for k, v in m.items() if k != "generated"}, sort_keys=True)

    if old and stable(old) == stable(mirror):
        log(f"\nunchanged — {a.out} left alone")
        return 0
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(mirror, indent=1, sort_keys=False) + "\n")
    log(f"\nwrote {a.out} ({a.out.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
