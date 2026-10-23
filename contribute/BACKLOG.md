# Contribution backlog

Checked against upstream `development` 5.4.6-20261020 on 2026-10-21.

| feature | status | target | upstream today | MMGIS-Lite reference |
|---|---|---|---|---|
| [PMTiles raster layer type](pmtiles-layertype/SPEC.md) | spec | plugin (layertype) | no PMTiles anywhere, no protocol handlers | `web/index.html` — Global PMTiles layer, `PmtImagery` |
| [Embed mode + agent bridge](embed-agent-bridge/SPEC.md) | spec | core (`QueryURL`, `mmgisAPI`) + plugin (backend) | no chromeless flag; `window.mmgisAPI` exists, no postMessage/remote control | `web/index.html` — embed, Agent → map commands, Deep-link bridge |
| [Layer series: one quantity, several sources](layer-series/SPEC.md) | spec | plugin (layertype) | one `url` per layer; `header` nodes only group rows | `web/index.html` — Layer series (`SERIES_SPEC`, `serSync`) |
| [Time series at a clicked point](point-timeseries/SPEC.md) | spec | plugin (tool) | Identifier gives one value via TiTiler `/point`; no series | `web/index.html` — Range time series at the clicked pixel |
| Live hazard feeds (NWS alerts, MRMS radar, tide gauges) | idea | plugin (layertype or tool) | none | `web/index.html` — Emergency: live hazard feeds |
| Filmstrip PNG layers colour-mapped in the browser | idea | plugin (layertype) | Data type decodes and colours values with WebGL shaders — check it covers this before proposing | `web/index.html` — Baked event rasters |
| Per-layer data availability strip | idea | core (`TimeUI`) | `time.js` `availability` hook already drives a histogram — likely covered, compare first | `web/index.html` — Per-layer data availability |
