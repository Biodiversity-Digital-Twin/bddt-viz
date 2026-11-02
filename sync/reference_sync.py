#!/usr/bin/env python3
"""
Reference layers — public stand-ins for the ESDT products, written down once
============================================================================
Until the ESDT Record publishes, the viewer shows public data that already
exists for the study area: GEDI biomass and canopy height, land cover and
forest change, the driver layers (population, night lights, built-up), the
protected areas and the OSM reference features. This script turns the table
below into `data/reference.json`, which index.html loads at start-up
(turn it off with `?ref=0`).

    python3 sync/reference_sync.py             # validate against GIBS, write, report
    python3 sync/reference_sync.py --dry-run   # report only

Two kinds of row, the same shape as the mission mirror (sync/mission_sync.py):

* `gibs` — a NASA GIBS WMTS layer. Matrix set, maxzoom, time ranges, legend and
  palette come from GIBS capabilities through mission_sync's own validators, so
  a categorical palette (MODIS IGBP) can be read back to a class at a click.
* `xyz`  — any other pre-coloured tile source (an XYZ template or a WMS
  `{bbox-epsg-3857}` template), with the legend written here because these
  servers do not publish one we can use. An optional `years` list fills `{year}`
  from the time slider.

Each row names the deliverable it stands in for, so the tree can say what the
real ESDT product will replace. Standard library plus defusedxml, like mission_sync.
"""
from __future__ import annotations
import argparse, datetime as dt, json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mission_sync as ms  # noqa: E402  (GIBS capabilities, palettes, fetch helpers)

GIBS_TILES = "https://gibs.earthdata.nasa.gov/wmts/epsg3857/best"
OUT = Path("data") / "reference.json"

# One period string per composite, for the legend and the time readout.
GEDI_PERIOD = "Apr 2019 – Mar 2023"

# (wmts layer, label, group, domain, unit, stands in for, extra)
# `static` rows are one picture whatever the slider says: GEDI's gridded products are a
# single 4-year composite (one WMTS {time}), and the GPW / HBASE / urban-expansion /
# reference layers have no time dimension at all.
GIBS_ROWS = [
    ("GEDI_ISS_L4B_Aboveground_Biomass_Density_Mean_201904-202303",
     "Aboveground biomass density (GEDI L4B, 1 km)", ["Forest", "Biomass and carbon"],
     "what-now", "Mg/ha", "D1 forest structure: biomass", {"period": GEDI_PERIOD}),
    ("GEDI_ISS_L4B_Aboveground_Biomass_Density_StandardError_201904-202303",
     "Biomass standard error (GEDI L4B, 1 km)", ["Forest", "Biomass and carbon"],
     "what-now", "Mg/ha", "D1 uncertainty", {"period": GEDI_PERIOD}),
    ("GEDI_ISS_L3_Canopy_Height_Mean_RH100_201904-202303",
     "Canopy height, mean RH100 (GEDI L3, 1 km)", ["Forest", "Forest structure"],
     "what-now", "m", "D1 forest structure: canopy height", {"period": GEDI_PERIOD}),
    ("MODIS_Combined_L3_IGBP_Land_Cover_Type_Annual",
     "Land cover type (MODIS IGBP, annual)", ["Land cover", "Land cover and change"],
     "what-then", None, "D2 LCLUC time series", {}),
    ("GPW_Population_Density_2000",
     "Population density 2000 (GPW v4)", ["Land cover", "Drivers"],
     "what-then", "people/km²", "D3 driver stack: population", {"period": "2000"}),
    ("GPW_Population_Density_2020",
     "Population density 2020 (GPW v4)", ["Land cover", "Drivers"],
     "what-now", "people/km²", "D3 driver stack: population", {"period": "2020"}),
    ("VIIRS_Black_Marble",
     "Night lights 2016 (VIIRS Black Marble)", ["Land cover", "Drivers"],
     "what-now", None, "D3 driver stack: night lights", {"period": "2016", "time": "2016-01-01"}),
    ("Landsat_Human_Built-up_And_Settlement_Extent",
     "Built-up and settlement extent (HBASE, Landsat 2010)", ["Land cover", "Drivers"],
     "what-then", None, "D3 driver stack: urban", {"period": "2010"}),
    ("Probabilities_of_Urban_Expansion_2000-2030",
     "Urban expansion probability to 2030 (SEDAC)", ["Land cover", "Driver forecasts"],
     "what-next", "%", "D7 driver forecasts", {"period": "2000 → 2030"}),
    ("ASTER_GDEM_Color_Shaded_Relief",
     "Elevation, colour shaded relief (ASTER GDEM)", ["Reference", "Elevation"],
     "what-now", None, "D3 driver stack: topography", {}),
    ("Reference_Features_15m",
     "Roads, rivers and borders (OSM)", ["Reference", "Reference layers"],
     "what-now", None, "D3 driver stack: roads, hydrology", {}),
    ("Reference_Labels_15m",
     "Place names (OSM)", ["Reference", "Reference layers"],
     "what-now", None, None, {}),
]

