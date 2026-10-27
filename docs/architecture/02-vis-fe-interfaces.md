# Visualization & Front-End Subsystems — Interface Definitions

| | |
|---|---|
| Status | DRAFT (proposed). Every value marked **TBR** is to be reviewed and every **TBD** is to be determined. |
| Owner | Visualization & Front-End team (Marc, KS, Peter) |
| Related | [01-architecture-review.md](01-architecture-review.md), [03-vis-fe-requirements.md](03-vis-fe-requirements.md) |

## 1. Interface summary

| ID | Interface | Provider → Consumer | Protocol / standard | Pilot (09/27) | Full (09/28) |
|---|---|---|---|---|---|
| IF-VF-01 | Front-End ↔ API Gateway (portal APIs) | Gateway → FE | HTTPS REST/JSON, OpenAPI 3.1 | ● | ● |
| IF-VF-02 | Record data access (catalog, tiles, features, query) | Record (via Gateway) → VIZ, FE, Assistant | STAC API 1.0, OGC API Tiles/WMTS, OGC API Features/WFS, Data Query REST | ● | ● |
| IF-VF-03 | Analysis/forecast job execution | What-Then/Now, What-Next (via Gateway) → FE, Assistant | OGC API – Processes Part 1 (async) | ○ (What-Now) | ● |
| IF-VF-04 | Event stream (job status, catalog updates) | Event Bus / digital thread (via Gateway) → FE, VIZ | SSE (default) or WebSocket, CloudEvents 1.0 JSON | ○ | ● |
| IF-VF-05 | Viz Control API (in-browser) | VIZ → FE, Assistant UI tools | TypeScript API + DOM events | ● | ● |
| IF-VF-06 | Assistant tools | Assistant Service ↔ Gateway APIs / FE | MCP (Model Context Protocol) tools; UI tools relayed to IF-VF-05 | ○ | ● |
| IF-VF-07 | External/PANGEA access (share links, embed, public API) | FE/Gateway → external | Permalink URL, iframe embed, public REST | ○ | ● |
| IF-VF-08 | Identity | IdP → Gateway → FE | OIDC Authorization Code + PKCE, JWT | ● | ● |
| IF-VF-09 | Telemetry | VIZ/FE → Infrastructure monitoring | OpenTelemetry (OTLP/HTTP) | ○ | ● |

● required, ○ partial / prototype.

General conventions that apply to all HTTP interfaces:
- All browser-facing calls go through the **API Gateway** at a single origin (e.g., `https://<esdt-host>/api/...`). CORS is enabled for registered origins only.
- Times are ISO 8601 UTC. Geometry is GeoJSON in EPSG:4326 for exchange. Map tiles are served in EPSG:3857 (2D) and in WGS84 / the globe tiling scheme (3D).
- Errors use RFC 9457 `application/problem+json`.
- Every response that serves data carries a `X-ESDT-Sensitivity` header (`public` | `restricted`), so the client can label the view.
- APIs are versioned in the path (`/v1/`). A breaking change requires a new version and a 3-month (TBR) overlap.

---

## 2. IF-VF-01 — Front-End ↔ API Gateway (portal APIs)

Portal-specific services, owned by FE and routed through the Gateway.

| Endpoint | Method | Purpose |
|---|---|---|
| `/api/v1/me` | GET | Current user, roles, preferences (language, units) |
| `/api/v1/workspace/views` | GET, POST | List and save view states (IF-VF-05 `ViewState`) |
| `/api/v1/workspace/views/{id}` | GET, PUT, DELETE | Manage one saved view |
| `/api/v1/share` | POST | Create a short share link for a `ViewState`. Returns `{id, url}` |
| `/api/v1/share/{id}` | GET | Resolve a share link. The sensitivity tier is re-evaluated for the *viewer* |
| `/api/v1/exports` | POST | Request a data export: subset by bbox/polygon, time and variables; format GeoTIFF, NetCDF, CSV or GeoJSON. Runs as an async job (returns a job ID; status via IF-VF-04) |
| `/api/v1/exports/{id}` | GET | Export status and a signed download URL |
| `/api/v1/assistant/sessions` | POST | Start an Assistant conversation (IF-VF-06) |
| `/api/v1/assistant/sessions/{id}/messages` | POST | Send a message. Streams the response over SSE |

