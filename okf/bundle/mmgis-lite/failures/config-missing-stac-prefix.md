---
type: Failure Mode
title: Mission config node missing the stac-collection prefix
description: An MMGIS layer node whose url is a bare pgSTAC id without the stac-collection prefix is treated by MMGIS as a raw URL and draws nothing; the mirror reads it as the STAC id it is and reports it as UPSTREAM.
tags: [failure, mmgis, config, upstream]
signature: "UPSTREAM .* stac-collection"
remediation: escalate
generated: { by: mmgis-lite-okf-author/claude-opus-5-5, at: 2026-10-21T00:00:00Z }
status: draft
relations:
  - { predicate: affects, target: /sync/mission-mirror.md }
---

# Mission config node missing the stac-collection prefix

A site config bug, not ours: report it to the mission's MMGIS maintainers. Until it is fixed upstream, an `OVERRIDES` entry with `clears_config_bug: True` keeps the layer working here.
