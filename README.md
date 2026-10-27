# Biodiversity Digital Twin — MMGIS-Lite

The map viewer for the **Earth System Digital Twin (ESDT) for Central Africa Carbon and
Biodiversity Corridors** (JPL, PI Seungwon Lee, [project site](https://github.jpl.nasa.gov/pages/seungwon/biodiversity-dt-webpages/index.html)).
It holds both the Visualization and the Front-End subsystems: one portal with the map,
discovery, workflows, workspace and the Assistant. It shows What Then, What Now and What Next maps of forest structure, carbon,
land cover, habitat suitability and corridors across the DRC, Republic of the Congo,
Cameroon, Gabon and Equatorial Guinea, in support of the PANGEA field campaign.

It starts from [MMGIS-Lite](https://github.jpl.nasa.gov/kyun/MMGIS-Lite), the agent-driven map
built for the Coastal Zone Digital Twin (CZDT), whose history this repo keeps. The page now opens on the
study area with What Then / Now / Next / If tabs; it has no layers of its own until the ESDT
Record publishes. [docs/BDDT-ADAPTATION.md](docs/BDDT-ADAPTATION.md) says what stays, what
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
| `sync/` | learning from MMGIS: `mission_sync.py` mirrors a mission's config, `upstream_watch.py` reports each upstream release |
| `contribute/` | features to give back to MMGIS core or MMGIS plugins: [backlog](contribute/BACKLOG.md) and specs |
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
| `layer=<id>[,…]` | layers to switch on at load |

`?embed=1` gives the chrome-free map used inside a chat; see
[the agent bridge](okf/bundle/mmgis-lite/interfaces/agent-bridge.md) for how an agent drives it.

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
