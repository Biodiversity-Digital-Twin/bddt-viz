#!/usr/bin/env python3
"""
Reference layers — public stand-ins for the ESDT products, written down once
============================================================================
Until the ESDT Record publishes, the viewer shows public data that already
exists for the study area: GEDI biomass and canopy height, land cover and
forest change, the driver layers (population, night lights, built-up), the
protected areas and the OSM reference features. This script turns the table
below into `data/reference.json`, which index.html loads at start-up
(turn it off with `?ref=0`).

    python3 sync/reference_sync.py             # validate against GIBS, write, report
    python3 sync/reference_sync.py --dry-run   # report only

Two kinds of row, the same shape as the mission mirror (sync/mission_sync.py):

* `gibs` — a NASA GIBS WMTS layer. Matrix set, maxzoom, time ranges, legend and
  palette come from GIBS capabilities through mission_sync's own validators, so
  a categorical palette (MODIS IGBP) can be read back to a class at a click.
* `xyz`  — any other pre-coloured tile source (an XYZ template or a WMS
  `{bbox-epsg-3857}` template), with the legend written here because these
  servers do not publish one we can use. An optional `years` list fills `{year}`
  from the time slider.
* `track` — animal tracks from sync/tracking_sync.py (data/tracking/*.json), drawn
  as vectors by index.html: `trails` or `density` per row.

Every row carries `source_url`, the page to go to to find where the data came from
(the product's DOI where it has one), which the layer panel links. A GIBS row's comes
from GIBS's layer metadata → the CMR collection → its DOI; the others are written here.

Each row names the deliverable it stands in for, so the tree can say what the
real ESDT product will replace. Standard library plus defusedxml, like mission_sync.
"""
from __future__ import annotations
import argparse, datetime as dt, json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mission_sync as ms  # noqa: E402  (GIBS capabilities, palettes, fetch helpers)

GIBS_TILES = "https://gibs.earthdata.nasa.gov/wmts/epsg3857/best"
OUT = Path("data") / "reference.json"

# One period string per composite, for the legend and the time readout.
GEDI_PERIOD = "Apr 2019 – Mar 2023"

# (wmts layer, label, group, domain, unit, stands in for, extra)
# `static` rows are one picture whatever the slider says: GEDI's gridded products are a
# single 4-year composite (one WMTS {time}), and the GPW / HBASE / urban-expansion /
# reference layers have no time dimension at all.
# How a click reads a layer whose tiles are a picture, when its numbers live somewhere else
# (index.html readPoint). `none` says why there is no number rather than "pre-coloured tiles".
# ASTER's shaded relief is a picture; the click reads metres from the GLO-30 terrarium tiles
# (the Topography row below) and says so, rather than inverting a hillshade.
MAPTERHORN = "https://tiles.mapterhorn.com/{z}/{x}/{y}.webp"
DEM_READ = {"dem": MAPTERHORN, "tile_size": 512, "maxzoom": 12, "src": "Copernicus GLO-30"}

