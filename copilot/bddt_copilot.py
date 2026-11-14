#!/usr/bin/env python3
"""
BDDT Assistant server: POST /copilot, answered by Claude on Amazon Bedrock
==========================================================================
The viewer (web/index.html) has a robot "BDDT Assistant" button in the left rail. Without a
server it answers from a built-in command router; with this server it asks Claude.

    browser ──POST /copilot {messages, state, selection, catalog, voice}──► answer()
      answer(): Claude tool-use loop over this file's TOOLS — read-only lookups over the
                repo's own data (data/reference.json, data/tracking/*.json, data/tours/)
                and map commands, which are queued rather than run here
    ◄── {reply, tools:[{name, ok}], cmds:[{op, args}], model}
      the viewer plays cmds through applyCmd (the same path the agent bridge uses)

This is the contract CZDT's console uses (CZDT-agent-demo/czdt_copilot.py), so either
viewer can talk to either server.

It also serves the repo's static files with byte ranges (web/serve-local.py), so one
command runs the whole thing and the viewer finds /copilot on its own origin:

    copilot/.venv/bin/python copilot/bddt_copilot.py            # http://localhost:8765/
    copilot/.venv/bin/python copilot/bddt_copilot.py --port 9000

A viewer served from somewhere else points at it with ?copilot=http://localhost:8765.

Credentials: AWS_BEARER_TOKEN_BEDROCK from .env.bedrock at the repo root (gitignored), read
by AnthropicBedrockMantle. The token never reaches the browser. Nothing here can write: the
tools read files under data/ and queue map commands.

Environment:
    BDDT_COPILOT_MODEL     default anthropic.claude-opus-5-5
    BDDT_COPILOT_FALLBACK  default anthropic.claude-opus-4-8   (used when the model refuses)
    BDDT_COPILOT_REGION    default us-east-1
    BDDT_COPILOT_EFFORT    default low                          (chat answers; voice wants speed)
    BDDT_COPILOT_ORIGINS   extra CORS origins, comma-separated   (localhost is always allowed)
    BDDT_COPILOT           0 turns live answers off (GET /copilot then says live:false)
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import importlib.util
import json
import os
import pathlib
import re
import statistics
import sys
import threading
import time
from urllib.parse import urlparse

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


def _load_env(path: pathlib.Path) -> None:
    """KEY=VALUE lines into os.environ (without overriding what is already set)."""
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_env(ROOT / ".env.bedrock")

import anthropic  # noqa: E402
from anthropic import AnthropicBedrockMantle  # noqa: E402

MODEL = os.environ.get("BDDT_COPILOT_MODEL", "anthropic.claude-opus-5-5")
FALLBACK = os.environ.get("BDDT_COPILOT_FALLBACK", "anthropic.claude-opus-4-8")
REGION = os.environ.get("BDDT_COPILOT_REGION", "us-east-1")
EFFORT = os.environ.get("BDDT_COPILOT_EFFORT", "low")

MAX_ROUNDS = 8          # model turns per question (each may call several tools)
MAX_MESSAGES = 12       # conversation turns kept from the browser
MAX_CHARS = 2000        # per browser message
MAX_RESULT = 12000      # chars of one tool result handed back to the model
TIMEOUT_S = 120         # one model call

SYSTEM = """You are the BDDT Assistant, the chat window inside the Biodiversity Digital Twin
viewer (NASA JPL, Earth System Digital Twins). The viewer is a map of forest structure, land
cover, human pressure and animal-tracking data, focused on Central Africa's forests and the
animals that migrate to them. Layers are grouped "what then" (past), "what now", "what next"
(forecasts) and "what if" (scenarios).

The visitor is looking at the map right now:
- Map tools act on the visitor's map. When you talk about a layer, place or date, show it:
  set_map_layers / fly_to / set_map_date / annotate_map, then say what is on screen.
- Only use layer ids that list_layers returns. Check map_status before describing what is on.
- Every number you state must come from a tool result in this conversation. If no tool gives
  it, say so; do not estimate. Name the dataset a number comes from.