WDPA = ("https://data-gis.unep-wcmc.org/server/rest/services/ProtectedSites/"
        "The_World_Database_of_Protected_Areas/MapServer")
TMF_WMS = "https://ies-ows.jrc.ec.europa.eu/iforce/tmf_v1/wms.py"

# Measured 2026-10-27: the GFC tiles stop at z12 (z13 is 404); the WDPA cache answers
# to z12 at least and is drawn coarser past it; the TMF WMS renders any bbox.
XYZ_ROWS = [
    {"id": "ref_wdpa_protected_areas", "label": "Protected areas (WDPA)",
     "group": ["Reference", "Protected areas"], "cat": "what-now",
     "stands_in": "D3 driver stack: protected areas",
     "tiles": f"{WDPA}/tile/{{z}}/{{y}}/{{x}}", "maxzoom": 12,
     "src": "UNEP-WCMC & IUCN, Protected Planet",
     "attribution": "UNEP-WCMC and IUCN (2026), Protected Planet: The World Database on "
                    "Protected and Conserved Areas, protectedplanet.net",
     "legend": {"classes": [["#38a700", "Terrestrial"], ["#004da7", "Marine and coastal"]]}},
    {"id": "ref_gfc_tree_cover_loss", "label": "Tree cover loss 2001–2024 (Hansen GFC v1.12)",
     "group": ["Land cover", "Land cover and change"], "cat": "what-then",
     "stands_in": "D2 LCLUC: forest loss",
     "tiles": "https://storage.googleapis.com/earthenginepartners-hansen/tiles/gfc_v1.12/"
              "loss_alpha/{z}/{x}/{y}.png", "maxzoom": 12,
     "src": "Hansen et al. 2013, UMD / Google / USGS / NASA",
     "attribution": "Hansen/UMD/Google/USGS/NASA, Global Forest Change 2000–2024 v1.12",
     "period": "2001 → 2024",
     "legend": {"classes": [["#ff0000", "Loss 2001–2024 (stronger red = more of the 30 m pixels lost)"]]}},
    {"id": "ref_tmf_annual_change", "label": "Tropical moist forest, annual change (JRC TMF)",
     "group": ["Land cover", "Land cover and change"], "cat": "what-then",
     "stands_in": "D2 LCLUC time series",
     "tiles": f"{TMF_WMS}?service=WMS&version=1.1.1&request=GetMap&layers=AnnualChange_{{year}}"
              "&styles=&srs=EPSG:3857&bbox={bbox-epsg-3857}&width=256&height=256"
              "&format=image/png&transparent=true", "maxzoom": 14,
     "years": list(range(1990, 2026)),
     "src": "EC JRC, Tropical Moist Forest dataset (Vancutsem et al. 2021)",
     "attribution": "EC JRC TMF, Vancutsem et al. 2021",
     # The JRC palette for the six AnnualChange classes, read off the rendered tiles.
     "legend": {"classes": [["#005a00", "Undisturbed tropical moist forest"],
                            ["#649b23", "Degraded forest"],
                            ["#ff870f", "Deforested land"],
                            ["#d2fa3c", "Forest regrowth"],
                            ["#008cbe", "Permanent and seasonal water"],
                            ["#ffffff", "Other land cover"]]},
     # Drawn transparent: "other" is everything that is not moist forest, and white over it
     # hides the basemap the forest classes are read against. A click still names it.
     "clear": ["#ffffff"]},
]


def gibs_rows():
    rows = []
    for layer, label, group, cat, unit, stands_in, extra in GIBS_ROWS:
        rows.append({"id": "gibs_" + ms.slug(layer), "kind": "gibs", "label": label,
                     "group": group, "cat": cat, "unit": unit, "stands_in": stands_in,
                     "wmts_layer": layer, "src": "NASA GIBS (WMTS)", **extra})
    return rows


