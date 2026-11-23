#!/usr/bin/env python3
"""
Animal tracks: Movebank Data Repository packages turned into viewer tracks
==========================================================================
Downloads a published (open-licence) Movebank Data Repository package and writes one compact
JSON per study to `data/tracking/`, which the viewer reads through the `track` rows
of `data/reference.json` (see sync/reference_sync.py).

    python3 sync/tracking_sync.py             # fetch (cached), convert, write
    python3 sync/tracking_sync.py --dry-run   # report only

The raw CSVs are cached in sync/.cache/movebank/ (git-ignored). They are not put
in data/, because everything in data/ is published to Pages.

Output shape, one file per study:
    {"id", "label", "taxon", "site", "doi", "citation", "license", "bbox",
     "utc_offset_h", "tz",             # the study's local time, for display
     "gap_min", "tail_min",            # a silence longer than gap_min breaks the line; playback tail
     "window_days",                    # null: the slider's window as is; n: the n days up to it
     "speeds", "marker",               # player speeds [[s per s, label]]; "bat" or "bird" icon
     "focus_day",                      # the day the viewer opens on (most animals inside the AOI)
     "t0", "t1",                       # ISO days, UTC
     "base": <epoch s>,                # each animal's t[] counts minutes from here
     "animals": [{"id", "sex", "mass_g", "stage", "n",
                  "t": [min, ...], "c": [lon, lat, lon, lat, ...]}]}
Only fixes with visible == true are kept. Movebank sets visible to false for fixes
without a position and for fixes the owner flagged as outliers. Argos fixes of class Z
(invalid) are dropped too, and so is any fix that implies a speed over max_kmh from the
previous kept fix of that animal (Argos error spikes). A study may list several location
files (an Argos and a GPS file of one project); they are merged per animal.
Migration studies keep only the animals that enter the AOI (AOI below), with their whole
journey, so the flyway into and out of Central Africa stays visible.
Standard library only.
"""
from __future__ import annotations
import argparse, csv, datetime as dt, json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mission_sync as ms  # noqa: E402  (fetch helper, log)

CACHE = Path(__file__).resolve().parent / ".cache" / "movebank"
OUT = Path("data") / "tracking"
BITS = "https://datarepository.movebank.org/server/api/core/bitstreams"
AOI = (0.0, -10.0, 40.0, 10.0)      # lon0, lat0, lon1, lat1: the BDDT Central Africa box
BAT_SPEEDS = [[60, "1 min/s"], [300, "5 min/s"], [900, "15 min/s"], [3600, "1 h/s"]]
MIG_SPEEDS = [[3600, "1 h/s"], [21600, "6 h/s"], [86400, "1 day/s"], [259200, "3 days/s"]]
WALK_SPEEDS = [[900, "15 min/s"], [3600, "1 h/s"], [10800, "3 h/s"], [21600, "6 h/s"]]

