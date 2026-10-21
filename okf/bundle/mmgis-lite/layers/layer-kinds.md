---
type: Concept
title: Layer kinds
description: The kinds of layer MMGIS-Lite draws, the source of their pixels, and which can return a number at a clicked point.
tags: [layers, stac, gibs, wms, pmtiles]
sources:
  - { resource: https://github.jpl.nasa.gov/kyun/MMGIS-Lite/blob/main/web/index.html }
  - { resource: https://github.jpl.nasa.gov/kyun/MMGIS-Lite/blob/main/sync/mission_sync.py }
generated: { by: mmgis-lite-okf-author/claude-opus-5-5, at: 2026-10-21T00:00:00Z }
status: draft
relations:
  - { predicate: populated_by, target: /sync/mission-mirror.md }
---

# Layer kinds

| kind | pixels from | value at a click |
|---|---|---|
| `stac` | pgSTAC collection rendered by TiTiler | yes (TiTiler point query) |
| `gibs` | NASA GIBS WMTS, pre-coloured | no, except categorical palettes inverted from the published palette table |
| `wms` | GeoServer WMS; features via WFS | feature attributes |
| `basemap` | tile basemap | no |
| `pmtiles` | one PMTiles archive of pre-coloured WebP per frame, read by HTTP range requests (`pmtiles://` protocol; a small Cesium ImageryProvider in 3D) | no |
| baked filmstrip | one PNG of quantized frames, colour-mapped in the browser | yes, decoded in the tab |
| wind | u/v grid animated client-side | yes |
| station | NOAA tide gauges and buoys | yes (time series) |

The mirror also records `dead` and `unreachable` rows: on the MMGIS tree, not drawable here.
