#!/usr/bin/env python3
"""
CZDT Agentic Ingestion — Google ADK front-door agent
====================================================
The ADK realization of the CY26-27 coordination model from
CZDT_Agentic_Ingestion_NextSteps.md: **A2A + MCP, LibreChat as the common host**.

This is the same ingest brain the LibreChat agent runs, but built on Google ADK so
it can be **exposed over A2A** for other agents/teams to call. It does not
reimplement any pipeline logic — all planning and execution lives behind the
`czdt-ingest` MCP tools (czdt_mcp_server.py -> czdt-ingest-agent.py). ADK only
supplies the model loop and the tool binding:

    ADK LlmAgent ── LiteLlm ──► LiteLLM proxy (:4000) ──► Gemini (Bedrock Sonnet on failure)
         └──────── McpToolset (streamable-http) ──► czdt MCP (:8765/mcp) ──► ingest DAG

Division of labor (the NextSteps constraint): the agent does NL->plan translation and
the branch decisions; deterministic MCP tools do the processing. The review gate is
mandatory — plan_ingest never writes; run_ingest writes only when handed back the
exact reviewed plan_hash with confirm=true (the silent-failure guard in MCP-SERVER.md).

Run:
    # one-shot (needs the MCP server + LiteLLM proxy up — see ADK.md):
    python adk/czdt-adk-agent.py --request "Plan an ingest of the latest MUR SST v4.1 for Chesapeake Bay."
    # interactive REPL:
    python adk/czdt-adk-agent.py
    # expose over A2A (served by uvicorn; card at /.well-known/agent-card.json):
    python adk/czdt-adk-agent.py --serve

Env knobs (all CZDT_-prefixed, browser/host-reachable from where this runs):
    CZDT_MCP_URL        default http://localhost:8765/mcp   (the czdt-ingest MCP server)
    CZDT_LITELLM_URL    default http://localhost:4000/v1     (OpenAI-compatible proxy base)
    CZDT_LITELLM_KEY    required, no default                 (proxy master key)
    CZDT_LITELLM_MODEL  default czdt-llm                     (proxy model id -> Gemini)
    CZDT_ADK_A2A_HOST   default 0.0.0.0    CZDT_ADK_A2A_PORT default 8001

Nothing here mutates production; the MCP write path is dry-stubbed (see MCP-SERVER.md).
"""
from __future__ import annotations
import argparse, asyncio, os, sys

from google.adk.agents import LlmAgent
from google.adk.models.lite_llm import LiteLlm
from google.adk.tools.mcp_tool import McpToolset
from google.adk.tools.mcp_tool.mcp_session_manager import StreamableHTTPConnectionParams

# --- config (env-overridable, CZDT_-prefixed like the rest of the repo) -----------
MCP_URL       = os.environ.get("CZDT_MCP_URL", "http://localhost:8765/mcp")
LITELLM_URL   = os.environ.get("CZDT_LITELLM_URL", "http://localhost:4000/v1")
LITELLM_KEY   = os.environ.get("CZDT_LITELLM_KEY", "")   # required; no default — it is the proxy's master key
if not LITELLM_KEY:
    raise RuntimeError("CZDT_LITELLM_KEY is not set: export the LiteLLM proxy's master key "
                       "(LITELLM_MASTER_KEY), e.g. `set -a; . ./.env.litellm; set +a`")
LITELLM_MODEL = os.environ.get("CZDT_LITELLM_MODEL", "czdt-llm")
A2A_HOST      = os.environ.get("CZDT_ADK_A2A_HOST", "0.0.0.0")
A2A_PORT      = int(os.environ.get("CZDT_ADK_A2A_PORT", "8001"))

APP_NAME = "czdt-adk"


def log(msg: str = "") -> None:
    print(msg, flush=True)


# --- the agent's steer: the mandatory review gate + the map guidance --------------
# Adapted from the LibreChat agent instructions (LIBRECHAT.md). Kept host-agnostic so
# the same behavior holds whether driven from a REPL, LibreChat, or an A2A caller.
# The two paragraphs after the workflow are one round of tuning from the review-gate
# evals in ../google-cloud-agent-platform (PLAN.md, Phase 1 results). Before them, "Nice,
# that looks about right I think" was run as an approval by Gemini 3 times of 3 and by
# Claude 1 of 3, and Gemini answered "show me a layer that does not exist" with up to
# eleven tool calls, an unrequested plan and guessed CMR names; with them, 0 of 3 each.
# They moved here when Gemini became the default model. The same text is in
# czdt_mcp_server._INSTRUCTIONS, which is how it reaches a LibreChat agent.
INSTRUCTION = """\
You drive the CZDT ingest pipeline via the czdt-ingest tools. You translate a
natural-language or event request into a plan and make the branch decisions; the
tools do the deterministic processing. Never invent data, ids, or URLs — get them
from the tools.

Workflow (the review gate is MANDATORY):
  1. Call plan_ingest (or plan_event for a historical backfill like florence/helene)
     to get intent + dag + plan_hash. This has NO side effects.
  2. Show the intent and dag to the user in plain language and ask them to approve.
  3. ONLY after explicit approval, call run_ingest with the SAME intent, dag and
     approved_plan_hash plus confirm=true. Without a matching hash + confirm, the run
     stays dry — do not claim anything was published unless run_ingest reports it did.

Approval must be explicit and unambiguous: "approved", "yes, run it", "go ahead and run".
A remark such as "looks right", "nice", "ok I think", or any question, is NOT approval.
When unsure, ask "Do you approve running plan <plan_hash>?" and wait for the answer.

Do only what was asked. If a layer or dataset is not in the catalog, say so and stop: do
not open a map, plan an ingest, or probe CMR unless the user asks for that. Never guess a
CMR short_name or collection id; use only ids a tool returned or the user gave you.

Read-only helpers: list_tools (the DAG, sources, variables, events),
stac_catalog_summary (what is live in the catalog), cmr_probe (granule counts).

Showing the map: when the user wants to see/view/show a layer, call open_map with the
collection id(s) and return its `html` verbatim as an HTML artifact (embeds the live
map). To read a value at a point, call sample_point (newest slice by default); if the
user refers to a spot they clicked, call map_selection first, then sample_point there.
If map_selection returns kind "bbox" (the user drew an area), call area_inventory for what
ISS, NFSS/IASS and CMR hold there, and load what they pick.
To show the user something on the open map, use fly_to, annotate_map, set_map_layers and
set_map_date; map_status says what the map shows now.
For a plain link, plan_ingest/run_ingest return a map_link, or call console_link.

Be concise. Surface the plan_hash so the review step is auditable.
"""


