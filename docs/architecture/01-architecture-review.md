# Biodiversity ESDT — Architecture Review (Visualization & Front-End perspective)

| | |
|---|---|
| Status | DRAFT for team review — action item from 2026-10-19 meeting |
| Scope | System architecture as shown in the Kickoff deck (2026-09-11, slide 22) and Meeting Notes (slides 22–31), reviewed from the Visualization (VIZ) and Front-End (FE) point of view |
| Milestone | Feeds "Complete ESDT architecture design" (12/26) |
| Companion docs | [02-vis-fe-interfaces.md](02-vis-fe-interfaces.md) (interface definitions), [03-vis-fe-requirements.md](03-vis-fe-requirements.md) (requirements) |

Source material: *Biodiversity DT Kickoff Meeting Sep 11 2026* (PDF), *Biodiversity DT Project Meeting Notes* (ODP), slides 2, 8, 22–31.

---

## 1. Current architecture as drawn (baseline)

The baseline diagram has these elements:

- **External Data Sources:** ForestPlots.net, ForestGEO, AfriTron, Liège U., drone, airborne LiDAR and SAR (AfriSAR), CongoFlux, Movebank, GEDI, GFC/TMF/RADD/GLAD, Landsat/VHR/ALOS-PALSAR.
- **Internally Generated Data:** ancillary data, prior model outputs (ED2.2, emulators) and downscaled climate.
- **Ingest:** acquisition, preprocessing, harmonization, QA/QC and metadata. Reuses CZDT ISS components: CMR Subscription, Localizer, Scraper and the transformation pipelines.
- **Record:** Zarr/COG storage, a STAC catalog, a Search API, TiTiler (OGC API Tiles + STAC API) and GeoServer (WFS + WMTS).
- **What-Then & What-Now:** current-state assessment, habitat suitability and corridor analysis.
- **Model:** the LCLUC and habitat/corridor models. They run in batch or on demand and are invoked by What-Then/Now and What-Next. ED2.2 and the emulators are *not* housed here.
- **What-Next:** forecasting, uncertainty quantification (UQ), risk assessment and decision-support products.
- **API Routing:** REST APIs, the data/services catalog, authentication, user management and scalable deployment.
- **Visualization:** interactive maps, time series, scenario exploration and download/sharing.
- **Front-End:** the UI, workflow tools, analysis configuration and access to results.
- **Users:** scientists, decision makers, conservation partners and the public.
- **Data Storage & Computing Infrastructure:** cloud, HPC and on-prem resources, plus archival, workflow management and monitoring.

Stated VIZ/FE technology direction (slide 28):
- Browser-based 2D/3D visualization that is accurate for engineering and science use.
- Reuse of JPL visualization, the **digital thread** communication framework and **MMGIS**.
- **Bi-directional** communication with the data pipeline.
- **Agentic AI** for natural-language discovery, configuration, execution and exploration.
- Support on Mac, Windows and iPad.

---

## 2. Findings

Severity: **H** means it blocks interface definition, **M** means it must be resolved before the pilot (09/27), and **L** is a clarification.