Each saved or shared object stores `stac_item_ids` and the `model_run_id`s it depends on, so a view can be reproduced later (provenance).

---

## 3. IF-VF-02 — Record data access

Provider: Record subsystem (CZDT ISS components). The VIZ/FE team does not implement these endpoints. It **requires** them in the forms below.

### 3.a Catalog & search (STAC API 1.0)

- `GET /api/v1/stac/collections`, `/collections/{cid}`, `/collections/{cid}/items`
- `GET|POST /api/v1/stac/search`
- Conformance classes required: core, item-search, **filter (CQL2)**, sort, fields.
- Free-text discovery (FE search box, Assistant) uses the Record Search API (`/api/v1/search?q=`). Its results must resolve to STAC collection or item IDs.

### 3.b Raster & vector rendering

| Data type | Service | Endpoint pattern (TBR) | Consumer |
|---|---|---|---|
| COG / Zarr rasters | TiTiler (OGC API Tiles) | `/api/v1/tiles/collections/{cid}/items/{iid}/tiles/{tms}/{z}/{x}/{y}?assets=&rescale=&colormap_name=&expression=` | VIZ 2D/3D |
| Time-series mosaics | TiTiler mosaic / STAC search tiles | `/api/v1/tiles/searches/{search_id}/tiles/{tms}/{z}/{x}/{y}?datetime=` | VIZ time slider |
| Point value | TiTiler | `/api/v1/tiles/.../point/{lon},{lat}` | VIZ click query |
| Vectors (protected areas, corridors, plots, roads) | GeoServer (WFS / OGC API Features), vector tiles (MVT) | `/api/v1/features/collections/{cid}/items?bbox=&datetime=` and `/api/v1/vt/{layer}/{z}/{x}/{y}.pbf` | VIZ |
| LiDAR / 3D (full version, optional) | OGC 3D Tiles | `/api/v1/3dtiles/{tileset}/tileset.json` | VIZ 3D |

**Difference maps** (scenario or time comparison) are computed on the fly with TiTiler `expression` when both inputs share a grid. Otherwise What-Next pre-computes them as STAC items with role `difference`.

### 3.c Data Query Service (new — see review finding F7)

| Endpoint | Method | Input | Output |
|---|---|---|---|
| `/api/v1/query/timeseries` | POST | `{collection, variable, geometry (Point or Polygon), datetime: [start,end], reducer: mean\|median\|sum\|min\|max, quantiles?: [..], scenario?, model_run_id?}` | `{units, times[], values[], quantiles?: {p05: [], p95: []}, n_pixels, provenance: {item_ids[], model_run_id}}` |
| `/api/v1/query/zonal` | POST | `{collection(s), variable(s), geometry \| feature_collection_ref, datetime, reducers[]}` | Statistics per feature and per variable, with units |
| `/api/v1/query/histogram` | POST | `{collection, variable, geometry, datetime, bins}` | `{edges[], counts[]}` |

Performance targets (TBR):
- Point time series of ≤ 50 years of annual data, or ≤ 5 years of monthly data: **p95 < 2 s**.
- Zonal statistics for a polygon ≤ 10,000 km² at 30 m: **p95 < 10 s**. Larger requests return 202 and an async job.

### 3.d Requirements VIZ/FE place on published data

These are derived requirements on Record and on the data producers (also listed in 03 §7):