GIBS_ROWS = [
    ("GEDI_ISS_L4B_Aboveground_Biomass_Density_Mean_201904-202303",
     "Aboveground biomass density (GEDI L4B, 1 km)", ["Forest", "Biomass and carbon"],
     "what-now", "Mg/ha", "D1 forest structure: biomass", {"period": GEDI_PERIOD}),
    ("GEDI_ISS_L4B_Aboveground_Biomass_Density_StandardError_201904-202303",
     "Biomass standard error (GEDI L4B, 1 km)", ["Forest", "Biomass and carbon"],
     "what-now", "Mg/ha", "D1 uncertainty", {"period": GEDI_PERIOD}),
    ("GEDI_ISS_L3_Canopy_Height_Mean_RH100_201904-202303",
     "Canopy height, mean RH100 (GEDI L3, 1 km)", ["Forest", "Forest structure"],
     "what-now", "m", "D1 forest structure: canopy height", {"period": GEDI_PERIOD}),
    ("MODIS_Combined_L3_IGBP_Land_Cover_Type_Annual",
     "Land cover type (MODIS IGBP, annual)", ["Land cover", "Land cover and change"],
     "what-then", None, "D2 LCLUC time series", {}),
    ("GPW_Population_Density_2000",
     "Population density 2000 (GPW v4)", ["Land cover", "Drivers"],
     "what-then", "people/km²", "D3 driver stack: population", {"period": "2000"}),
    ("GPW_Population_Density_2020",
     "Population density 2020 (GPW v4)", ["Land cover", "Drivers"],
     "what-now", "people/km²", "D3 driver stack: population", {"period": "2020"}),
    ("VIIRS_Black_Marble",
     "Night lights 2016 (VIIRS Black Marble)", ["Land cover", "Drivers"],
     "what-now", None, "D3 driver stack: night lights", {"period": "2016", "time": "2016-01-01",
     "read": {"none": "true-colour picture, no radiance values"},
     # GIBS's metadata names no CMR collection for the Earth Observatory composite.
     "source_url": "https://blackmarble.gsfc.nasa.gov/"}),
    ("Landsat_Human_Built-up_And_Settlement_Extent",
     "Built-up and settlement extent (HBASE, Landsat 2010)", ["Land cover", "Drivers"],
     "what-then", None, "D3 driver stack: urban", {"period": "2010"}),
    ("Probabilities_of_Urban_Expansion_2000-2030",
     "Urban expansion probability to 2030 (SEDAC)", ["Land cover", "Driver forecasts"],
     "what-next", "%", "D7 driver forecasts", {"period": "2000 → 2030"}),
    ("ASTER_GDEM_Color_Shaded_Relief",
     "Elevation, colour shaded relief (ASTER GDEM)", ["Reference", "Elevation"],
     "what-now", None, "D3 driver stack: topography", {"read": DEM_READ}),
    # ---- Added 2026-11-16: more GIBS stand-ins for rows of the dataset directory ----
    # GEDI L3 companions: spread of canopy height in each 1 km cell, and how many shots it rests on.
    ("GEDI_ISS_L3_Canopy_Height_StdDev_RH100_201904-202303",
     "Canopy height variability, std dev RH100 (GEDI L3, 1 km)", ["Forest", "Forest structure"],
     "what-now", "m", "D1 forest structure: vertical heterogeneity", {"period": GEDI_PERIOD}),
    ("GEDI_ISS_L3_Laser_Footprint_Count_201904-202303",
     "GEDI shot count per 1 km cell (L3)", ["Forest", "Forest structure"],
     "what-now", "shots", "D1 sampling density", {"period": GEDI_PERIOD}),
    # MODIS vegetation products, to set beside the ED v3 LAI and GPP layers.
    ("MODIS_Combined_L4_LAI_8Day",
     "Leaf area index (MODIS MCD15A3H, 8-day)", ["Forest", "Vegetation (MODIS)"],
     "what-now", "m²/m²", "D1 forest structure: LAI", {}),
    ("MODIS_Terra_L4_Gross_Primary_Productivity_8Day",
     "Gross primary productivity (MODIS MOD17, 8-day)", ["Forest", "Vegetation (MODIS)"],
     "what-now", "kgC/m²/8 days", "ED outputs: GPP (observation-based)", {}),
    ("MODIS_Terra_L3_NDVI_Monthly",
     "NDVI (MODIS Terra, monthly)", ["Forest", "Vegetation (MODIS)"],
     "what-now", None, "Vegetation greenness", {}),
    ("Mangrove_Forest_Distribution_2000",
     "Mangrove forests 2000 (Giri et al., Landsat)", ["Forest", "Forest extent"],
     "what-then", None, "D2 LCLUC: coastal forest class", {"period": "2000"}),
    # OPERA (JPL) products from HLS = Landsat 8/9 + Sentinel-2 at 30 m, and from Sentinel-1.
    ("OPERA_L3_DIST-ALERT-HLS_Color_Index",
     "Vegetation disturbance alerts (OPERA DIST-ALERT, HLS 30 m)", ["Land cover", "Disturbance alerts (OPERA)"],
     "what-now", None, "RADD-like near-real-time disturbance alerts", {}),
    ("OPERA_L3_DIST-ANN-HLS_Color_Index",
     "Annual vegetation disturbance (OPERA DIST-ANN, HLS 30 m)", ["Land cover", "Disturbance alerts (OPERA)"],
     "what-then", None, "D2 LCLUC: disturbance", {}),
    ("OPERA_L3_Dynamic_Surface_Water_Extent-HLS",
     "Surface water (OPERA DSWx, HLS 30 m)", ["Land cover", "Surface water"],
     "what-now", None, "D3 driver stack: hydrology", {}),
    ("OPERA_L3_Dynamic_Surface_Water_Extent-Sentinel-1",
     "Surface water (OPERA DSWx, Sentinel-1 30 m)", ["Land cover", "Surface water"],
     "what-now", None, "D3 driver stack: hydrology", {}),
    # Imagery: Sentinel-2 / Landsat (HLS, daily swaths), Landsat annual mosaics, Sentinel-1 radar.
    ("HLS_S30_Nadir_BRDF_Adjusted_Reflectance",
     "Sentinel-2 true colour (HLS S30, daily)", ["Imagery", "Optical"],
     "what-now", None, "Sentinel-2 mission data", {"read": {"none": "true-colour picture"}}),
    ("HLS_L30_Nadir_BRDF_Adjusted_Reflectance",
     "Landsat 8/9 true colour (HLS L30, daily)", ["Imagery", "Optical"],
     "what-now", None, "Landsat mission data", {"read": {"none": "true-colour picture"}}),
    ("Landsat_WELD_CorrectedReflectance_TrueColor_Global_Annual",
     "Landsat annual mosaic, true colour (WELD, 1985 / 1990 / 2000 eras)", ["Imagery", "Optical"],
     "what-then", None, "Landsat mission data (historical)", {"read": {"none": "true-colour picture"}}),
    ("OPERA_L2_Radiometric_Terrain_Corrected_SAR_Sentinel-1",
     "Sentinel-1 radar backscatter (OPERA RTC-S1, daily)", ["Imagery", "Radar"],
     "what-now", None, "Sentinel-1 mission data", {"read": {"none": "colour composite of VV/VH backscatter"}}),
    # Drivers: the other GPW years, impervious surface, nightly lights radiance.
    ("GPW_Population_Density_2005",
     "Population density 2005 (GPW v4)", ["Land cover", "Drivers"],
     "what-then", "people/km²", "D3 driver stack: population", {"period": "2005"}),
    ("GPW_Population_Density_2010",
     "Population density 2010 (GPW v4)", ["Land cover", "Drivers"],
     "what-then", "people/km²", "D3 driver stack: population", {"period": "2010"}),
    ("GPW_Population_Density_2015",
     "Population density 2015 (GPW v4)", ["Land cover", "Drivers"],
     "what-then", "people/km²", "D3 driver stack: population", {"period": "2015"}),
    ("Landsat_Global_Man-made_Impervious_Surface",
     "Impervious surface (Landsat GMIS, 2010)", ["Land cover", "Drivers"],
     "what-then", "%", "D3 driver stack: urban footprint", {"period": "2010"}),
    ("VIIRS_SNPP_GapFilled_BRDF_Corrected_DayNightBand_Radiance",
     "Night lights radiance (VIIRS Black Marble VNP46A2, daily)", ["Land cover", "Drivers"],
     "what-now", None, "D3 driver stack: night lights (2012 → present)", {}),
    # Climate: MERRA-2 monthly reanalysis (stand-in for the ERA5 / MERRA-21C rows).
    ("MERRA2_2m_Air_Temperature_Monthly",
     "Air temperature at 2 m (MERRA-2, monthly)", ["Climate", "Reanalysis (MERRA-2)"],
     "what-then", "K", "ERA5 / MERRA-21C reanalysis", {}),
    ("MERRA2_Precipitation_Bias_Corrected_Monthly",
     "Precipitation, bias-corrected (MERRA-2, monthly)", ["Climate", "Reanalysis (MERRA-2)"],
     "what-then", None, "ERA5 / MERRA-21C reanalysis", {}),
    ("MERRA2_Soil_Water_Root_Zone_Monthly",
     "Root-zone soil wetness (MERRA-2, monthly)", ["Climate", "Reanalysis (MERRA-2)"],
     "what-then", None, "ERA5 / MERRA-21C reanalysis", {}),
    ("SMAP_L4_Mean_Net_Ecosystem_Exchange",
     "Net ecosystem CO2 exchange (SMAP L4C, daily)", ["Forest", "Carbon fluxes"],
     "what-now", "gC/m²/day", "ED outputs: NEE (observation-constrained)", {}),
    # The z9 layers, not their *_15m (z13) twins: as of 2026-11-02 GIBS answers every
    # Reference_Labels_15m / Reference_Features_15m tile with an opaque black square (or a 500),
    # which blacks out the whole map. Past z9 MapLibre upscales the z9 tiles.
    ("Reference_Features",
     "Roads, rivers and borders (OSM)", ["Reference", "Reference layers"],
     "what-now", None, "D3 driver stack: roads, hydrology", {"read": {"none": "map overlay"},
     "source_url": "https://www.openstreetmap.org/copyright"}),
    ("Reference_Labels",
     "Place names (OSM)", ["Reference", "Reference layers"],
     "what-now", None, None, {"read": {"none": "map overlay"},
     "source_url": "https://www.openstreetmap.org/copyright"}),
]

