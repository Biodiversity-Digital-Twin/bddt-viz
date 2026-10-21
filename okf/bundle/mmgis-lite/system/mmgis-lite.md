---
type: System
title: MMGIS-Lite
description: A single-page MapLibre GL + CesiumJS map that mirrors an MMGIS mission's layer tree and is driven by an AI agent; the CZDT console is its first host.
tags: [system, maplibre, cesium, mmgis]
sources:
  - { resource: https://github.jpl.nasa.gov/kyun/MMGIS-Lite/blob/main/web/index.html }
  - { resource: https://github.jpl.nasa.gov/kyun/MMGIS-Lite/blob/main/docs/MMGIS-vs-MapLibre.md }
generated: { by: mmgis-lite-okf-author/claude-opus-5-5, at: 2026-10-21T00:00:00Z }
status: draft
relations:
  - { predicate: exposes, target: /interfaces/agent-bridge.md }
  - { predicate: exposes, target: /interfaces/embed-mode.md }
  - { predicate: exposes, target: /interfaces/deep-links.md }
  - { predicate: draws, target: /layers/layer-kinds.md }
  - { predicate: mirrors, target: /sync/mission-mirror.md }
  - { predicate: tracks, target: /sync/upstream-tracking.md }
---

# MMGIS-Lite

One static file, `web/index.html`. No build step and no server of its own: it reads static frames (filmstrip PNGs, PMTiles), the live MMGIS stack (pgSTAC through TiTiler, GIBS WMTS, GeoServer WMS/WFS), and an optional agent bridge.

**Relation to MMGIS.** MMGIS is the system of record; MMGIS-Lite is the agent's lightweight view onto it. It reads an MMGIS mission's own config (see [mission mirror](/sync/mission-mirror.md)) so the two show the same tree, colormaps and ranges. Features proven here that MMGIS lacks are candidates to contribute back (the repo's `contribute/`).

**Relation to CZDT.** CZDT carries this repo as a submodule and serves `web/index.html` next to its own `data/`. The page resolves `data/...` relative to its URL, so the host decides what data exists.
