# MMGIS-Lite

A lightweight, agent-driven map that mirrors an [MMGIS](https://github.com/NASA-AMMOS/MMGIS)
mission, plus the tooling to keep it in step with MMGIS and to hand its features back.

MMGIS is the system of record; MMGIS-Lite is the agent's lightweight view onto it. It is a
single static page (MapLibre GL JS + CesiumJS, no build step, no server of its own) that an AI
agent can open inside a chat and drive. It came out of the
[CZDT agent demo](https://github.jpl.nasa.gov/kyun/czdt-agent-demo), which carries this repo
as a submodule; the history of every file here goes back to its first commit there.

## Layout

| path | what |
|---|---|
| `web/` | the map (`index.html`) and a range-capable dev server (`serve-local.py`) |
| `adk/` | Google ADK agent that drives ingest and the map through MCP tools, exposable over A2A ([adk/ADK.md](adk/ADK.md)) |
| `okf/` | [OKF](okf/czdt-okf/README.md) knowledge: `bundle/mmgis-lite/` describes this map for agents; `czdt-okf/` (submodule) holds the OKF tools and the CZDT ingest bundle |
| `sync/` | learning from MMGIS: `mission_sync.py` mirrors a mission's config, `upstream_watch.py` reports each upstream release |
| `contribute/` | features to give back to MMGIS core or MMGIS plugins: [backlog](contribute/BACKLOG.md) and specs |
| `data/mission/` | sample mission mirror (CZDT CoastalZone) |
| `docs/` | design notes, e.g. [MMGIS vs MapLibre](docs/MMGIS-vs-MapLibre.md) |

Clone with the submodule:

```bash
git clone --recurse-submodules https://github.jpl.nasa.gov/kyun/MMGIS-Lite.git
```

## Run the map

The page reads `data/...` relative to its own URL, so serve it from a directory that has both
the page and the data. In a host repo that carries MMGIS-Lite as a submodule, that is the
host's root. Use a server that supports HTTP range requests, or PMTiles layers stay blank:

```bash
python3 web/serve-local.py 8000
```

`?embed=1` gives the chrome-free map used inside a chat; see
[the agent bridge](okf/bundle/mmgis-lite/interfaces/agent-bridge.md) for how an agent drives it.

## Learn from MMGIS

```bash
# mirror a mission's layer tree into ./data/mission/<mission>.json and print the drift
python3 sync/mission_sync.py                                  # CZDT CoastalZone
python3 sync/mission_sync.py --instance https://host --mission Name

# what changed upstream since the last review
python3 sync/upstream_watch.py               # writes sync/reports/<date>-<from>..<to>.md
python3 sync/upstream_watch.py --mark-reviewed   # after deciding adopt / skip / contribute
```

`upstream_watch.py` follows `NASA-AMMOS/MMGIS` `development`. Upstream versions such as
`5.4.6-20261020` live in `package.json`, and only some releases are tagged. The last reviewed
commit is recorded in `sync/upstream.json`. Set `GITHUB_TOKEN` to lift the API rate limit.

## Give back to MMGIS

See [contribute/README.md](contribute/README.md). Since MMGIS 5.4, layer types and tools
are plugins (`plugins/<container>/<kind>/<Name>/plugin.json`), so most contributions are
plugins, and core changes are reserved for existing surfaces such as `QueryURL` and `mmgisAPI`.

## Knowledge bundle

```bash
python3 okf/czdt-okf/tools/okf_validate.py --strict okf/bundle/mmgis-lite
python3 okf/czdt-okf/tools/okf_graph.py okf/bundle/mmgis-lite --out okf/graph
```

Every concept is `status: draft` until a maintainer reviews it and adds a `verified` entry.

## Secrets

None are committed. The ADK agent reads `CZDT_MCP_URL` / `CZDT_LITELLM_*` from the
environment, and the 3D view reads a Cesium ion token from `web/cesium-token.js`, which is gitignored and written by the host.