WDPA = ("https://data-gis.unep-wcmc.org/server/rest/services/ProtectedSites/"
        "The_World_Database_of_Protected_Areas/MapServer")
TMF_WMS = "https://ies-ows.jrc.ec.europa.eu/iforce/tmf_v1/wms.py"

# DeforestationYear and DegradationYear colour each pixel by the year it was first disturbed,
# one colour per year 1990–2025. Calibrated 2026-10-29 against AnnualChange_{year} over
# 24.5–25.5°E, 0–1°N: from 1998 on, every colour's pixels first turn deforested in exactly that
# year (>99%). Earlier years are sparsely observed, so 1990–1997 are placed by the ramp order.
TMF_YEAR_COLORS = [
    "#3a97c2", "#469dbc", "#4b9bbd", "#579fba", "#78adad", "#82b3a6", "#a4c497", "#b1cc93",
    "#d2e080", "#dbe67a", "#e3eb73", "#eef26b", "#fafa64", "#faed5f", "#fce158", "#fcd553",
    "#fcc84e", "#fcbd47", "#fcaf42", "#fca03d", "#fa9537", "#fa8932", "#f77c2f", "#f7722a",
    "#f56325", "#f25622", "#f0471d", "#ed3a1a", "#eb2917", "#e81014", "#d00909", "#b30800",
    "#8c0800", "#780800", "#5b0800", "#500800"]
TMF_YEARS = list(range(1990, 2026))
assert len(TMF_YEAR_COLORS) == len(TMF_YEARS)


def tmf_tiles(layer):
    return (f"{TMF_WMS}?service=WMS&version=1.1.1&request=GetMap&layers={layer}"
            "&styles=&srs=EPSG:3857&bbox={bbox-epsg-3857}&width=256&height=256"
            "&format=image/png&transparent=true")


TMF_SRC = "EC JRC, Tropical Moist Forest dataset (Vancutsem et al. 2021)"
TMF_ATTR = "EC JRC TMF, Vancutsem et al. 2021"
TMF_GROUP = ["Land cover", "Forest change (JRC TMF)"]
# The six AnnualChange classes, in the JRC palette read off the rendered tiles.
TMF_CLASSES = [["#005a00", "Undisturbed tropical moist forest"],
               ["#649b23", "Degraded forest"],
               ["#ff870f", "Deforested land"],
               ["#d2fa3c", "Forest regrowth"],
               ["#008cbe", "Permanent and seasonal water"],
               ["#ffffff", "Other land cover"]]
# The fallback copy of the WMS (sync/tmf_mirror.py builds data/tmf/{layer}.pmtiles from the
# staged TMF on gattaca2): web/index.html answers GetMaps from it once the WMS fails.
TMF_MIRROR = {"prefix": TMF_WMS, "tiles": "tmf/{layer}.pmtiles", "maxzoom": 12,
              "note": "JRC's forest-change service is not responding: showing BDDT's copy of "
                      "TMF v1_2025 (detailed over the tour's areas, coarser elsewhere)."}
# The disturbance-year layers a `derive` row reads, by year colour.
TMF_DISTURBED = [tmf_tiles("DeforestationYear"), tmf_tiles("DegradationYear")]

# The TMF change sublayers. Each follows the time bar's year: `derive` rows are recoloured
# in the browser from the JRC tiles (web/index.html, the tmfx:// protocol):
#   years    — pixels first disturbed inside the time window, darker = more recent
#   hotspot  — the share of each grid cell disturbed in the `lookback` years to the bar's year
#   frontier — forest still standing in that year within `buffer_m` of that recent disturbance
TMF_ROWS = [
    {"id": "ref_tmf_annual_change", "label": "Tropical moist forest, annual change (JRC TMF)",
     "stands_in": "D2 LCLUC time series", "tiles": tmf_tiles("AnnualChange_{year}"),
     "legend": {"classes": TMF_CLASSES},
     # Drawn transparent: "other" is everything that is not moist forest, and white over it
     # hides the basemap the forest classes are read against. A click still names it.
     "clear": ["#ffffff"]},
    {"id": "ref_tmf_deforestation_year", "label": "Deforestation by year (JRC TMF)",
     "stands_in": "D2 LCLUC: forest loss", "tiles": tmf_tiles("DeforestationYear"),
     "derive": {"op": "years", "what": "Deforested", "year_colors": TMF_YEAR_COLORS,
                "ramp": ["#fcbba1", "#ef3b2c", "#67000d"]}},
    {"id": "ref_tmf_degradation_year", "label": "Degradation by year (JRC TMF)",
     "stands_in": "D2 LCLUC: forest degradation", "tiles": tmf_tiles("DegradationYear"),
     "derive": {"op": "years", "what": "Degraded", "year_colors": TMF_YEAR_COLORS,
                "ramp": ["#dadaeb", "#807dba", "#3f007d"]}},
    # The AnnualChange tiles with every class but regrowth keyed out; a click still names any.
    {"id": "ref_tmf_regrowth", "label": "Forest regrowth (JRC TMF)",
     "stands_in": "D2 LCLUC: forest gain", "tiles": tmf_tiles("AnnualChange_{year}"),
     "legend": {"classes": TMF_CLASSES},
     "clear": [c for c, _ in TMF_CLASSES if c != "#d2fa3c"]},
    {"id": "ref_tmf_disturbance_hotspots", "label": "Recent disturbance hotspots (JRC TMF)",
     "stands_in": "D6 vulnerability: where forest is being lost now",
     "tiles": TMF_DISTURBED[0],
     "derive": {"op": "hotspot", "what": "Disturbed", "year_colors": TMF_YEAR_COLORS,
                "from": TMF_DISTURBED, "lookback": 3, "cell_m": 5000,
                "min": 0.02, "max": 0.3, "ramp": ["#fed976", "#fd8d3c", "#e31a1c", "#800026"]}},
    {"id": "ref_tmf_frontier", "label": "Forest at the disturbance frontier (JRC TMF)",
     "stands_in": "D6 vulnerability: intact forest next to active loss",
     "tiles": TMF_DISTURBED[0],
     "derive": {"op": "frontier", "what": "Disturbed", "year_colors": TMF_YEAR_COLORS,
                "from": TMF_DISTURBED, "forest": tmf_tiles("AnnualChange_{year}"),
                "forest_colors": ["#005a00", "#649b23"], "lookback": 3, "buffer_m": 1000,
                "color": "#ff2bd6"}},
]
TMF_ROWS = [{**r, "group": TMF_GROUP, "cat": "what-then", "maxzoom": 14, "years": TMF_YEARS,
             "src": TMF_SRC, "attribution": TMF_ATTR,
             "source_url": "https://forobs.jrc.ec.europa.eu/TMF"} for r in TMF_ROWS]

