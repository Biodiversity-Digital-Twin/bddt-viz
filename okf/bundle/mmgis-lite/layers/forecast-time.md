---
type: Concept
title: Forecast time
description: Which layers hold days that have not happened yet, how the time bar separates them from the past, and how an agent links to or reads a forecast day.
tags: [layers, time, forecast, timeline]
sources:
  - { resource: https://github.jpl.nasa.gov/kyun/MMGIS-Lite/blob/main/web/index.html }
generated: { by: mmgis-lite-okf-author/claude-opus-5-5, at: 2026-10-24T00:00:00Z }
status: draft
relations:
  - { predicate: affects, target: /layers/layer-series.md }
  - { predicate: affects, target: /interfaces/deep-links.md }
---

# Forecast time

A layer counts as a **forecast** on the time bar when its newest day starts after the current
instant. This is decided from its data, not from where it sits in the tree. Today (UTC) is
never a forecast day: forecast days are whole days after it.

| layer | in the tree | runs ahead |
|---|---|---|
| `ser_lis_flood` (operational run `daily_flood_prediction_forecast-FloodedFrac_tavg`) | Forecast › Flooding | yes, about 5 days, re-issued daily |
| `ser_lis_pop` (`daily_flood_prediction-impacted_population`) | Assess | yes, built from the same forecast |
| ChesROMS `*-forecast-*`, `ser_lis_elev`, NFSS `flood_prediction_<date>_forecast-*` | Forecast | no: their runs have ended (the tree says "no current run" after 30 days) |

## The time bar

* A dashed **now** line marks the current instant. The bar ends there unless a layer that
  runs ahead is on.
* When one is on, the bar extends to its last day. Everything after the line is tinted and
  labelled **forecast**, and coverage after it is drawn in the what-next colour. Turning the
  layer on zooms the bar to the last two weeks plus the forecast and parks the playhead on
  today, unless a date was already chosen.
* The readout says `Forecast +N d` (or `Incl. N forecast days` for a range that crosses
  today), and its tooltip gives the run's issue time (`ProductionDateTime`).
* **Forecast ▸** jumps to the first forecast day; on a forecast day it reads **◂ Today**.
  The step arrows and playback reach the last forecast day.
* Turning the last such layer off with the playhead out there brings the playhead back to
  today.

## For an agent

* `?layers=ser_lis_flood&t=2026-10-26` opens on a forecast day. A future `t` is honoured only
  when a linked layer has that day.
* `/map-state` carries `forecast: {lead_days, today, issued}` while the playhead is after
  today (null otherwise), and each layer that runs ahead has `forecast_to: <last day>`.
  Say "forecast" when describing such a view; it is not an observation.
