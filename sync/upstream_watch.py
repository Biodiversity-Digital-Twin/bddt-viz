#!/usr/bin/env python3
"""
MMGIS upstream watch — what did NASA-AMMOS/MMGIS change since we last looked?
=============================================================================
MMGIS-Lite borrows from MMGIS and hands features back to it, so each upstream
release raises three questions: what should we mirror, what now overlaps with
something we built (or are about to contribute), and what breaks our readers
(the mission config shape that sync/mission_sync.py parses). This script turns
the diff between the last reviewed upstream commit and the head of
`development` into a report that answers them.

    python3 sync/upstream_watch.py                    # write sync/reports/<date>-<from>..<to>.md
    python3 sync/upstream_watch.py --stdout           # print the report, write nothing
    python3 sync/upstream_watch.py --mark-reviewed    # after a human read the report: advance the marker

The marker lives in sync/upstream.json and moves ONLY on --mark-reviewed. A run
that nobody read must not hide its changes from the next one.

Upstream ships from `development` with versions like 5.4.6-20261020 in package.json
and tags only some releases (plain semver, no `v`), so the watch follows the
branch and reports the version string, not tags.

Standard library only. GITHUB_TOKEN, when set, is sent to api.github.com to lift
the unauthenticated rate limit (60 requests/hour; one run uses about four).
"""
from __future__ import annotations
import argparse, datetime as dt, json, os, re, sys, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
STATE = HERE / "upstream.json"
REPORTS = HERE / "reports"
CONTRIBUTE = ROOT / "contribute"

API = "https://api.github.com"
RAW = "https://raw.githubusercontent.com"
UA = {"User-Agent": "mmgis-lite-upstream-watch/1.0", "Accept": "application/vnd.github+json"}
TIMEOUT = 60

# Where an upstream change lands, and what it means for MMGIS-Lite. First match wins,
# so the specific paths come before the catch-alls. The paths are the 5.4 plugin
# layout (plugins/<container>/<kind>/<Name>/plugin.json).
AREAS = [
    (r"^plugins/core/layertypes/([^/]+)/", "Layer type",
     "a layer type's plugin.json config tabs are the mission-config keys mission_sync.py classifies"),
    (r"^configure/src/metaconfigs/", "Mission config schema",
     "mission-level keys (time, look, panels); check mission_sync.py still reads what it needs"),
    (r"^plugins/core/backend/Config/", "Config API",
     "/api/configure/get is what mission_sync.py fetches"),
    (r"^plugins/core/tools/([^/]+)/", "Tool", "feature parity with the map's own tools"),
    (r"^plugins/core/backend/([^/]+)/", "Backend", None),
    (r"^(API/plugin|API/updateTools|plugin-cli/|plugins/README)", "Plugin system",
     "the contract every contribute/ port is written against"),
    (r"^src/essence/mmgisAPI/", "mmgisAPI",
     "the window API an embed/agent bridge would drive"),
    (r"^src/essence/services/QueryURL", "Deep links", "parity with web/ URL parameters"),
    (r"^src/essence/Basics/TimeControl_/", "Time", "parity with the time slider"),
    (r"^src/essence/Basics/Globe_/", "3D globe", None),
    (r"^src/essence/Basics/(Map_|Layers_)/", "2D map and layers", None),
    (r"^(tests/|.*\.spec\.js$|playwright)", "Tests", None),
    (r"^docs/", "Docs", None),
    (r"(^|/)(package(-lock)?\.json)$", "Dependencies", None),
]


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def get(url: str) -> bytes:
    h = dict(UA)
    if url.startswith(API) and os.environ.get("GITHUB_TOKEN"):
        h["Authorization"] = f"Bearer {os.environ['GITHUB_TOKEN']}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=TIMEOUT) as r:
        return r.read()


def get_json(url: str):
    return json.loads(get(url))


def version_at(repo: str, sha: str) -> str:
    return json.loads(get(f"{RAW}/{repo}/{sha}/package.json"))["version"]


def vkey(v: str) -> tuple:
    """5.4.6-20261020 -> (5, 4, 6, 20261020); a non-numeric suffix sorts as 0."""
    m = re.match(r"(\d+)\.(\d+)\.(\d+)(?:-(\d+))?", v.strip())
    return tuple(int(x or 0) for x in m.groups()) if m else (0,)


def changelog_since(text: str, base_version: str) -> list[tuple[str, str]]:
    """The `## <version>` sections newer than base_version, newest first."""
    out, cur, buf = [], None, []
    for line in text.splitlines():
        m = re.match(r"^##\s+(\d+\.\d+\.\d+\S*)\s*$", line)
        if m:
            if cur:
                out.append((cur, "\n".join(buf).strip()))
            cur, buf = m.group(1), []
        elif cur:
            buf.append(line)
    if cur:
        out.append((cur, "\n".join(buf).strip()))
    base = vkey(base_version)[:3]
    return [(v, body) for v, body in out if vkey(v)[:3] > base]


def classify(path: str):
    for rx, area, why in AREAS:
        m = re.match(rx, path)
        if m:
            # Only the plugin-folder patterns capture a name; the rest group alternatives.
            return area, (m.group(1) if area in ("Layer type", "Tool", "Backend") else None), why
    return "Other", None, None