STUDIES = [
    {"id": "hypsignathus_congo_2020",
     "label": "Hammer-headed fruit bats, Republic of Congo (Jan 2020)",
     "taxon": "Hypsignathus monstrosus",
     "doi": "https://doi.org/10.5441/001/1.278",
     "citation": "Schloesing E et al. 2024, Movebank Data Repository, doi:10.5441/001/1.278; "
                 "Schloesing et al. 2023, Ecol Evol 13(7):e10240",
     "license": "CC0 1.0",
     # Local time for display: Republic of Congo is WAT, UTC+1 all year (no DST).
     "utc_offset_h": 1, "tz": "WAT",
     # Bitstream ids of the package's -gps.csv and -reference-data.csv (listed 2026-11-04).
     # The 145 MB accelerometer zip is not used.
     "files": {"gps": "7cc2bd3f-a9d3-4529-bd6d-7fc1fc47e000",
               "ref": "90da2331-91a0-48da-9c6d-8b80cbc12480"},
     # GPS every ~5 min at night: 60 min of silence is a roost, 30 min of tail.
     "gap_min": 60, "tail_min": 30, "window_days": None, "speeds": BAT_SPEEDS,
     "marker": "bat", "max_kmh": None, "aoi_only": False, "decimals": 5},
    # Two migrants picked from a fix-level scan of the public repository (2026-11-04):
    # the open studies with the most animals inside the AOI.
    {"id": "stork_mpiab_argos",
     "label": "White storks wintering in Africa (1992-2015)",
     "taxon": "Ciconia ciconia",
     "doi": "https://doi.org/10.5441/001/1.k29d81dh",
     "citation": "Berthold P, Kaatz C, Kaatz M, Querner U, van den Bossche W, Chernetsov N, "
                 "Fiedler W, Wikelski M 2022, Study \"MPIAB Argos white stork tracking "
                 "(1991-2017)\", Movebank Data Repository, doi:10.5441/001/1.k29d81dh",
     "license": "CC0 1.0",
     # Storks cross many zones, so times stay in UTC.
     "utc_offset_h": 0, "tz": "UTC",
     "files": {"argos": "f0147626-8366-4b23-9a55-b2a76e75acbc",
               "gps": "84f0b4f6-360c-4f4a-930a-f3b1ee17ccb0",
               "ref": "4076248b-11f8-4e2c-8e3c-4187e1f8b68b"},
     # Argos/GPS a few times a day, up to ~2 days apart: 4 days of silence breaks the line.
     "gap_min": 4 * 1440, "tail_min": 3 * 1440, "window_days": 30, "speeds": MIG_SPEEDS,
     "marker": "bird", "max_kmh": 120, "aoi_only": True, "decimals": 3},
    {"id": "cuckoo_nigeria",
     "label": "African cuckoos, Nigeria to Central Africa (2013-2017)",
     "taxon": "Cuculus gularis",
     "doi": "https://doi.org/10.5441/001/1.b800b7c3",
     "citation": "Iwajomo SB, Willemoes M, Ottosson U, Strandberg R, Thorup K 2017, Movebank "
                 "Data Repository, doi:10.5441/001/1.b800b7c3; Iwajomo et al. 2018, Ibis 160:769",
     "license": "CC0 1.0",
     "utc_offset_h": 1, "tz": "WAT",
     "files": {"argos": "6772610c-821a-446c-ab5f-9d1f787769cd",
               "ref": "22bd9569-23a2-440f-a165-438b8a7a5004"},
     # Solar PTTs on a 10 h on / 48 h off cycle: fixes come in bursts ~2 days apart.
     "gap_min": 5 * 1440, "tail_min": 3 * 1440, "window_days": 30, "speeds": MIG_SPEEDS,
     "marker": "bird", "max_kmh": 120, "aoi_only": True, "decimals": 3,
     # They breed at the tagging site in the rains and move east into Cameroon and the CAR
     # from October to March; open on that move rather than on the tagging site.
     "focus_day": "2013-12-01"},
    # Real flight height: Alpine swifts carrying light-level geolocators with a pressure
    # sensor (Swiss Ornithological Institute GDL3pam). Five colony packages, merged; only the
    # birds that log pressure inside the AOI. Positions are the FLightR twilight estimates
    # (two a day, ~100 km uncertain, and still for weeks on the wintering grounds); the height
    # is the pressure altitude every 15-30 min, averaged per hour. See convert_geobaro.
    {"id": "swifts_height", "kind": "geobaro",
     "label": "Alpine swifts in Africa: flight height (2014-2017)",
     "taxon": "Apus melba",
     "doi": "https://doi.org/10.5441/001/1.34k562m5",
     "citation": "Meier CM, Liechti F et al. 2020, Movebank Data Repository: Alpine swift colony "
                 "studies Pirasali (doi:10.5441/001/1.34k562m5), Sofia (1.7kd62k00), Baden "
                 "(1.d6n476k0), Luzern (1.21nq5932), Lenzburg (1.31v444sc)",
     "license": "CC0 1.0",
     "utc_offset_h": 0, "tz": "UTC",
     # name: (tracks, barometer, reference) bitstreams; cached in .cache/movebank/swifts/<name>/
     "packages": {
         "turkey_pirasali": ("79b8c8e7-a6a2-4d4c-8c49-d508ef4df11a", "080b5500-381c-492c-8249-a53d6fdfe8d5",
                             "aea4daa2-f5d3-45f8-be43-ce697229a953"),
         "bulgaria_sofia": ("a3eadd36-0892-4125-affe-d0484ae1ee09", "9e25ceb7-21ce-4158-8229-09c376736ff9",
                            "dfccf127-f917-40fd-b983-72700c3b75cc"),
         "swiss_baden": ("5e02071e-6dcb-4c61-bda4-ffda8fc23a7a", "6706c47d-478b-4029-b7b2-479b31621208",
                         "13c5ce6a-012b-407d-a31c-960ce5fafb12"),
         "swiss_luzern": ("c9d3504c-c043-4fc3-8687-cc7a9edc505d", "93eed385-a91a-4e13-9ba8-f9eb14282ad1",
                          "7ef49443-c8b7-4817-89cf-fc567d98fe93"),
         "swiss_lenzburg": ("6fd5e466-2172-451e-8a45-cdb370e223a6", "4108e374-f713-483e-aa80-bdd3e5790896",
                            "c853cfb4-9a29-44ee-a504-d4342ad3056b")},
     # Twilight fixes ~12 h apart: 3 days of silence breaks the line. A slider day shows the
     # 7 days up to it, short enough to see the daily climbs at dusk and dawn.
     "gap_min": 3 * 1440, "tail_min": 2 * 1440, "window_days": 7,
     "speeds": [[3600, "1 h/s"], [10800, "3 h/s"], [21600, "6 h/s"], [86400, "1 day/s"]],
     "marker": "bird", "decimals": 2},
    # West/Central African elephants from Movebank studies the user downloaded with their own
    # account (2026-11-16, shapefile exports in data/elephants/). They are not repository
    # packages: sync/elephants_import.py writes their cache, and "local": True stops fetch()
    # from going to the repository. Licences (Movebank study pages, checked 2026-11-16): the
    # "Elephant Research/Study" collars are CC0 (PI Michael Loomis; credit is good practice),
    # the Forest Elephant Telemetry Programme is CC BY (PI Stephen Blake; Movebank lists no
    # citation text, so credit study, PI and Movebank). The licences allow reuse, but forest
    # elephant positions are SENSITIVE (F9/D7, poaching): the zips and the output JSON stay
    # git-ignored and local until a generalized public product is agreed.
    # (The Kruger NP stand-in was removed 2026-11-16: outside the interest area.)
    {"id": "elephant_fetp", "local": True,
     "label": "Forest elephants, Gabon & Congo (1998-2007)",
     "taxon": "Loxodonta cyclotis",
     "doi": "https://www.movebank.org",
     "src": "Movebank (CC BY)",
     "citation": "Forest Elephant Telemetry Programme (PI: Stephen Blake). Movebank study, "
                 "www.movebank.org, CC BY; accessed 2026-11-16",
     "license": "CC BY",
     "utc_offset_h": 1, "tz": "WAT",
     "files": {"gps": None, "ref": None},
     # GPS ~hourly (21 fixes a day), thinned to hourly. A slider day shows the week up to it.
     "thin_min": 60,
     "gap_min": 6 * 60, "tail_min": 6 * 60, "window_days": 7, "speeds": WALK_SPEEDS,
     "marker": "elephant", "max_kmh": 10, "spike_km": 10, "aoi_only": False, "decimals": 4},
    {"id": "elephant_research_collars", "local": True,
     "label": "Elephant collars, Cameroon, Nigeria & Côte d'Ivoire (1998-2023)",
     "taxon": "Loxodonta",
     "doi": "https://www.movebank.org",
     "src": "Movebank (CC0 1.0)",
     "citation": "Elephant Research / Elephant Study collars, Cameroon, Nigeria and Côte "
                 "d'Ivoire (PI: Michael Loomis). Movebank studies, www.movebank.org, CC0 1.0; "
                 "accessed 2026-11-16",
     "license": "CC0 1.0",
     "utc_offset_h": 1, "tz": "WAT",
     "files": {"gps": None, "ref": None},
     # Mostly Argos, 1-5 fixes a day, many dated to the day only (00:00). Class B fixes
     # (errors of several km) are dropped, the best class is kept when one instant has
     # several fixes, and a 10 km/h cap removes the remaining spikes. The Ivory Coast
     # collars are GPS, ~10 a day. A slider day shows the 30 days up to it.
     "drop_lc": {"Z", "B"}, "spike_km": 20,
     "gap_min": 5 * 1440, "tail_min": 3 * 1440, "window_days": 30, "speeds": MIG_SPEEDS,
     "marker": "elephant", "max_kmh": 10, "aoi_only": False, "decimals": 3},
]
LC_RANK = {"3": 0, "2": 1, "1": 2, "0": 3, "A": 4, "B": 5, "Z": 6}   # Argos class, best first