- Pixel values of the raster layers (biomass, canopy height, land cover) are not available to
  you; tell the visitor to click the map, which reads the value under the cursor.
- Keep answers short: at most about 120 words, plain sentences, **bold** for key figures,
  "- " bullets only for lists. No headings, no tables.
- When the request says the visitor is speaking (voice), answer in at most 60 words of plain
  spoken sentences: no bullets, no bold, no ids, no URLs. Dates as words.
"""

# ---------- data ----------
_cache: dict[str, object] = {}
_lock = threading.Lock()


def _json(path: pathlib.Path):
    key = str(path)
    with _lock:
        hit = _cache.get(key)
        mt = path.stat().st_mtime
        if hit and hit[0] == mt:
            return hit[1]
    val = json.loads(path.read_text())
    with _lock:
        _cache[key] = (mt, val)
    return val


def reference_rows() -> list[dict]:
    p = DATA / "reference.json"
    return _json(p).get("rows", []) if p.exists() else []


def tracking_ids() -> list[str]:
    d = DATA / "tracking"
    return sorted(p.stem for p in d.glob("*.json")) if d.exists() else []


def tracking(tid: str) -> dict | None:
    tid = tid.removeprefix("trk_")
    if tid not in tracking_ids():
        return None
    return _json(DATA / "tracking" / f"{tid}.json")


def tours() -> list[dict]:
    p = DATA / "tours" / "index.json"
    return _json(p).get("tours", []) if p.exists() else []


def _day(epoch_s: float) -> str:
    return dt.datetime.fromtimestamp(epoch_s, dt.timezone.utc).strftime("%Y-%m-%d")


def _parse_day(s: str | None, end: bool = False) -> float | None:
    if not s:
        return None
    s = s.strip()
    for fmt, step in (("%Y-%m-%d", dt.timedelta(days=1)), ("%Y-%m", None), ("%Y", None)):
        try:
            d = dt.datetime.strptime(s, fmt).replace(tzinfo=dt.timezone.utc)
        except ValueError:
            continue
        if end:
            if fmt == "%Y-%m-%d":
                d += step
            elif fmt == "%Y-%m":
                d = (d.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
            else:
                d = d.replace(year=d.year + 1)
        return d.timestamp()
    raise ValueError(f"not a date: {s!r} (use YYYY-MM-DD, YYYY-MM or YYYY)")


def _in_bbox(lon, lat, bb):
    return bb is None or (bb[0] <= lon <= bb[2] and bb[1] <= lat <= bb[3])


# ---------- tools ----------
# Each returns a JSON-able result. Map tools append to ctx["cmds"]; the browser plays them.
class ToolError(Exception):
    pass


def t_map_status(ctx, _):
    st = ctx.get("state") or {}
    return {"view": st.get("view"), "time": st.get("time"), "layers_on": st.get("layers") or [],
            "tour": st.get("tour"), "selection": ctx.get("selection"),
            "selection_note": "selection is the visitor's last map click (lon/lat) or a drawn box (bbox)"}


def _catalog(ctx) -> dict[str, dict]:
    """Layer id -> row. The browser's catalog says what this viewer can draw; the repo's
    reference rows and tracking files add what each layer is."""
    out: dict[str, dict] = {}
    for row in ctx.get("catalog") or []:
        if isinstance(row, list) and row:
            out[str(row[0])] = {"id": str(row[0]), "name": row[1] if len(row) > 1 else "",
                                "cat": row[2] if len(row) > 2 else "",
                                "t0": row[3] if len(row) > 3 else "", "t1": row[4] if len(row) > 4 else ""}
    for r in reference_rows():
        o = out.setdefault(r["id"], {"id": r["id"]})
        o.update({"name": r.get("label") or o.get("name", ""), "cat": r.get("cat") or o.get("cat", ""),
                  "group": " / ".join(r.get("group") or []), "period": r.get("period", ""),
                  "unit": r.get("unit", ""), "source": r.get("src", "")})
    for tid in tracking_ids():
        j = tracking(tid) or {}
        o = out.setdefault("trk_" + tid, {"id": "trk_" + tid})
        o.update({"name": o.get("name") or (j.get("label", tid) + ": tracks"), "group": "Animal tracking",
                  "period": f"{j.get('t0', '')} to {j.get('t1', '')}", "taxon": j.get("taxon", ""),
                  "animals": len(j.get("animals", []))})
    return out


def t_list_layers(ctx, a):
    rows = list(_catalog(ctx).values())
    q = (a.get("query") or "").lower().split()
    if q:
        rows = [r for r in rows if all(w in json.dumps(r).lower() for w in q)] or \
               [r for r in rows if any(w in json.dumps(r).lower() for w in q)]
    return {"count": len(rows), "layers": rows[:60]}


def t_describe_layer(ctx, a):
    lid = str(a.get("id", ""))
    j = tracking(lid) if lid.startswith("trk_") or lid in tracking_ids() else None
    if j:
        an = j.get("animals", [])
        return {"id": "trk_" + j["id"], "label": j.get("label"), "taxon": j.get("taxon"),
                "start": j.get("t0"), "end": j.get("t1"), "bbox": j.get("bbox"), "sites": j.get("site"),
                "animals": len(an), "fixes": sum(x.get("n", 0) for x in an),
                "sex": dict(collections.Counter(str(x.get("sex")) for x in an)),
                "stage": dict(collections.Counter(str(x.get("stage")) for x in an)),
                "flight_heights": any(x.get("h") for x in an),
                "citation": j.get("citation"), "doi": j.get("doi"), "license": j.get("license")}
    for r in reference_rows():
        if r["id"] == lid:
            keep = ("id", "label", "group", "cat", "unit", "stands_in", "src", "period", "source_url",
                    "legend", "categorical", "maxzoom")
            return {k: r[k] for k in keep if k in r}
    row = _catalog(ctx).get(lid)
    if row:
        return row
    raise ToolError(f"no layer {lid!r}; call list_layers")


def t_tracking_stats(ctx, a):
    j = tracking(str(a.get("layer", "")))
    if not j:
        raise ToolError(f"not a tracking layer: {a.get('layer')!r}. Tracking layers: "
                        + ", ".join("trk_" + t for t in tracking_ids()))
    bb = a.get("bbox")
    if bb is not None and (not isinstance(bb, list) or len(bb) != 4):
        raise ToolError("bbox is [west, south, east, north]")
    t0, t1 = _parse_day(a.get("start")), _parse_day(a.get("end"), end=True)
    want = str(a.get("animal") or "")
    base = j["base"]
    animals, months, lats, lons, heights = [], collections.Counter(), [], [], []
    first = last = None
    for an in j.get("animals", []):
        if want and an.get("id") != want:
            continue
        ts, cs = an.get("t", []), an.get("c", [])
        n = 0
        a_first = a_last = None
        for i, m in enumerate(ts):
            s = base + m * 60
            if (t0 and s < t0) or (t1 and s >= t1):
                continue
            lon, lat = cs[2 * i], cs[2 * i + 1]
            if not _in_bbox(lon, lat, bb):
                continue
            n += 1
            lats.append(lat); lons.append(lon)
            months[_day(s)[:7]] += 1
            a_first = s if a_first is None else min(a_first, s)
            a_last = s if a_last is None else max(a_last, s)
        for h0, zs in an.get("h") or []:
            for k, z in enumerate(zs):
                s = base + (h0 + 60 * k + 30) * 60
                if (t0 and s < t0) or (t1 and s >= t1):
                    continue
                heights.append(z)
        if n:
            animals.append({"id": an.get("id"), "fixes": n, "first": _day(a_first), "last": _day(a_last),
                            **({"site": an["site"]} if an.get("site") else {})})
            first = a_first if first is None else min(first, a_first)
            last = a_last if last is None else max(last, a_last)
    out = {"layer": "trk_" + j["id"], "label": j.get("label"), "taxon": j.get("taxon"),
           "filter": {"bbox": bb, "start": a.get("start"), "end": a.get("end"), "animal": want or None},
           "animals_with_fixes": len(animals), "animals_in_study": len(j.get("animals", [])),
           "fixes": sum(x["fixes"] for x in animals)}
    if animals:
        out.update({"first_fix": _day(first), "last_fix": _day(last),
                    "lat_range": [round(min(lats), 2), round(max(lats), 2)],
                    "lon_range": [round(min(lons), 2), round(max(lons), 2)],
                    "fixes_by_month_top": dict(months.most_common(12)),
                    "fixes_by_calendar_month": dict(sorted(collections.Counter(
                        k[5:] for k in months.elements()).items())),
                    "animals": sorted(animals, key=lambda x: -x["fixes"])[:12]})
    if heights:
        out["flight_height_m"] = {"samples": len(heights), "median": statistics.median(heights),
                                  "p90": sorted(heights)[int(0.9 * (len(heights) - 1))], "max": max(heights),
                                  "note": "hourly barometric height samples"}
    out["source"] = j.get("citation")
    return out


def t_set_map_layers(ctx, a):
    ids = [str(x) for x in a.get("ids") or []]
    mode = a.get("mode", "add")
    if mode not in ("add", "replace", "remove"):
        raise ToolError("mode is add, replace or remove")
    known = _catalog(ctx)
    bad = [i for i in ids if i not in known]
    if bad:
        raise ToolError(f"unknown layer ids {bad}; call list_layers for valid ids")
    ctx["cmds"].append({"op": "layers", "args": {"ids": ids, "mode": mode}})
    return {"ok": True, "queued": {"ids": ids, "mode": mode}, "names": [known[i].get("name") for i in ids]}


def _bbox(v):
    if not (isinstance(v, list) and len(v) == 4 and all(isinstance(x, (int, float)) for x in v)):
        raise ToolError("bbox is [west, south, east, north] in degrees")
    w, s, e, n = v
    if not (-180 <= w < e <= 180 and -90 <= s < n <= 90):
        raise ToolError("bbox out of range or inverted")
    return v


def t_fly_to(ctx, a):
    if a.get("bbox") is not None:
        args = {"bbox": _bbox(a["bbox"])}
    elif a.get("center") is not None:
        c = a["center"]
        if not (isinstance(c, list) and len(c) == 2):
            raise ToolError("center is [lon, lat]")
        args = {"center": c, "zoom": float(a.get("zoom", 6))}
    else:
        raise ToolError("give bbox or center")
    ctx["cmds"].append({"op": "fly", "args": args})
    return {"ok": True, "queued": args}


def t_set_map_date(ctx, a):
    day = str(a.get("day", ""))
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
        raise ToolError("day is YYYY-MM-DD")
    ctx["cmds"].append({"op": "date", "args": {"day": day}})
    return {"ok": True, "queued": day,
            "note": "the viewer clamps a day outside the visible layers' coverage and says so"}


def t_annotate_map(ctx, a):
    label = str(a.get("label", ""))[:80]
    color = str(a.get("color") or "#ffb000")
    if a.get("bbox") is not None:
        w, s, e, n = _bbox(a["bbox"])
        geom = {"type": "Polygon", "coordinates": [[[w, s], [e, s], [e, n], [w, n], [w, s]]]}
    elif a.get("point") is not None:
        p = a["point"]
        if not (isinstance(p, list) and len(p) == 2):
            raise ToolError("point is [lon, lat]")
        geom = {"type": "Point", "coordinates": p}
    else:
        raise ToolError("give bbox or point")
    ctx["cmds"].append({"op": "annotate", "args": {"label": label, "color": color, "fly": bool(a.get("fly")),
                                                   "features": [{"type": "Feature", "geometry": geom,
                                                                 "properties": {"label": label}}]}})
    return {"ok": True}


def t_clear_map_annotations(ctx, _):
    ctx["cmds"].append({"op": "clear", "args": {}})
    return {"ok": True}


def t_list_tours(ctx, _):
    return {"tours": tours()}


def t_play_tour(ctx, a):
    tid = str(a.get("id", ""))
    if not re.fullmatch(r"[a-z0-9_-]{1,60}", tid, re.I) or not (DATA / "tours" / f"{tid}.json").exists():
        raise ToolError(f"no tour {tid!r}; tours: {[t['id'] for t in tours()]}")
    spec = _json(DATA / "tours" / f"{tid}.json")
    ctx["cmds"].append({"op": "tour", "args": {"spec": {**spec, "id": tid}}})
    return {"ok": True, "title": spec.get("title"), "shots": len(spec.get("shots", []))}


def t_stop_tour(ctx, _):
    ctx["cmds"].append({"op": "tour_stop", "args": {}})
    return {"ok": True}


BBOX = {"type": "array", "items": {"type": "number"}, "minItems": 4, "maxItems": 4,
        "description": "[west, south, east, north] in degrees"}
TOOLS = [
    ("map_status", t_map_status, "What the visitor's map shows now: camera, date, visible layers, tour, last click or drawn box.", {}),
    ("list_layers", t_list_layers, "Layers this viewer can draw, with id, name, group, period and source. Optional query filters by words.",
     {"query": {"type": "string"}}),
    ("describe_layer", t_describe_layer, "Details of one layer: source, period, units; for tracking layers the species, study period, animals, fixes and citation.",
     {"id": {"type": "string"}}, ["id"]),
    ("tracking_stats", t_tracking_stats,
     "Counts from an animal-tracking layer (ids start trk_): animals and GPS/Argos fixes, optionally inside a bbox, a date range and/or for one animal; fixes per month; flight-height stats where recorded.",
     {"layer": {"type": "string"}, "bbox": BBOX, "start": {"type": "string", "description": "YYYY-MM-DD, YYYY-MM or YYYY"},
      "end": {"type": "string", "description": "inclusive; YYYY-MM-DD, YYYY-MM or YYYY"}, "animal": {"type": "string"}}, ["layer"]),
    ("set_map_layers", t_set_map_layers, "Show, replace or hide layers on the visitor's map. mode: add (default), replace (only these), remove.",
     {"ids": {"type": "array", "items": {"type": "string"}}, "mode": {"type": "string", "enum": ["add", "replace", "remove"]}}, ["ids"]),
    ("fly_to", t_fly_to, "Move the visitor's map camera to a bbox, or to a center [lon, lat] with a zoom (0-18).",
     {"bbox": BBOX, "center": {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2}, "zoom": {"type": "number"}}),
    ("set_map_date", t_set_map_date, "Move the viewer's time bar to a day (YYYY-MM-DD).", {"day": {"type": "string"}}, ["day"]),
    ("annotate_map", t_annotate_map, "Draw a labelled callout on the map: a bbox outline or a point. fly=true also frames it.",
     {"label": {"type": "string"}, "bbox": BBOX, "point": {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2},
      "color": {"type": "string", "description": "CSS colour, default amber"}, "fly": {"type": "boolean"}}, ["label"]),
    ("clear_map_annotations", t_clear_map_annotations, "Remove the callouts drawn on the map.", {}),
    ("list_tours", t_list_tours, "Guided story tours the viewer can play.", {}),
    ("play_tour", t_play_tour, "Start a guided tour on the visitor's map by id.", {"id": {"type": "string"}}, ["id"]),
    ("stop_tour", t_stop_tour, "Stop the tour that is playing.", {}),
]
TOOL_DEFS = [{"name": n, "description": d,
              "input_schema": {"type": "object", "properties": p, **({"required": r[0]} if r else {})}}
             for n, _f, d, p, *r in TOOLS]
TOOL_FN = {n: f for n, f, *_ in TOOLS}


# ---------- the loop ----------
_client = None


def client():
    global _client
    if _client is None:
        _client = AnthropicBedrockMantle(aws_region=REGION, timeout=TIMEOUT_S, max_retries=2)
    return _client


def available() -> bool:
    return os.environ.get("BDDT_COPILOT", "1") != "0" and bool(
        os.environ.get("AWS_BEARER_TOKEN_BEDROCK") or os.environ.get("AWS_ACCESS_KEY_ID"))


def _history(raw) -> list[dict]:
    """The browser's [{role, text}] as alternating user/assistant text turns ending on user."""
    out: list[dict] = []
    for m in (raw or [])[-MAX_MESSAGES:]:
        role = m.get("role")
        text = str(m.get("text") or "")[:MAX_CHARS].strip()
        if role not in ("user", "assistant") or not text:
            continue
        if out and out[-1]["role"] == role:
            out[-1]["content"] += "\n\n" + text
        else:
            out.append({"role": role, "content": text})
    while out and out[0]["role"] != "user":
        out.pop(0)
    if not out or out[-1]["role"] != "user":
        raise ValueError("the last message must be the visitor's")
    return out