# Measured 2026-10-27: the GFC tiles stop at z12 (z13 is 404); the WDPA cache answers
# to z12 at least and is drawn coarser past it; the TMF WMS renders any bbox.
XYZ_ROWS = [
    {"id": "ref_wdpa_protected_areas", "label": "Protected areas (WDPA)",
     "group": ["Reference", "Protected areas"], "cat": "what-now",
     "stands_in": "D3 driver stack: protected areas",
     "tiles": f"{WDPA}/tile/{{z}}/{{y}}/{{x}}", "maxzoom": 12,
     "src": "UNEP-WCMC & IUCN, Protected Planet",
     "source_url": "https://www.protectedplanet.net/en/thematic-areas/wdpa",
     "attribution": "UNEP-WCMC and IUCN (2026), Protected Planet: The World Database on "
                    "Protected and Conserved Areas, protectedplanet.net",
     "legend": {"classes": [["#38a700", "Terrestrial"], ["#004da7", "Marine and coastal"]]},
     # The tiles are a cached picture; the same MapServer answers `identify` (CORS open,
     # checked 2026-11-02) with the protected area's attributes.
     "read": {"arcgis_identify": WDPA,
              "fields": ["English Name", "English Designation", "IUCN Management Category",
                         "Status Year", "GIS Area (km²)"]}},
    {"id": "ref_gfc_tree_cover_loss", "label": "Tree cover loss 2001–2024 (Hansen GFC v1.12)",
     "group": ["Land cover", "Land cover and change"], "cat": "what-then",
     "stands_in": "D2 LCLUC: forest loss",
     "tiles": "https://storage.googleapis.com/earthenginepartners-hansen/tiles/gfc_v1.12/"
              "loss_alpha/{z}/{x}/{y}.png", "maxzoom": 12,
     "src": "Hansen et al. 2013, UMD / Google / USGS / NASA",
     "source_url": "https://storage.googleapis.com/earthenginepartners-hansen/GFC-2024-v1.12/download.html",
     "attribution": "Hansen/UMD/Google/USGS/NASA, Global Forest Change 2000–2024 v1.12",
     "period": "2001 → 2024",
     "legend": {"classes": [["#ff0000", "Loss 2001–2024 (stronger red = more of the 30 m pixels lost)"]]},
     # The sibling loss_year_alpha pyramid carries the year: alpha > 0 where lost, green =
     # ceil(k*255/23) for k = year - 2001 (24 levels, decoded 2026-11-02 from z12 tiles).
     # z12 is the deepest level, ~38 m at the equator; a click reads it whatever the zoom.
     "read": {"loss_year": "https://storage.googleapis.com/earthenginepartners-hansen/tiles/"
                           "gfc_v1.12/loss_year_alpha/{z}/{x}/{y}.png",
              "z": 12, "y0": 2001, "y1": 2024}},
    # Copernicus GLO-30 as Mapterhorn's terrarium tiles (512 px webp, CORS open). Over Central
    # Africa every tile is GLO-30; elsewhere Mapterhorn swaps in finer national DEMs. Measured
    # 2026-11-01: z12 is the deepest level (z13 is 404) and the ocean is 0 m, no bathymetry.
    # The tiles are elevation, not a picture: `dem` has index.html (the demx:// protocol)
    # tint them by `stops` (metres) with a hillshade, and a click reads back the metres.
    {"id": "ref_copdem_glo30", "label": "Topography (Copernicus DEM GLO-30)",
     "group": ["Reference", "Elevation"], "cat": "what-now", "unit": "m",
     "stands_in": "D3 driver stack: topography",
     "tiles": MAPTERHORN, "maxzoom": 12, "tile_size": 512,
     "src": "Copernicus DEM GLO-30 (ESA), tiled by Mapterhorn",
     "source_url": "https://doi.org/10.5270/ESA-c5d3d65",
     "attribution": "Copernicus DEM GLO-30 © DLR e.V. 2010–2014 and © Airbus Defence and Space "
                    "GmbH 2014–2018, provided under COPERNICUS by the European Union and ESA; "
                    "tiles © Mapterhorn",
     "dem": {"encoding": "terrarium", "hillshade": 0.6,
             "stops": [[0, "#2b6f39"], [300, "#5c9a43"], [600, "#a8c25e"], [1000, "#e8d77f"],
                       [1500, "#d4a35b"], [2200, "#a8693a"], [3200, "#8a5a44"],
                       [4500, "#f5f5f5"]]}},
] + TMF_ROWS

# CarbonGlobe / DeepED forest carbon, 1982-2100, built on gattaca2 (work/cg_viz/cg_tiles.py from
# work/cg_cal/cg_agb_cal.nc and work/cg_scen/cg_agb_scen.nc) and copied to data/carbon/. Each pixel is
# the 0.5-degree cell's above-ground carbon in tropical moist forest per cell area (MgC/ha), terrarium-
# encoded like the DEM, so demx:// tints it and a click reads the number. 1982-2024: ED v3 (CarbonGlobe)
# weighted by JRC TMF forest age, calibrated to ESA CCI Biomass v6. 2025-2100: DeepED driven by the
# 6-model CMIP6 mean change (climate only: CO2 held at 2025, because DeepED's CO2 response above its
# training range is not physical), drift-corrected. Tile paths are relative to this file's folder.
CARBON_YEARS = list(range(1982, 2101))
CARBON_SRC = "CarbonGlobe ED v3 + DeepED emulator, TMF-weighted, CCI-calibrated (BDDT)"
CARBON_ROWS = [
    {"id": f"ref_carbon_{k}", "label": f"Forest carbon 1982–2100, {name} (CarbonGlobe emulator)",
     "tiles": f"carbon/{k}/{{year}}/{{z}}/{{x}}/{{y}}.png"} for k, name in [
        ("ssp126", "SSP1-2.6 climate"), ("ssp245", "SSP2-4.5 climate"), ("ssp585", "SSP5-8.5 climate"),
        ("ssp245_bau", "SSP2-4.5 + continued deforestation")]]
CARBON_ROWS = [{**r, "group": ["Forest", "Biomass and carbon"], "cat": "what-next", "unit": "MgC/ha",
                "stands_in": "What-Next forest carbon forecast",
                "years": CARBON_YEARS, "nodomain": True, "maxzoom": 5, "nearest": True,
                "bounds": [0, -10, 40, 10], "period": "1982 → 2100",
                "src": CARBON_SRC,
                "source_url": "https://huggingface.co/datasets/zhwang1/CarbonGlobe",
                "attribution": "CarbonGlobe (Wang et al., NeurIPS 2025, CC-BY-4.0); JRC TMF; ESA CCI Biomass v6; "
                               "CMIP6 (GFDL-ESM4, MPI-ESM1-2-LR, MRI-ESM2-0, MIROC6, IPSL-CM6A-LR, UKESM1-0-LL)",
                "dem": {"encoding": "terrarium", "hillshade": 0,
                        "zero_note": "no tropical moist forest carbon here (or outside the model area)",
                        "legend_note": "per 0.5° cell · TMF forest only",
                        "stops": [[0, "#ffffcc"], [25, "#d9f0a3"], [50, "#addd8e"], [100, "#78c679"],
                                  [150, "#31a354"], [200, "#006837"], [250, "#00441b"]]}}
               for r in CARBON_ROWS]

