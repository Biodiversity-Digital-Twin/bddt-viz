# Contributing back to MMGIS

Features proven in MMGIS-Lite that MMGIS lacks get written up here and carried to
[NASA-AMMOS/MMGIS](https://github.com/NASA-AMMOS/MMGIS) or to a plugin repository.

## Where a feature goes

MMGIS 5.4 moved layer types, tools, backends and interactions into plugins:
`plugins/<container>/<layertypes|tools|backend|components|interactions>/<Name>/plugin.json`,
discovered by `API/pluginDiscovery.js` and scaffolded with `npm run plugins -- create`.
So most features ship as a **plugin** and never touch core:

| target | when |
|---|---|
| **plugin** in our own container repo (installed under `plugins/`) | a new layer type, tool or backend; mission-agnostic but not something every mission needs |
| **MMGIS core** (`plugins/core/...` or `src/essence/...`) | a change to an existing core surface: `QueryURL`, `mmgisAPI`, an existing core tool |

The legacy `MMGIS-Plugin-Tools-*` / `MMGIS-Plugin-Backend-*` directories are no longer
discovered by upstream; those repos need porting to `plugin.json` before they can host
anything new.

## Upstream rules (CONTRIBUTING.md)

- Fork, branch, PR against `development` (`master` holds releases).
- Open an issue first; commits and the PR title carry it: `#<issue> - title`.
- PR template: Purpose, Proposed Changes (`[ADD]`/`[CHANGE]`/`[FIX]`), Issues, Testing.
- Mission-agnostic only: nothing CZDT-specific in the contribution.
- Tests: co-located `plugins/**/tests/*.spec.js`, Playwright e2e in `tests/e2e`.
- No CLA.

## A feature's folder

```
contribute/<feature>/
  SPEC.md     frontmatter (status, target, watch) + what, why, design, MMGIS-Lite reference
  port/       the MMGIS-shaped code, once work starts
```

`watch:` in SPEC.md is a list of regexes that `sync/upstream_watch.py` searches upstream
commits, changed paths and CHANGELOG entries for, so we notice if upstream builds the
same thing first.

Status moves `idea → spec → port → pr-open → merged` (or `dropped`). Keep
[BACKLOG.md](BACKLOG.md) in step.