1. Raster assets are **COG with internal overviews**, or **Zarr with multiscale pyramids**, so they render at every zoom level.
2. Each item carries the `esdt:` profile (§4) and the STAC `render` extension (default rescale and colormap), so a layer has correct styling the first time it is displayed.
3. Units, `nodata` and the valid range are populated (`raster:bands`).
4. Uncertainty is published as **sibling assets** of the same item, with roles `uncertainty` plus `quantile-05`, `quantile-50`, `quantile-95` or `stddev`. It is not published as separate unlinked collections.

---

## 4. Shared STAC metadata profile (`esdt:`) — proposed

Owner: architecture (Brian) and Record (Alex). VIZ/FE consume it.

| Property | Type | Example | Used by VIZ/FE for |
|---|---|---|---|
| `esdt:domain` | enum | `what-then` \| `what-now` \| `what-next` | Navigation, filtering |
| `esdt:product` | string | `canopy_height`, `agb`, `lclu`, `habitat_suitability`, `corridor` | Layer grouping, legend, Assistant grounding |
| `esdt:scenario` | string \| null | `historical`, `bau`, `ssp2-4.5_lu-bau` | Scenario picker, comparison |
| `esdt:model` | string | `ED2.2`, `ED2-emulator-ecodiffusion`, `lcluc-v1` | Provenance panel |
| `esdt:model_run_id` | string | `wnx-2028-03-14-0007` | Reproducibility, share links |
| `esdt:horizon` | string | `2030`, `2050`, `2100` | Time slider ticks for forecasts |
| `esdt:ensemble_member` | int \| null | `12` | UQ views |
| `esdt:sensitivity` | enum | `public` \| `restricted` | Gateway enforcement, UI badge |
| `esdt:version` | semver | `1.2.0` | "What changed" notices |
| `esdt:source_datasets` | string[] | STAC IDs | Lineage graph |

Collections that vary in time, scenario or ensemble also declare the STAC **datacube** extension (`cube:dimensions`). VIZ builds its time and scenario controls from it automatically.

---

## 5. IF-VF-03 — Analysis & forecast jobs (OGC API – Processes)

Providers: What-Then/Now and What-Next. Consumers: FE workflow tools and the Assistant. Model is never called directly.

| Endpoint | Method | Purpose |
|---|---|---|
| `/api/v1/processes` | GET | List the available analyses (e.g., `habitat-suitability-current`, `corridor-analysis`, `forest-forecast-scenario`, `scenario-compare`) |
| `/api/v1/processes/{pid}` | GET | Process description: inputs with JSON Schema, outputs, **cost class** (`interactive` < 30 s, `batch` minutes–hours, `hpc` needs approval), allowed roles |
| `/api/v1/processes/{pid}/execution` | POST (`Prefer: respond-async`) | Submit a job. Returns `201` with a `Location: /jobs/{jobId}` header |
| `/api/v1/jobs/{jobId}` | GET | Status (`accepted`, `running`, `successful`, `failed`, `dismissed`) and `progress` (0–100) |
| `/api/v1/jobs/{jobId}/results` | GET | Results as **STAC item references** registered in Record. Small numeric results may be returned inline |
| `/api/v1/jobs/{jobId}` | DELETE | Cancel |

Rules:
- FE builds configuration forms **automatically from the process input JSON Schema**, so new analyses need no front-end code change.
- Every job result is a STAC item, so VIZ renders it the same way as any other product. There is no special result-rendering path.
- Jobs of cost class `hpc` require explicit user confirmation and the `analyst` role. The Assistant can only *propose* them.

---

## 6. IF-VF-04 — Event stream

- Endpoint: `GET /api/v1/events?topics=jobs,catalog,system` (SSE). A WebSocket fallback at `/api/v1/events/ws` is TBD.
- The Gateway filters events by user permissions. Users only receive events for their own jobs and for collections they can read.
- Envelope: CloudEvents 1.0, JSON format.

