---
type: Interface
title: Agent bridge
description: How an agent drives the embedded map — the page polls <bridge>/map-command for ops (fly, layers, date, annotate, clear, tour, tour_stop) and reports clicks, boxes and its state to /map-click and /map-state.
tags: [interface, agent, mcp, bridge]
sources:
  - { resource: https://github.jpl.nasa.gov/kyun/MMGIS-Lite/blob/main/web/index.html }
generated: { by: mmgis-lite-okf-author/claude-opus-5-5, at: 2026-10-21T00:00:00Z }
status: draft
relations:
  - { predicate: requires, target: /interfaces/embed-mode.md }
---

# Agent bridge

Query params set by whoever builds the frame (in CZDT, the MCP tool `open_map`):

* `bridge=<base>/map-click` — the bridge root; `/map-command` and `/map-state` are derived from it.
* `cmd=<n>` — command cursor at frame build time, so commands sent in the same agent turn before the frame existed still apply. Absent: take the live cursor, replay nothing.

**Commands in.** The page polls `GET <base>/map-command?after=<cursor>` every 1.5 s while visible (5 s hidden or on error) and gets `{seq, cmds:[{op, ...}]}`. A `seq` below the cursor means the server restarted: resync, replay nothing.

| op | effect |
|---|---|
| `fly` | fly to a point or bounds |
| `layers` | set the visible layers |
| `date` | move the time slider |
| `annotate` / `clear` | add or clear map annotations |
| `tour` / `tour_stop` | start or stop a story tour |

**Events out.** Clicks and drawn boxes go to `/map-click` (so "what's in my box?" works in chat); the page posts what it shows to `/map-state`.