# The same four forecasts as % change from 2025 per 0.5° cell (cg_change_tiles.py, from the carbon tiles):
# the scenarios agree to ~1 % until mid-century, which the absolute ramp cannot show. Brown = loss.
# Cells under 5 MgC/ha in 2025 are left out (their ratios are noise). `signed`: 0 and below are values.
CHANGE_ROWS = [{**r, "id": r["id"].replace("ref_carbon_", "ref_carbon_change_"),
                "label": r["label"].replace("Forest carbon 1982–2100", "Forest carbon change since 2025"),
                "tiles": r["tiles"].replace("carbon/", "carbon_change/"), "unit": "%",
                "years": list(range(2025, 2101)), "period": "2025 → 2100",
                "dem": {"encoding": "terrarium", "hillshade": 0, "signed": True,
                        "zero_note": "no forest carbon to compare (under 5 MgC/ha in 2025, or outside the model area)",
                        "legend_note": "vs 2025, per 0.5° cell · brown = loss",
                        "stops": [[-50, "#543005"], [-25, "#bf812d"], [-10, "#dfc27d"], [-2, "#f6e8c3"],
                                  [0, "#f5f5f5"], [2, "#c7eae5"], [10, "#80cdc1"], [25, "#35978f"],
                                  [50, "#003c30"]]}}
               for r in CARBON_ROWS]

# ED v3.0 global simulation (Ma et al. 2022, GMD 15:1971; Zenodo 6901510, CC-BY-4.0): the process
# model CarbonGlobe emulates, as published, 0.5 deg monthly 1981-2016. sync/edv3_tiles.py averages each
# variable to calendar years, cuts the AOI and bakes terrarium PNG (z0-5) into data/edv3/<var>/<year>/.
# Values are per whole 0.5 deg cell (natural + secondary land, savanna included), not TMF forest only
# like the CarbonGlobe rows. Raw download: gattaca2 /scratch/biodiversity-dt/data/edv3/.
ED3_SRC = "ED v3.0 global simulation (Ma et al. 2022, GMD), 0.5° monthly, annual means (BDDT)"
ED3_ATTR = ("Ma L, Hurtt G, Ott L et al. 2022, Global evaluation of the Ecosystem Demography model "
            "(ED v3.0), Geosci. Model Dev. 15:1971-1994; data doi:10.5281/zenodo.6901510 (CC-BY-4.0)")
ED3_GREENS = [[0, "#ffffcc"], [25, "#d9f0a3"], [50, "#addd8e"], [100, "#78c679"],
              [150, "#31a354"], [200, "#006837"], [250, "#00441b"]]
ED3_ROWS = [
    ("agb", "Aboveground biomass carbon 1981–2016 (ED v3.0)", ["Forest", "Biomass and carbon"],
     "MgC/ha", "D1 forest structure: biomass (process model)", {"stops": ED3_GREENS}),
    ("gpp", "Gross primary production 1981–2016 (ED v3.0)", ["Forest", "Carbon fluxes"],
     "MgC/ha/yr", "ED2.2 / ED emulator outputs (Deliverable 6)",
     {"dec": 1, "stops": [[0, "#ffffe5"], [5, "#f7fcb9"], [10, "#d9f0a3"], [20, "#addd8e"], [30, "#41ab5d"],
                [40, "#006837"], [50, "#004529"]]}),
    ("nbp", "Net biome production 1981–2016 (ED v3.0)", ["Forest", "Carbon fluxes"],
     "MgC/ha/yr", "ED2.2 / ED emulator outputs (Deliverable 6)",
     {"signed": True, "dec": 2, "legend_note": "per 0.5° cell · green = land takes up carbon, brown = releases",
      "zero_note": "no data (sea, or outside the model area)",
      "stops": [[-3, "#543005"], [-1.5, "#bf812d"], [-0.5, "#dfc27d"], [-0.1, "#f6e8c3"], [0, "#f5f5f5"],
                [0.1, "#c7eae5"], [0.5, "#80cdc1"], [1.5, "#35978f"], [3, "#003c30"]]}),
    ("lai", "Leaf area index 1981–2016 (ED v3.0)", ["Forest", "Forest structure"],
     "m²/m²", "D1 forest structure: LAI (process model)",
     {"dec": 2, "stops": [[0, "#ffffe5"], [1, "#d9f0a3"], [2, "#addd8e"], [3, "#78c679"], [4, "#31a354"],
                [5, "#006837"], [6, "#004529"]]}),
    ("soilc", "Soil carbon 1981–2016 (ED v3.0)", ["Forest", "Biomass and carbon"],
     "MgC/ha", "ED2.2 / ED emulator outputs (Deliverable 6)",
     {"stops": [[0, "#fff7ec"], [25, "#fee8c8"], [50, "#fdd49e"], [80, "#fdbb84"], [120, "#ef6548"],
                [170, "#b30000"], [220, "#7f0000"]]}),
]
ED3_ROWS = [{"id": f"ref_edv3_{k}", "label": label, "group": group, "cat": "what-then", "unit": unit,
             "stands_in": stands, "tiles": f"edv3/{k}/{{year}}/{{z}}/{{x}}/{{y}}.png",
             "years": list(range(1981, 2017)), "nodomain": True, "maxzoom": 5, "nearest": True,
             "bounds": [0, -10, 40, 10], "period": "1981 → 2016", "src": ED3_SRC,
             "source_url": "https://doi.org/10.5281/zenodo.6901510", "attribution": ED3_ATTR,
             "dem": {"encoding": "terrarium", "hillshade": 0,
                     "zero_note": "no data (sea, or outside the model area)",
                     "legend_note": "per 0.5° cell, annual mean · whole cell, not forest only", **dem}}
            for k, label, group, unit, stands, dem in ED3_ROWS]

