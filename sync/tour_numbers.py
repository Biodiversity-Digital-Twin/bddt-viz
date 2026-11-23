#!/usr/bin/env python3
"""Reproduce every number quoted in data/tours/connected_forests.json.

Animal numbers come from data/tracking/*.json (Movebank; CC0, except the forest-elephant
collars, CC BY, local-only and git-ignored: their part is skipped when the file is absent). Forest shares are pixel counts
of JRC TMF v1 AnnualChange over a box, read from the JRC WMS. Protected-area checks are WDPA
identify queries against UNEP-WCMC's ArcGIS service. Needs Pillow; run from the repo root:

    python3 sync/tour_numbers.py            # tracks only (offline)
    python3 sync/tour_numbers.py --online   # plus TMF and WDPA
"""
import collections, datetime as dt, io, json, math, statistics as st, sys, urllib.request
from concurrent.futures import ThreadPoolExecutor

TRK = 'data/tracking/'
EARTH_KM = 40075.0


def hav(lon1, lat1, lon2, lat2):
    p = math.radians
    x = math.sin(p(lat2 - lat1) / 2) ** 2 + math.cos(p(lat1)) * math.cos(p(lat2)) * math.sin(p(lon2 - lon1) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(x))


def load(name):
    d = json.load(open(TRK + name + '.json'))
    for a in d['animals']:
        a['P'] = list(zip(a['c'][0::2], a['c'][1::2]))
        a['T'] = [dt.datetime.fromtimestamp(d['base'] + m * 60, dt.timezone.utc).replace(tzinfo=None) for m in a['t']]
    return d


def animal(d, aid):
    return next(a for a in d['animals'] if str(a['id']) == str(aid))


def tracks():
    studies = {n: load(n) for n in ('stork_mpiab_argos', 'swifts_height', 'cuckoo_nigeria', 'hypsignathus_congo_2020')}
    print('animals per study', {n: len(d['animals']) for n, d in studies.items()},
          'total', sum(len(d['animals']) for d in studies.values()))

    # Prinzesschen: spring 2002 through daily medians, and the lifetime path without Argos outliers.
    p = animal(studies['stork_mpiab_argos'], 'Prinzesschen')
    days = collections.OrderedDict()
    for (x, y), t in zip(p['P'], p['T']):
        if dt.datetime(2002, 2, 20) <= t < dt.datetime(2002, 4, 22):
            days.setdefault(t.date(), []).append((x, y))
    med = [(st.median(q[0] for q in v), st.median(q[1] for q in v)) for v in days.values()]
    print('Prinzesschen spring 2002: path %.0f km, straight %.0f km' % (
        sum(hav(*med[i], *med[i + 1]) for i in range(len(med) - 1)), hav(*med[0], *med[-1])))
    keep = [0]
    for i in range(1, len(p['P'])):
        j = keep[-1]
        h = max((p['T'][i] - p['T'][j]).total_seconds() / 3600, 0.1)
        if hav(*p['P'][j], *p['P'][i]) / h <= 80:
            keep.append(i)
    life = sum(hav(*p['P'][keep[k]], *p['P'][keep[k + 1]]) for k in range(len(keep) - 1))
    print('Prinzesschen lifetime: %.0f km over %d of %d fixes (%.2f x Earth), %s to %s, years %s' % (
        life, len(keep), len(p['P']), life / EARTH_KM, p['T'][0].date(), p['T'][-1].date(),
        sorted({t.year for t in p['T']})))

    # Swifts: autumn 2016 arrival, heights, winter clusters.
    s = studies['swifts_height']
    d0, d1 = dt.datetime(2016, 9, 15), dt.datetime(2016, 12, 15)
    tracked = [a for a in s['animals'] if any(d0 <= t < d1 for t in a['T'])]
    south = [a for a in tracked if any(dt.datetime(2016, 12, 1) <= t < dt.datetime(2016, 12, 8) and y < 10
                                       for (x, y), t in zip(a['P'], a['T']))]
    print('swifts autumn 2016: tracked %d, south of 10N in 1-7 Dec %d' % (len(tracked), len(south)))
    print('swift heights', {k: s['height'][k] for k in ('p10', 'p50', 'p90', 'max')})
    zmax = max(((z, a['id'], t0 + 60 * i) for a in s['animals'] for t0, zz in (a.get('h') or [])
                for i, z in enumerate(zz) if z is not None))
    print('  max %d m, %s, %s' % (zmax[0], zmax[1], dt.datetime.fromtimestamp(s['base'] + zmax[2] * 60, dt.timezone.utc).date()))
    boxes = {'Cameroon-CAR': (13.5, 6.0, 16.5, 8.5), 'NE DR Congo': (29.5, 2.0, 31.5, 5.5)}
    for name, (w, so, e, n) in boxes.items():
        birds = collections.Counter()
        for a in s['animals']:
            xs = [(x, y) for (x, y), t in zip(a['P'], a['T']) if t.month in (12, 1, 2) and 8 <= x <= 31 and -13 <= y <= 8]
            if xs:
                mx, my = st.median(q[0] for q in xs), st.median(q[1] for q in xs)
                if w <= mx <= e and so <= my <= n:
                    birds[a.get('site', '?').split(',')[0]] += 1
        print('swift winter median inside %s: %d %s' % (name, sum(birds.values()), dict(birds)))

    # Cuckoo 126694: out and back.
    c = animal(studies['cuckoo_nigeria'], 126694)
    for when in ('2013-06-02', '2013-12-01', '2014-02-01', '2014-04-15'):
        i = next(k for k, t in enumerate(c['T']) if t.date().isoformat() >= when)
        print('cuckoo 126694', c['T'][i].date(), [round(v, 2) for v in c['P'][i]])
    print('cuckoo Amurum -> CAR straight line %.0f km' % hav(8.977, 9.863, 17.2, 6.1))

    # Bats: one night, noon to noon local (WAT = UTC+1).
    b = studies['hypsignathus_congo_2020']
    night = dt.date(2020, 1, 21)
    km = []
    for a in b['animals']:
        v = [(x, y) for (x, y), t in zip(a['P'], a['T']) if (t + dt.timedelta(hours=1) - dt.timedelta(hours=12)).date() == night]
        if len(v) > 1:
            km.append(sum(hav(*v[i], *v[i + 1]) for i in range(len(v) - 1)))
    print('bats night of %s: %d bats, %.0f km total, median %.1f, max %.1f' % (night, len(km), sum(km), st.median(km), max(km)))
    print('bat fixes, all nights', sum(a['n'] for a in b['animals']))
    eve = collections.Counter()
    for a in b['animals']:
        for (x, y), t in zip(a['P'], a['T']):
            if 19 <= (t + dt.timedelta(hours=1)).hour <= 23:
                eve[(round(x, 3), round(y, 3))] += 1
    print('lek (densest evening fixes)', eve.most_common(3))


