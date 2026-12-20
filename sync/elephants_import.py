#!/usr/bin/env python3
"""
Elephant collars from Movebank shapefile exports (data/elephants/*.zip) -> tracking cache
=========================================================================================
The user downloaded these Movebank studies with their own account on 2026-11-16, as
Movebank "shapefile" exports (points.shp + lines.shp per zip). This script turns the
West/Central African ones into the gps.csv + ref.csv that sync/tracking_sync.py reads:

    sync/.cache/movebank/elephant_fetp/              "Forest Elephant Telemetry Programme"
                                                     (35 L. cyclotis, Gabon/Congo, GPS 1998-2007)
    sync/.cache/movebank/elephant_research_collars/  every "Elephant Research - <site> - Collar n"
                                                     study (Cameroon, Nigeria, Cote d'Ivoire;
                                                     Argos 1998-2014, GPS 2018-2023)

    python3 sync/elephants_import.py

Not imported, because they are outside the West/Central Africa interest area: Etosha
(Namibia; the open repository copy is in the cache already) and "Elephants Java FZG MPIAB
DAMN" (Asian elephants, Sumatra).

Licences (Movebank, checked 2026-11-16): the collar studies are CC0 (PI Michael Loomis),
the Forest Elephant Telemetry Programme is CC BY (PI Stephen Blake); the citations are in
tracking_sync.py. Of the skipped ones, Etosha is CC BY-NC (Getz et al. 2025 data DOI;
Tsalyuk et al. 2019) and Java is custom: do not use without asking the PI (M. Wikelski).
Forest elephant positions are SENSITIVE (F9/D7 in the architecture review, poaching). On
2026-12-19 the project chose to publish the full tracks anyway: the JSON that tracking_sync
writes is committed and on Pages; only the raw exports in data/elephants/ stay git-ignored.
Needs pyshp (`pip install pyshp`).
"""
from __future__ import annotations
import csv, io, re, sys, zipfile
from pathlib import Path
import shapefile  # pyshp

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "elephants"
CACHE = Path(__file__).resolve().parent / ".cache" / "movebank"
COLS = ["event-id", "visible", "timestamp", "location-long", "location-lat", "argos:lc",
        "sensor-type", "individual-taxon-canonical-name", "individual-local-identifier",
        "study-name"]
COLLAR = re.compile(r"^Elephant (?:Research|Study) - (.+?) - Collar (\d+)$")


def read_points(zpath):
    with zipfile.ZipFile(zpath) as z:
        r = shapefile.Reader(shp=io.BytesIO(z.read("points.shp")),
                             shx=io.BytesIO(z.read("points.shx")),
                             dbf=io.BytesIO(z.read("points.dbf")))
        names = [f[0] for f in r.fields[1:]]
        for sr in r.iterShapeRecords():
            yield dict(zip(names, sr.record))


def site_name(s):
    """'Lobeke National Park (Cameroon)' -> 'Lobeke'; 'Mt. Cameroon' -> 'Mt. Cameroon'."""
    return re.sub(r"\s*(National Park|Game Reserve|Reserve)?\s*\(.*\)$", "", s).strip()


def write(sub, events, ref):
    d = CACHE / sub
    d.mkdir(parents=True, exist_ok=True)
    with (d / "gps.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(COLS)
        for i, e in enumerate(events):
            w.writerow([i] + [e[c] for c in COLS[1:]])
    with (d / "ref.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["animal-id", "animal-sex", "animal-mass", "animal-life-stage", "study-site"])
        for aid, site in sorted(ref.items()):
            w.writerow([aid, "", "", "", site])
    print(f"{sub}: {len(events):,} fixes, {len(ref)} animals -> {d}")


def event(r, aid, study, taxon):
    sensor = r.get("sensor_typ") or ""
    lc = (r.get("comments") or "").strip() if sensor.startswith("argos") else ""
    return {"visible": "true" if r.get("visible", True) is not False else "false",
            "timestamp": str(r["timestamp"])[:19] + ".000",
            "location-long": r["long"], "location-lat": r["lat"],
            "argos:lc": lc, "sensor-type": sensor,
            "individual-taxon-canonical-name": taxon,
            "individual-local-identifier": aid, "study-name": study}


def main():
    if not RAW.is_dir():
        sys.exit(f"no {RAW}")
    # Forest Elephant Telemetry Programme: one study, 35 named animals.
    fetp = RAW / "Forest Elephant Telemetry Programme.zip"
    ev, ref = [], {}
    for r in read_points(fetp):
        aid = str(r["ind_ident"])
        ev.append(event(r, aid, "Forest Elephant Telemetry Programme", "Loxodonta cyclotis"))
        ref[aid] = None
    write("elephant_fetp", ev, ref)

    # The per-collar studies. A collar number can be reused at another site (47574 is a
    # Benoue and a Lobeke animal), so the id is "<site> <collar>". Some exports are the same
    # collar twice (Lobeke 14120 holds collar 14118's fixes): exact duplicates are dropped.
    ev, ref, seen = [], {}, set()
    for z in sorted(RAW.glob("*.zip")):
        m = COLLAR.match(z.stem)
        if not m:
            continue
        site = site_name(m.group(1))
        for r in read_points(z):
            aid = f"{site} {str(r['ind_ident']).replace('Collar ', '').lstrip('0') or '0'}"
            key = (aid, str(r["timestamp"]), r["long"], r["lat"])
            if key in seen:
                continue
            seen.add(key)
            e = event(r, aid, z.stem, "Loxodonta")
            ev.append(e)
            ref[aid] = m.group(1)
    write("elephant_research_collars", ev, ref)


if __name__ == "__main__":
    main()