def _call(model, messages):
    return client().messages.create(
        model=model, max_tokens=16000, system=SYSTEM, tools=TOOL_DEFS, messages=messages,
        thinking={"type": "adaptive"}, output_config={"effort": EFFORT})


def answer(body: dict) -> dict:
    ctx = {"state": body.get("state") or {}, "selection": body.get("selection"),
           "catalog": body.get("catalog") or [], "cmds": []}
    messages = _history(body.get("messages"))
    st = ctx["state"]
    note = (f"\n\n[viewer context: {'the visitor is speaking (voice)' if body.get('voice') else 'typed'}; "
            f"layers on: {', '.join(x.get('id', '') for x in st.get('layers') or []) or 'none'}; "
            f"time: {json.dumps(st.get('time'))}]")
    messages[-1]["content"] += note
    used: list[dict] = []
    model = MODEL
    reply = ""
    for _ in range(MAX_ROUNDS):
        r = _call(model, messages)
        if r.stop_reason == "refusal" and model != FALLBACK:
            model = FALLBACK                      # Bedrock has no server-side fallback
            r = _call(model, messages)
        if r.stop_reason == "refusal":
            reply = "I can't help with that one. Ask me about the map, its layers or the animal tracks."
            break
        text = "".join(b.text for b in r.content if b.type == "text").strip()
        calls = [b for b in r.content if b.type == "tool_use"]
        if r.stop_reason != "tool_use" or not calls:
            reply = text or ("(The answer was cut off.)" if r.stop_reason == "max_tokens" else "")
            break
        messages.append({"role": "assistant", "content": r.content})
        results = []
        for b in calls:
            fn = TOOL_FN.get(b.name)
            try:
                if not fn:
                    raise ToolError(f"unknown tool {b.name}")
                out = json.dumps(fn(ctx, dict(b.input or {})), default=str)[:MAX_RESULT]
                results.append({"type": "tool_result", "tool_use_id": b.id, "content": out})
                used.append({"name": b.name, "ok": True})
            except (ToolError, ValueError, TypeError, KeyError) as e:
                results.append({"type": "tool_result", "tool_use_id": b.id, "content": str(e), "is_error": True})
                used.append({"name": b.name, "ok": False})
        messages.append({"role": "user", "content": results})
    else:
        reply = reply or "That took too many steps. Try a narrower question."
    return {"reply": reply, "tools": used, "cmds": ctx["cmds"], "model": model.removeprefix("anthropic.")}


