"""Find and download Movebank elephant studies the logged-in account can read.

Uses the Movebank REST direct-read API (needs a Movebank login):
    export MOVEBANK_USER=...  MOVEBANK_PASS=...

    python movebank_fetch.py list                 # -> .cache/movebank/_catalog/elephant_studies.csv
    python movebank_fetch.py get <study_id> [slug] # -> .cache/movebank/<slug>/gps.csv, ref.csv, README.txt
    python movebank_fetch.py get-all [--aoi]      # every downloadable study in the list (--aoi: AOI only)

gps.csv uses the hyphenated column names of a Movebank web download, so tracking_sync.py
reads it the same way as the Data Repository packages. A study whose license has not
been accepted yet returns the license text first. The script saves it to LICENSE.txt and
accepts it by sending its MD5, the method the API documents. Read LICENSE.txt before you
publish anything: many studies are "custom" or CC-BY-NC.
"""
import csv, hashlib, io, os, re, sys, time
from pathlib import Path
import requests

API = "https://www.movebank.org/movebank/service/direct-read"
CACHE = Path(__file__).parent / ".cache" / "movebank"
AOI = (0.0, -10.0, 40.0, 10.0)
TAXA = re.compile(r"loxodonta|elephas|elephant", re.I)
EVENT_ATTRS = ["event_id", "visible", "timestamp", "location_long", "location_lat",
               "comments", "sensor_type", "individual_taxon_canonical_name",
               "tag_local_identifier", "individual_local_identifier", "study_name"]


def session():
    u, p = os.environ.get("MOVEBANK_USER"), os.environ.get("MOVEBANK_PASS")
    if not (u and p):
        sys.exit("set MOVEBANK_USER and MOVEBANK_PASS")
    s = requests.Session()
    s.auth = (u, p)
    s.headers["User-Agent"] = "bddt-movebank-fetch"
    return s


def call(s, params, timeout=600):
    """GET with retry on 429/5xx. Returns response text."""
    for attempt in range(6):
        r = s.get(API, params=params, timeout=timeout)
        if r.status_code == 429 or r.status_code >= 500:
            wait = 30 * (attempt + 1)
            print(f"  HTTP {r.status_code}, waiting {wait}s", file=sys.stderr)
            time.sleep(wait)
            continue
        r.raise_for_status()
        return r.text
    sys.exit(f"gave up: {params}")


def rows(text):
    return list(csv.DictReader(io.StringIO(text)))


def in_aoi(lon, lat):
    try:
        return AOI[0] <= float(lon) <= AOI[2] and AOI[1] <= float(lat) <= AOI[3]
    except (TypeError, ValueError):
        return False


def cmd_list(s):
    print("listing studies (one big request, can take minutes)...", file=sys.stderr)
    studies = rows(call(s, {"entity_type": "study"}))
    hits = [r for r in studies
            if TAXA.search(r.get("taxon_ids", "") or "") or TAXA.search(r.get("name", "") or "")]
    keep = ["id", "name", "taxon_ids", "i_have_download_access", "i_can_see_data",
            "there_are_data_which_i_cannot_see", "license_type", "number_of_individuals",
            "number_of_deployed_locations", "timestamp_first_deployed_location",
            "timestamp_last_deployed_location", "main_location_long", "main_location_lat",
            "principal_investigator_name", "contact_person_name", "sensor_type_ids", "is_test"]
    out = CACHE / "_catalog" / "elephant_studies.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(keep + ["in_aoi"])
        for r in sorted(hits, key=lambda r: (not in_aoi(r.get("main_location_long"), r.get("main_location_lat")), r.get("name", ""))):
            w.writerow([r.get(k, "") for k in keep] +
                       [in_aoi(r.get("main_location_long"), r.get("main_location_lat"))])
    dl = sum(r.get("i_have_download_access") == "true" for r in hits)
    aoi = sum(in_aoi(r.get("main_location_long"), r.get("main_location_lat")) for r in hits)
    print(f"{len(studies)} studies total, {len(hits)} elephant, {dl} downloadable, {aoi} centred in AOI -> {out}")


def slugify(name):
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")[:60]


def get_with_license(s, params, dest):
    """Event/individual request; accept the study license via MD5 if the API asks."""
    text = call(s, params)
    if text.lstrip().startswith("<") or "License Terms" in text[:2000]:
        (dest / "LICENSE.txt").write_text(text)
        md5 = hashlib.md5(text.encode("utf-8")).hexdigest()
        print(f"  accepting license (saved LICENSE.txt, md5 {md5})", file=sys.stderr)
        text = call(s, {**params, "license-md5": md5})
    return text


def cmd_get(s, study_id, slug=None):
    meta = rows(call(s, {"entity_type": "study", "study_id": study_id}))
    if not meta:
        sys.exit(f"study {study_id} not visible to this account")
    m = meta[0]
    slug = slug or slugify(m["name"])
    dest = CACHE / slug
    dest.mkdir(parents=True, exist_ok=True)
    print(f"{study_id} {m['name']} -> {dest}", file=sys.stderr)

    ev = rows(get_with_license(s, {"entity_type": "event", "study_id": study_id,
                                   "attributes": ",".join(EVENT_ATTRS)}, dest))
    ev = [r for r in ev if r.get("location_long") and r.get("location_lat")]
    with (dest / "gps.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow([a.replace("_", "-") for a in EVENT_ATTRS])
        for r in ev:
            w.writerow([r.get(a, "") for a in EVENT_ATTRS])

    ind = get_with_license(s, {"entity_type": "individual", "study_id": study_id}, dest)
    (dest / "ref.csv").write_text(ind)

    n_aoi = sum(in_aoi(r["location_long"], r["location_lat"]) for r in ev)
    animals = {r["individual_local_identifier"] for r in ev}
    (dest / "README.txt").write_text(
        f"Movebank study {study_id}: {m['name']}\n"
        f"PI: {m.get('principal_investigator_name','')}  contact: {m.get('contact_person_name','')}\n"
        f"license_type: {m.get('license_type','')}\n"
        f"citation: {m.get('citation','')}\n"
        f"downloaded {time.strftime('%Y-%m-%d')} via direct-read; {len(ev)} fixes, "
        f"{len(animals)} animals, {n_aoi} fixes in AOI\n")
    print(f"  {len(ev)} fixes, {len(animals)} animals, {n_aoi} in AOI, license {m.get('license_type')}")


def cmd_get_all(s, aoi_only):
    cat = CACHE / "_catalog" / "elephant_studies.csv"
    if not cat.exists():
        sys.exit("run `list` first")
    for r in csv.DictReader(cat.open()):
        if r["i_have_download_access"] != "true" or r["is_test"] == "true":
            continue
        if aoi_only and r["in_aoi"] != "True":
            continue
        cmd_get(s, r["id"])
        time.sleep(5)  # stay under the rate limit


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    s = session()
    if a[0] == "list":
        cmd_list(s)
    elif a[0] == "get":
        cmd_get(s, a[1], a[2] if len(a) > 2 else None)
    elif a[0] == "get-all":
        cmd_get_all(s, "--aoi" in a)
    else:
        sys.exit(__doc__)
