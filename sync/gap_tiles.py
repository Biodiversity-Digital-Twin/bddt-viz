"""Bake the Product B v1 canopy-gap map (scene-normalised gaps/km2, 0.01 deg) into terrarium PNG
XYZ tiles for the BDDT viewer's demx:// layer (value = R*256 + G + B/256 - 32768).
No data / non-forest = 0 (drawn clear); valid values are clipped to >= 0.1 so a real zero still draws.
Usage: python gap_tiles.py mosaic.tif out_dir maxzoom"""
import sys, os, math, numpy as np, rasterio
from rasterio.warp import reproject, Resampling
from rasterio.transform import from_bounds
from PIL import Image
src_p, out, ZMAX = sys.argv[1], sys.argv[2], int(sys.argv[3])
R = 6378137 * math.pi
def lon2x(lon, z): return int((lon + 180) / 360 * 2**z)
def lat2y(lat, z):
    s = math.sin(math.radians(lat)); return int((0.5 - math.log((1 + s) / (1 - s)) / (4 * math.pi)) * 2**z)
with rasterio.open(src_p) as s:
    a = s.read(1); a = np.where(np.isnan(a), np.nan, np.maximum(a, 0.1)).astype(np.float32)
    st, sc = s.transform, s.crs; W, S, E, N = s.bounds
n = 0
for z in range(ZMAX + 1):
    for x in range(lon2x(W, z), lon2x(E - 1e-9, z) + 1):
        for y in range(lat2y(N, z), lat2y(S + 1e-9, z) + 1):
            t = 2 * R / 2**z
            tr = from_bounds(-R + x * t, R - (y + 1) * t, -R + (x + 1) * t, R - y * t, 256, 256)
            d = np.full((256, 256), np.nan, np.float32)
            reproject(a, d, src_transform=st, src_crs=sc, dst_transform=tr, dst_crs="EPSG:3857",
                      resampling=Resampling.nearest if z == ZMAX else Resampling.average,
                      src_nodata=np.nan, dst_nodata=np.nan)
            if np.isnan(d).all(): continue
            v = np.nan_to_num(d, nan=0.0) + 32768
            rgb = np.stack([np.floor(v / 256), np.floor(v % 256), np.floor((v - np.floor(v)) * 256)], -1).astype(np.uint8)
            os.makedirs(f"{out}/{z}/{x}", exist_ok=True)
            Image.fromarray(rgb, "RGB").save(f"{out}/{z}/{x}/{y}.png", optimize=True); n += 1
print(n, "tiles")
v = a[~np.isnan(a)]; print("value p1/p50/p99/max: %.1f %.1f %.1f %.1f" % (*np.percentile(v, [1, 50, 99]), v.max()))
