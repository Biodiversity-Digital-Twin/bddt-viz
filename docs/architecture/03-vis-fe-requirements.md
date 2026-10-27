# Visualization & Front-End Subsystems — Requirements

| | |
|---|---|
| Status | DRAFT. Numbers marked **TBR** are proposals to validate with stakeholders and PANGEA use cases |
| Related | [01-architecture-review.md](01-architecture-review.md), [02-vis-fe-interfaces.md](02-vis-fe-interfaces.md) |

**Phase:** P = pilot release (09/27, What-Now demo), F = full release (09/28, What-Next demo), E = end-to-end and PANGEA infusion (06/29).
**Verification:** T = test, D = demonstration, I = inspection, A = analysis.
**Trace:** S1–S6 are the Science Tasks (slide 7): S1 forest structure, S2 regional drivers, S3 habitat suitability, S4 land-use forecast, S5 climate forecast, S6 corridor forecast. WT, WN and WX are What-Then, What-Now and What-Next.

"Shall" means mandatory, "should" means a goal.

---

## 1. Users and use cases driving these requirements

| User class | Example need | Key requirements |
|---|---|---|
| Scientist (team, PANGEA) | Compare GEDI-derived canopy height with plot data at a field site, then pull the time series of AGB | VIZ-01..12, VIZ-20..24, FE-10 |
| Field campaign planner (PANGEA) | Find intact, high-carbon areas near corridors to plan sampling sites | VIZ-03, VIZ-30, FE-30, NFR-20 |
| Decision maker / conservation partner | See how corridors change by 2050 under business-as-usual vs a protected-area expansion scenario | VIZ-25..29, FE-20..23, NFR-30 |
| Public | Explore current forest and carbon maps, with no sensitive data | FE-02, SEC-01..03 |

The use cases will be refined with the PANGEA team (Approach item 2). Every requirement below will then be traced to a numbered use case.

---

## 2. Visualization Subsystem (VIZ)

### 2.1 Map & layers

| ID | Requirement | Ph | Ver | Trace |
|---|---|---|---|---|
| VIZ-01 | VIZ shall display raster products from Record (COG/Zarr through tile services) and vector products (GeoJSON, OGC Features, vector tiles) on an interactive 2D map. | P | D | S1–S6 |
| VIZ-02 | VIZ shall provide a 3D globe view with the same layers draped on terrain. Switching between 2D and 3D shall keep the active layers, time and extent. | P | D | — |
| VIZ-03 | VIZ shall let users toggle, reorder and set the opacity of layers, and shall show a legend with units for every visible layer. | P | D | all |
| VIZ-04 | VIZ shall style layers by default from STAC `render` metadata. Users shall be able to change colormap and range. Colormaps shall include perceptually uniform, color-vision-deficiency-safe options. | P | I/D | all |
| VIZ-05 | VIZ shall return the values of all visible raster layers, with units, at a clicked point. | P | T | all |
| VIZ-06 | VIZ shall let users draw or upload (GeoJSON, Shapefile zip, KML) an area of interest (AOI). The AOI shall be usable for charts, statistics and exports. | P | D | all |
| VIZ-07 | VIZ shall show a provenance panel for every layer: source datasets, model and version, `model_run_id`, processing date and a link to the STAC record. | P | I | Approach: provenance |
| VIZ-08 | VIZ shall render standard reference layers: national boundaries, protected areas, hydrology, roads, settlements, and PANGEA sites and plot locations. | P | D | S2, PANGEA |
| VIZ-09 | VIZ should render OGC 3D Tiles (e.g., drone or airborne LiDAR point clouds) at selected sites. | F | D | S1 (D9) |
| VIZ-10 | VIZ shall label each layer with its sensitivity tier, and shall show the generalization notice when a generalized product is displayed. | P | I | SEC-02 |
| VIZ-11 | VIZ shall refresh visible layers automatically when an `esdt.catalog.item.updated` event affects them (IF-VF-04). | F | T | digital thread |
| VIZ-12 | VIZ shall expose all of its functions through the Viz Control API (IF-VF-05). The FE and the Assistant shall not use any other path to change the view. | P | I | F2 |