def fetch(study, key):
    p = CACHE / study["id"] / f"{key}.csv"
    if not p.exists() and study.get("local"):
        sys.exit(f"{p} missing: run sync/elephants_import.py first")
    if not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        ms.log(f"  fetch {study['id']} {key}")
        p.write_bytes(ms.get(f"{BITS}/{study['files'][key]}/content", binary=True, timeout=600))
    return p


def km(p, q):
    import math
    r = math.pi / 180
    dl = (q[1] - p[1]) * r * math.cos((p[2] + q[2]) / 2 * r)
    return 6371 * math.hypot(dl, (q[2] - p[2]) * r)


def in_aoi(lon, lat):
    return AOI[0] <= lon <= AOI[2] and AOI[1] <= lat <= AOI[3]


def fetch_id(sub, key, bid):
    p = CACHE / sub / f"{key}.csv"
    if not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        ms.log(f"  fetch {sub} {key}")
        p.write_bytes(ms.get(f"{BITS}/{bid}/content", binary=True, timeout=900))
    return p


def ts(s):
    return dt.datetime.strptime(s[:19], "%Y-%m-%d %H:%M:%S").replace(tzinfo=dt.timezone.utc)


def convert(study):
    meta = {}
    with open(fetch(study, "ref"), newline="") as f:
        for r in csv.DictReader(f):
            mass = r.get("animal-mass") or ""
            meta[r["animal-id"]] = {"sex": (r.get("animal-sex") or "").replace("u", "") or None,
                                    "mass_g": float(mass) if mass else None,
                                    "stage": r.get("animal-life-stage") or None,
                                    "site": r.get("study-site") or None}
    fixes = {}
    drop_lc = study.get("drop_lc", {"Z"})
    for key in study["files"]:
        if key == "ref":
            continue
        with open(fetch(study, key), newline="") as f:
            for r in csv.DictReader(f):
                lc = r.get("argos:lc") or ""
                if r["visible"] != "true" or not r["location-lat"] or lc in drop_lc:
                    continue
                fixes.setdefault(r["individual-local-identifier"], []).append(
                    (ts(r["timestamp"]), LC_RANK.get(lc, 0),
                     float(r["location-long"]), float(r["location-lat"])))
    for aid in list(fixes):
        # Sorted by time, then Argos class: the best fix of an instant comes first and the
        # same-instant rule below keeps it. The class is then dropped from the tuple.
        pts, keep = [(p[0], p[2], p[3]) for p in sorted(set(fixes[aid]))], []
        for p in pts:
            if keep and p[0] == keep[-1][0]:
                continue                    # same instant in both files
            if keep and study.get("thin_min") and (p[0] - keep[-1][0]).total_seconds() < study["thin_min"] * 60 - 300:
                continue                    # thinned to one fix per thin_min (5 min slack)
            if keep and study["max_kmh"]:
                h = (p[0] - keep[-1][0]).total_seconds() / 3600
                if km(keep[-1], p) / max(h, 1 / 60) > study["max_kmh"]:
                    continue
            keep.append(p)
        if study.get("spike_km"):
            # Out-and-back spikes: one fix far from both neighbours while the neighbours are
            # close together. Daily Argos fixes pass the speed cap even 200 km off.
            s, i = study["spike_km"], 1
            while i < len(keep) - 1:
                a, b = km(keep[i - 1], keep[i]), km(keep[i], keep[i + 1])
                if a > s and b > s and km(keep[i - 1], keep[i + 1]) < 0.3 * min(a, b):
                    del keep[i]
                else:
                    i += 1
        if study["aoi_only"] and not any(in_aoi(p[1], p[2]) for p in keep):
            keep = []
        if len(keep) > 1:
            fixes[aid] = keep
        else:
            del fixes[aid]
    allt = [x[0] for v in fixes.values() for x in v]
    base = min(allt).replace(hour=0, minute=0, second=0)
    lo = [x[1] for v in fixes.values() for x in v]
    la = [x[2] for v in fixes.values() for x in v]
    animals, nd = [], study["decimals"]
    for aid in sorted(fixes):
        pts = fixes[aid]
        m = meta.get(aid, {})
        animals.append({"id": aid, "sex": m.get("sex"), "mass_g": m.get("mass_g"),
                        "stage": m.get("stage"), "n": len(pts),
                        "t": [round((p[0] - base).total_seconds() / 60) for p in pts],
                        "c": [v for p in pts for v in (round(p[1], nd), round(p[2], nd))]})
    # The day to open on: the one with the most animals inside the AOI (a study outside the
    # AOI: the most animals anywhere).
    per_day = {}
    for aid, pts in fixes.items():
        for p in pts:
            if in_aoi(p[1], p[2]):
                per_day.setdefault(p[0].date().isoformat(), set()).add(aid)
    if not per_day:
        for aid, pts in fixes.items():
            for p in pts:
                per_day.setdefault(p[0].date().isoformat(), set()).add(aid)
    focus = study.get("focus_day") or (
        max(sorted(per_day), key=lambda d: len(per_day[d])) if per_day else None)
    sites = sorted({meta[a]["site"] for a in fixes if meta.get(a, {}).get("site")})
    return {k: study[k] for k in ("id", "label", "taxon", "doi", "citation", "license",
                                  "utc_offset_h", "tz", "gap_min", "tail_min",
                                  "window_days", "speeds", "marker")} | {
        "src": study.get("src"),
        "site": "; ".join(sites[:4]) + (f" and {len(sites) - 4} more" if len(sites) > 4 else "") or None,
        "focus_day": focus,
        "bbox": [round(min(lo), 4), round(min(la), 4), round(max(lo), 4), round(max(la), 4)],
        "t0": min(allt).date().isoformat(), "t1": max(allt).date().isoformat(),
        "base": int(base.timestamp()), "animals": animals}


