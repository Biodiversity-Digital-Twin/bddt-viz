---
okf_version: "0.2"
type: Bundle Index
title: MMGIS-Lite — Knowledge Bundle
description: What MMGIS-Lite is, the interfaces an agent drives it through, the layer kinds it draws, how it tracks MMGIS, and how it fails — structured so an agent can operate the map and reason about MMGIS parity.
resource: https://github.jpl.nasa.gov/kyun/MMGIS-Lite
tags: [mmgis, mmgis-lite, maplibre, agent, okf]
generated: { by: mmgis-lite-okf-author/claude-opus-5-5, at: 2026-10-21T00:00:00Z }
status: draft
stale_after: 2027-01-21T00:00:00Z
---

# MMGIS-Lite — Knowledge Bundle

Start with [the system](/system/mmgis-lite.md). An agent that has to *drive the map* should read [the agent bridge](/interfaces/agent-bridge.md) first.

## Sections

* [System](/system/mmgis-lite.md) - What MMGIS-Lite is and how it relates to MMGIS and CZDT.
* [Interfaces](/interfaces/index.md) - Embed mode, deep links, and the agent bridge (commands in, clicks and state out).
* [Layers](/layers/index.md) - The layer kinds the map draws and where each one's pixels come from.
* [Sync](/sync/index.md) - Mirroring an MMGIS mission config and tracking upstream MMGIS releases.
* [Failure modes](/failures/index.md) - Known failure signatures and their remediations.