| `type` | `data` | VIZ/FE reaction |
|---|---|---|
| `esdt.job.status` | `{jobId, processId, status, progress, message}` | Job monitor update and toast. On `successful`, an "Open results" action |
| `esdt.catalog.item.created` / `.updated` | `{collection, itemId, datetime, esdt:version}` | Refresh affected visible layers. Show a "new data" badge |
| `esdt.model_run.completed` | `{model_run_id, scenario, collections[]}` | Make the new scenario available in pickers |
| `esdt.system.notice` | `{level, text, until}` | Banner (maintenance, degraded service) |

Delivery: at-least-once. Clients de-duplicate by CloudEvents `id`. On reconnect, the client sends `Last-Event-ID` and the Gateway replays the last 15 minutes (TBR).

Fan-out may use the JPL digital-thread framework behind the Gateway. Clients see only the interface above.

---

## 7. IF-VF-05 — Viz Control API (in-browser)

Provider: VIZ. Consumers: FE components and the Assistant UI tool relay. This is the *only* way anything outside VIZ changes what the map and charts show. It is a façade over MMGIS internals (`mmgisAPI`, to be verified), so the MMGIS version can change without breaking FE.

```ts
// Version of this contract; FE checks compatibility at startup.
export const VIZ_API_VERSION = "1.0";

export interface VizController {
  // Layers
  addLayer(spec: LayerSpec): Promise<LayerHandle>;
  updateLayer(id: string, patch: Partial<LayerSpec>): void;
  removeLayer(id: string): void;
  listLayers(): LayerHandle[];

  // View & time
  setView(view: ViewSpec): Promise<void>;          // animated fly-to
  setTime(time: TimeSpec): void;
  play(opts?: { stepMs?: number; loop?: boolean }): void;
  pause(): void;

  // Comparison & charts
  setCompare(spec: CompareSpec | null): void;
  openChart(req: ChartRequest): Promise<ChartHandle>;   // uses IF-VF-02c
  closeChart(id: string): void;

  // State, export
  getState(): ViewState;                            // serializable → permalink/workspace
  setState(state: ViewState): Promise<void>;
  exportImage(opts?: { width?: number; height?: number; includeLegend?: boolean }): Promise<Blob>;
  exportAnimation(opts: { format: "gif" | "mp4"; time: TimeSpec; stepMs: number }): Promise<Blob>;

  // Events
  on<E extends keyof VizEvents>(event: E, cb: (e: VizEvents[E]) => void): () => void;
}

export interface LayerSpec {
  id?: string;
  title?: string;
  source:
    | { type: "stac-item"; collection: string; item: string; asset?: string }
    | { type: "stac-collection"; collection: string; asset?: string; filter?: object } // time-enabled mosaic
    | { type: "features"; collection: string; filter?: object }
    | { type: "vector-tiles"; layer: string }
    | { type: "3dtiles"; tileset: string }
    | { type: "geojson"; data: GeoJSON.FeatureCollection };                 // user-drawn / uploaded AOIs
  style?: { colormap?: string; rescale?: [number, number]; expression?: string; opacity?: number; vector?: object };
  uncertainty?: { mode: "none" | "band" | "hatch" | "opacity" | "side-by-side"; asset?: string };
  visible?: boolean;
}

export type TimeSpec = { instant: string } | { start: string; end: string };
export interface ViewSpec { mode?: "2d" | "3d"; center?: [number, number]; zoom?: number; bbox?: [number, number, number, number]; bearing?: number; pitch?: number; }
export interface CompareSpec { mode: "swipe" | "side-by-side" | "difference"; left: string; right: string; } // layer ids
export interface ChartRequest { kind: "timeseries" | "histogram" | "scenario-bars"; layers: string[]; geometry: GeoJSON.Geometry; reducer?: string; showUncertainty?: boolean; }

export interface ViewState {
  v: "1";
  view: ViewSpec;
  time?: TimeSpec;
  layers: LayerSpec[];
  compare?: CompareSpec | null;
  charts?: ChartRequest[];
  provenance: { stac_item_ids: string[]; model_run_ids: string[]; created: string };
}

export interface VizEvents {
  ready: { version: string };
  viewChanged: ViewSpec;
  timeChanged: TimeSpec;
  layerChanged: { id: string; change: "added" | "updated" | "removed" | "loaded" | "error"; error?: string };
  pointQueried: { lon: number; lat: number; values: Array<{ layerId: string; value: number | null; units?: string }> };
  featureSelected: { layerId: string; feature: GeoJSON.Feature };
  aoiDrawn: { geometry: GeoJSON.Geometry };
  error: { code: string; message: string };
}
```

