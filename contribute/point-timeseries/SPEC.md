---
status: spec
target: plugin — tool `PointSeries` (or an Identifier extension in core)
watch: ["time ?series", timeseries, "/point", Identifier]
---

# Time series at a clicked point

## What

With a time range selected, clicking the map plots each visible layer's value at that
point across the range, one chart row per layer.

## Why

"How did turbidity at this pier change through the storm?" is the most common question
after "what is this value?". Identifier already answers the second; the first needs a
series.

## Upstream today

Identifier (`plugins/core/tools/Identifier/IdentifierTool.js`) asks TiTiler-pgSTAC
`/collections/{id}/point` for STAC layers and `/titiler/cog/point` for COGs: one value per
click. There is no series tool; the Utils backend has `getprofile` (a line profile, not time).

## Design

- STAC layers: one `/collections/{id}/point/{lon},{lat}` request with a `datetime=start/end`
  filter. titiler-pgstac answers with a value per item, so this is one request per layer,
  not one per timestep.
- COG layers with `{t}` in the URL: one `/cog/point` per timestep in the window, capped,
  with the cap stated in the chart.
- Layers with no number behind the pixels (pre-coloured WMTS, PMTiles) are listed without
  a chart and say why, rather than disappearing.
- Chart: the ECharts already in the bundle; time on x, value plus units on y.

## MMGIS-Lite reference

`web/index.html`: *Range time series at the clicked pixel* (`tsWanted`, `bakedSeries`, the
pgSTAC `/point` over the range).