def finish_gibs(rows, notes):
    """Fill matrix set and template, then let mission_sync validate against capabilities."""
    matrices, caps = ms.gibs_capabilities()
    for r in rows:
        c = caps.get(r["wmts_layer"])
        if not c:
            continue                      # validate_gibs marks it dead
        r["matrix_set"] = c["matrix_sets"][0]
        ext = "jpg" if c["format"] == "image/jpeg" else "png"
        # A single composite (GEDI: one value, start == end) is baked into the URL too.
        one = c["values"][0].split("/") if len(c["values"]) == 1 else None
        single = one[0] if one and len(one) == 3 and one[0] == one[1] else None
        time = r.pop("time", None) or single or ("{time}" if c["values"] else None)
        r["tiles"] = "/".join(p for p in (GIBS_TILES, r["wmts_layer"], "default", time,
                                          r["matrix_set"], f"{{z}}/{{y}}/{{x}}.{ext}") if p)
    ms.gibs_capabilities = lambda: (matrices, caps)   # one fetch of the 6 MB document, not two
    ms.validate_gibs(rows, notes)
    for r in rows:
        r.pop("equivalent", None)         # a mission_sync notion; nothing here has a float twin yet
        r.pop("age_days", None)
        r.pop("stale", None)
        if "{time}" not in r.get("tiles", "{time}"):
            # One picture: no ranges, so the slider never withdraws it.
            r["static"] = True
            for k in ("ranges", "t0", "t1", "default_day"):
                r.pop(k, None)
            continue
        # GIBS snaps a day to its period (2015-06-01 and 2015-01-01 return the same IGBP
        # tile, measured 2026-10-27), but a range's end is the START of its last period.
        # Without this the playhead on 2024-06-01 finds no 2024 land cover.
        for rg in r.get("ranges", []):
            a, b, per = rg
            if per == "P1Y":
                rg[1] = f"{b[:4]}-12-31"
            elif per == "P1M":
                y, m = int(b[:4]), int(b[5:7])
                nxt = dt.date(y + (m == 12), m % 12 + 1, 1)
                rg[1] = (nxt - dt.timedelta(days=1)).isoformat()
        if r.get("ranges"):
            r["t1"] = r["ranges"][-1][1]
    notes[:] = [n for n in notes if "no float equivalent" not in n and not n.startswith("STALE")]


def add_bins(palettes, notes):
    """A continuous GIBS ramp is a table of bins, `[lo,hi)` per colour. With no float
    collection behind these layers yet, the bin is the best reading a click can give,
    so it is written down (mission_sync deliberately does not: CZDT has the floats)."""
    import re
    ET = ms.ET  # defusedxml.ElementTree, never the raw stdlib parser
    for key, p in palettes.items():
        if p["categorical"]:
            continue
        cms = ET.fromstring(ms.get(p["url"])).findall("ColorMap")
        cm = max(cms, key=lambda c: len(c.findall(".//ColorMapEntry")))
        bins = {}
        for e in cm.iter("ColorMapEntry"):
            m = re.fullmatch(r"\[([-\d.]+),([-\d.]+|\+INF)\)", e.get("sourceValue") or "")
            if not m or e.get("transparent") == "true" or e.get("rgb") in bins:
                continue
            hi = None if m.group(2) == "+INF" else float(m.group(2))
            bins[e.get("rgb")] = [float(m.group(1)), hi]
        # GPW's top bin ends at its nodata sentinel (1e6): it is open-ended, not a range.
        last = list(bins.values())[-1] if bins else None
        if last and last[1] is not None and last[1] >= 100 * max(last[0], 1):
            last[1] = None
        p["bins"], p["units"] = bins, cm.get("units")
        notes.append(f"BINS      palette {key}: {len(bins)} bins, a click reads the bin")
    notes[:] = [n for n in notes if "is a continuous ramp" not in n]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args(argv)

    notes: list[str] = []
    rows = gibs_rows()
    finish_gibs(rows, notes)
    palettes = ms.build_palettes(rows, notes)
    add_bins(palettes, notes)
    rows += [{**r, "kind": "xyz"} for r in XYZ_ROWS]
    for r in rows:
        if r["kind"] == "dead":
            notes.append(f"DEAD  {r['id']} — {r.get('why')}")

    out = {"source": "sync/reference_sync.py",
           "generated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "palettes": palettes, "rows": rows, "notes": notes}
    for n in notes:
        ms.log("  " + n)
    ms.log(f"  rows: {len(rows)} ({sum(r['kind'] == 'gibs' for r in rows)} gibs, "
           f"{sum(r['kind'] == 'xyz' for r in rows)} xyz, {sum(r['kind'] == 'dead' for r in rows)} dead)")
    if a.dry_run:
        return 0
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    ms.log(f"wrote {a.out} ({a.out.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
