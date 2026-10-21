#!/usr/bin/env python3
"""
CZDT A2A orchestrator — a consumer agent that calls the ingest agent over A2A
=============================================================================
The other half of the A2A demo. `czdt-adk-agent.py --serve` EXPOSES the ingest agent
over A2A; this script CONSUMES it. It shows the Phase-3 NextSteps goal made concrete —
**agents coordinating over A2A** — with the ingest brain reached purely as a remote
agent-card, no shared code and no direct MCP wiring on this side.

    czdt_orchestrator (LlmAgent, local)
        └── sub_agent ── RemoteA2aAgent ──A2A──► czdt_ingest_agent (:8001)
                                                    └── McpToolset ──► czdt MCP (:8765) ──► ingest DAG

The orchestrator is a thin coordinator: it owns no ingest logic. When a request is
about ingesting / planning / running / cataloging / showing a dataset, it delegates to
the remote `czdt_ingest_agent` over A2A and relays the answer. The remote agent still
enforces its own mandatory review gate (plan_ingest never writes; run_ingest needs the
matching plan_hash + confirm) — the gate lives with the tools, so it holds across the
A2A boundary.

Run (the ingest agent's A2A server must be up — start it first, in another shell):
    python adk/czdt-adk-agent.py --serve                      # terminal 1: exposes :8001
    python adk/czdt-a2a-orchestrator.py --request "Plan an ingest of the latest MUR SST for Chesapeake Bay."
    python adk/czdt-a2a-orchestrator.py                        # interactive REPL

Env knobs (CZDT_-prefixed):
    CZDT_INGEST_A2A_CARD  default http://localhost:8001/.well-known/agent-card.json
    CZDT_LITELLM_URL / CZDT_LITELLM_KEY / CZDT_LITELLM_MODEL   (same proxy as the agent)

Nothing here mutates production; the MCP write path is dry-stubbed (see MCP-SERVER.md).
"""
from __future__ import annotations
import argparse, asyncio, os

from google.adk.agents import LlmAgent
from google.adk.agents.remote_a2a_agent import RemoteA2aAgent
from google.adk.models.lite_llm import LiteLlm

# --- config (env-overridable, CZDT_-prefixed) -------------------------------------
INGEST_CARD   = os.environ.get("CZDT_INGEST_A2A_CARD",
                               "http://localhost:8001/.well-known/agent-card.json")
LITELLM_URL   = os.environ.get("CZDT_LITELLM_URL", "http://localhost:4000/v1")
LITELLM_KEY   = os.environ.get("CZDT_LITELLM_KEY", "")   # required; no default — it is the proxy's master key
if not LITELLM_KEY:
    raise RuntimeError("CZDT_LITELLM_KEY is not set: export the LiteLLM proxy's master key "
                       "(LITELLM_MASTER_KEY), e.g. `set -a; . ./.env.litellm; set +a`")
LITELLM_MODEL = os.environ.get("CZDT_LITELLM_MODEL", "czdt-llm")

APP_NAME = "czdt-a2a-orchestrator"


def log(msg: str = "") -> None:
    print(msg, flush=True)


# The remote ingest agent, reached over A2A by its agent card. Its name must match the
# remote agent's own name so the orchestrator's transfer_to_agent call resolves to it.
ingest_agent = RemoteA2aAgent(
    name="czdt_ingest_agent",
    description="Remote CZDT ingest agent (over A2A): plans and, on approval, runs "
                "dataset ingests via the czdt-ingest MCP tools, and can show the map.",
    agent_card=INGEST_CARD,
)

INSTRUCTION = """\
You are the CZDT orchestrator. You own no ingest logic yourself. For ANY request about
ingesting, planning, running, backfilling, cataloging, sampling, or showing a dataset or
layer on the map, delegate to czdt_ingest_agent (a remote agent reachable over A2A) and
relay its answer to the user — including any plan, plan_hash, or review request it
returns. Do not invent plans, ids, or results, and do not try to approve a plan on the
user's behalf: the human approves, then the remote agent runs it. For a general question
you can answer directly, keep it brief.
"""

root_agent = LlmAgent(
    model=LiteLlm(model=f"openai/{LITELLM_MODEL}", api_base=LITELLM_URL, api_key=LITELLM_KEY),
    name="czdt_orchestrator",
    description="Coordinates CZDT work by delegating ingest/catalog/map tasks to the "
                "remote czdt_ingest_agent over A2A.",
    instruction=INSTRUCTION,
    sub_agents=[ingest_agent],
)


async def _run_turn(runner, user_id: str, session_id: str, text: str) -> None:
    """Send one message; narrate the A2A delegation + print the final answer."""
    from google.genai import types
    content = types.Content(role="user", parts=[types.Part(text=text)])
    async for event in runner.run_async(user_id=user_id, session_id=session_id,
                                        new_message=content):
        for part in (event.content.parts if event.content else []) or []:
            fc = getattr(part, "function_call", None)
            if fc:
                # transfer_to_agent is the A2A hand-off; other calls run on the remote side
                label = "→ A2A delegate" if fc.name == "transfer_to_agent" else "↳ tool"
                log(f"  {label}: {fc.name}({dict(fc.args or {})})")
        if event.is_final_response() and event.content:
            for part in event.content.parts or []:
                if getattr(part, "text", None):
                    log(f"\n{part.text}")


async def _chat(request: str | None) -> int:
    from google.adk.runners import InMemoryRunner
    runner = InMemoryRunner(agent=root_agent, app_name=APP_NAME)
    user_id = "local"
    session = await runner.session_service.create_session(app_name=APP_NAME, user_id=user_id)

    if request:
        log(f"> {request}")
        await _run_turn(runner, user_id, session.id, request)
        return 0

    log(f"CZDT A2A orchestrator — delegating to {INGEST_CARD}")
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


def main() -> int:
    ap = argparse.ArgumentParser(description="CZDT orchestrator that consumes the ingest "
                                             "agent over A2A (RemoteA2aAgent).")
    ap.add_argument("--request", help="run a single request and exit (else interactive REPL)")
    a = ap.parse_args()
    try:
        return asyncio.run(_chat(a.request))
    except KeyboardInterrupt:
        log("")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
