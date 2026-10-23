---
status: spec
target: plugin — layertype `Series` in our plugin container; core only if `LayersTool` needs a hook
watch: ["layer ?series", "time ?stitch", "multi[- ]?source", "sources?:", LayersTool]
---

# Layer series: one quantity, several sources stitched by time and place

## What

A layer whose config lists several **parts**, each an ordinary layer (a STAC collection, a COG
with `{t}`, a WMTS) that holds the same quantity over a different window or box. The Layers
panel shows one row. For the date on the Time UI, the series draws every part whose time
window covers that date, with the first-listed part on top, all on one colormap and one range,
under one legend entry and one time-availability lane. A second mode, **pick**, lists parts
that cover the same place and time (model runs, product variants) and draws the one the user
picks on the row.

## Why

A mission's tree grows one row per *place or window we hold the data for*, not one per
*question*. On CZDT CoastalZone, MUR sea-surface temperature exists as a rolling near-real-time
grid, two archive collections and four storm backfills (2005, 2016, 2018, 2024). That's seven
rows with the same name and different dates, and a user has to know which one covers the day
they want. In MMGIS-Lite, grouping these into series took the panel from 176 rows to 85
without dropping any data.

The same pattern covers:

- an archive collection that stops where its near-real-time successor starts (PACE OCI L2:
  archive to 2026-03-25, NRT from 2026-04-01);
- a global product with a finer regional bake inside it;
- a collection whose recent slices are known-bad (`cut`: stop using a part after a date).

## Upstream today

Each layer config node has one `url` and one `time` block; `header` nodes only group rows. A
mission that wants one quantity across several collections has to list them as sibling rows.
Before proposing this, check `development` for anything that composites several sources into
one layer, and for the `time` config gaining a list of sources.

## Design

- **Config** (`plugin.json` `config.tabs`): `mode: stitch | pick`; `parts`: an ordered list of
  `{ layer: <existing layer uuid or inline layer config>, cut?: <ISO date> }`; `colormap`,
  `min`, `max`, `scale` (linear/log), `units`; per-part `offset` for unit conversion (e.g. K
  stored, °C shown).
- **Coverage** comes from each part's own time: its STAC item dates when known, otherwise its
  advertised extent. A part outside the current window is hidden, and a part the Time UI never
  reaches is never requested.
- **Draw order** is list order. Parts drawn together share one range, so they don't seam
  where they meet. MMGIS-Lite also lets the default range follow the topmost part's own tuned
  range, which keeps a regional bake's contrast; that is optional.
- **Legend:** one entry, from the topmost drawn part. **Time UI:** one availability row, each
  part's spans drawn in it.
- **Identifier:** report the value from each drawn part, labelled with that part's name, so
  the source of a number is never hidden.
- **Addressing:** the series has its own id, and a deep link or `mmgisAPI` call naming a part
  still turns that part on.
- **Pick mode:** a `<select>` on the row; the choice is part of the layer's state in the URL.

## MMGIS-Lite reference

`web/index.html`, *Layer series*: `SERIES_SPEC` (the parts, as id regexes in priority order),
`buildSeries`, `serWanted` (coverage at the playhead), `serApply` / `serDefault` (one range
across parts, with the Kelvin offset), `serSync` / `serOrder` (show, hide, stack), and
`serRowHtml` (the row, its picker and its sources list).
