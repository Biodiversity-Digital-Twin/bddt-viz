---
type: Process
title: Mission mirror
description: sync/mission_sync.py reads <instance>/api/configure/get?mission=<name>, classifies every layer node, validates each origin, and writes data/mission/<mission>.json plus a drift report. Read-only toward MMGIS.
tags: [sync, mmgis, config]
sources:
  - { resource: https://github.jpl.nasa.gov/kyun/MMGIS-Lite/blob/main/sync/mission_sync.py }
generated: { by: mmgis-lite-okf-author/claude-opus-5-5, at: 2026-10-21T00:00:00Z }
status: draft
relations:
  - { predicate: produces, target: /layers/layer-kinds.md }
  - { predicate: fails_with, target: /failures/mirror-unreadable.md }
  - { predicate: fails_with, target: /failures/config-missing-stac-prefix.md }
---

# Mission mirror

`python3 sync/mission_sync.py [--instance URL] [--mission NAME] [--dry-run] [--no-validate]`, run from the host repo's root; output is `data/mission/<mission lowercased>.json` under the current directory.

Deliberate disagreements with the site live in one `OVERRIDES` table, each with a `measured` date and a `reason`. Layers left off on purpose are in `HIDE`. The drift report separates *the site added a layer we cannot serve* from *the catalog lost a collection we used to serve*.