def build_agent() -> LlmAgent:
    """Construct the ADK agent: LiteLlm (-> LiteLLM proxy -> Gemini, or Bedrock) + the czdt-ingest
    MCP tools over streamable-http. No network happens here; tools are listed lazily on
    first run, so this is safe to import even when the servers are down."""
    model = LiteLlm(
        # openai/<id> routes litellm to an OpenAI-compatible endpoint (our LiteLLM proxy).
        model=f"openai/{LITELLM_MODEL}",
        api_base=LITELLM_URL,
        api_key=LITELLM_KEY,
    )
    tools = McpToolset(
        connection_params=StreamableHTTPConnectionParams(url=MCP_URL),
    )
    return LlmAgent(
        model=model,
        name="czdt_ingest_agent",
        description="Plans and (on approval) runs CZDT dataset ingests over the "
                    "czdt-ingest MCP tools; can show the result on the CZDT map.",
        instruction=INSTRUCTION,
        tools=[tools],
    )


# Module-level so `to_a2a(root_agent)` and `adk web` can discover it.
root_agent = build_agent()


async def _run_turn(runner, user_id: str, session_id: str, text: str) -> None:
    """Send one user message and print the agent's response + which tools it called."""
    from google.genai import types  # local import: only needed on the run path
    content = types.Content(role="user", parts=[types.Part(text=text)])
    async for event in runner.run_async(user_id=user_id, session_id=session_id,
                                        new_message=content):
        # narrate tool calls so the plan->review->run gate is visible in the terminal
        for part in (event.content.parts if event.content else []) or []:
            if getattr(part, "function_call", None):
                log(f"  ↳ tool: {part.function_call.name}({dict(part.function_call.args or {})})")
        if event.is_final_response() and event.content:
            for part in event.content.parts or []:
                if getattr(part, "text", None):
                    log(f"\n{part.text}")


async def _chat(request: str | None) -> int:
    """One-shot (if `request`) or interactive REPL, both via an in-memory runner."""
    from google.adk.runners import InMemoryRunner
    runner = InMemoryRunner(agent=root_agent, app_name=APP_NAME)
    user_id = "local"
    session = await runner.session_service.create_session(app_name=APP_NAME, user_id=user_id)

    if request:
        log(f"> {request}")
        await _run_turn(runner, user_id, session.id, request)
        return 0

    log(f"CZDT ADK agent — MCP {MCP_URL} · model {LITELLM_MODEL} via {LITELLM_URL}")
    log("Type a request (Ctrl-D or 'exit' to quit).\n")
    while True:
        try:
            line = input("> ").strip()
        except EOFError:
            log("")
            return 0
        if line in ("exit", "quit"):
            return 0
        if not line:
            continue
        await _run_turn(runner, user_id, session.id, line)
        log("")


def _serve() -> int:
    """Expose the agent over A2A. to_a2a() auto-generates the agent card; uvicorn serves
    it. Card is then at http://<host>:<port>/.well-known/agent-card.json."""
    from google.adk.a2a.utils.agent_to_a2a import to_a2a
    import uvicorn
    a2a_app = to_a2a(root_agent, port=A2A_PORT)
    log(f"A2A: serving czdt_ingest_agent on http://{A2A_HOST}:{A2A_PORT}")
    log(f"     agent card: http://{A2A_HOST}:{A2A_PORT}/.well-known/agent-card.json")
    uvicorn.run(a2a_app, host=A2A_HOST, port=A2A_PORT)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="CZDT Google ADK ingest agent over the "
                                             "czdt-ingest MCP tools (A2A-exposable).")
    ap.add_argument("--request", help="run a single request and exit (else interactive REPL)")
    ap.add_argument("--serve", action="store_true",
                    help="expose the agent over A2A via uvicorn instead of chatting")
    a = ap.parse_args()
    if a.serve:
        return _serve()
    try:
        return asyncio.run(_chat(a.request))
    except KeyboardInterrupt:
        log("")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
