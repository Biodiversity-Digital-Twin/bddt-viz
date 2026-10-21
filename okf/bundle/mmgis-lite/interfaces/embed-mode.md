---
type: Interface
title: Embed mode
description: index.html?embed=1 renders the map without console chrome at full iframe size; used to show the map inside a LibreChat conversation as an HTML artifact.
tags: [interface, embed, librechat]
sources:
  - { resource: https://github.jpl.nasa.gov/kyun/MMGIS-Lite/blob/main/web/index.html }
generated: { by: mmgis-lite-okf-author/claude-opus-5-5, at: 2026-10-21T00:00:00Z }
status: draft
relations:
  - { predicate: enables, target: /interfaces/agent-bridge.md }
---

# Embed mode

`?embed=1` sets `data-embed="1"` on the root element before styles and the map build, so the first paint is already chrome-free. An attribution puck replaces the footer. The agent bridge (`?bridge=`, `?cmd=`) is honoured only in embed mode.