### 2.2 Time

| ID | Requirement | Ph | Ver | Trace |
|---|---|---|---|---|
| VIZ-20 | VIZ shall provide a time slider whose steps come from the `cube:dimensions` time dimension of the active layers, including irregular steps and forecast horizons. | P | D | WT, WN, WX |
| VIZ-21 | VIZ shall animate time-enabled layers with play, pause, step and speed controls. | P | D | S1, S4–S6 |
| VIZ-22 | VIZ shall plot time series for a point or AOI for one or more variables, with units and uncertainty envelopes where available (via IF-VF-02c). | P | T | S1–S6 |
| VIZ-23 | VIZ shall show the observation period (What-Then/Now) and the forecast period (What-Next) differently on time axes and on the slider. | F | I | WX |
| VIZ-24 | VIZ shall export the current view as PNG and an animation as GIF or MP4, with legend, time stamp, attribution and scenario label. | F | D | outreach |

### 2.3 Scenarios & uncertainty

| ID | Requirement | Ph | Ver | Trace |
|---|---|---|---|---|
| VIZ-25 | VIZ shall let users choose the scenario, horizon and model run for What-Next layers, using controls built from the `esdt:` metadata. | F | D | S4–S6 |
| VIZ-26 | VIZ shall compare two layers (scenario vs scenario, or time vs time) in **swipe**, **side-by-side (synced)** and **difference** modes. | F | D | S4–S6 |
| VIZ-27 | VIZ shall show summary comparisons of scenarios for an AOI (e.g., carbon stock, forest area, corridor connectivity per scenario and horizon). | F | D | S4–S6 |
| VIZ-28 | VIZ shall render the uncertainty of forecast products in at least two ways: (a) a quantile or spread map, and (b) bands on time-series and summary charts. | F | D | S4–S6, UQ |
| VIZ-29 | VIZ should render exceedance probability (e.g., "P(forest loss > 50%) by 2050") when distributions are available from emulators. | E | D | S5 (EcoDiffusion) |
| VIZ-30 | VIZ shall display habitat suitability and corridor products, with corridors as vector overlays on suitability rasters. | P | D | S3, S6 |

---

## 3. Front-End Subsystem (FE)

### 3.1 Portal, discovery, access

| ID | Requirement | Ph | Ver | Trace |
|---|---|---|---|---|
| FE-01 | FE shall provide a web portal that hosts VIZ, discovery, workflows, workspace and the Assistant in one application. | P | D | — |
| FE-02 | FE shall support anonymous `public` use (read-only, public tier) and authenticated use through OIDC (IF-VF-08). The UI shall adapt to the user's role. | P | T | F10 |
| FE-03 | FE shall provide catalog discovery: free-text search plus facets (domain, product, time, scenario, spatial extent), with dataset detail pages (description, citation, license, provenance, preview). | P | D | all |
| FE-04 | FE shall let authorized users export subsets of data by AOI, time and variable in GeoTIFF, NetCDF and CSV (and GeoJSON for vectors), with the citation and license attached. | P | T | "Download & sharing" |
| FE-05 | FE shall create permalinks and share links that restore the full view (IF-VF-07). Access tiers shall be re-checked for the viewer. | P | T | "Sharing" |
| FE-06 | FE shall provide a workspace for saving views, AOIs and job results per user. | F | D | — |
| FE-07 | FE shall provide a read-only embed mode for PANGEA and partner web pages (IF-VF-07). | E | D | PANGEA infusion |
| FE-08 | FE shall host API documentation pages generated from subsystem OpenAPI specs. | F | I | "API services" |

### 3.2 Workflows & analysis

