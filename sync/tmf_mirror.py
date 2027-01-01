#!/usr/bin/env python3
"""Build the viewer's fallback copy of the JRC TMF WMS (data/tmf/*.pmtiles).

JRC's WMS went down in December 2026, and with it every TMF layer and the tour's forest shots.
web/index.html falls back to this copy when a GetMap to the WMS fails (reference.json `mirrors`).
Each archive holds one WMS layer as 256 px lossless WebP tiles (43% smaller than PNG here; method 4: 1% bigger than 6, 200× faster) in
the WMS's own palette, so the browser's
readers (keyout, tmfx://, a click) see the same colours either way.

Input: rasters already on the web-mercator tile grid, from gattaca2 (sync/tmf_warp.sbatch: JRC TMF
v1_2025, nearest, as the WMS draws it), named {layer}_{area}.tif:
  full     the whole study area, 0-40E 10S-10N, at z9 (AnnualChange) or z10 (the year layers)
  bats, maiko, salonga   the tour's three areas at z12
Output: {layer}.pmtiles for each layer. Tiles go from z0 to --full-max everywhere and on to
--area-max over the areas (AREA_MAX over the small bat area, which the tour shows at z12);
past that the viewer enlarges the deepest tile.

  python sync/tmf_mirror.py WARP_DIR data/tmf [--full-max 8] [--area-max 11] [--only LAYER ...]
"""
import argparse
import io
import math
import sys
from pathlib import Path

import numpy as np
import rasterio
from PIL import Image
from pmtiles.tile import Compression, TileType, zxy_to_tileid
from pmtiles.writer import Writer

sys.path.insert(0, str(Path(__file__).parent))
from reference_sync import TMF_CLASSES, TMF_YEAR_COLORS, TMF_YEARS  # noqa: E402

C = 20037508.342789244
AREAS = ("bats", "maiko", "salonga")
AREA_MAX = {"bats": 12}   # deeper than --area-max: small, and the tour flies in close


def hex_rgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def palette_for(layer):
    """value -> palette index, and the palette (index 0 is transparent)."""
    if layer.startswith("AnnualChange"):
        # AnnualChange values 1-6 are the classes in the legend's order.
        cols = [hex_rgb(h) for h, _ in TMF_CLASSES]
        lut = np.zeros(256, np.uint8)
        lut[1:7] = np.arange(1, 7)
    else:
        # A year layer holds the year first disturbed (0: never). Years before the WMS's
        # first colour take it.
        cols = [hex_rgb(h) for h in TMF_YEAR_COLORS]
        lut = np.zeros(65536, np.uint8)
        y0, y1 = TMF_YEARS[0], TMF_YEARS[-1]
        lut[1:y0] = 1
        lut[y0:y1 + 1] = np.arange(1, len(cols) + 1)
    return lut, cols


