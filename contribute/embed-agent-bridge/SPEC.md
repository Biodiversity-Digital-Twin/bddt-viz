---
status: spec
target: core — `QueryURL` (embed flag) and `mmgisAPI` (remote control); plugin — backend relay
watch: [embed, chromeless, postMessage, "remote control", mmgisAPI, "agent"]
---

# Embed mode and agent bridge

## What

1. **Embed flag**: `?embed=true` hides all chrome (top bar, toolbar, panels) and gives the
   map the whole frame, without editing the mission config.
2. **Remote control**: a host page or an AI agent drives an embedded MMGIS (fly, set layers,
   set time, annotate) and gets clicks, drawn boxes and view state back.

## Why

MMGIS-Lite runs inside a LibreChat conversation: the agent opens the map as an artifact,
then moves it as the conversation goes ("show Helene's surge at landfall"), and the user's
clicks and boxes come back to the agent as context. MMGIS already has the pieces an
agent needs (`window.mmgisAPI`); what is missing is a way to reach them from outside the
page and to strip the UI per embed.

## Upstream today

- No embed flag; chrome is configured per mission via `look.*`
  (`configure/src/metaconfigs/tab-ui-config.json`).
- `window.mmgisAPI` (`src/essence/mmgisAPI/mmgisAPI.js`) has `toggleLayer`, `setTime`,
  `selectFeature`, `getVisibleLayers`, `addEventListener`, `writeCoordinateURL`, … — in-page only.
- No `postMessage` handling.

## Design

- **Embed flag** in `QueryURL.js`: set a root attribute early, hide `look.*` surfaces when present.
- **Two transports, one command set**, both mapped onto existing `mmgisAPI` calls:
  - `postMessage` for a same-browser host (iframe parent), with an origin allow-list from
    the mission config.
  - Polling a relay for an agent that has no browser: `?bridge=<url>` and `?cmd=<cursor>`.
    The page polls `<bridge>/map-command?after=<cursor>` and posts events to
    `<bridge>/map-click` and `<bridge>/map-state`. The relay is a small backend plugin.
- Commands, as MMGIS-Lite uses them: `fly`, `layers`, `date`, `annotate`, `clear`, `tour`,
  `tour_stop`. Each becomes one `mmgisAPI` call or a short sequence.
- Cursor semantics: commands sent before the frame existed still apply (`cmd` is the cursor
  at frame build time); a server `seq` below the cursor means a restart, so resync and replay
  nothing.

## MMGIS-Lite reference

`web/index.html`: `?embed=1` handling at the top of the file, *Agent → map commands*
(`pollCmds`, `applyCmd`), *Deep-link bridge*, and the `/map-click` / `/map-state` reporters.
The relay in CZDT is the MCP server (`open_map`, `fly_to`, `set_map_layers`, `set_map_date`,
`annotate_map`).