def isa_m(hpa):
    """Pressure altitude in the ICAO standard atmosphere (m above sea level). Weather moves
    sea-level pressure by roughly +-15 hPa, i.e. +-150 m on this number."""
    return 44330.77 * (1 - (hpa / 1013.25) ** 0.190263)


HEIGHT_BOX = (AOI[0] - 2, AOI[1] - 2, AOI[2] + 2, AOI[3] + 2)   # the AOI plus ~200 km


def convert_geobaro(study):
    """Geolocator tracks plus hourly pressure altitude, merged across colony packages.

    Each animal keeps its whole track (both migrations, for the flyway), and an `h` list of
    hourly height runs [[t0_min, [m, m, ...]], ...] (a run breaks at a missing hour) for the
    hours its position (interpolated between twilight fixes) is inside HEIGHT_BOX.
    Only animals with at least one such hour are kept.
    """
    import bisect
    meta, fixes, hours = {}, {}, {}
    for pk, (tid, bid, rid) in study["packages"].items():
        sub = f"swifts/{pk}"
        with open(fetch_id(sub, "ref", rid), newline="") as f:
            for r in csv.DictReader(f):
                mass = r.get("animal-mass") or ""
                meta[r["animal-id"]] = {"sex": (r.get("animal-sex") or "").replace("u", "") or None,
                                        "mass_g": float(mass) if mass else None,
                                        "stage": r.get("animal-life-stage") or None,
                                        "site": r.get("study-site") or None}
        with open(fetch_id(sub, "tracks", tid), newline="") as f:
            for r in csv.DictReader(f):
                if r["visible"] != "true" or not r["location-lat"]:
                    continue
                fixes.setdefault(r["individual-local-identifier"], []).append(
                    (ts(r["timestamp"]), float(r["location-long"]), float(r["location-lat"])))
        with open(fetch_id(sub, "baro", bid), newline="") as f:
            for r in csv.DictReader(f):
                p = r["bar:barometric-pressure"]
                if r["visible"] != "true" or not p:
                    continue
                h = int(ts(r["timestamp"]).timestamp() // 3600)
                hours.setdefault(r["individual-local-identifier"], {}).setdefault(h, []).append(float(p))
    animals_h = {}
    for aid, pts in fixes.items():
        pts.sort()
        T = [p[0].timestamp() for p in pts]
        runs, cur, prev = [], [], None
        for h in sorted(hours.get(aid, {})):
            t = h * 3600 + 1800                  # the middle of the hour
            k = bisect.bisect_right(T, t) - 1
            if k < 0 or k + 1 >= len(pts):
                continue
            f = (t - T[k]) / (T[k + 1] - T[k])
            lon = pts[k][1] + (pts[k + 1][1] - pts[k][1]) * f
            lat = pts[k][2] + (pts[k + 1][2] - pts[k][2]) * f
            if not (HEIGHT_BOX[0] <= lon <= HEIGHT_BOX[2] and HEIGHT_BOX[1] <= lat <= HEIGHT_BOX[3]):
                continue
            hp = hours[aid][h]
            z = int(round(isa_m(sum(hp) / len(hp)) / 10) * 10)
            if prev is None or h != prev + 1:
                if cur:
                    runs.append(cur)
                cur = [h, []]
            cur[1].append(z)
            prev = h
        if cur:
            runs.append(cur)
        if runs:
            animals_h[aid] = runs
    keep = sorted(animals_h)
    allt = [p[0] for a in keep for p in fixes[a]]
    base = min(allt).replace(hour=0, minute=0, second=0)
    b0 = base.timestamp()
    nd = study["decimals"]
    animals, zs, per_day = [], [], {}
    for aid in keep:
        pts, m = fixes[aid], meta.get(aid, {})
        h = [[round((r[0] * 3600 - b0) / 60), r[1]] for r in animals_h[aid]]
        for r in animals_h[aid]:
            zs += r[1]
            for i in range(len(r[1])):
                d = dt.datetime.fromtimestamp((r[0] + i) * 3600, dt.timezone.utc).date().isoformat()
                per_day.setdefault(d, set()).add(aid)
        animals.append({"id": aid, "sex": m.get("sex"), "mass_g": m.get("mass_g"),
                        "stage": m.get("stage"), "n": len(pts),
                        "t": [round((p[0] - base).total_seconds() / 60) for p in pts],
                        "c": [v for p in pts for v in (round(p[1], nd), round(p[2], nd))],
                        "site": m.get("site"),       # its own colony (the study merges five)
                        "h": h})
    zs.sort()
    q = lambda f: zs[int(f * (len(zs) - 1))]
    sites = sorted({meta[a]["site"] for a in keep if meta.get(a, {}).get("site")})
    lo = [p[1] for a in keep for p in fixes[a]]
    la = [p[2] for a in keep for p in fixes[a]]
    return {k: study[k] for k in ("id", "label", "taxon", "doi", "citation", "license",
                                  "utc_offset_h", "tz", "gap_min", "tail_min",
                                  "window_days", "speeds", "marker")} | {
        "site": "; ".join(sites),
        "focus_day": max(sorted(per_day), key=lambda d: len(per_day[d])),
        "height": {"kind": "pressure altitude (ICAO standard atmosphere)", "unit": "m",
                   "step_min": 60, "hours": len(zs),
                   "p10": q(0.1), "p50": q(0.5), "p90": q(0.9), "max": zs[-1],
                   "note": "hourly mean of the tag's 15-30 min pressure readings; weather "
                           "adds roughly +-150 m. Heights are kept only while the bird is "
                           "inside the AOI (+-2 deg). Positions are light-level estimates, "
                           "~100 km uncertain."},
        "bbox": [round(min(lo), 3), round(min(la), 3), round(max(lo), 3), round(max(la), 3)],
        "t0": min(allt).date().isoformat(), "t1": max(allt).date().isoformat(),
        "base": int(b0), "animals": animals}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--only", help="comma-separated study ids")
    a = ap.parse_args(argv)
    only = set(a.only.split(",")) if a.only else None
    for s in STUDIES:
        if only and s["id"] not in only:
            continue
        out = convert_geobaro(s) if s.get("kind") == "geobaro" else convert(s)
        n = sum(x["n"] for x in out["animals"])
        ms.log(f"  {s['id']}: {len(out['animals'])} animals, {n:,} fixes, "
               f"{out['t0']} → {out['t1']}, bbox {out['bbox']}")
        if a.dry_run:
            continue
        p = OUT / f"{s['id']}.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(out, separators=(",", ":"), ensure_ascii=False) + "\n")
        ms.log(f"wrote {p} ({p.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