TMF = {(0, 90, 0): 'undisturbed', (100, 155, 35): 'degraded', (255, 135, 15): 'deforested',
       (210, 250, 60): 'regrowth', (0, 140, 190): 'water', (255, 255, 255): 'other'}


def tmf_share(box, year):
    from PIL import Image
    merc = lambda lon, lat: (lon * 20037508.34 / 180, math.log(math.tan((90 + lat) * math.pi / 360)) * 20037508.34 / math.pi)
    (x0, y0), (x1, y1) = merc(box[0], box[1]), merc(box[2], box[3])
    u = ('https://ies-ows.jrc.ec.europa.eu/iforce/tmf_v1/wms.py?service=WMS&version=1.1.1&request=GetMap'
         f'&layers=AnnualChange_{year}&styles=&srs=EPSG:3857&bbox={x0},{y0},{x1},{y1}'
         '&width=1024&height=1024&format=image/png&transparent=true')
    im = Image.open(io.BytesIO(urllib.request.urlopen(u, timeout=60).read())).convert('RGBA')
    cnt = collections.Counter()
    for px in im.getdata():
        if px[3]:
            cnt[TMF[min(TMF, key=lambda c: sum((a - b) ** 2 for a, b in zip(c, px[:3])))]] += 1
    tot = sum(cnt.values())
    return {k: round(100 * v / tot, 1) for k, v in cnt.most_common()}


WDPA = 'https://data-gis.unep-wcmc.org/server/rest/services/ProtectedSites/The_World_Database_of_Protected_Areas/MapServer'


def wdpa(lon, lat):
    u = (f'{WDPA}/identify?f=json&geometry={lon},{lat}&geometryType=esriGeometryPoint&sr=4326&layers=all'
         f'&tolerance=1&returnGeometry=false&mapExtent={lon-.5},{lat-.5},{lon+.5},{lat+.5}&imageDisplay=600,600,96')
    j = json.load(urllib.request.urlopen(u, timeout=30))
    return sorted({(r['attributes'].get('English Name'), r['attributes'].get('GIS Area (km²)')) for r in j.get('results', [])})


def online():
    kis, sal = (24.7, 0.3, 25.5, 0.9), (20.5, -2.6, 21.5, -1.8)
    for y in (1990, 2012, 2025):
        print('TMF Kisangani box', y, tmf_share(kis, y))
    print('TMF Salonga box 2025', tmf_share(sal, 2025))
    print('WDPA Salonga box centre', wdpa(21.0, -2.2))
    grid = [(14.03 + i * 0.08, 0.08 + j * 0.065) for i in range(5) for j in range(5)]
    with ThreadPoolExecutor(8) as ex:
        hits = [(p, r) for p, r in zip(grid, ex.map(lambda p: wdpa(*p), grid)) if r]
    print('WDPA over the bat range: %d of %d grid points protected %s' % (len(hits), len(grid), hits))


if __name__ == '__main__':
    tracks()
    try:                                    # git-ignored: sensitive forest-elephant shots
        import tour_numbers_local
        tour_numbers_local.elephants(sys.modules[__name__], '--online' in sys.argv)
    except ImportError:
        pass
    if '--online' in sys.argv:
        online()
