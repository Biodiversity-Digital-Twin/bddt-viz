---
type: Failure Mode
title: Previous mission mirror unreadable
description: A merge-conflicted data/mission/<mission>.json raised JSONDecodeError after a successful crawl, so the fresh mirror was discarded and every later run died the same way.
tags: [failure, sync, git]
signature: "previous mirror unreadable"
remediation: auto_fix
generated: { by: mmgis-lite-okf-author/claude-opus-5-5, at: 2026-10-21T00:00:00Z }
status: draft
relations:
  - { predicate: affects, target: /sync/mission-mirror.md }
---

# Previous mission mirror unreadable

Fixed in the script: the old mirror is only a drift baseline, so an unreadable one is logged and the new mirror is written without a drift report. The log line above is the signature that it happened; resolve whatever left conflict markers (two writers on the same file).
