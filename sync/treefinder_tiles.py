"""Bake TreeFinder (DeepLabV3-RGB, exp105) dead-crown predictions on the DRC drone sites into
pre-coloured XYZ PNG tiles for the BDDT viewer.
Input: <id>_prob.tif (EPSG:3857, 0.6 m, uint8 = probability x 250, 255 = no data).
z <= ZFILL: the survey footprint, filled, so the sites can be found zoomed out.
z >  ZFILL: the footprint outline (grey) and every pixel with probability > 0.5 (magenta);
            coarser zooms take the max, so a dead crown never disappears when zoomed out.
Usage: python treefinder_tiles.py prob_dir out_dir zmin zmax"""
import sys, os, glob, math, numpy as np, rasterio
from rasterio.warp import reproject, Resampling
from rasterio.transform import from_bounds
from scipy import ndimage as ndi
from PIL import Image
pdir, out, ZMIN, ZMAX = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
ZFILL = 9
R = 6378137 * math.pi
DEAD, EDGE, FILL = (231, 41, 138, 255), (230, 230, 230, 230), (231, 41, 138, 170)
tiles = {}   # (z,x,y) -> RGBA array, so overlapping sites share one tile
for f in sorted(glob.glob(f"{pdir}/*_prob.tif")):
    with rasterio.open(f) as s:
        p = s.read(1); st, crs = s.transform, s.crs; b = s.bounds
    # one band: 0 = no data, 1 = surveyed, 2 = dead (probability > 0.5); max keeps dead over alive
    cls = np.where(p == 255, 0, np.where(p > 125, 2, 1)).astype(np.uint8); del p
    for z in range(ZMIN, ZMAX + 1):
        t = 2 * R / 2**z
        for x in range(int((b.left + R) // t), int((b.right + R) // t) + 1):
            for y in range(int((R - b.top) // t), int((R - b.bottom) // t) + 1):
                tr = from_bounds(-R + x * t, R - (y + 1) * t, -R + (x + 1) * t, R - y * t, 256, 256)
                rs = Resampling.nearest if t / 256 < 0.9 else Resampling.max
                c = np.zeros((256, 256), np.uint8)
                reproject(cls, c, src_transform=st, src_crs=crs, dst_transform=tr, dst_crs=crs, resampling=rs, src_nodata=0, dst_nodata=0)
                if not c.any(): continue
                v = c > 0
                img = tiles.setdefault((z, x, y), np.zeros((256, 256, 4), np.uint8))
                if z <= ZFILL:
                    img[v] = FILL
                else:
                    edge = v & ~ndi.binary_erosion(v, iterations=1 if z < 15 else 2, border_value=1)
                    img[edge] = EDGE; img[c == 2] = DEAD
    print("site", os.path.basename(f).split("_")[0], "tiles so far", len(tiles), flush=True)
for (z, x, y), img in tiles.items():
    os.makedirs(f"{out}/{z}/{x}", exist_ok=True)
    Image.fromarray(img).save(f"{out}/{z}/{x}/{y}.png", optimize=True)
print(len(tiles), "tiles written")
