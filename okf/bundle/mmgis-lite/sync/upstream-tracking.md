---
type: Process
title: Upstream tracking
description: sync/upstream_watch.py lists NASA-AMMOS/MMGIS releases newer than the last reviewed one, classifies the changed files by area, pulls the CHANGELOG entries, and flags overlap with the contribute/ backlog.
tags: [sync, mmgis, upstream, releases]
sources:
  - { resource: https://github.jpl.nasa.gov/kyun/MMGIS-Lite/blob/main/sync/upstream_watch.py }
generated: { by: mmgis-lite-okf-author/claude-opus-5-5, at: 2026-10-21T00:00:00Z }
status: draft
---

# Upstream tracking

The last release a human reviewed is recorded in `sync/upstream.json`. Each run writes `sync/reports/<date>-<from>..<to>.md`; a maintainer reads it, decides adopt / skip / contribute for each item, and then runs `--mark-reviewed <tag>`. The script never advances the marker by itself.
