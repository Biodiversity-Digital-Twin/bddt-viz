"""Generalize the restricted elephant collar tracks into a coarse public-style product: how many
collared elephants were recorded in each 0.5 degree cell (about 55 km), 1998-2023, both studies pooled.

What is deliberately left out (F9 / D7, exact forest-elephant positions are a poaching risk):
no tracks, no dates, no animal or site names, no fix counts, and cells where fewer than MIN_ANIMALS
elephants were recorded are dropped (they draw as no data, the same as cells nobody collared in).

Reads the git-ignored data/tracking/elephant_*.json; writes terrarium PNG tiles (as edv3_tiles.py:
value = R*256 + G + B/256 - 32768, alpha 0 = no data). The output is git-ignored too, and its row is
local-only, until the data owners agree to the product (reference_sync.py ELEPHANT_GRID_PUBLIC).

Usage: python3 sync/elephant_grid.py            (from the repo root; needs numpy and Pillow)
"""
import collections, json, math, shutil
from pathlib import Path
import numpy as np
from PIL import Image

STUDIES = ("elephant_fetp", "elephant_research_collars")
OUT = Path("data/elephant_grid")
D, MIN_ANIMALS, ZMAX = 0.5, 3, 5

cells = collections.defaultdict(set)
animals = set()
for s in STUDIES:
    for a in json.loads(Path(f"data/tracking/{s}.json").read_text())["animals"]:
        animals.add((s, a["id"]))
        for lo, la in zip(a["c"][::2], a["c"][1::2]):
            cells[math.floor(lo / D), math.floor(la / D)].add((s, a["id"]))
grid = {k: len(v) for k, v in cells.items() if len(v) >= MIN_ANIMALS}
shown = set().union(*(cells[k] for k in grid))
W, E = min(i for i, _ in grid) * D, (max(i for i, _ in grid) + 1) * D
S, N = min(j for _, j in grid) * D, (max(j for _, j in grid) + 1) * D

if OUT.exists():
    shutil.rmtree(OUT)
n = 0
for z in range(ZMAX + 1):
    k = 2 ** z
    ty = lambda la: int((0.5 - math.asinh(math.tan(math.radians(la))) / (2 * math.pi)) * k)
    for x in range(int((W + 180) / 360 * k), int((E - 1e-9 + 180) / 360 * k) + 1):
        for y in range(ty(N), ty(S + 1e-9) + 1):
            i = (np.arange(256) + 0.5) / 256
            lo = np.floor(((x + i) / k * 360 - 180) / D).astype(int)
            la = np.floor(np.degrees(np.arctan(np.sinh(np.pi * (1 - 2 * (y + i) / k)))) / D).astype(int)
            v = np.array([[grid.get((a, b), 0) for a in lo] for b in la])
            if not v.any():
                continue
            w = v + 32768
            px = np.stack([w // 256, w % 256, 0 * w, (v > 0) * 255], -1).astype(np.uint8)
            p = OUT / str(z) / str(x)
            p.mkdir(parents=True, exist_ok=True)
            Image.fromarray(px).save(p / f"{y}.png", optimize=True)
            n += 1
print(f"{n} tiles; {len(grid)} of {len(cells)} cells kept (>= {MIN_ANIMALS} elephants); "
      f"{len(shown)} of {len(animals)} elephants represented; max {max(grid.values())} per cell; "
      f"bounds {W, S, E, N}")