| ID | Requirement | Ph | Ver | Trace |
|---|---|---|---|---|
| FE-10 | FE shall list the analyses available to the user (IF-VF-03) and generate input forms from the process JSON Schema. Inputs shall include AOI and time picked on the map. | P (What-Now) / F | T | WN, WX |
| FE-11 | FE shall submit, monitor (live progress through IF-VF-04) and cancel jobs, and notify the user when a job finishes, including after they navigate away. | P / F | T | — |
| FE-12 | FE shall open job results directly in VIZ, with provenance linked to the job inputs. | P / F | D | — |
| FE-13 | FE shall show the cost class of an analysis and require explicit confirmation for `batch` and `hpc` jobs. | F | T | — |
| FE-14 | FE shall support guided scenario exploration: choose a scenario, choose a horizon and region, then compare against current state, in ≤ 5 user steps (TBR). | F | D | S4–S6 |

### 3.3 Assistant (agentic AI)

| ID | Requirement | Ph | Ver | Trace |
|---|---|---|---|---|
| AST-01 | The Assistant shall answer natural-language requests to discover datasets, display them, query values or time series, and configure or run analyses, using the tools in IF-VF-06. | P (prototype) / F | D | slide 28 |
| AST-02 | The Assistant shall act only with the requesting user's permissions. | P | T | SEC-01 |
| AST-03 | Every quantitative claim from the Assistant shall come from a tool result. The UI shall show which tools were called and which datasets (STAC IDs) were used. | P | T/I | trust |
| AST-04 | The Assistant shall not start `batch` or `hpc` jobs without user confirmation in the UI. | F | T | FE-13 |
| AST-05 | The Assistant's map and chart actions shall be visible in VIZ and reversible (undo or state history). | F | D | — |
| AST-06 | The LLM provider shall be replaceable through configuration, with no FE code change. | F | I | D8 |
| AST-07 | An evaluation set of ≥ 50 (TBR) representative questions with expected tool calls and answers shall be maintained. Task success rate shall be reported for each release. | F | A | TRL |
| AST-08 | The Assistant should accept and respond in French. | F | D | NFR-31 |

---

## 4. Security & data sensitivity

| ID | Requirement | Ph | Ver |
|---|---|---|---|
| SEC-01 | Access control shall be enforced at the Gateway and data services. Client-side hiding alone shall not count as enforcement. | P | T |
| SEC-02 | Data tagged `esdt:sensitivity = restricted` (e.g., raw animal locations) shall never reach `public` users. Only generalized products shall be shown to them (rules per D7). | P | T |
| SEC-03 | Share links, embeds, exports and Assistant answers shall apply the viewer's tier, not the creator's. | P | T |
| SEC-04 | The portal shall meet NASA/JPL IT security requirements for the hosting environment (TLS 1.2+, CSP, dependency scanning in CI). | P | I |

## 5. Interfaces (summary)

| ID | Requirement | Ph | Ver |
|---|---|---|---|
| INT-01 | VIZ/FE shall consume Record, What-Then/Now and What-Next services only through the API Gateway, as defined in IF-VF-01..04. | P | I |
| INT-02 | VIZ shall publish the Viz Control API (IF-VF-05) and keep it backward compatible within a major version. | P | I/T |
| INT-03 | FE shall consume the event stream (IF-VF-04) and recover from disconnects without losing events (`Last-Event-ID`). | F | T |

## 6. Non-functional requirements