# ---------- rate limit (the route can be public) ----------
_hits: dict[str, collections.deque] = {}


def allow(ip: str, n: int = 30, window_s: int = 600) -> bool:
    now = time.time()
    with _lock:
        q = _hits.setdefault(ip, collections.deque())
        while q and now - q[0] > window_s:
            q.popleft()
        if len(q) >= n:
            return False
        q.append(now)
        return True


# ---------- HTTP ----------
def _range_handler():
    """web/serve-local.py's RangeHandler (pmtiles needs byte ranges). Its module reads a port
    from sys.argv at import, so import it with a clean argv."""
    spec = importlib.util.spec_from_file_location("serve_local", ROOT / "web" / "serve-local.py")
    mod = importlib.util.module_from_spec(spec)
    argv, sys.argv = sys.argv, sys.argv[:1]
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.argv = argv
    return mod.RangeHandler, mod.Server


RangeHandler, Server = _range_handler()
EXTRA_ORIGINS = {o.strip().rstrip("/") for o in os.environ.get("BDDT_COPILOT_ORIGINS", "").split(",") if o.strip()}


def _origin_ok(origin: str) -> bool:
    if not origin:
        return False
    if origin.rstrip("/") in EXTRA_ORIGINS:
        return True
    h = urlparse(origin).hostname or ""
    return h in ("localhost", "127.0.0.1", "::1") or h.endswith(".localhost")


