# Biodiversity Digital Twin — MMGIS-Lite

The map viewer for the **Earth System Digital Twin (ESDT) for Central Africa Carbon and
Biodiversity Corridors** (JPL, PI Seungwon Lee, [project site](https://github.jpl.nasa.gov/pages/seungwon/biodiversity-dt-webpages/index.html)).
It holds both the Visualization and the Front-End subsystems: one portal with the map,
discovery, workflows, workspace and the Assistant. It shows What Then, What Now and What Next maps of forest structure, carbon,
land cover, habitat suitability and corridors across the DRC, Republic of the Congo,
Cameroon, Gabon and Equatorial Guinea, in support of the PANGEA field campaign.

It starts from [MMGIS-Lite](https://github.jpl.nasa.gov/kyun/MMGIS-Lite), the agent-driven map
built for the Coastal Zone Digital Twin (CZDT), whose history this repo keeps. The page now opens on the
study area with What Then / Now / Next / If tabs. Until the ESDT Record publishes, its tree holds
public reference layers that stand in for the project's products (GEDI biomass and canopy height,
MODIS land cover, JRC TMF, Hansen forest loss, the driver layers, WDPA protected areas). [docs/BDDT-ADAPTATION.md](docs/BDDT-ADAPTATION.md) says what stays, what
goes, and the order of work.

## Documents

| doc | what |
|---|---|
| [docs/BDDT-ADAPTATION.md](docs/BDDT-ADAPTATION.md) | purpose, deliverables to show, requirements vs what exists, CZDT parts to remove, plan |
| [docs/architecture/01-architecture-review.md](docs/architecture/01-architecture-review.md) | VIZ/FE review of the ESDT architecture, findings F1–F16, decisions D1–D10 |
| [docs/architecture/02-vis-fe-interfaces.md](docs/architecture/02-vis-fe-interfaces.md) | interfaces IF-VF-01..09, incl. the Viz Control API (IF-VF-05) |
| [docs/architecture/03-vis-fe-requirements.md](docs/architecture/03-vis-fe-requirements.md) | VIZ, FE, Assistant, security and non-functional requirements |
| [docs/MMGIS-vs-MapLibre.md](docs/MMGIS-vs-MapLibre.md) | why the page draws with MapLibre + Cesium and how it tracks MMGIS |

## Layout

| path | what |
|---|---|
| `web/` | the map (`index.html`) and a range-capable dev server (`serve-local.py`) |
| `adk/` | Google ADK agent that drives ingest and the map through MCP tools (CZDT; pattern for the Assistant Service) ([adk/ADK.md](adk/ADK.md)) |
| `okf/` | [OKF](okf/czdt-okf/README.md) knowledge: `bundle/mmgis-lite/` describes this map for agents; `czdt-okf/` (submodule) holds the OKF tools |
| `sync/` | `reference_sync.py` writes the reference layers; `mission_sync.py` mirrors an MMGIS mission's config; `upstream_watch.py` reports each MMGIS release |
| `contribute/` | features to give back to MMGIS core or MMGIS plugins: [backlog](contribute/BACKLOG.md) and specs |
| `data/reference.json` | the reference layers (written by `sync/reference_sync.py`) |
| `data/mission/` | sample mission mirror (CZDT CoastalZone, until an ESDT mission exists) |
| `docs/` | the documents above |

Clone with the submodule:

```bash
git clone --recurse-submodules https://github.jpl.nasa.gov/Biodiversity-Digital-Twin/biodiversity-digital-twin-mmgis-lite.git
```

## Run the map

The page reads `data/...` relative to its own URL, so serve it from a directory that has both
the page and the data. Use a server that supports HTTP range requests, or PMTiles layers stay
blank:

```bash
python3 web/serve-local.py 8000        # then open http://localhost:8000/web/index.html
```

Where the layers come from, per load (all optional):

| param | source |
|---|---|
| `stac=<STAC API>` + `titiler=<TiTiler>` | a STAC catalog and its tiler (IF-VF-02). Any pgSTAC + titiler-pgstac pair works as a stand-in until the ESDT Record exists |
| `mmgis=<instance>` + `mission=<Name>` | an MMGIS mission's layer tree, over the mirror in `data/mission/<name>.json` |
| `eph=<store>` / `bridge=<agent>` | layers an agent made on demand, and the agent bridge |
| `layer=<id>[,…]` (+ `t=<day>`) | layers to switch on at load, and the day to show |
| `ref=0` | leave out the reference layers |
| `#s=<ViewState>` | the full view: layers, styles, time, camera (see below). Wins over `layer` and `t` |

`?embed=1` gives the chrome-free map used inside a chat; see
[the agent bridge](okf/bundle/mmgis-lite/interfaces/agent-bridge.md) for how an agent drives it.

## Viz Control API

`window.vizController` is the one way anything outside the map changes it (IF-VF-05,
[contract](docs/architecture/02-vis-fe-interfaces.md#7-if-vf-05--viz-control-api-in-browser)).
The agent bridge, permalinks and embedding pages go through it too.

```js
await vizController.ready;
await vizController.addLayer({id: 'ref_tmf_annual_change'});
await vizController.addLayer({id: 'gibs_GEDI_ISS_L4B_Aboveground_Biomass_Density_Mean_201904_202303', style: {opacity: 0.5}});
vizController.setTime({instant: '2005-06-01'});            // or {start, end}, [start, end); null = all time
await vizController.setView({center: [16, -1], zoom: 6});  // mode: '2d' | '3d'; duration in s (0 jumps)
vizController.on('pointQueried', e => console.log(e.values));
const state = vizController.getState();                    // ViewState → setState(state) restores it
```

| | |
|---|---|
| works | `addLayer` / `updateLayer` / `removeLayer` / `listLayers`, `setView`, `setTime`, `play` / `pause`, `getState` / `setState`, `exportImage`, `on` with `ready`, `viewChanged`, `timeChanged`, `layerChanged`, `pointQueried`, `aoiDrawn` |
| not yet (throws `{code:'not_implemented'}`) | `setCompare`, `openChart` / `closeChart`, `exportAnimation`, `exportImage({includeLegend})`; layer sources other than `stac-collection` and `geojson` |
| additions | a LayerSpec with an `id` and no `source` names a catalog row (reference layers, mission rows); `showLayers(ids, {mode: 'add' \| 'replace' \| 'remove'})`; `permalink()`; `ready` (a promise) |

**Permalinks.** The address bar keeps `#s=<base64url(ViewState)>` up to date, and the link
button in the rail copies it. A state over 2 KB has no fragment until `/api/v1/share` exists.

**Embedding.** A parent page on an allowed origin (`EMBED_ORIGINS` in the page; only the
page's own origin for now) may send `{type:'viz', id, op:'setTime'|'setView', args}` and gets
`{type:'viz', id, ok, error?}` back. It hears `ready` and `timeChanged` as
`{type:'viz', event, payload}`. Nothing else is open to it.

## Reference layers

`data/reference.json` lists public layers that stand in for the ESDT deliverables until the
Record publishes. Each row names the deliverable it stands in for (hover the row in the tree).

| group | layers | source |
|---|---|---|
| Forest | aboveground biomass density and its standard error (GEDI L4B), canopy height (GEDI L3), 2019–2023 | NASA GIBS |
| Land cover | MODIS IGBP land cover 2001–2024, JRC TMF annual change 1990–2025, Hansen tree cover loss 2001–2024 | GIBS, JRC WMS, Hansen GFC tiles |
| Drivers | population 2000 and 2020 (GPW v4), night lights 2016, built-up extent 2010, urban expansion to 2030 | GIBS (SEDAC, VIIRS) |
| Reference | protected areas (WDPA), elevation (ASTER GDEM), OSM roads/rivers/borders and place names | Protected Planet, GIBS |

A click on a GIBS layer reads its pixel back through the published colormap: a class for land
cover, a bin for the continuous ramps (e.g. `198–199 Mg/ha`). JRC TMF is read the same way
from a small WMS image. For the yearly class layers (JRC TMF, MODIS IGBP) the popup's
**Time series** button shows the class at that pixel for each year in the time bar's range
(every year when it shows all time), e.g. `1990–2012 Undisturbed`, `2013–2025 Degraded forest`.
WDPA and Hansen loss are pictures only. To change the list, edit the tables in `sync/reference_sync.py` and run it; it checks
every GIBS layer against the capabilities document and writes the file:

```bash
pip install -r sync/requirements.txt   # once: defusedxml, for parsing the fetched GIBS XML safely
python3 sync/reference_sync.py
```

## Learn from MMGIS

```bash
# mirror a mission's layer tree into ./data/mission/<mission>.json and print the drift
python3 sync/mission_sync.py --instance https://host --mission Name

# what changed upstream since the last review
python3 sync/upstream_watch.py               # writes sync/reports/<date>-<from>..<to>.md
python3 sync/upstream_watch.py --mark-reviewed   # after deciding adopt / skip / contribute
```

`upstream_watch.py` follows `NASA-AMMOS/MMGIS` `development`. The last reviewed commit is
recorded in `sync/upstream.json`. Set `GITHUB_TOKEN` to lift the API rate limit.

## Give back to MMGIS

See [contribute/README.md](contribute/README.md). Since MMGIS 5.4, layer types and tools
are plugins (`plugins/<container>/<kind>/<Name>/plugin.json`), so most contributions are
plugins, and core changes are reserved for existing surfaces such as `QueryURL` and `mmgisAPI`.

## Secrets

None are committed. The ADK agent reads `CZDT_MCP_URL` / `CZDT_LITELLM_*` from the
environment, and the 3D view reads a Cesium ion token from `web/cesium-token.js`, which is
gitignored and written by the host.