| ID | Requirement | Ph | Ver |
|---|---|---|---|
| NFR-01 | Supported clients: latest two major versions of Chrome, Edge, Firefox and Safari on macOS and Windows, and Safari on iPadOS (iPad, 2021 or newer, TBR). | P | T |
| NFR-02 | 3D mode on iPad shall stay within mobile WebGL memory limits, degrading resolution gracefully instead of crashing (no context loss in a 30-minute session, TBR). | F | T |
| NFR-03 | Layouts and controls shall work with touch input and on screens ≥ 1024 px wide. A phone layout is a goal (view-only). | P | D |
| NFR-10 | Map tiles: p95 latency < 1 s cached and < 3 s uncached at the gateway (TBR). | P | T |
| NFR-11 | Time-slider step on a loaded layer: next frame displayed in < 1 s p95 (TBR). | P | T |
| NFR-12 | Initial portal load < 5 s on a 10 Mbps link. It shall stay usable at 2 Mbps (low-bandwidth mode: fewer prefetched tiles, lower resolution) (TBR). | F | T |
| NFR-13 | Concurrency: 50 concurrent users (pilot), 200 (full), with a scaling path to 1000+ for public events (TBR). | P/F | A/T |
| NFR-20 | Values shown in VIZ (point query, charts, statistics) shall match values computed directly from the Record source data within stated numeric tolerance. Verified by automated "science accuracy" tests on reference datasets. | P | T |
| NFR-21 | Map projection, georeferencing and areal statistics shall be correct (areas computed on an equal-area basis). | P | T |
| NFR-30 | The public-facing UI shall conform to Section 508 / WCAG 2.1 AA. | F | I/T |
| NFR-31 | The UI shall be internationalization-ready from the pilot onward. A French translation shall ship with the full release. | P/F | I |
| NFR-40 | Availability during demo and campaign periods ≥ 99% (TBR). Planned maintenance shall be announced through `esdt.system.notice`. | F | A |
| NFR-41 | VIZ/FE shall emit telemetry per IF-VF-09. | F | I |
| NFR-50 | Source code shall be developed openly in the project GitHub organization under the approved open-source license. CI shall run unit, end-to-end (browser) and accessibility tests. | P | I |
| NFR-51 | Deployment shall be containerized and run on the project infrastructure (NASA Science Cloud) from infrastructure-as-code. | P | I |

---

## 7. Requirements VIZ/FE place on other subsystems (for negotiation)

| ID | On | Requirement |
|---|---|---|
| DR-REC-01 | Record | Publish rasters as COG with overviews, or as multiscale Zarr. |
| DR-REC-02 | Record | Populate the `esdt:`, `render`, `raster` and `datacube` STAC metadata on every item (02 §4). |
| DR-REC-03 | Record | Provide the Data Query Service (time series, zonal statistics, histograms) at the stated performance targets (02 §3.c). |
| DR-REC-04 | Record | Emit catalog create/update events to the Event Bus. |
| DR-REC-05 | Record | Tag and enforce data sensitivity, and provide generalized derivatives of restricted data. |
| DR-WX-01 | What-Then/Now, What-Next | Expose analyses through OGC API – Processes with JSON Schema inputs, cost class, progress, and STAC-registered results. |
| DR-WX-02 | What-Next | Publish UQ as linked assets (quantiles or stddev, ensemble members). Pre-compute difference products when grids differ. |
| DR-WX-03 | What-Next | Assign stable scenario IDs, with human-readable names and descriptions for the UI. |
| DR-GW-01 | Gateway / Infra | Single origin, CORS, OIDC/JWT validation, role and tier enforcement, SSE pass-through, CDN for tiles, rate limits. |
| DR-INF-01 | Infra | OTLP collector endpoint, log retention and dashboards for VIZ/FE telemetry. |

## 8. Release plan (VIZ/FE view)

| Release | Scope |
|---|---|
| **Pilot (09/27)** — What-Now demo with PANGEA | MMGIS-based portal; 2D/3D map; STAC discovery; current-state layers (S1–S3); time slider and animation; point query; AOI time series; provenance; permalinks; public/partner tiers; Assistant prototype with data tools and basic UI tools |
| **Full (09/28)** — What-Next demo | Scenario picker and compare modes; UQ rendering; job workflows through OGC Processes; event stream; workspace; exports; French UI; Assistant v1 with confirmation flow and evaluation set |
| **End-to-end (06/29)** — PANGEA infusion | Embed mode; API documentation; 3D Tiles (if selected); exceedance-probability views; performance hardening; TRL assessment evidence from telemetry and test reports |