| # | Sev | Finding | Recommendation |
|---|---|---|---|
| F1 | H | **The data-access path is inconsistent.** On slide 22, Record connects only to What-Then/Now, and VIZ/FE are reached only through API Routing. Slide 24 shows Record (STAC, TiTiler, GeoServer) serving VIZ *directly*. Rendering a map needs tiles straight from TiTiler/GeoServer. | Make the **API Gateway the single public ingress** for every service, including Record's access services. Treat Record's STAC, Search, TiTiler and GeoServer as first-class upstreams of the gateway. Put tile endpoints behind a CDN cache. Redraw the diagram with a Record → Gateway edge. |
| F2 | H | **The VIZ/FE boundary is not defined.** They are two boxes, but slide 27 shows a single integrated app: chat, map and charts. Without a boundary, two teams could build overlapping state management. | VIZ owns the *rendering engine and view state*: the 2D/3D map, layers, time, compare, charts, animation and view export. FE owns the *application*: shell, auth/session, discovery, workflow configuration, job monitoring, workspace, sharing and the Assistant. They meet at an in-browser **Viz Control API** (IF-VF-05). Both the UI and the AI agent drive VIZ through that one API. |
| F3 | H | **The Agentic AI component has no place in the architecture.** It appears only as an FE bullet. Its tool backends, LLM dependency and authorization model are undefined. | Add an **Assistant Service**, owned by FE, with two tool sets. *Data tools* (search, describe, sample, series, stats) wrap gateway APIs, reusing the CZDT ISS agent tools where possible. *UI tools* (add layer, set time, compare, plot) are forwarded to the browser through IF-VF-05. The agent acts **with the user's own credentials and permissions**. Add an LLM provider as an external dependency. |
| F4 | H | **Bi-directional, event-driven communication is claimed but not drawn.** Every arrow into VIZ/FE is request/response. Job progress, "new data available" and digital-thread updates all need a push channel. | Add an **Event Bus** to the core and an **event stream** (SSE or WebSocket) at the gateway (IF-VF-04). Use CloudEvents envelopes for job status, catalog updates and model-run completion. |
| F5 | H | **The model invocation path for users is unclear.** "Workflow tools / Analysis configuration" in FE implies users run models. Slide 25 says models are invoked *only* by What-Then/Now and What-Next. | FE **never calls the Model subsystem directly**. FE submits *analysis jobs* to What-Then/Now and What-Next through an OGC API – Processes–style interface (IF-VF-03), and those subsystems call Model. Results are always registered in Record as STAC items, so VIZ renders every result the same way. |
| F6 | M | **There is no shared scenario/run vocabulary.** What-Next products vary by scenario × time horizon × model × ensemble member or quantile. VIZ cannot build scenario comparison without a consistent way to address these. | Define a **common STAC metadata profile** (`esdt:` extension, proposed in 02 §4). Required properties: `scenario`, `model`, `model_run_id`, `horizon`, UQ asset roles, units and default rendering (STAC `render` extension). The architecture owner (Brian) and Record (Alex) should own this profile. |
| F7 | M | **Time series and zonal statistics have no service.** The Record access list has tiles, features and search, but no service that pulls a time series at a point or polygon across many time steps. That is a core VIZ feature, and the CZDT demo shows the agent relying on it (`plot_series`). Querying TiTiler point by point per item does not scale for multi-decade stacks. | Add a **Data Query Service** (Zarr/xarray-backed) to Record, or a shared analytics component: point/polygon time series, zonal statistics and histograms (IF-VF-02c). |
| F8 | M | **Uncertainty is produced but has no presentation path.** What-Next produces UQ, and EcoDiffusion outputs *distributions*. No VIZ or FE requirement covers it. | VIZ must render uncertainty: quantile and band maps, spread and confidence layers, chart envelopes, and exceedance probability. Producers must publish UQ assets in a known structure (F6). |
| F9 | M | **Sensitive data is not addressed.** Movebank tracks of forest elephants (Critically Endangered) and other species can enable poaching if exposed. The public is listed as a user. | Add **data-sensitivity tiers** to the architecture. Enforce them at the gateway and Record, never only in the UI. Public views of sensitive layers show only generalized or delayed products. Data-owner permissions from Movebank and partners are honored. |
| F10 | M | **User tiers and identity are not defined.** "Authentication / User management" sits in API Routing with no identity provider (IdP) and no role model. | Pick an IdP (e.g., NASA Earthdata Login via OIDC) and define roles: `public` (anonymous, read-only, generalized data), `partner` (full read, download), `analyst` (runs jobs) and `admin`. Decide how African partner institutions get accounts. |
| F11 | M | **Constraints from the deployment context are missing.** Central African partners and PANGEA field teams may have low or intermittent bandwidth. The region's working language is largely **French** (DRC, Rep. of Congo, Gabon, Cameroon, CAR). Public NASA web content must meet **Section 508**. iPad Safari has strict WebGL memory limits. | Capture these as non-functional requirements (03 §6). Open question: is offline or field use (e.g., downloadable map packages for PANGEA field teams) in scope? |
| F12 | M | **3D scope is unspecified.** "3D" could mean a globe, terrain exaggeration of canopy height, or LiDAR point clouds (drone and airborne LiDAR). These differ greatly in cost. | Pilot: 3D globe with draped rasters. Full version: optional canopy-height extrusion and OGC 3D Tiles for selected LiDAR sites. Confirm with the science team which they actually need. |
| F13 | L | "**CMC** / GeoServer visualization" (slide 8) is undefined. | Clarify. It may be a typo for CMR, or an existing JPL component. |
| F14 | L | **API Routing has no owner.** The task list assigns Brian "Architecture, Interface", but the gateway is not mapped to a subsystem team. | Assign an owner. Recommendation: system engineering owns the gateway and its config; each subsystem owns its routes and OpenAPI spec. |
| F15 | L | There is **no external API consumer or PANGEA system interface**. "Web portal + API services" (slide 8) implies programmatic users. PANGEA infusion (06/29) implies a system-to-system interface. | Show the gateway's public API as an external interface. Add a PANGEA interface placeholder covering data exchange and possibly embedding ESDT views (IF-VF-07). |
| F16 | L | **Monitoring is listed only under infrastructure.** User-experience telemetry (errors, latency, usage per use case) is needed to report TRL and adoption. | VIZ/FE emit client telemetry to the infrastructure monitoring stack (IF-VF-09). |

---

## 3. Refined architecture (proposed)

Changes from the baseline are marked **★**.

