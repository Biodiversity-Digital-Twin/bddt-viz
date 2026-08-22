# CZDT ingest agent on Google ADK (A2A-exposable)

`czdt-adk-agent.py` is the [Google ADK](https://google.github.io/adk-docs/) realization
of the CY26–27 coordination model from
[`CZDT_Agentic_Ingestion_NextSteps.md`](CZDT_Agentic_Ingestion_NextSteps.md): **A2A + MCP,
with LibreChat as the common host**. It is the *same ingest brain* the LibreChat agent
runs, rebuilt on ADK so it can be **exposed over A2A** — the mechanism by which other
agents and teams call the ingestion process instead of re-implementing it (NextSteps
Phase 3).

It reimplements **no** pipeline logic. All planning and execution live behind the
`czdt-ingest` MCP tools (`czdt_mcp_server.py` → `czdt-ingest-agent.py`); ADK only
supplies the model loop and the tool binding.

```
  ADK LlmAgent ── LiteLlm ──► LiteLLM proxy (:4000/v1) ──► AWS Bedrock (opus, bearer token)
       └──────── McpToolset (streamable-http) ──► czdt MCP (:8765/mcp) ──► the ingest DAG
                                                       (plan_ingest / run_ingest / open_map / …)
```

**Division of labor** (the load-bearing NextSteps constraint): the agent does the
NL→plan translation and the branch decisions; the deterministic MCP tools do the
processing. **The review gate is mandatory** — `plan_ingest` has no side effects;
`run_ingest` writes only when handed back the exact reviewed `plan_hash` with
`confirm=true` (the silent-failure guard in [`MCP-SERVER.md`](MCP-SERVER.md)).

## Prerequisites

Two host-side services must be up (both already used by the LibreChat stack — see
[`LIBRECHAT.md`](LIBRECHAT.md)):

| service | endpoint | start |
|---|---|---|
| czdt MCP server | `http://localhost:8765/mcp` | `CZDT_MCP_TRANSPORT=streamable-http python3 czdt_mcp_server.py` |
| LiteLLM → Bedrock | `http://localhost:4000/v1` | the `czdt-litellm` container (LIBRECHAT.md) |

## Install

Keep the ADK runtime separate from the NetCDF/xarray ingest deps. Install into the
same interpreter that runs the MCP server (the one with `mcp`):

```bash
pip install -r requirements-adk.txt      # google-adk[a2a], litellm, uvicorn
python3 -c "import google.adk"           # should print nothing
```

## Run

```bash
# one-shot:
python3 czdt-adk-agent.py --request "Plan an ingest of the latest MUR SST v4.1 for Chesapeake Bay."

# interactive REPL:
python3 czdt-adk-agent.py

# expose over A2A (served by uvicorn):
python3 czdt-adk-agent.py --serve
```

A one-shot plan run prints the tools the agent calls (so the plan→review→run gate is
visible) and the model's reply, e.g. it calls `plan_ingest` (no writes) and returns the
intent, DAG and `plan_hash`. To actually run, the agent must call `run_ingest` with that
same `plan_hash` **and** `confirm=true` — which it only does after you approve; even then
the write path is dry-stubbed (production pgSTAC is read-only to this demo).

### A2A

`--serve` wraps the agent with ADK's `to_a2a()`, which auto-generates an
[Agent Card](https://a2a-protocol.org/) from the agent's name/description/tools and
serves it with uvicorn:

```bash
python3 czdt-adk-agent.py --serve
curl -s http://localhost:8001/.well-known/agent-card.json   # the generated card
```

Any A2A client (another ADK agent via `RemoteA2aAgent`, or any A2A-speaking stack) can
then discover and call this agent. That is the Phase-3 "let agents coordinate over A2A"
surface, over the same MCP tools MMGIS and the chat-first stacks share.

## Config (env, all `CZDT_`-prefixed)

| var | default | meaning |
|---|---|---|
| `CZDT_MCP_URL` | `http://localhost:8765/mcp` | the czdt-ingest MCP server |
| `CZDT_LITELLM_URL` | `http://localhost:4000/v1` | OpenAI-compatible proxy base |
| `CZDT_LITELLM_KEY` | `sk-czdt-local` | proxy master key |
| `CZDT_LITELLM_MODEL` | `czdt-llm` | proxy model id → Bedrock opus |
| `CZDT_ADK_A2A_HOST` / `CZDT_ADK_A2A_PORT` | `0.0.0.0` / `8001` | A2A serve address |

## Relationship to the LibreChat agent

Same tools, same gate, same Bedrock model — different host. LibreChat is the human
front door (chat + the embedded map artifact); this ADK agent is the programmatic /
agent-to-agent front door (A2A). Because both go through the `czdt-ingest` MCP server,
neither drifts from the other, and the ingest logic stays single-sourced in
`czdt-ingest-agent.py`. See [`MCP-SERVER.md`](MCP-SERVER.md) for the tool contract.