def backlog_watches() -> dict[str, list[str]]:
    """{feature: [regex, ...]} from each contribute/<feature>/SPEC.md `watch:` line."""
    out = {}
    for spec in sorted(CONTRIBUTE.glob("*/SPEC.md")):
        m = re.search(r"^watch:\s*\[(.*)\]\s*$", spec.read_text(), re.M)
        if m:
            out[spec.parent.name] = [w.strip().strip("'\"") for w in m.group(1).split(",") if w.strip()]
    return out


def build_report(state: dict, head_sha: str, head_version: str, cmp: dict, changelog: str) -> str:
    repo, base_sha, base_version = state["repo"], state["reviewed"]["sha"], state["reviewed"]["version"]
    files = cmp.get("files") or []
    commits = cmp.get("commits") or []
    today = dt.date.today().isoformat()

    by_area: dict[str, dict] = {}
    for f in files:
        area, name, why = classify(f["filename"])
        a = by_area.setdefault(area, {"why": why, "names": set(), "files": []})
        if name:
            a["names"].add(name)
        elif area == "Other":    # no plugin name to show, so show where in the tree it is
            a["names"].add("/".join(f["filename"].split("/")[:2]))
        a["files"].append(f)

    corpus = "\n".join([c["commit"]["message"] for c in commits] + [f["filename"] for f in files]
                       + [changelog])
    overlaps = {}
    for feature, pats in backlog_watches().items():
        hits = sorted({m.group(0) for p in pats for m in re.finditer(p, corpus, re.I)})
        if hits:
            overlaps[feature] = hits

    L = [f"# MMGIS upstream: {base_version} → {head_version}", "",
         f"*{today}* · `{repo}` `development` · "
         f"[{base_sha[:8]}…{head_sha[:8]}](https://github.com/{repo}/compare/{base_sha}...{head_sha}) · "
         f"{cmp.get('ahead_by', len(commits))} commits, {len(files)} files", ""]
    if cmp.get("ahead_by", 0) > len(commits) or len(files) >= 300:
        L += ["> The compare API truncates at 250 commits / 300 files; this range is larger, so "
              "the lists below are partial. Review in smaller steps or locally.", ""]

    L += ["## Decide", "",
          "For each item: **adopt** (mirror in MMGIS-Lite), **skip**, or **contribute** "
          "(we have it; upstream doesn't). Then run `python3 sync/upstream_watch.py --mark-reviewed`.", ""]

    L += ["## Overlap with the contribute/ backlog", ""]
    if overlaps:
        for feature, hits in overlaps.items():
            L.append(f"- **{feature}** — upstream mentions {', '.join(f'`{h}`' for h in hits)}. "
                     f"Check whether upstream now does what `contribute/{feature}` proposes.")
    else:
        L.append("- none")
    L.append("")

    L += ["## Changed areas", "", "| area | what | files | why it matters here |", "|---|---|---|---|"]
    order = [a for _, a, _ in AREAS] + ["Other"]
    for area in sorted(by_area, key=order.index):
        a = by_area[area]
        L.append(f"| {area} | {', '.join(sorted(a['names'])) or '—'} | {len(a['files'])} | {a['why'] or ''} |")
    L.append("")

    if changelog:
        L += ["## CHANGELOG entries", "", changelog, ""]

    L += ["## Commits", ""]
    for c in reversed(commits):
        first = c["commit"]["message"].splitlines()[0]
        L.append(f"- [`{c['sha'][:8]}`](https://github.com/{repo}/commit/{c['sha']}) {first}")
    L.append("")
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--stdout", action="store_true", help="print the report; write nothing")
    ap.add_argument("--mark-reviewed", nargs="?", const="HEAD", metavar="SHA",
                    help="advance the reviewed marker to SHA (default: head of the branch)")
    a = ap.parse_args(argv)

    state = json.loads(STATE.read_text())
    repo, branch = state["repo"], state["branch"]

    if a.mark_reviewed:
        sha = a.mark_reviewed
        if sha == "HEAD":
            sha = get_json(f"{API}/repos/{repo}/commits/{branch}")["sha"]
        state["reviewed"] = {"sha": sha, "version": version_at(repo, sha),
                             "at": dt.date.today().isoformat()}
        STATE.write_text(json.dumps(state, indent=2) + "\n")
        log(f"reviewed marker → {state['reviewed']['version']} ({sha[:8]})")
        return 0

    head_sha = get_json(f"{API}/repos/{repo}/commits/{branch}")["sha"]
    base_sha = state["reviewed"]["sha"]
    if head_sha == base_sha:
        log(f"no upstream change since {state['reviewed']['version']} ({base_sha[:8]})")
        return 0
    head_version = version_at(repo, head_sha)
    log(f"{repo}@{branch}: {state['reviewed']['version']} → {head_version}")

    cmp = get_json(f"{API}/repos/{repo}/compare/{base_sha}...{head_sha}")
    changelog = "\n\n".join(f"### {v}\n\n{body}" for v, body in
                            changelog_since(get(f"{RAW}/{repo}/{head_sha}/CHANGELOG.md").decode(),
                                            state["reviewed"]["version"]))
    report = build_report(state, head_sha, head_version, cmp, changelog)

    if a.stdout:
        print(report)
        return 0
    REPORTS.mkdir(exist_ok=True)
    out = REPORTS / f"{dt.date.today().isoformat()}-{state['reviewed']['version']}..{head_version}.md"
    out.write_text(report)
    log(f"wrote {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
