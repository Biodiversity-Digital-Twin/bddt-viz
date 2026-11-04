#!/usr/bin/env python3
"""
Animal tracks: Movebank Data Repository packages turned into viewer tracks
==========================================================================
Downloads a published (CC0) Movebank Data Repository package and writes one compact
JSON per study to `data/tracking/`, which the viewer reads through the `track` rows
of `data/reference.json` (see sync/reference_sync.py).

    python3 sync/tracking_sync.py             # fetch (cached), convert, write
    python3 sync/tracking_sync.py --dry-run   # report only

The raw CSVs are cached in sync/.cache/movebank/ (git-ignored). They are not put
in data/, because everything in data/ is published to Pages.

Output shape, one file per study:
    {"id", "label", "taxon", "site", "doi", "citation", "license", "bbox",
     "utc_offset_h", "tz",             # the study's local time, for display
     "t0", "t1",                       # ISO days, UTC
     "base": <epoch s>,                # each animal's t[] counts minutes from here
     "animals": [{"id", "sex", "mass_g", "stage", "n",
                  "t": [min, ...], "c": [lon, lat, lon, lat, ...]}]}
Only fixes with visible == true are kept. Movebank sets visible to false for fixes
without a position and for fixes the owner flagged as outliers.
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
     "gps": "7cc2bd3f-a9d3-4529-bd6d-7fc1fc47e000",
     "ref": "90da2331-91a0-48da-9c6d-8b80cbc12480"},
]


def fetch(study, key):
    p = CACHE / study["id"] / f"{key}.csv"
    if not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        ms.log(f"  fetch {study['id']} {key}")
        p.write_bytes(ms.get(f"{BITS}/{study[key]}/content", binary=True, timeout=300))
    return p


def ts(s):
    return dt.datetime.strptime(s[:19], "%Y-%m-%d %H:%M:%S").replace(tzinfo=dt.timezone.utc)


def convert(study):
    meta = {}
    with open(fetch(study, "ref"), newline="") as f:
        for r in csv.DictReader(f):
            mass = r.get("animal-mass") or ""
            meta[r["animal-id"]] = {"sex": r.get("animal-sex") or None,
                                    "mass_g": float(mass) if mass else None,
                                    "stage": r.get("animal-life-stage") or None,
                                    "site": r.get("study-site") or None}
    fixes = {}
    with open(fetch(study, "gps"), newline="") as f:
        for r in csv.DictReader(f):
            if r["visible"] != "true" or not r["location-lat"]:
                continue
            fixes.setdefault(r["individual-local-identifier"], []).append(
                (ts(r["timestamp"]), float(r["location-long"]), float(r["location-lat"])))
    allt = [x[0] for v in fixes.values() for x in v]
    base = min(allt).replace(hour=0, minute=0, second=0)
    lo = [x[1] for v in fixes.values() for x in v]
    la = [x[2] for v in fixes.values() for x in v]
    animals = []
    for aid in sorted(fixes):
        pts = sorted(fixes[aid])
        m = meta.get(aid, {})
        animals.append({"id": aid, "sex": m.get("sex"), "mass_g": m.get("mass_g"),
                        "stage": m.get("stage"), "n": len(pts),
                        "t": [round((p[0] - base).total_seconds() / 60) for p in pts],
                        "c": [v for p in pts for v in (round(p[1], 5), round(p[2], 5))]})
    sites = sorted({m["site"] for m in meta.values() if m.get("site")})
    return {k: study[k] for k in ("id", "label", "taxon", "doi", "citation", "license",
                                  "utc_offset_h", "tz")} | {
        "site": ", ".join(sites) or None,
        "bbox": [round(min(lo), 4), round(min(la), 4), round(max(lo), 4), round(max(la), 4)],
        "t0": min(allt).date().isoformat(), "t1": max(allt).date().isoformat(),
        "base": int(base.timestamp()), "animals": animals}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    for s in STUDIES:
        out = convert(s)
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
