# MMGIS interface vs. this demo's MapLibre stack

Two ways to put a CZDT layer on a map. The **production** stack is
MMGIS → TiTiler → pgSTAC/COG (see `UNDER-THE-HOOD.md` §3–7). **This demo's** map
is MapLibre GL JS reading pre-rendered **PMTiles / filmstrip PNGs** as static
files — no tile server at all (§6, §12).

> **Since this was written, the demo stopped being purely static.** The table below is
> still the right comparison of the two *rendering models*, but the console now also reads
> the production stack live — pgSTAC's 74 collections through TiTiler — pulls real NASA data
> on demand into memory (`ingest_ephemeral`, `ingest_dswx`), and **mirrors the MMGIS
> CoastalZone mission's own layer tree**: its GIBS WMTS and GeoServer layers, its grouping,
> its colormaps. So the honest current statement is not "no tile server" but "no tile server
> *required* — pre-baked frames still work with everything down, and the live paths are
> additive". What is mirrored, and which of those layers can answer a question about a
> number, is in `MCP-SERVER.md` (*The CoastalZone mission: three kinds of layer*).

---

## Side-by-side

| Dimension | **MMGIS interface** (production CZDT) | **This demo — MapLibre GL + PMTiles/PNG** |
|---|---|---|
| **Map engine** | MMGIS (AMMOS-funded, Leaflet/Cesium-based front end) | MapLibre GL JS — a single `index.html` |
| **Tile server** | **TiTiler required** — renders PNG tiles on request from COGs | **None.** Tiles/frames are pre-baked; browser fetches static files |
| **Rendering model** | Dynamic: TiTiler reads COG byte-ranges, applies colormap/range **per request** | Static: PMTiles hold **pre-coloured WebP** tiles; PNG filmstrips are colour-mapped **in the browser** |
| **Catalog / index** | **pgSTAC** mosaic + search hash; TiTiler queries it | None needed — a small `manifest.json` lists frames |
| **What the browser gets** | Live PNG tiles from a running service | One PMTiles archive per composite (HTTP range reads) or one filmstrip PNG (~100 KB for 2 months of daily 4 km) |
| **Auth on write/publish** | **Keycloak** (MMGIS config) + Earthdata on ingest | None — commit a file / push to static host |
| **Runtime services to keep alive** | TiTiler, pgSTAC/Postgres, GeoServer, MMGIS server, Keycloak | **Zero.** Any static host (GitHub Pages, S3) |
| **Adding a new date to a layer** | Ingest → COG per timestep → STAC items in pgSTAC → register TiTiler mosaic → publish MMGIS layer (multi-service, Keycloak-gated) | Crawler quantizes + **appends the new frame** to the PMTiles/PNG and updates `manifest.json` — one artifact, one commit |
| **Time animation** | Server-side time dimension via mosaics | Client flips through frames already in the archive |
| **On-demand / what-if run UI** | ✅ Planned strength — submit model runs, poll status, surface new dynamic layers | ❌ Not present (read-only viewer) |
| **Feature tools (SAM3), 3D (Cesium/deck.gl), layer grouping** | ✅ Roadmap capabilities | ❌ Basemap + raster frames only |
| **Multi-mission / maintenance** | Maintained separately across many missions → sustainable | Self-contained demo; you own it |
| **Failure mode** | Any service down → layer unavailable | CDN/host down only; otherwise nothing to break |

### The three questions this answers directly

- **No TiTiler?** Correct — the demo eliminates it. Because tiles are
  pre-coloured (PMTiles) or colour-mapped in-browser (PNG), there's no
  per-request rendering service, and therefore also **no pgSTAC and no Keycloak**
  on the read path.
- **Other interface?** Yes — MapLibre GL JS replaces the whole MMGIS front end.
  The trade is simplicity for capability: you lose MMGIS's on-demand-run UI,
  SAM3 segmentation, Cesium 3D, and shared/curated layer config.
- **Much simpler date updates?** Yes. Production is a 5-service dance
  (COG → STAC → TiTiler mosaic → MMGIS publish, Keycloak-gated). The demo is
  **append one frame + edit `manifest.json` + commit** — the crawler already
  does the "ask before fetching / fetch only the gap / dedup / retain by date"
  logic (`UNDER-THE-HOOD.md` §8).

---

## Pros and cons

### MMGIS + TiTiler + pgSTAC (production stack)

**Pros**

- **Dynamic rendering** — colormap and value range applied per request, so you
  can restyle a layer without re-baking anything.
- **Interactive capability** — the only path that supports on-demand/what-if run
  submission, status polling, SAM3 feature ID, Cesium 3D, curated layer grouping.
- **Sustainably maintained** — MMGIS is AMMOS-funded and used across many
  missions; you inherit fixes rather than owning them.
- **Full-resolution science access** — TiTiler reads COG byte-ranges, so there's
  no pre-quantization loss; users can query actual pixel values.
- **Provenance-rich** — every layer is a STAC item with a recoverable history in
  pgSTAC.

**Cons**

- **Many moving parts** — TiTiler, pgSTAC/Postgres, GeoServer, Keycloak, MMGIS
  server all have to stay alive; any one down = layer unavailable.
- **Heavy update path** — a new date means COG → STAC items → register mosaic →
  publish MMGIS layer, gated by Keycloak.
- **Ops cost** — running tile-rendering + a database is real infrastructure and
  money.
- **Bus-factor risk already realized** — production layers served from personal
  dev workspaces, and the prior front end became unsustainable when its
  developers left.

### MapLibre + PMTiles/PNG (this demo)

**Pros**

- **Zero backend** — static files on any host (GitHub Pages, S3); nothing to keep
  running, nothing to break but the CDN.
- **Trivial updates** — append one frame + edit `manifest.json` + commit. The
  crawler already handles fetch-the-gap/dedup/retain-by-date.
- **Cheap and fast** — pre-coloured tiles, ~100 KB for two months of daily 4 km
  data; one request per frame.
- **No auth on the read path** — no Keycloak, no pgSTAC, no Earthdata for viewers.
- **Self-contained and demonstrable** — one `index.html`, easy to reason about
  and hand off.

**Cons**

- **Read-only** — no on-demand runs, no what-if UI, no SAM3, no 3D. It verifies;
  it doesn't execute.
- **Styling is baked in** — changing colormap/range means re-rendering the tiles,
  not a request parameter.
- **Lossy for science** — quantized frames are for *looking*, not for querying
  exact pixel values.
- **You own it** — no shared upstream maintenance; the sustainability burden is
  back on you.
- **Scales awkwardly** — fine for a handful of curated layers; a large, deep,
  frequently-restyled catalog is what the dynamic stack is actually for.

---

## The one-line trade

The demo trades **capability and dynamism** for **simplicity and near-zero ops** —
ideal for fast, durable, low-maintenance demos to stakeholders (NOAA, CNES).
MMGIS trades **operational weight** for the **interactive what-if tooling and
multi-mission maintenance** that CZDT ultimately needs. They're complementary:
the static viewer keeps demo momentum while MMGIS is the sustainable long-term
home.