The `ViewState` JSON is the payload for permalinks (encoded in the URL fragment when it is ≤ 2 KB; otherwise stored through `/api/v1/share`), saved views, and Assistant answers ("open this in the map").

---

## 8. IF-VF-06 — Assistant tools

The Assistant Service (FE-owned backend) runs the agent loop against an external LLM. Tools fall into two groups:

| Group | Tool | Backed by | Side effects |
|---|---|---|---|
| Data (server-side; reuse/align with CZDT ISS agent tools) | `search_catalog(query, bbox?, datetime?, domain?)` | Search API + STAC | none |
| | `describe_dataset(collection_id)` | STAC | none |
| | `sample_point(collection, variable, lon, lat, datetime)` | TiTiler point / Data Query Service | none |
| | `get_timeseries(...)`, `get_zonal_stats(...)` | Data Query Service | none |
| | `list_analyses()`, `describe_analysis(pid)` | IF-VF-03 | none |
| | `run_analysis(pid, inputs)` | IF-VF-03 | **creates job. Needs user confirmation for `batch`/`hpc` cost classes** |
| UI (relayed to the browser → IF-VF-05) | `show_layer`, `set_time`, `set_view`, `compare`, `open_chart`, `get_view_state` | Viz Control API | changes the user's view only |

Rules:
- The agent calls tools with the **user's own token**. It never sees data the user cannot see.
- Every quantitative statement in a response must come from a tool result. The UI shows the tool calls and the STAC IDs used, as in the CZDT demo.
- Tool schemas are published as an MCP server, so external agents (e.g., PANGEA tooling) can reuse the data tools.
- Conversation logs are retained for N days (TBD) to evaluate the assistant. Users are told this on first use.

---

## 9. IF-VF-07 — External / PANGEA access

- **Permalink:** `https://<esdt-host>/map#s=<base64url(ViewState)>` or `/s/{shareId}`.
- **Embed:** `https://<esdt-host>/embed?s=...` renders a VIZ-only, chrome-less, read-only view for PANGEA web pages or reports. It also allows a `postMessage` subset of IF-VF-05 (`setTime`, `setView`, `ready`, `timeChanged`) from allow-listed origins.
- **Programmatic:** external clients use the same Gateway APIs (IF-VF-02, -03) with API tokens. FE hosts the API documentation pages, rendered from each subsystem's OpenAPI spec.
- PANGEA system-to-system data exchange (e.g., ingesting field observations) belongs to Ingest, not VIZ/FE (TBD with the PANGEA liaison).

## 10. IF-VF-08 — Identity

- OIDC Authorization Code + PKCE from the browser. The IdP is TBD (proposed: NASA Earthdata Login).
- The Gateway validates JWTs and maps them to roles: `public` (anonymous), `partner`, `analyst`, `admin`.
- FE adapts the UI to roles (e.g., hides Run for `public`). **Enforcement happens only at the Gateway and Record.**

## 11. IF-VF-09 — Telemetry

- OpenTelemetry web SDK sends to the infrastructure collector (OTLP/HTTP).
- Signals: page and route loads, tile and query latency, JS errors, WebGL context loss, job submit-to-view latency, Assistant tool-call counts and failures, and feature usage per use case (What-Then, What-Now, What-Next).
- No PII beyond a pseudonymous user ID. Respect the "do not track" preference for the `public` role.