class Grid:
    """A raster on the tile grid: where its pixels sit at its own zoom."""

    def __init__(self, path):
        with rasterio.open(path) as ds:
            self.a = ds.read(1)
            t = ds.transform
        self.res = t.a
        self.z = round(math.log2(2 * C / 256 / self.res))
        self.px0 = round((t.c + C) / self.res)      # global pixel column of the first column
        self.py0 = round((C - t.f) / self.res)      # and row of the first row
        self.h, self.w = self.a.shape

    def sample(self, z, gx, gy):
        """Values at zoom-z global pixels (gx columns, gy rows): centre samples, nearest.
        Returns values and a mask of which fall inside this raster."""
        k = 2 ** (self.z - z)
        if k >= 1:
            sx = gx * k + k // 2 - self.px0
            sy = gy * k + k // 2 - self.py0
        else:                                    # finer than this raster: enlarge it
            f = 2 ** (z - self.z)
            sx = gx // f - self.px0
            sy = gy // f - self.py0
        okx = (sx >= 0) & (sx < self.w)
        oky = (sy >= 0) & (sy < self.h)
        v = np.zeros((len(gy), len(gx)), self.a.dtype)
        if okx.any() and oky.any():
            v[np.ix_(oky, okx)] = self.a[np.ix_(sy[oky], sx[okx])]
        return v, np.outer(oky, okx)

    def tiles(self, z):
        """The zoom-z tiles this raster touches."""
        k = 2.0 ** (self.z - z)
        x0 = int(self.px0 / k // 256)
        x1 = int((self.px0 + self.w - 1) / k // 256)
        y0 = int(self.py0 / k // 256)
        y1 = int((self.py0 + self.h - 1) / k // 256)
        return [(x, y) for y in range(y0, y1 + 1) for x in range(x0, x1 + 1)]


def webp(idx, cols):
    """Palette indices as a lossless WebP: index 0 clear, the rest exactly their colour."""
    rgba = np.zeros(idx.shape + (4,), np.uint8)
    pal = np.array([(0, 0, 0)] + list(cols), np.uint8)
    rgba[..., :3] = pal[idx]
    rgba[..., 3] = np.where(idx > 0, 255, 0)
    b = io.BytesIO()
    Image.fromarray(rgba, "RGBA").save(b, "WEBP", lossless=True, quality=50, method=4, exact=True)
    return b.getvalue()


def build(layer, warp, out, full_max, area_max):
    full = Grid(warp / f"{layer}_full.tif")
    areas = [(a, Grid(p)) for a in AREAS if (p := warp / f"{layer}_{a}.tif").exists()]
    lut, cols = palette_for(layer)
    zf = min(full.z, full_max)
    deep = {a: min(g.z, AREA_MAX.get(a, area_max)) for a, g in areas}
    za = max([zf, *deep.values()])
    tiles = {}
    for z in range(0, za + 1):
        want = set(full.tiles(z)) if z <= zf else set()
        if z > zf:
            for a, g in areas:
                if z <= deep[a]:
                    want.update(g.tiles(z))
        for x, y in sorted(want):
            gx = np.arange(x * 256, x * 256 + 256)
            gy = np.arange(y * 256, y * 256 + 256)
            v, _ = full.sample(z, gx, gy)
            if z > zf:
                # Past the full raster's depth only the areas add detail; around them the full
                # raster, enlarged, so an area's edge tile has no hole.
                for a, g in areas:
                    va, m = g.sample(z, gx, gy)
                    v = np.where(m, va, v)
            idx = lut[v]
            if not idx.any():
                continue
            tiles[zxy_to_tileid(z, x, y)] = webp(idx, cols)
        print(f"  {layer} z{z}: {sum(1 for t in tiles if t >= zxy_to_tileid(z, 0, 0))} tiles", flush=True)
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{layer}.pmtiles"
    with open(path, "wb") as f:
        w = Writer(f)
        for tid in sorted(tiles):
            w.write_tile(tid, tiles[tid])
        w.finalize(
            {"tile_type": TileType.WEBP, "tile_compression": Compression.NONE,
             "min_zoom": 0, "max_zoom": za,
             "min_lon_e7": 0, "min_lat_e7": int(-10.04e7), "max_lon_e7": int(40e7), "max_lat_e7": int(10.04e7),
             "center_zoom": 5, "center_lon_e7": int(20e7), "center_lat_e7": 0},
            {"name": f"JRC TMF {layer}", "attribution": "EC JRC TMF v1_2025, Vancutsem et al. 2021",
             "description": f"Fallback copy of the JRC TMF WMS layer {layer}: z0-{zf}, to z{za} over the tour areas"})
    print(f"{path}: {len(tiles)} tiles, {path.stat().st_size / 1e6:.1f} MB", flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("warp", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--full-max", type=int, default=8, help="deepest zoom over the whole area")
    ap.add_argument("--area-max", type=int, default=11, help="deepest zoom over the tour areas")
    ap.add_argument("--only", nargs="*", help="layers to build (default: every {layer}_full.tif)")
    a = ap.parse_args()
    layers = a.only or sorted(p.name[:-len("_full.tif")] for p in a.warp.glob("*_full.tif"))
    for layer in layers:
        build(layer, a.warp, a.out, a.full_max, a.area_max)


if __name__ == "__main__":
    main()
