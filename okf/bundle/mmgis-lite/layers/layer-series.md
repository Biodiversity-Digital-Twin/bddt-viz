---
type: Concept
title: Layer series
description: One tree row per quantity, stitched from several layers that hold it over different windows and boxes (stitch), or chosen among alternative runs and variants (pick).
tags: [layers, series, time, tree]
sources:
  - { resource: https://github.jpl.nasa.gov/kyun/MMGIS-Lite/blob/main/web/index.html }
  - { resource: https://github.jpl.nasa.gov/kyun/MMGIS-Lite/blob/main/contribute/layer-series/SPEC.md }
generated: { by: mmgis-lite-okf-author/claude-opus-5-5, at: 2026-10-23T00:00:00Z }
status: draft
relations:
  - { predicate: affects, target: /layers/layer-kinds.md }
---

# Layer series

The Layers panel shows one row per quantity. Where the catalog holds that quantity in
several layers, a **series** row (id `ser_*`) stands for all of them. The layers it stands for
are its **parts**. Parts are still ordinary layers with their own ids, but they no longer
appear as rows in the tree.

| mode | parts are | what is drawn |
|---|---|---|
| stitch | the same field over different windows or boxes (keep-up grid, storm backfills, archive + NRT collections) | every part whose coverage holds the playhead, first-listed on top; on "all time", the first part only |
| pick | alternatives over the same place and time (LIS model runs, GIBS product variants) | the one chosen in the row's picker |

A stitched series puts one colour range on all its parts, converting units where a part stores
K and the series shows °C. The default range is the top drawn part's own tuned range when that
part is a bake (Florence SST 22–30 °C), otherwise the series default. A range typed on the row
overrides both. The series has one legend entry and one timeline lane. Clicking a point reports
each drawn part by its own name.

## For an agent

* `?layers=ser_mur_sst` and `set_map_layers("ser_mur_sst")` switch the series on. A part id
  (`2018_hurricane_florence-analysed_sst`) still turns on just that layer, as before.
* `/map-state` lists the parts actually drawn, each with `series: <ser id>`. To ask about a
  value, use the part id: that is the layer with the data.
* Main series: `ser_mur_sst`, `ser_mur_ssta`, `ser_modis_chl`, `ser_modis_chl8`,
  `ser_pace_chl`, `ser_modis_kd`, `ser_modis_kd8`, `ser_pace_kd8`, `ser_cci_rrs`, `ser_tsm`,
  `ser_pace_poc`, `ser_pace_cphyto`, `ser_merra_prectot` / `_prectotcorr` / `_preccon`;
  pick: `ser_lis_flood`, `ser_lis_elev`, `ser_lis_soil`, `ser_lis_precip`, `ser_lis_pop`,
  `ser_gibs_sst`, `ser_gibs_sss`, `ser_gibs_chl`, `ser_gibs_dswx`.

## What the tree no longer shows

These rows are hidden from the tree but stay in the catalog, so a link can still name them:
per-user and placeholder model runs (`*_gov-`, `*_edu-` and UUID-prefixed ids), the site's
rows nothing can draw (NOT IN pgSTAC, MIXED CONTENT), `test-collection-curl`, and the storms'
planned SSHA. Each scenario group now holds a "go to" row (it flies to the event and sets its
time window, with toggles for the series that have data there) plus the layers only that event
has.
