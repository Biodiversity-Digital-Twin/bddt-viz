"""ADK web/api discovery shim.

`adk web` and `adk api_server` scan a directory for agent packages, each exposing a
module-level `root_agent`. The real agent lives in the hyphenated CLI script
`czdt-adk-agent.py` at the repo root (not a legal module name), so load it by path and
re-export its `root_agent` — single-sourced, no duplicate agent definition.

    adk web adk/adk_agents          # browser UI at http://localhost:8000, pick "czdt_ingest"

Requires the MCP server (:8765) and the LiteLLM proxy (:4000) to be up — see ADK.md.
"""
from __future__ import annotations
import importlib.util
import pathlib

_REPO = pathlib.Path(__file__).resolve().parents[2]      # …/adk_agents/czdt_ingest/agent.py -> repo
_spec = importlib.util.spec_from_file_location("czdt_adk_agent_impl", _REPO / "czdt-adk-agent.py")
_impl = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_impl)

root_agent = _impl.root_agent                            # what adk web / adk api_server discover
