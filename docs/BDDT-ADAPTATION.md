# From MMGIS-Lite (CZDT) to the Biodiversity ESDT viewer

| | |
|---|---|
| Status | DRAFT, 2026-10-27 |
| Starting point | MMGIS-Lite `e7868eb` (history kept), the agent-driven map built for the Coastal Zone Digital Twin |
| Purpose | The Visualization (VIZ) and Front-End (FE) subsystems of the Earth System Digital Twin for Central Africa Carbon and Biodiversity Corridors: one portal (FE-01) with the map, discovery, workflows, workspace and the Assistant |
| Drives it | [architecture review](architecture/01-architecture-review.md), [interfaces IF-VF-01..09](architecture/02-vis-fe-interfaces.md), [requirements](architecture/03-vis-fe-requirements.md), the [project website](https://biodiversity-digital-twin.github.io/biodiversity-dt-webpages/) |

## 1. What the viewer is for

The ESDT answers three questions for Central Africa: **What Then** (past state, 2000–present), **What Now** (current forest structure, carbon, habitat and corridors) and **What Next** (forecasts to 2050, vegetation to 2100, under scenarios). It supports the PANGEA field campaign. A **What-If** line (SVI / EVDT model) is also listed on the team page.

Study area: DRC, Republic of the Congo, Cameroon, Gabon and Equatorial Guinea (roughly `[5.5, -13.5, 31.5, 13.1]` lon/lat).

The viewer has to show the nine project deliverables:

| # | Deliverable | Pillar | Owner | How it shows in the viewer |
|---|---|---|---|---|
| 1 | Forest structure time series (2017–present): canopy height, vertical structure, biomass | Observation | Maryland | time-enabled raster, What Then/Now |
| 2 | LCLUC time series (2000–present) | Observation | JPL | categorical raster, time-enabled |
| 3 | LCLUC driver stack: population, roads, hydrology, urban, night lights, protected areas, topography | Observation | MIT | reference rasters and vectors (VIZ-08) |
| 4 | Driver–LCLUC linkage models | Process | MIT | provenance, not a layer |
| 5 | Habitat suitability and corridors | Process | NCMNS | suitability raster with corridor vectors on top (VIZ-30) |
| 6 | ED2.2 vegetation demography (2017–2100) | Forecast | Maryland, Cornell | scenario × horizon raster, UQ |
| 7 | Driver forecasts (present–2050) | Forecast | MIT | scenario rasters |
| 8 | LCLUC forecasts (present–2050) | Forecast | MIT | scenario categorical rasters, compare with #2 |
| 9 | Forecast habitat suitability and corridors | Forecast | NCMNS | scenario compare with #5 |

Animal tracks (Movebank, forest elephants) were planned as **restricted**, with the public seeing only generalized products (F9, SEC-02). On 2026-12-19 the project chose to publish the full elephant tracks on the public site; D7 with the data owners is still open.

## 2. Proposal vs current direction

The project website shows the proposal design. The kickoff and the architecture review changed it.

| | Proposal (website) | Current direction (kickoff, review) |
|---|---|---|
| VIZ engine | ReactJS SPAs on the **Common Mapping Client (CMC)** + GeoServer | **MMGIS** reuse, digital thread, agentic AI, 2D/3D |
| FE | FastAPI on Azure Apps, Azure Maps for GIS queries | Portal behind an API Gateway (IF-VF-01), Assistant Service |
| Infrastructure | Azure: Blob / Planetary Computer, Functions, Batch, Databricks, ML | not fixed in the review; NFR-51 says "NASA Science Cloud" |
| Record | COG + NetCDF with kerchunk references (Zarr-compatible) | Zarr/COG, STAC, TiTiler, GeoServer, Data Query Service |

Consequences:
- Finding **F13** in the review ("CMC is undefined") is answered: CMC is JPL's Common Mapping Client. MMGIS-Lite takes its place here; whether any CMC parts are still wanted is a question for Marc.
- **Cloud is open.** The website says Azure, NFR-51 says NASA Science Cloud. The viewer is static files and does not care, but the gateway and tile URLs do. To settle with Brian.
- Kerchunk/NetCDF in Record means TiTiler may need a Zarr/kerchunk reader (titiler-xarray, or something similar). DR-REC-01 (COG with overviews or multiscale Zarr) still holds.

## 3. Requirements against what MMGIS-Lite has today

● there now, ◐ partial, ○ missing. Pilot (P) items come first.

| Req | Ph | Today | Gap / work |
|---|---|---|---|
| VIZ-01 2D rasters and vectors | P | ● MapLibre 5.24; STAC/TiTiler, GIBS WMTS, GeoServer WMS/WFS, PMTiles, baked filmstrips | point the STAC rows at the ESDT gateway (`/api/v1/tiles`) instead of `iss.czdt.smce.nasa.gov` |
| VIZ-02 3D globe, same layers | P | ● CesiumJS globe, layers draped ("CZDT layers in 3D"), Google photoreal tiles | photoreal tiles add little over rainforest canopy; check terrain and iPad memory (NFR-02) |
| VIZ-03 toggle, opacity, legend with units | P | ◐ toggle, opacity slider, legend stack; draw order follows activation | user reordering |
| VIZ-04 style from STAC `render`, colormaps | P | ● a collection opens on its `render` spec (assets, bidx, expression, rescale, colormap or classes, RGB); range, lin/log and a colormap picker (viridis, cividis, magma, inferno, plasma) | — |
| VIZ-05 values at a click | P | ● click-to-value (TiTiler point, decoded filmstrips, GIBS class or colour bin) | values for every visible layer at once, with units |
| VIZ-06 draw/upload AOI | P | ◐ bbox tool (Area panel) | polygons, GeoJSON/Shapefile/KML upload |
| VIZ-07 provenance panel | P | ● card per layer: collection link, product, model and version, runs, scenario, processing date, sources, providers, license, items drawn now | processing date per item needs the Record to publish it |
| VIZ-08 reference layers | P | ◐ WDPA, OSM roads/rivers/borders and labels, elevation, drivers (`data/reference.json`) | vector boundaries we can style and query, PANGEA sites, plots |
| VIZ-10 sensitivity label | P | ● public / restricted / unlabelled badge from `esdt:sensitivity` or `X-ESDT-Sensitivity`; generalization notice from `esdt:generalization` (proposed field) | enforcement is the gateway's (SEC-02); settle the generalization field with Record |
| VIZ-12 / IF-VF-05 Viz Control API | P | ● `window.vizController` (layers, view, time, play, state, image export, events); the agent bridge and permalinks use it; compare, charts, uncertainty and animation export are in `web/analysis.js` | remaining LayerSpec sources |
| VIZ-20 time slider from `cube:dimensions` | P | ● MMGIS-style Time UI, per-layer availability; a datacube's `values` or `extent`+`step` give the coverage, and prev/next/play walk its steps | — |
| VIZ-21 animation | P | ● play, step, rate | — |
| VIZ-22 AOI time series | P | ◐ time series at a clicked pixel | AOI reducer via Data Query Service (IF-VF-02c), units, UQ envelope |
| VIZ-23 past vs forecast on axes | F | ● forecast days told apart on the time bar | multi-year horizons (2030, 2050, 2100) instead of days |
| VIZ-25 scenario/horizon/run picker | F | ◐ Analysis panel: scenario buttons for forest carbon, from the `scenario` field of the reference rows | drive it from `esdt:scenario`, `esdt:horizon`, `esdt:model_run_id` |
| VIZ-26 swipe, side-by-side, difference | F | ○ | new |
| VIZ-28 UQ maps and bands | F | ○ | new |
| VIZ-30 suitability + corridors | P | ◐ raster + WFS overlay works | product styling |
| FE-05 permalinks | P | ● full `ViewState` in `#s=`, kept in the address bar; `?layer=`, `?t=` still read | `/api/v1/share` for states over 2 KB; access re-check needs the gateway |
| FE-07 embed | E | ● `?embed=1`, chrome-free; `postMessage` `setTime`/`setView`, `ready`/`timeChanged` | add PANGEA's origins to `EMBED_ORIGINS` |
| AST-01..03 Assistant | P (proto) | ◐ CZDT agent panel, LibreChat link, ADK agent with MCP tools | rebuild on the IF-VF-06 tools (`search_catalog`, `get_timeseries`, `show_layer`, …); show tool calls and STAC IDs |
| FE-02 roles, OIDC | P | ○ | not in a static page; needs the gateway |
| NFR-31 i18n, French | P/F | ○ | extract UI strings from the start |
| NFR-30 508 / WCAG 2.1 AA | F | ○ (not audited) | axe in CI |

## 4. What is CZDT-specific and goes

These parts of `web/index.html` serve CZDT only. They come out or are replaced by ESDT equivalents:

- Branding: title, `CZDT` mark, header subtitle, attribution footer.
- The `DATA` catalog constant (CZDT pgSTAC collections: SST, SWOT, PACE, ChesROMS, flood forecasts).
- Event backfills: Florence, Matthew, Katrina, Florence water-quality, Helene (with GFS wind), the nor'easter, and county exposure.
- Emergency: live hazard feeds (NWS alerts, MRMS radar, FEMA flood, tide gauges) and the NOAA stations popup.
- Water-quality questions, the ingest console's trace and stages, and the `open in LibreChat` link.
- `data/mission/coastalzone.json`. It is replaced by an ESDT mission mirror once an MMGIS instance exists (`sync/mission_sync.py --instance … --mission …`).
- `adk/`: the CZDT ingest agent. Kept for now as the pattern for the Assistant Service (F3), then replaced by IF-VF-06 tools.

These stay: the map/globe core, layer registry and tree, layer series, legend, click-to-value, point series, Time UI and availability, Area tool, embed mode, agent bridge, deep links, story tours, `sync/`, `contribute/` and the OKF bundle (to be renamed).

## 5. Proposed order of work

1. **Rebrand and re-center.** ✓ Done 2026-10-26. ESDT title and mark, map-first layout (the ingest console column is gone), study-area home view, What Then / Now / Next / If tabs, ESDT layer groups and search terms. CZDT data and event loaders are removed, and STAC, TiTiler and the MMGIS mission are opt-in per load (`?stac=`, `?titiler=`, `?mmgis=`, `?mission=`). The page loads with an empty catalog and no errors, in standalone and embed mode.
   *Still in the page, dormant:* lookup tables keyed by CZDT ids or variables (`VIZ`, `VMETA`, `TITLE`, `ID_TITLE`, `SCEN_*`, `NODATA`, `ZERO_ANCHORED`, the MUR and keep-up special cases), and the renderers for NOAA stations, county exposure and the emergency feeds. Nothing reaches them without CZDT ids; remove them as the ESDT products replace them.
2. **Reference layers and stand-ins.** ✓ Done 2026-10-27. Fifteen public layers in `data/reference.json`, written by `sync/reference_sync.py`:
   - **Forest:** GEDI L4B biomass and its standard error, GEDI L3 canopy height.
   - **Land cover:** MODIS IGBP land cover (annual), JRC TMF annual change (follows the time slider by year), Hansen GFC loss.
   - **Drivers:** GPW population, night lights, HBASE built-up, urban expansion to 2030.
   - **Reference:** WDPA, ASTER elevation, OSM reference features and labels.

   GIBS layers reuse the mission's GIBS path. The other sources are a new `xyz` row kind, an XYZ or WMS-bbox template with an optional `{year}`. Each row records the deliverable it stands in for.

   A click reads a GIBS layer's class, or for a continuous ramp its colour bin (`198–199 Mg/ha`); the other sources are pictures only. The script also fixes `mission_sync.build_palettes` for a multi-code class (IGBP water is `0,17`).

   *Not done:*
   - National boundaries come only as the OSM raster. GIBS has the DoS boundaries as vector tiles only, and the viewer does not style vector tiles yet.
   - GIBS's OSM reference tiles intermittently return HTTP 500 (an upstream problem).
3. **Viz Control API (IF-VF-05).** ✓ Done 2026-10-27. `window.vizController` in `web/index.html`, a façade over the page's own layer, time and camera code:
   - `addLayer`, `updateLayer`, `removeLayer`, `listLayers`, `setView` (2D/3D), `setTime` (instant, `[start, end)` or all time), `play`/`pause`, `getState`/`setState`, `exportImage`, and the events `ready`, `viewChanged`, `timeChanged`, `layerChanged`, `pointQueried`, `aoiDrawn`.
   - The agent bridge's `fly`, `layers` and `date` commands now call it.
   - `#s=` permalinks: the address bar follows the view, the rail's link button copies it, and a loaded `#s=` wins over `?layer=`/`?t=`.
   - Embed `postMessage` subset (`setTime`, `setView` in; `ready`, `timeChanged` out) for origins in `EMBED_ORIGINS`.

   Two additions to the contract, to settle with FE: a LayerSpec with only an `id` names a catalog row (the reference layers have no STAC source), and `showLayers(ids, {mode})` switches several at once, as `set_map_layers` does.

   *Not done:* `stac-item`, `features`, `vector-tiles` and `3dtiles` sources wait for step 4; GeoJSON layers draw in 2D only; `provenance` in the state is empty until layers carry `esdt:` fields.
4. **STAC-driven layers.** ✓ Done 2026-10-29. With `?stac=…&titiler=…` the tree is built from the catalog and each collection is read once (`stacMeta` in `web/index.html`):
   - **`render`** styles the tiles, the click value and the point series: assets, bands, expression, nodata, rescale, colormap name, an explicit colormap (drawn as classes), or RGB. TiTiler colormaps the page has no stops for are read from `/colorMaps/{name}` for the legend. The layer panel adds a colormap picker with CVD-safe ramps.
   - **`cube:dimensions`** gives the time coverage without enumerating items (`values`, or `extent` walked by `step`, so an annual layer covers its year). With a datacube layer on, prev/next and play walk its steps; in range mode the window becomes the step (a year for `P1Y`). Items with `start_datetime`/`end_datetime` and no `datetime` now count too.
   - **`esdt:`** decides the tab (`domain`) and the group (`product`, else title and keywords). Collections without the profile are listed only where they reach the study area.
   - **Provenance card** (ⓘ on the tree row or the legend entry), and `getState().provenance` names the items drawn now and their runs.
   - **Sensitivity badge** on the row, the legend and the card; restricted is red. A generalized product shows its notice under the legend title.
   - `web/mock-record.py` stands in for the Record: four NASA VEDA collections over Central Africa with made-up `esdt:` fields, datacube steps, a render spec and the sensitivity header. Tiles come from VEDA's TiTiler.

   *Not done:* `stac-item`, `features`, `vector-tiles` and `3dtiles` LayerSpec sources; a collection with several renders offers only the first (`default` if present); non-time datacube dimensions (scenario, ensemble) are shown on the card but drive nothing until step 5; VEDA answers some tile and item requests with 503, so the mock shows gaps.
5. **Full-release items.** Compare modes, charts, animation export, uncertainty and the scenario picker: done 2026-12-14 for the layers the viewer already has (`web/analysis.js`).
   *Not done:* driving them from `esdt:` fields of STAC layers; model spread for the carbon scenarios (the tiles hold only the model mean); band-style map uncertainty.

## 6. Open questions

- Is there an ESDT MMGIS instance planned, or is MMGIS-Lite the pilot viewer? The sync tooling assumes an MMGIS system of record.
- Which cloud (§2), and what gateway host and tile URLs to target?
- How to share code with MMGIS-Lite upstream: a fork that diverges, or a common core with each mission's parts as config?