```mermaid
flowchart LR
  subgraph EXT["External"]
    SRC["External data sources<br/>(GEDI, Landsat, Movebank, plots, LiDAR…)"]
    IDP["★ Identity Provider<br/>(OIDC, e.g. Earthdata Login)"]
    LLM["★ LLM provider"]
    PANGEA["★ PANGEA systems /<br/>external API clients"]
  end

  subgraph CORE["ESDT core (internal)"]
    ING["Ingest"]
    REC["Record<br/>Zarr/COG · STAC · Search<br/>TiTiler · GeoServer<br/>★ Data Query Service"]
    WTN["What-Then &<br/>What-Now"]
    WNX["What-Next"]
    MOD["Model<br/>(LCLUC, habitat/corridor)"]
    BUS[("★ Event Bus")]
  end

  GW["API Gateway ★single ingress<br/>routing · authN/Z · sensitivity tiers<br/>rate limit · ★event stream · CDN"]

  subgraph UX["User-facing"]
    FE["Front-End<br/>app shell · discovery · workflows<br/>jobs · workspace · sharing"]
    AST["★ Assistant Service<br/>(agent + tool server)"]
    VIZ["Visualization<br/>(MMGIS-based)<br/>2D/3D map · time · compare<br/>charts · UQ · animation"]
  end

  USERS(["Scientists · Decision makers<br/>Conservation partners · Public"])

  SRC --> ING --> REC
  WTN <--> MOD
  WNX <--> MOD
  MOD --> REC
  WTN <--> REC
  WNX <--> REC
  REC -. events .-> BUS
  WTN -. events .-> BUS
  WNX -. events .-> BUS

  REC -- "IF-VF-02 STAC/tiles/features/query" --> GW
  WTN -- "IF-VF-03 processes/jobs" --> GW
  WNX -- "IF-VF-03 processes/jobs" --> GW
  BUS -- "IF-VF-04 events" --> GW
  IDP -- "IF-VF-08" --> GW

  GW <--> FE
  GW <--> VIZ
  GW <--> AST
  AST <--> LLM
  FE <-- "IF-VF-05 Viz Control API (in-browser)" --> VIZ
  AST <-- "IF-VF-06 agent tools" --> FE
  GW <-- "IF-VF-07 public API" --> PANGEA
  USERS <--> FE
```

### 3.1 Responsibility split: Visualization vs Front-End

| Concern | VIZ | FE |
|---|---|---|
| 2D map, 3D globe, basemaps, projections | ● | |
| Layer rendering (raster tiles, vectors, 3D Tiles), styling, legends | ● | |
| Time slider, animation, playback | ● | |
| Scenario compare (swipe, side-by-side, difference) | ● | |
| Charts (time series, histograms, scenario bars, UQ envelopes) | ● | |
| Uncertainty rendering | ● | |
| View state serialization (permalink payload) | ● | |
| Export of view (PNG, animated GIF/MP4) | ● | |
| App shell, navigation, responsive layout, i18n, accessibility shell | | ● |
| Sign-in, session, role-aware UI | | ● |
| Catalog discovery and search UI, dataset detail and provenance pages | | ● (VIZ supplies previews) |
| Analysis/workflow configuration, job submit/monitor/cancel | | ● |
| Workspace: saved views, results, share links, downloads/exports of data | | ● |
| Assistant chat UI and Assistant Service | | ● |
| Notifications (job done, new data) | | ● (VIZ refreshes affected layers) |

### 3.2 What VIZ/FE reuse vs build

| Component | Source | Notes |
|---|---|---|
| Map/globe engine, layer config, time-enabled layers | **MMGIS** (NASA-AMMOS, open source) | Confirm the MMGIS version and how it supports STAC/TiTiler/COG. Decide whether to fork or contribute upstream. Use MMGIS's external JS API (`mmgisAPI`) as the base of IF-VF-05; verify its coverage. |
| Event/streaming fabric | JPL **digital thread** | Used for IF-VF-04 fan-out to many clients (Mars 2020 EDL precedent: 1000+ clients). |
| Agent pattern and data tools | **CZDT** natural-language interface (slides 29–30) | Reuse the tool designs (`open_map`, `plot_series`, catalog search). Align tool names with IF-VF-06. |
| Tile, feature and catalog services | **CZDT ISS** via Record | Consumed, not built, by VIZ/FE. |

---

## 4. Decisions requested from the team

| ID | Decision | Proposed | Owner |
|---|---|---|---|
| D1 | Gateway as the single ingress for all services, including tiles (F1) | Yes, with a CDN for tiles | Brian |
| D2 | VIZ/FE boundary and in-browser Viz Control API (F2) | Adopt §3.1 | Marc / VIZ-FE team |
| D3 | Job API standard for What-Then/Now and What-Next (F5) | OGC API – Processes Part 1 (async) | Gary + Brian |
| D4 | STAC `esdt:` metadata profile (F6) | Adopt 02 §4 as the starting point | Alex + Brian |
| D5 | Data Query Service ownership (F7) | Record subsystem | Alex |
| D6 | IdP and roles (F10) | Earthdata Login (OIDC) + 4 roles | Brian |
| D7 | Sensitivity tiers for animal-location data (F9) | Generalize public products, e.g., to ≥10 km grid and/or with a delay. Exact rule set with Roland Kays and Movebank data owners | Antonio + Roland |
| D8 | LLM provider and hosting under NASA AI-use policy (F3) | TBD; keep it swappable behind the Assistant Service | PI + Marc |
| D9 | 3D scope (F12) | Globe + draped rasters (pilot); 3D Tiles LiDAR optional (full) | Antonio + Marc |
| D10 | French localization and offline/field use (F11) | i18n-ready pilot, French UI at full release; offline TBD with PANGEA | Antonio + PANGEA liaison |
