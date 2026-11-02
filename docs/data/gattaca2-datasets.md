# GATTACA2 datasets — Central Africa

These are the input datasets for the Biodiversity Digital Twin that Antonio shared, staged on GATTACA2 at:

```
/scratch/biodiversity-dt/data/
├── tmf/            JRC Tropical Moist Forest v1_2025 (annual deforestation)   15 GB
├── copdem_glo30/   Copernicus DEM GLO-30 (topography)                          16 GB
└── echosat/        ECHOSAT canopy height 2018–2024                             338 GB
```

gdoran staged the files on 2026-10-29/30. Everything is clipped to the project's Central Africa area, not the full global products. kyun inventoried and checked them on 2026-11-02.

Every product comes with GDAL `.vrt` mosaics. Open those rather than individual tiles:

```bash
module load gdal/3.9.0          # gdal/3.8.3 is also available
gdalinfo /scratch/biodiversity-dt/data/copdem_glo30/copdem_glo30.vrt
```

---

## 1. Annual deforestation — JRC TMF (`tmf/`)

| | |
|---|---|
| Source | https://forobs.jrc.ec.europa.eu/TMF/data |
| Tile download URL | `https://ies-ows.jrc.ec.europa.eu/iforce/tmf_v1/download.py?type=tile&dataset=<PRODUCT>&lat=<N0\|N10>&lon=<E0..E30>` |
| Version | TMF v1, 2025 release (1990–2025) |
| Sensors | Landsat archive (with Sentinel-2 in recent years) |
| Extent | 8 tiles of 10°×10°: about 10°S–10°N, 0°–40°E (JRC tile IDs AFR_ID33–36 and ID53–56) |
| CRS / resolution | EPSG:4326, 0.00026949° (~30 m) |
| Manifest | `tmf/manifest.json` lists product, URL, file and byte size; all 328 files were checked against it |

| Product | Contents | Type | Mosaic |
|---|---|---|---|
| `AnnualChange/` | 36 years (1990–2025) × 8 tiles = 288 GeoTIFFs, 13 GB | Byte | `AnnualChange/AnnualChange_<YYYY>.vrt` (one per year) |
| `DeforestationYear/` | Year of first deforestation | UInt16 | `DeforestationYear.vrt` |
| `DegradationYear/` | Year of first degradation | UInt16 | `DegradationYear.vrt` |
| `TransitionMap_MainClasses/` | Transition map, main classes, 1982–2025 | Byte | `TransitionMap_MainClasses.vrt` |
| `TransitionMap_Subtypes/` | Transition map, sub-types, 1982–2025 | Byte | `TransitionMap_Subtypes.vrt` |
| `UndisturbedDegradedForest/` | Undisturbed vs degraded TMF | Byte | `UndisturbedDegradedForest.vrt` |

File names look like `JRC_TMF_AnnualChange_v1_<YYYY>_AFR_ID<nn>_<N0|N10>_<E0..E30>.tif`.

AnnualChange classes:

| Value | Class |
|---|---|
| 1 | Undisturbed tropical moist forest |
| 2 | Degraded tropical moist forest |
| 3 | Deforested land |
| 4 | Forest regrowth |
| 5 | Permanent or seasonal water |
| 6 | Other land cover |

For the other products' legends and the QGIS styles, see `https://forobs.jrc.ec.europa.eu/TMF/download?type=metadata&dataset=<PRODUCT>` and `...type=symbology&dataset=<PRODUCT>&output=qgis`.

License: free to use with attribution. Cite Vancutsem et al. (2021), *Science Advances* 7(10), eabe1603.

---

## 2. Topography — Copernicus DEM GLO-30 (`copdem_glo30/`)

| | |
|---|---|
| Source | AWS Open Data, https://registry.opendata.aws/copernicus-dem (public bucket `s3://copernicus-dem-30m`, no credentials needed) |
| Extent | 415 tiles of 1°×1°, 9°S–8°N, 5°E–33°E. Ocean-only tiles have no source file. |
| CRS / resolution | EPSG:4326, 1 arc-second (~30 m) |
| Values | Float32 elevation in metres, EGM2008 geoid. This is a surface model, so it includes canopy and buildings. |
| Files | `tiles/Copernicus_DSM_COG_10_<N|S>yy_00_<E|W>xxx_00_DEM.tif` (Cloud-Optimized GeoTIFF) |
| Mosaic | `copdem_glo30.vrt` |
| Manifest | `copdem_glo30/manifest.json` lists tile, URL and byte size; all 415 files were checked against it |

License: Copernicus DEM licence (free use with attribution). Credit "© DLR e.V. 2010–2014 and © Airbus Defence and Space GmbH 2014–2018, provided under COPERNICUS by the European Union and ESA; all rights reserved."

---

## 3. Forest height — ECHOSAT (`echosat/`)

| | |
|---|---|
| Source | https://github.com/AI4Forest/ECHOSAT. Data is served from https://echosat.uni-muenster.de and the GEE asset `projects/ai4forest/assets/echosat`. We haven't recorded which of the two the staged copy came from. |
| Extent | Sentinel-2 MGRS zones T31N, T32M/N, T33L/M/N, T34L/M/N, T35L/M/N, T36L/M/N |
| CRS / resolution | WGS 84 / UTM, one zone per folder (e.g. T33M → EPSG:32733), 10 m |
| Values | Int16 canopy height in **centimetres**, nodata = -9999 |
| Bands | 7 bands, one per year: `canopy_height_cm_2018` … `canopy_height_cm_2024` |
| Files | `<ZONE>/<ZONE>_r<row>_c<col>.tif` chunks, 3,225 GeoTIFFs in total |
| Mosaic | `<ZONE>.vrt` per zone. These are in different UTM CRSs, so reproject before mosaicking across zones (e.g. `gdalwarp -t_srs EPSG:4326`). |
| Manifest | None. No zero-byte files, but nothing checks the files against the source. |

| Zone | Chunks | Size | Zone | Chunks | Size |
|---|---|---|---|---|---|
| T31N | 55 | 4.2 GB | T34N | 400 | 47.8 GB |
| T32M | 144 | 14.7 GB | T35L | 8 | <0.1 GB |
| T32N | 316 | 36.7 GB | T35M | 403 | 45.6 GB |
| T33L | 8 | <0.1 GB | T35N | 396 | 46.7 GB |
| T33M | 400 | 43.8 GB | T36L | **0** | — (no `.vrt`) |
| T33N | 398 | 48.6 GB | T36M | 135 | 13.3 GB |
| T34L | 18 | 0.2 GB | T36N | 130 | 12.8 GB |
| T34M | 414 | 47.5 GB | | | |

The L-band zones (8°S–16°S) only cover the area's southern edge, so they hold just a few chunks. T36L is empty; check with gdoran whether that's on purpose.

License: CC-BY 4.0. Cite the ECHOSAT paper listed in the repo README.

---

## Access and permissions

- `/scratch/biodiversity-dt/` is writable by the `biodiversity-dt` group (`rwxrws---`).
- `data/` and everything under it is owned by gdoran and is currently **not group-writable** (`drwxr-sr-x`, the umask 022 default). We've asked gdoran for `chmod -R g+w` on it. Until that's done, put new data in a separate folder at the top level.
- If you add data, run `umask 002` first so the rest of the group can write to it. Also add a `manifest.json` and an entry in this file.