class Handler(RangeHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(ROOT), **kw)

    def log_message(self, fmt, *args):
        if "/copilot" in (self.path or ""):
            super().log_message(fmt, *args)

    def _cors(self):
        o = self.headers.get("Origin", "")
        if _origin_ok(o):
            self.send_header("Access-Control-Allow-Origin", o)
            self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Access-Control-Max-Age", "600")

    def _send(self, code: int, obj: dict):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        self._cors()
        self.end_headers()
        self.wfile.write(b)

    def _is_copilot(self):
        return urlparse(self.path).path.rstrip("/") == "/copilot"

    def do_OPTIONS(self):
        if not self._is_copilot():
            return self._send(404, {"error": "not found"})
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_GET(self):
        if self._is_copilot():
            return self._send(200, {"live": available(), "model": MODEL.removeprefix("anthropic.")})
        if self.path.split("?")[0] in ("", "/"):
            self.send_response(302)
            self.send_header("Location", "/web/index.html")
            self.end_headers()
            return
        return super().do_GET()

    def do_POST(self):
        if not self._is_copilot():
            return self._send(404, {"error": "not found"})
        o = self.headers.get("Origin", "")
        if o and not _origin_ok(o) and o != f"http://{self.headers.get('Host', '')}":
            return self._send(403, {"error": "origin not allowed"})
        if not available():
            return self._send(503, {"error": "live answers are off on this server"})
        if not allow(self.client_address[0]):
            return self._send(429, {"error": "Too many questions in a short time. Wait a few minutes."})
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if n > 400_000:
                return self._send(413, {"error": "request too large"})
            body = json.loads(self.rfile.read(n) or b"{}")
            t0 = time.time()
            out = answer(body)
            out["seconds"] = round(time.time() - t0, 1)
            return self._send(200, out)
        except ValueError as e:
            return self._send(400, {"error": str(e)})
        except anthropic.RateLimitError:
            return self._send(429, {"error": "The model is busy. Try again in a moment."})
        except anthropic.AuthenticationError:
            return self._send(502, {"error": "The Bedrock token was rejected; it may have expired. Refresh .env.bedrock."})
        except anthropic.PermissionDeniedError:
            return self._send(502, {"error": "This AWS account has no access to the model."})
        except anthropic.APIStatusError as e:
            return self._send(502, {"error": f"The model service answered {e.status_code}."})
        except anthropic.APIConnectionError:
            return self._send(502, {"error": "Could not reach the model service."})


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--port", type=int, default=int(os.environ.get("PORT", 8765)))
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--ask", help="answer one question on the command line and exit")
    a = ap.parse_args()
    if a.ask:
        print(json.dumps(answer({"messages": [{"role": "user", "text": a.ask}]}), indent=1))
        return
    print(f"model   {MODEL} (fallback {FALLBACK}) in {REGION}, effort {EFFORT}")
    print(f"token   {'present' if available() else 'MISSING: put AWS_BEARER_TOKEN_BEDROCK in .env.bedrock'}")
    with Server((a.host, a.port), Handler) as httpd:
        print(f"viewer  http://localhost:{a.port}/web/index.html   (Ctrl-C to stop)")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nstopped")


if __name__ == "__main__":
    main()