# Canopy-gap density, Product B v1 of the TreeFinder adaptation (BDDT/docs/science/treefinder-
# adaptation-plan.md). Built on thor01 from the Meta/WRI 1 m canopy height map: a gap is a connected
# patch with CHM < 5 m of 25-5000 m2, counted per ~1 km forest cell (forest fraction >= 0.5). Each Meta
# source image (2009-2020) is rescaled so its median is the AOI median (18 gaps/km2), which removes the
# image-to-image patchwork but also real regional differences: read it as relative hotspots within an
# image, not absolute density. 0.01 deg, baked to terrarium PNG (z0-7) by gap_tiles.py into
# data/canopy_gaps/; 0 = non-forest / no data (clear), real zeros stored as 0.1.
GAP_ROWS = [
    {"id": "ref_canopy_gaps_v1", "label": "Canopy gap hotspots, relative (Meta 1 m CHM, BDDT)",
     "group": ["Forest", "Forest structure"], "cat": "what-now", "unit": "gaps/km²",
     "stands_in": "fine-scale tree mortality (TreeFinder adaptation, Product B)",
     "tiles": "canopy_gaps/{z}/{x}/{y}.png", "maxzoom": 7, "nearest": True,
     "bounds": [0, -10, 40, 10], "period": "imagery 2009–2020",
     "src": "BDDT gap density from Meta/WRI global 1 m canopy height (v6), scene-normalised",
     "source_url": "https://registry.opendata.aws/dataforgood-fb-forests/",
     "attribution": "Canopy height © Meta and World Resources Institute (CC BY 4.0); gap analysis BDDT",
     "dem": {"encoding": "terrarium", "hillshade": 0,
             "zero_note": "not forest, or no canopy height data",
             "legend_note": "per ~1 km forest cell · each image scaled to the area median (18) · relative, not absolute"
                            " · checked only at Mondah (Gabon) against LVIS lidar: rank correlation ~0.9",
             "stops": [[0, "#fff5eb"], [5, "#fee6ce"], [10, "#fdd0a2"], [18, "#fdae6b"], [30, "#fd8d3c"],
                       [50, "#f16913"], [80, "#d94801"], [120, "#a63603"], [200, "#7f2704"]]}}]

# TreeFinder dead-crown map, Product A pilot of the same adaptation. TreeFinder (Wang et al., NeurIPS
# 2025 D&B; github.com/ai-spatial/treefinder) DeepLabV3, retrained by BDDT on its US NAIP labels with
# RGB only (exp105, dead-tree IoU 0.39 on TreeFinder's own test split), applied unchanged to 15
# deadtrees.earth orthophotos of a 2014-15 DRC aerial survey (Fischer et al. 2017), resampled to 0.6 m.
# There are no labels in Africa, so this is a plausibility demo: leafless (deciduous) crowns read as dead.
# Baked by treefinder_tiles.py (thor01) into data/treefinder_drc/: footprints filled at z <= 9, then the
# outline plus every pixel with probability > 0.5, max-resampled so crowns survive zooming out.
TREEFINDER_BOUNDS = [18.81, -3.63, 28.66, 2.77]   # the 15 survey footprints, padded 0.05 deg
TREEFINDER_ROWS = [
    {"id": "ref_treefinder_drc", "label": "Standing dead trees, TreeFinder pilot (DRC drone sites, 0.6 m)",
     "group": ["Forest", "Forest structure"], "cat": "what-now",
     "stands_in": "fine-scale tree mortality (TreeFinder adaptation, Product A)",
     "tiles": "treefinder_drc/{z}/{x}/{y}.png", "maxzoom": 17,
     "bounds": TREEFINDER_BOUNDS, "period": "imagery 2014–2015",
     "src": "BDDT: TreeFinder DeepLabV3 (RGB, trained on US NAIP) on deadtrees.earth DRC orthophotos",
     "source_url": "https://github.com/ai-spatial/treefinder",
     "attribution": "Model: TreeFinder (Wang et al., NeurIPS 2025); imagery: deadtrees.earth, DRC aerial "
                    "survey (Fischer et al. 2017, Sci. Rep., CC BY-NC); predictions BDDT, not validated in Africa",
     "legend": {"classes": [["#e7298a", "Dead crown (model probability > 0.5); a whole site when zoomed out"],
                            ["#e6e6e6", "Drone survey footprint"]]}}]

# Collared elephants per 0.5 degree cell, the generalized form of the restricted collar studies
# (sync/elephant_grid.py): cells under 3 elephants are dropped and nothing dates or names an animal.
# Published 2026-12-18 at the project's request (False makes it local-only again; re-ignore data/elephant_grid/).
ELEPHANT_GRID_PUBLIC = True
ELEPHANT_GRID_ROWS = [
    {"id": "ref_elephant_grid", "label": "Collared elephants per 0.5° cell, generalized (1998–2023)",
     "group": ["Biodiversity", "Animal movement"], "cat": "what-now", "unit": "elephants",
     **({} if ELEPHANT_GRID_PUBLIC else {"local_only": True}),
     "stands_in": "D5 habitat and corridors: observed movement",
     "tiles": "elephant_grid/{z}/{x}/{y}.png", "maxzoom": 5, "nearest": True,
     "bounds": [8.5, -2.5, 17.0, 9.0], "period": "collars 1998–2023, pooled",
     "src": "BDDT grid from two Movebank collar programmes (CC BY, CC0 1.0)",
     "source_url": "https://www.movebank.org",
     "attribution": "Forest Elephant Telemetry Programme (PI: Stephen Blake), CC BY; Elephant Research collars "
                    "(PI: Michael Loomis), CC0 1.0; via Movebank. Generalized by BDDT",
     "dem": {"encoding": "terrarium", "hillshade": 0,
             "zero_note": "fewer than 3 collared elephants, or none collared here",
             "legend_note": "~55 km cells · cells under 3 elephants hidden · shows where animals were collared, not abundance",
             "stops": [[0, "#fde7f1"], [3, "#f3a6cb"], [5, "#d94f96"], [8, "#8e1a5c"]]}}]
if not (Path("data") / "elephant_grid").exists():
    ELEPHANT_GRID_ROWS = []

# What the viewer's analysis tools need to know (web/analysis.js): rows that are one product under
# several scenarios, and the sibling layer that holds a layer's uncertainty.
SCENARIOS = [("ssp126", "SSP1-2.6"), ("ssp245", "SSP2-4.5"), ("ssp585", "SSP5-8.5"),
             ("ssp245_bau", "SSP2-4.5 + deforestation")]
UNCERTAINTY = {   # mean layer -> (sibling layer, kind): se = standard error of the mean, sd = spread inside the cell
    "gibs_GEDI_ISS_L4B_Aboveground_Biomass_Density_Mean_201904_202303":
        ("gibs_GEDI_ISS_L4B_Aboveground_Biomass_Density_StandardError_201904_202303", "se"),
    "gibs_GEDI_ISS_L3_Canopy_Height_Mean_RH100_201904_202303":
        ("gibs_GEDI_ISS_L3_Canopy_Height_StdDev_RH100_201904_202303", "sd")}


