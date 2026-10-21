---
type: Failure Mode
title: PMTiles layer blank on a server without range requests
description: A static server that ignores Range and answers 200 with the whole file makes pmtiles.js refuse the archive, so the PMTiles layer draws nothing.
tags: [failure, pmtiles, serving]
signature: "Server returned no content-length header or content-length exceeding request"
remediation: auto_fix
generated: { by: mmgis-lite-okf-author/claude-opus-5-5, at: 2026-10-21T00:00:00Z }
status: draft
relations:
  - { predicate: affects, target: /layers/layer-kinds.md }
---

# PMTiles layer blank on a server without range requests

`python -m http.server` answers a ranged GET with 200 and the full body; pmtiles.js rejects that. Serve with a range-capable server (nginx, Caddy, GitHub Pages, or `web/serve-local.py`). Check: `curl -r 0-99 -o /dev/null -w '%{http_code}' <archive>` must print 206.
