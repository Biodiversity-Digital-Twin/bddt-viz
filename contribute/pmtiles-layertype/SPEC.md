---
status: spec
target: plugin — layertype `PMTiles` in our plugin container; propose for core once it has users
watch: [pmtiles, protomaps, "range request"]
---

# PMTiles raster layer type

## What

A layer type that draws a raster [PMTiles](https://github.com/protomaps/PMTiles) archive (a
whole XYZ pyramid in one file, read by HTTP range requests) in the 2D map and on the Cesium
globe, with optional time: one archive per timestep.

## Why

A tile pyramid otherwise means either a tile server (TiTiler) or millions of small files.
One archive per timestep is a single static object any range-capable host serves: S3,
GitHub Pages, nginx. MMGIS-Lite ships global PACE Kd(490) this way, 8-day composites at
4 km, about 4.5 MB per frame.

## Upstream today

No PMTiles support, no protocol handlers. Closest is `Tile` (XYZ/WMTS/TiTiler-COG) and
`VectorTile` (MVT through `L.vectorGrid`).

## Design

Scaffold: `npm run plugins -- create layertype PMTiles --container <ours>`, with `Tile`
(`plugins/core/layertypes/Tile/`) as the template.

- `plugin.json`: `typeId: "pmtiles"`, `capabilities.renderers: ["leaflet", "cesium"]`,
  modules `map`, `globe.cesium`, `time`, `legend`; `config.tabs` with `url` (an archive, or
  a template with `{t}` for one archive per time), `minzoom`/`maxzoom` (default from the
  archive header), `opacity`, `legend`.
- `map.js` (Leaflet): `pmtiles.leafletRasterLayer(new pmtiles.PMTiles(url), opts)` from the
  `pmtiles` npm package.
- `globe/cesium.js`: an ImageryProvider over `PMTiles.getZxy`, ported from MMGIS-Lite's
  `PmtImagery`. Return an `<img>`, not an `ImageBitmap` (Cesium flips bitmaps at decode,
  so one that skipped it drapes upside down); return an empty canvas for tiles not in the
  archive.
- `time.js`: substitute `{t}` with the formatted time and swap the archive; `availability`
  from a configured list of times.
- Docs: `docs/pages/Configure/Layers/PMTiles/`.
- Tests: a tiny fixture archive and a `tests/*.spec.js` that loads it.

## Known failure

A host that ignores `Range` and answers 200 with the whole file makes pmtiles.js throw
"Server returned no content-length header or content-length exceeding request". Document
it; the configure form could test the URL with a 0-99 range request and warn.

## MMGIS-Lite reference

`web/index.html`: *Global PMTiles layer* (`pmtUrl`, `refreshPmt`) and `class PmtImagery`.
Builder: CZDT's `pace-kd490-global.py` (pre-colours WebP tiles with the `pmtiles` Python writer).