def add_analysis_meta(rows):
    for r in rows:
        for fam, name in (("ref_carbon_change_", "Forest carbon change since 2025"), ("ref_carbon_", "Forest carbon")):
            key = r["id"].removeprefix(fam)
            if key in dict(SCENARIOS):
                r["scenario"] = {"family": fam.rstrip("_"), "family_name": name, "key": key, "name": dict(SCENARIOS)[key]}
                break
        if r["id"] in UNCERTAINTY:
            r["uncertainty"] = dict(zip(("layer", "kind"), UNCERTAINTY[r["id"]]))


# Animal tracks written by sync/tracking_sync.py. Each study gives two rows over one file:
# `trails` (all paths faint, the slider's window bright and fading toward its start) and
# `density` (a heatmap of the window's fixes). Run tracking_sync first; a study whose file
# is missing is left out with a note.
TRACK_GROUP = ["Biodiversity", "Animal movement"]
# The two elephant studies are sensitive (F9: exact forest-elephant positions) and git-ignored: they are listed
# only when their JSON exists locally (sync/elephants_import.py, then tracking_sync.py).
TRACK_STUDIES = ["hypsignathus_congo_2020", "stork_mpiab_argos", "cuckoo_nigeria", "swifts_height",
                 "elephant_fetp", "elephant_research_collars"]
# Published 2026-12-19 on the project's instruction (was local-only under F9/D7; put the ids back here to undo).
TRACK_LOCAL_ONLY = set()
TRACK_DENSITY = {"hypsignathus_congo_2020", "elephant_fetp", "elephant_research_collars"}  # migrants are too sparse for a heatmap
TRACK_DAY_START = {"hypsignathus_congo_2020": 12}   # nocturnal: a "day" runs noon to noon, local time


def track_rows(notes):
    rows = []
    for sid in TRACK_STUDIES:
        p = Path("data") / "tracking" / f"{sid}.json"
        if not p.exists():
            if sid not in TRACK_LOCAL_ONLY:
                notes.append(f"MISSING   {p}: run sync/tracking_sync.py")
            continue
        j = json.loads(p.read_text())
        n = sum(a["n"] for a in j["animals"])
        common = {"kind": "track", "group": TRACK_GROUP, "cat": "what-now",
                  **({"local_only": True} if sid in TRACK_LOCAL_ONLY else {}),
                  "stands_in": "D5 habitat and corridors: observed movement",
                  "src": j.get("src") or f"Movebank Data Repository ({j['license']})",
                  "attribution": j["citation"],   # no `period`: the tree prints t0 → t1 itself
                  "source_url": j["doi"],
                  "t0": j["t0"], "t1": j["t1"], "bbox": j["bbox"],
                  # A one-day slider window is the night that starts that evening, local
                  # noon to noon; the viewer shows every time in the study's local zone.
                  "track": {"url": f"data/tracking/{sid}.json", "taxon": j["taxon"],
                            "utc_offset_h": j.get("utc_offset_h", 0), "tz": j.get("tz", "UTC"),
                            "day_start_local_h": TRACK_DAY_START.get(sid, 0),
                            "site": j["site"], "doi": j["doi"],
                            # Migrants: a bird marker, and a day on the slider shows the
                            # window_days up to it (a few fixes a day is too thin for one day).
                            "marker": j.get("marker", "bat"), "window_days": j.get("window_days"),
                            "animals": len(j["animals"]), "fixes": n}}
        if j.get("window_days"):
            # Migrants reach back to 1992: off, they must not stretch everyone's time bar.
            common["nodomain"] = True
        rows.append({**common, "id": f"trk_{sid}", "label": f"{j['label']}: tracks",
                     "track": {**common["track"], "mode": "trails"}})
        if sid in TRACK_DENSITY:
            rows.append({**common, "id": f"trk_{sid}_density", "label": f"{j['label']}: use density",
                         "track": {**common["track"], "mode": "density"}})
    return rows


def gibs_rows():
    rows = []
    for layer, label, group, cat, unit, stands_in, extra in GIBS_ROWS:
        rows.append({"id": "gibs_" + ms.slug(layer), "kind": "gibs", "label": label,
                     "group": group, "cat": cat, "unit": unit, "stands_in": stands_in,
                     "wmts_layer": layer, "src": "NASA GIBS (WMTS)", **extra})
    return rows


GIBS_META = "https://gibs.earthdata.nasa.gov/layer-metadata/v1.0"
CMR = "https://cmr.earthdata.nasa.gov/search"


def gibs_sources(rows, notes):
    """`source_url` for each GIBS row without one: GIBS's layer metadata names the CMR
    collection(s) behind the layer, and the collection's DOI is the product's own page.
    With no DOI the CMR collection page is the link; with no collection, a note."""
    for r in rows:
        if r.get("source_url") or r["kind"] != "gibs":
            continue
        try:
            cids = ms.get_json(f"{GIBS_META}/{r['wmts_layer']}.json").get("conceptIds") or []
        except Exception as e:  # noqa: BLE001 — a missing link is a note, not a failed sync
            notes.append(f"NO SOURCE {r['id']}: layer metadata unreadable ({e})")
            continue
        for c in cids:
            try:
                items = ms.get_json(f"{CMR}/collections.umm_json?concept_id={c['value']}")["items"]
                doi = (items[0]["umm"].get("DOI") or {}).get("DOI")
            except Exception:  # noqa: BLE001
                doi = None
            r["source_url"] = f"https://doi.org/{doi}" if doi else f"{CMR}/concepts/{c['value']}.html"
            break
        if not r.get("source_url"):
            notes.append(f"NO SOURCE {r['id']}: GIBS names no CMR collection; add source_url by hand")


