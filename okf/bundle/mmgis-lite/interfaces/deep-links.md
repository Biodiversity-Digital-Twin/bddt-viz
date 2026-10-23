---
type: Interface
title: Deep links
description: URL parameters layer=, q= and run= that open the map with collections switched on or the request box seeded.
tags: [interface, url]
sources:
  - { resource: https://github.jpl.nasa.gov/kyun/MMGIS-Lite/blob/main/web/index.html }
generated: { by: mmgis-lite-okf-author/claude-opus-5-5, at: 2026-10-21T00:00:00Z }
status: draft
---

# Deep links

| param | effect |
|---|---|
| `layer=<id>[,<id>…]` (alias `layers=`) | turn these collections on; ids resolve against the loaded catalog, then live STAC, then a best-effort footprint. A `ser_*` id turns on a [layer series](/layers/layer-series.md); the link button writes series ids, not the parts they happen to draw |
| `q=<text>` | seed the request box only |
| `run=<text>` | seed the request box and run it |

An agent returns such a link so a layer it just ingested opens on the map.
