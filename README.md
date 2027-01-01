# BDDT Viz — Biodiversity Digital Twin viewer

The map viewer for the **Earth System Digital Twin (ESDT) for Central Africa Carbon and
Biodiversity Corridors** (JPL, PI Seungwon Lee, [project site](https://biodiversity-digital-twin.github.io/biodiversity-dt-webpages/)).
It holds both the Visualization and the Front-End subsystems: one portal with the map,
discovery, workflows, workspace and the Assistant. It shows What Then, What Now and What Next maps of forest structure, carbon,
land cover, habitat suitability and corridors across the DRC, Republic of the Congo,
Cameroon, Gabon and Equatorial Guinea, in support of the PANGEA field campaign.

It starts from MMGIS-Lite, the agent-driven map built for the Coastal Zone Digital Twin (CZDT) and
modelled on [NASA-AMMOS/MMGIS](https://github.com/NASA-AMMOS/MMGIS); this repo keeps its history. The page now opens on the
study area with What Then / Now / Next / If tabs. Until the ESDT Record publishes, its tree holds
public reference layers that stand in for the project's products (GEDI biomass and canopy height,
MODIS land cover, JRC TMF, Hansen forest loss, the driver layers, WDPA protected areas). [docs/BDDT-ADAPTATION.md](docs/BDDT-ADAPTATION.md) says what stays, what
goes, and the order of work.

**Live viewer:** https://biodiversity-digital-twin.github.io/bddt-viz/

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
| `web/` | the map (`index.html`), a range-capable dev server (`serve-local.py`) and a mock ESDT Record (`mock-record.py`) |
| `copilot/` | the BDDT Assistant server: `POST /copilot` answered by Claude on Bedrock over this repo's data, plus the static map ([below](#bddt-assistant)) |
| `adk/` | Google ADK agent that drives ingest and the map through MCP tools (CZDT; pattern for the Assistant Service) ([adk/ADK.md](adk/ADK.md)) |
| `okf/` | OKF knowledge: `bundle/mmgis-lite/` describes this map for agents (layers, interfaces, known failures) |
| `sync/` | `reference_sync.py` writes the reference layers; `mission_sync.py` mirrors an MMGIS mission's config; `upstream_watch.py` reports each MMGIS release |
| `contribute/` | features to give back to MMGIS core or MMGIS plugins: [backlog](contribute/BACKLOG.md) and specs |
| `data/reference.json` | the reference layers (written by `sync/reference_sync.py`) |
| `data/mission/` | sample mission mirror (CZDT CoastalZone, until an ESDT mission exists) |
| `docs/` | the documents above |

Clone:

```bash
git clone https://github.com/Biodiversity-Digital-Twin/bddt-viz.git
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
| `stac=<STAC API>` + `titiler=<TiTiler>` | a STAC catalog and its tiler (IF-VF-02). Any pgSTAC + titiler-pgstac pair works as a stand-in until the ESDT Record exists (see [STAC layers](#stac-layers)) |
| `mmgis=<instance>` + `mission=<Name>` | an MMGIS mission's layer tree, over the mirror in `data/mission/<name>.json` |
| `eph=<store>` / `bridge=<agent>` | layers an agent made on demand, and the agent bridge |
| `layer=<id>[,…]` (+ `t=<day>`) | layers to switch on at load, and the day to show |
| `ref=0` | leave out the reference layers |
| `#s=<ViewState>` | the full view: layers, styles, time, camera (see below). Wins over `layer` and `t` |
| `copilot=<server>` | the BDDT Assistant server, when it is not the page's own origin |

`?embed=1` gives the chrome-free map used inside a chat; see
[the agent bridge](okf/bundle/mmgis-lite/interfaces/agent-bridge.md) for how an agent drives it.

## Tests

Browser tests cover loading, the Layers panel and its resizing, switching layers, permalinks, the
time rows, control labels and text contrast. Outside tile servers are stubbed, so they need only
unpkg and jsDelivr. CI runs them on every push to main and every pull request. Use the pinned
Playwright: an older one's Chromium may never finish loading the map on software WebGL.

```bash
pip install -r tests/requirements.txt && playwright install chromium
python -m pytest tests -q
```

## BDDT Assistant

The robot in the left rail opens a chat window. Type, press the mic to say one question, or
press the voice button for a hands-free conversation (listen, answer, speak, listen; say
"stop" to end). Voice uses the browser's Web Speech API: Chrome, Edge or Safari, over https or
localhost.

Without a server it answers from a built-in command router: show or hide layers, fly to a
place, set the date, 2D/3D, theme and the guided tour. With `copilot/bddt_copilot.py` it asks
Claude (Opus 5.5 on Amazon Bedrock), which reads `data/reference.json`, the tracking files and
the tours, and moves the map with its answer:

```bash
python3 -m venv copilot/.venv && copilot/.venv/bin/pip install "anthropic[bedrock]"
copilot/.venv/bin/python copilot/bddt_copilot.py      # then open http://localhost:8765/web/index.html
copilot/.venv/bin/python copilot/bddt_copilot.py --ask "Which animals reach the Congo forests?"
```

It serves the map too, so the page finds `/copilot` on its own origin. Settings are in the
module docstring.

### With your own key: Anthropic or Amazon Bedrock (GitHub Pages)

A static host such as GitHub Pages has no `/copilot`, so there a visitor can bring their own
key instead. The page then runs the same loop itself, with the same system prompt, tools and
limits (`data/copilot/spec.json`, which the server reads too), and calls Claude straight from
the browser. The key's prefix tells the page whose it is:

| Key | Starts with | Sent to |
|---|---|---|
| [Anthropic API key](https://platform.claude.com/settings/keys) | `sk-ant-` | `api.anthropic.com` |
| [Amazon Bedrock API key](https://console.aws.amazon.com/bedrock/home#/api-keys), short- or long-term | `bedrock-api-key-` or `ABSK` | `bedrock-runtime.<region>.amazonaws.com` (InvokeModel; the `us.`, `eu.` or `au.` profile for a region there, else `global.`) |

AWS access keys (`AKIA…`) do not work here.

1. Create a dedicated key and delete it when you are done. For Anthropic, use a workspace with a
   spend limit. For Bedrock, a short-term key is safest, and it works only in the region it was made in.
2. Open the Assistant and press the key button in its header. Paste the key, pick a model
   (Claude Sonnet 5.5 by default; Opus 5.5, Haiku 5.5 and Sonnet 5 are offered — on Bedrock, Sonnet 5 needs no access request; requests go through a cross-Region profile that stays in the region's geography (US, EU, Australia) where there is one), and for Bedrock the AWS
   region, then press Save. Save checks the key before keeping it: a free model lookup for an Anthropic key, a one-token reply for a Bedrock key (Bedrock has no model lookup or token counting).
3. Ask away. Answers are billed to the key's Anthropic or AWS account.

The key is kept in this tab's `sessionStorage`, or in `localStorage` if "Remember on this
device" is ticked, and is sent only to its own provider. It is never read from or put in a
URL. "Forget key" removes it. A BDDT server, when the page has one, answers first. Without a
key the built-in command router answers, as before.

## STAC layers

With `?stac=` and `?titiler=` the tree lists the catalog's collections, and each one is drawn
the way its metadata says (02 §3.d, §4):

| metadata | what the map does with it |
|---|---|
| `renders` (render extension) | assets, bands, expression, rescale, colormap or classes, RGB. The layer panel can change the range, lin/log and the colormap |
| `cube:dimensions` time | the layer's dates without listing its items; prev/next and play step through them |
| `esdt:domain`, `esdt:product` | the What Then / Now / Next / If tab and the group |
| `esdt:model`, `model_run_id`, `scenario`, `source_datasets`, ... | the provenance card (ⓘ on the row or in the legend) and `getState().provenance` |
| `esdt:sensitivity`, `X-ESDT-Sensitivity` | the public / restricted badge; `esdt:generalization` adds a notice |

A catalog without the `esdt:` profile is listed only where its collections reach the study area.
Until the Record exists, `web/mock-record.py` serves four NASA VEDA collections with made-up
ESDT fields:

```bash
python3 web/mock-record.py 8766 &
python3 web/serve-local.py 8765
# http://localhost:8765/web/index.html?stac=http://localhost:8766/stac&titiler=https://openveda.cloud/api/raster
```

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
| compare | `setCompare({mode:'swipe'\|'side-by-side'\|'difference', left, right, rightYear?})`, `setCompare(null)`. Both layers must be on. Difference (right minus left) needs layers with values: forest carbon, ED v3, canopy gaps. In the Analysis panel, Compare also offers each scenario family's pairs (left \| right, with Swap) and switches the chosen layers on |
| charts | `openChart({kind:'timeseries'\|'histogram'\|'scenario-bars', layers, geometry, reducer?, showUncertainty?, year?})` returns the numbers; `closeChart(id)` |
| scenario (an addition) | `setScenario('ref_carbon','ssp585')`; families and keys are the `scenario` field in `data/reference.json` |
| uncertainty | `updateLayer(id,{uncertainty:{mode:'none'\|'opacity'\|'hatch'\|'side-by-side'}})`, for GEDI biomass and GEDI canopy height |
| export | `exportImage({width,height,includeLegend})`, `exportAnimation({format:'gif'\|'mp4', time:{start,end}, stepMs})`; MP4 where the browser can record it |
| not yet (throws `{code:'not_implemented'}`) | layer sources other than `stac-collection` and `geojson` |

The chart icon in the left rail opens the same tools as a panel (`web/analysis.js`, `web/gif.js`). Two things to know when reading a chart:

- Samples that are compared (years, scenarios) use only the cells they all have. Forest carbon blanks cells that fall to about zero, so an average over each year's own cells would jump by about 10% at 2025 with no real change.
- The band is the 5th to 95th percentile of the cells in the area, that is how much places differ. It is not model uncertainty; the emulator runs have no per-model spread in the tiles yet.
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
| Reference | protected areas (WDPA), elevation (ASTER GDEM; Copernicus DEM GLO-30, hillshaded), OSM roads/rivers/borders and place names | Protected Planet, GIBS, Mapterhorn |

A click on a GIBS layer reads its pixel back through the published colormap: a class for land
cover, a bin for the continuous ramps (e.g. `198–199 Mg/ha`). JRC TMF is read the same way
from a small WMS image. For the yearly class layers (JRC TMF, MODIS IGBP) the popup's
**Time series** button shows the class at that pixel for each year in the time bar's range
(every year when it shows all time), e.g. `1990–2012 Undisturbed`, `2013–2025 Degraded forest`.
WDPA and Hansen loss are pictures only. The Copernicus DEM click reads the elevation in metres.

**Forest change (JRC TMF)** has five sublayers next to the annual change map, all following
the time bar:

| sublayer | shows |
|---|---|
| Deforestation by year | pixels first deforested inside the time window, darker = more recent (a click names the year) |
| Degradation by year | the same for first degradation |
| Forest regrowth | the AnnualChange regrowth class in the bar's year |
| Recent disturbance hotspots | share of each ~5 km cell deforested or degraded in the 3 years to the bar's year |
| Forest at the disturbance frontier | forest still standing in that year within 1 km of that recent disturbance |

The last two answer "where to focus". The browser derives them from JRC's `DeforestationYear`,
`DegradationYear` and `AnnualChange_{year}` WMS tiles (the `tmfx://` protocol in
`web/index.html`). The year-per-colour table is in `sync/reference_sync.py`.

**When JRC's WMS is down** (as in late December 2026), the first failed request switches all six
TMF layers to BDDT's own copy in `data/tmf/` for the rest of the session, with a notice. It's
TMF v1_2025 in JRC's colours, one PMTiles archive per WMS layer (112 MB): z8 (~600 m) over
0–40°E, 10°S–10°N, and z11–z12 over the tour's three areas, so the tour's figures read the same.
`sync/tmf_mirror.py` builds it from the TMF staged on gattaca2, reprojected there by a Slurm job
(`sync/tmf_warp.sbatch`).

To change the list, edit the tables in `sync/reference_sync.py` and run it; it checks
every GIBS layer against the capabilities document and writes the file:

```bash
pip install -r sync/requirements.txt   # once: defusedxml, for parsing the fetched GIBS XML safely
python3 sync/reference_sync.py
```

### Where the data comes from

Nothing in this repo holds imagery. `data/reference.json` is a catalogue only: for each layer,
its tile URL, name, group, legend, unit and years. `sync/reference_sync.py` writes it, checking
GIBS's capabilities document when it runs, not when the page loads. At runtime the browser
fetches each layer's tiles **directly from its provider** as the map pans and zooms:

| server | layers | how it is drawn |
|---|---|---|
| NASA GIBS (WMTS) | the 12 GEDI, MODIS, GPW, VIIRS, HBASE, urban expansion, ASTER GDEM and OSM rows | pre-coloured tiles, drawn as delivered |
| UNEP-WCMC ArcGIS | protected areas (WDPA) | pre-coloured tiles |
| Google Cloud Storage (Hansen/UMD) | tree cover loss | pre-coloured tiles |
| EC JRC WMS | the 6 TMF layers | annual change and regrowth drawn as delivered with classes keyed out (`keyout://`); the other four recoloured in the browser for the time bar's year (`tmfx://`) |
| Mapterhorn | Copernicus DEM GLO-30 (z12 max, ~20 m/px at the equator) | tiles hold metres, not colours: tinted and hillshaded in the browser (`demx://`); sea (0 m) left clear |

The basemap (Esri imagery) and the Globe view's terrain (AWS Terrain Tiles) are external too.
GIBS does not publish Copernicus DEM (its elevation layers are ASTER GDEM, SRTM and GEDI L3),
which is why that row comes from Mapterhorn.

A click on the map is one more small request to the same server for the value at that point.
So every layer depends on its server being up: when one is slow or down, that layer is slow
or empty and the rest are unaffected.

The viewer can also draw layers that are not third-party tiles: PNG filmstrips and PMTiles
archives served next to the page, and a STAC catalogue rendered by TiTiler (`?stac=…&titiler=…`,
see [STAC layers](#stac-layers)). None is configured in this copy. That STAC + TiTiler route is
the planned one for the ESDT products, and for our own copies of public data such as the full
30 m CopDEM.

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
gitignored and written by the host. On GitHub Pages the deploy workflow
(`.github/workflows/pages.yml`) writes it from the `CESIUM_ION_TOKEN` repo secret; the token is
then public in the served file, so it is limited in Cesium ion to `assets:read` and this site's URL. The Assistant server reads `AWS_BEARER_TOKEN_BEDROCK` from
`.env.bedrock` (gitignored, `.env*`); the token stays on the server. The published site holds no
LLM credential: a visitor's own Anthropic or Amazon Bedrock key stays in their browser
([above](#with-your-own-anthropic-api-key-github-pages)).

## Contributing and license

See [CONTRIBUTING.md](CONTRIBUTING.md) and [GOVERNANCE.md](GOVERNANCE.md). Issues and pull
requests go to https://github.com/Biodiversity-Digital-Twin/bddt-viz. Licensed under the terms
in [LICENSE.txt](LICENSE.txt) (Copyright 2026, California Institute of Technology).
