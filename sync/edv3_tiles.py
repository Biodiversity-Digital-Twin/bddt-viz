"""Bake ED v3.0 global simulation output (Ma et al. 2022, GMD; doi:10.5281/zenodo.6901510) into
terrarium PNG XYZ tiles for the BDDT viewer's demx:// layers (value = R*256 + G + B/256 - 32768).

Source: EDv3_global_simulation_1981_2016.nc, monthly, 0.5 deg global (same grid as CarbonGlobe).
Each variable is averaged to calendar years 1981-2016 and cut to the AOI (10S-10N, 0-40E).
No data (ocean / outside the AOI) is alpha 0, so a signed layer (NBP) keeps its zeros and negatives;
unsigned layers clip real values to >= 0.01 so a real zero still draws.

Usage: python3 sync/edv3_tiles.py path/to/EDv3_global_simulation_1981_2016.nc data/edv3 [maxzoom=5]
"""
import sys, os, json, math, numpy as np, xarray as xr
from PIL import Image

SRC, OUT = sys.argv[1], sys.argv[2]
ZMAX = int(sys.argv[3]) if len(sys.argv) > 3 else 5
W, S, E, N = 0.0, -10.0, 40.0, 10.0
# key: (nc variable, scale to display unit, signed)
VARS = {"agb": ("AGB", 10.0, False),        # kg C/m2 -> MgC/ha
        "gpp": ("GPP", 10.0, False),        # kg C/m2/yr -> MgC/ha/yr
        "nbp": ("NBP", 10.0, True),         # kg C/m2/yr -> MgC/ha/yr, + = land sink
        "lai": ("LAI", 1.0, False),         # m2/m2
        "soilc": ("soil_C", 10.0, False)}   # kg C/m2 -> MgC/ha

ds = xr.open_dataset(SRC).sel(lat=slice(N + 1, S - 1), lon=slice(W - 1, E + 1))
lat, lon = ds.lat.values.astype(float), ds.lon.values.astype(float)   # lat descending
d = 0.5


def tiles(z):
    def tx(lo): return int((lo + 180) / 360 * 2**z)
    def ty(la):
        s = math.sin(math.radians(la)); return int((0.5 - math.log((1 + s) / (1 - s)) / (4 * math.pi)) * 2**z)
    for x in range(tx(W), tx(E - 1e-9) + 1):
        for y in range(ty(N), ty(S + 1e-9) + 1):
            yield x, y


def pix(z, x, y):
    """Lon/lat of the 256x256 pixel centres of tile z/x/y."""
    n = 2**z; i = (np.arange(256) + 0.5) / 256
    lo = (x + i) / n * 360 - 180
    la = np.degrees(np.arctan(np.sinh(np.pi * (1 - 2 * (y + i) / n))))
    return np.meshgrid(lo, la)


def encode(v):
    ok = np.isfinite(v); w = np.where(ok, v, 0) + 32768
    r = np.floor(w / 256); g = np.floor(w % 256); b = np.floor((w - np.floor(w)) * 256)
    return np.stack([r, g, b, ok * 255], -1).astype(np.uint8)


man = {"source": "ED v3.0 global simulation 1981-2016 (Ma et al. 2022, GMD), doi:10.5281/zenodo.6901510",
       "aoi": [W, S, E, N], "maxzoom": ZMAX, "vars": {}}
idx = {z: {(x, y): pix(z, x, y) for x, y in tiles(z)} for z in range(ZMAX + 1)}
nfiles = nbytes = 0
for key, (var, k, signed) in VARS.items():
    a = (ds[var].groupby("time.year").mean("time") * k).astype(np.float32)
    years = [int(t) for t in a.year.values]; A = a.values
    if not signed: A = np.where(np.isfinite(A), np.maximum(A, 0.01), np.nan)
    aoi = A[:, (lat >= S) & (lat <= N)][:, :, (lon >= W) & (lon <= E)]
    man["vars"][key] = {"nc_var": var, "units": ds[var].attrs.get("units"), "scale": k, "signed": signed,
                        "years": [years[0], years[-1]],
                        "p1_p50_p99": [round(float(q), 3) for q in np.nanpercentile(aoi, [1, 50, 99])],
                        "aoi_mean": {str(y): round(float(np.nanmean(aoi[j])), 3) for j, y in enumerate(years)
                                     if y in (1981, 1990, 2000, 2010, 2016)}}
    for j, yr in enumerate(years):
        for z in range(ZMAX + 1):
            for (x, y), (LO, LA) in idx[z].items():
                ii = np.clip(np.floor((lat[0] + d / 2 - LA) / d).astype(int), 0, len(lat) - 1)
                jj = np.clip(np.floor((LO - (lon[0] - d / 2)) / d).astype(int), 0, len(lon) - 1)
                v = A[j][ii, jj]
                v = np.where((LO >= W) & (LO <= E) & (LA >= S) & (LA <= N), v, np.nan)
                if not np.isfinite(v).any(): continue
                p = f"{OUT}/{key}/{yr}/{z}/{x}"; os.makedirs(p, exist_ok=True)
                Image.fromarray(encode(v), "RGBA").save(f"{p}/{y}.png", optimize=True)
                nfiles += 1; nbytes += os.path.getsize(f"{p}/{y}.png")
    print(key, man["vars"][key])
man["files"], man["bytes"] = nfiles, nbytes
json.dump(man, open(f"{OUT}/manifest.json", "w"), indent=1)
print(nfiles, "tiles", round(nbytes / 1e6, 1), "MB")