def finish_gibs(rows, notes):
    """Fill matrix set and template, then let mission_sync validate against capabilities."""
    matrices, caps = ms.gibs_capabilities()
    for r in rows:
        c = caps.get(r["wmts_layer"])
        if not c:
            continue                      # validate_gibs marks it dead
        r["matrix_set"] = c["matrix_sets"][0]
        ext = "jpg" if c["format"] == "image/jpeg" else "png"
        # A single composite (GEDI: one value, start == end) is baked into the URL too.
        one = c["values"][0].split("/") if len(c["values"]) == 1 else None
        single = one[0] if one and len(one) == 3 and one[0] == one[1] else None
        time = r.pop("time", None) or single or ("{time}" if c["values"] else None)
        r["tiles"] = "/".join(p for p in (GIBS_TILES, r["wmts_layer"], "default", time,
                                          r["matrix_set"], f"{{z}}/{{y}}/{{x}}.{ext}") if p)
    ms.gibs_capabilities = lambda: (matrices, caps)   # one fetch of the 6 MB document, not two
    ms.validate_gibs(rows, notes)
    for r in rows:
        r.pop("equivalent", None)         # a mission_sync notion; nothing here has a float twin yet
        r.pop("age_days", None)
        r.pop("stale", None)
        if "{time}" not in r.get("tiles", "{time}"):
            # One picture: no ranges, so the slider never withdraws it.
            r["static"] = True
            for k in ("ranges", "t0", "t1", "default_day"):
                r.pop(k, None)
            continue
        # GIBS snaps a day to its period (2015-06-01 and 2015-01-01 return the same IGBP
        # tile, measured 2026-10-27), but a range's end is the START of its last period.
        # Without this the playhead on 2024-06-01 finds no 2024 land cover.
        for rg in r.get("ranges", []):
            a, b, per = rg
            if per == "P1Y":
                rg[1] = f"{b[:4]}-12-31"
            elif per == "P1M":
                y, m = int(b[:4]), int(b[5:7])
                nxt = dt.date(y + (m == 12), m % 12 + 1, 1)
                rg[1] = (nxt - dt.timedelta(days=1)).isoformat()
        if r.get("ranges"):
            r["t1"] = r["ranges"][-1][1]
    notes[:] = [n for n in notes if "no float equivalent" not in n and not n.startswith("STALE")]


# Source unit -> (factor, display unit) for bins and legend ticks.
UNIT_CONV = {"kg/m²/s": (86400, "mm/day"), "kg m-2 s-1": (86400, "mm/day")}


def add_bins(palettes, notes):
    """A continuous GIBS ramp is a table of bins, `[lo,hi)` per colour. With no float
    collection behind these layers yet, the bin is the best reading a click can give,
    so it is written down (mission_sync deliberately does not: CZDT has the floats).

    The physical number is the entry's `value`; `sourceValue` is the stored DN, which differs
    when the product is scaled (MODIS LAI: sourceValue [61], value [6.1]). Forms seen:
    `[a,b)`, `[a]` (one exact value), `[-INF,b)`, `[a,+INF)`, with scientific notation
    (MERRA-2 precip `[2.09e-04,2.10e-04)`). A bin is stored as [lo, hi]; null = open end.
    `ramp` keeps the colours in legend order, for the viewer's colorbar."""
    import re
    ET = ms.ET  # defusedxml.ElementTree, never the raw stdlib parser
    num = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?"
    pat = re.compile(rf"\[\s*(-INF|{num})\s*(?:,\s*(\+?INF|{num})\s*[)\]])?\s*\]?")
    for key, p in palettes.items():
        if p["categorical"]:
            continue
        cms = ET.fromstring(ms.get(p["url"])).findall("ColorMap")
        cm = ms.data_colormap(cms)
        bins, ramp = {}, []
        for e in cm.iter("ColorMapEntry"):
            rgb = e.get("rgb")
            m = pat.fullmatch((e.get("value") or e.get("sourceValue") or "").strip())
            if not m or e.get("transparent") == "true" or not rgb:
                continue
            lo = None if m.group(1) == "-INF" else float(m.group(1))
            if m.group(2) is None:
                hi = lo                                   # `[a]`: one exact value
            else:
                hi = None if m.group(2).endswith("INF") else float(m.group(2))
            ramp.append([rgb, lo, hi])
            if rgb not in bins:
                bins[rgb] = [lo, hi]
            else:                                          # one colour, several bins: say the span
                a, b = bins[rgb]
                bins[rgb] = [None if a is None or lo is None else min(a, lo),
                             None if b is None or hi is None else max(b, hi)]
        # GPW's top bin ends at its nodata sentinel (1e6): it is open-ended, not a range.
        if ramp and ramp[-1][2] is not None and ramp[-1][1] is not None \
                and ramp[-1][2] >= 100 * max(abs(ramp[-1][1]), 1):
            ramp[-1][2] = None
            bins[ramp[-1][0]] = [ramp[-1][1], None]
        units = cm.get("units")
        if units in UNIT_CONV:                             # a flux per second reads badly
            k, units = UNIT_CONV[units]
            sc = lambda v: None if v is None else float(f"{v * k:.4g}")
            ramp = [[c, sc(a), sc(b)] for c, a, b in ramp]
            bins = {c: [sc(a), sc(b)] for c, (a, b) in bins.items()}
        p["bins"], p["ramp"], p["units"] = bins, ramp, units
        if not bins:
            notes.append(f"WARN      palette {key}: no bins parsed, a click cannot read it")
        else:
            notes.append(f"BINS      palette {key}: {len(bins)} bins, a click reads the bin")
    notes[:] = [n for n in notes if "is a continuous ramp" not in n]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args(argv)

    notes: list[str] = []
    rows = gibs_rows()
    finish_gibs(rows, notes)
    gibs_sources(rows, notes)
    palettes = ms.build_palettes(rows, notes)
    add_bins(palettes, notes)
    rows += [{**r, "kind": "xyz"} for r in XYZ_ROWS + CARBON_ROWS + CHANGE_ROWS + ED3_ROWS + GAP_ROWS + TREEFINDER_ROWS + ELEPHANT_GRID_ROWS]
    rows += track_rows(notes)
    for r in rows:
        if r["kind"] != "gibs" and not r.get("source_url"):
            notes.append(f"NO SOURCE {r['id']}")
        if r["kind"] == "dead":
            notes.append(f"DEAD  {r['id']} — {r.get('why')}")

    add_analysis_meta(rows)
    out = {"source": "sync/reference_sync.py",
           "generated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "palettes": palettes, "mirrors": [TMF_MIRROR], "rows": rows, "notes": notes}
    for n in notes:
        ms.log("  " + n)
    ms.log(f"  rows: {len(rows)} ({sum(r['kind'] == 'gibs' for r in rows)} gibs, "
           f"{sum(r['kind'] == 'xyz' for r in rows)} xyz, {sum(r['kind'] == 'dead' for r in rows)} dead)")
    if a.dry_run:
        return 0
    a.out.parent.mkdir(parents=True, exist_ok=True)
    # Local-only rows (restricted tracks) go to a git-ignored sibling file that the viewer
    # merges in when it exists, so the published reference.json never lists them.
    local = [r for r in rows if r.get("local_only")]
    out["rows"] = [r for r in rows if not r.get("local_only")]
    a.out.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    ms.log(f"wrote {a.out} ({a.out.stat().st_size:,} bytes)")
    lp = a.out.with_name("reference.local.json")
    if local:
        lp.write_text(json.dumps({"source": out["source"], "generated": out["generated"],
                                  "rows": local}, indent=1, ensure_ascii=False) + "\n")
        ms.log(f"wrote {lp} ({len(local)} local-only rows)")
    elif lp.exists():
        lp.unlink()
    return 0


if __name__ == "__main__":
    sys.exit(main())
