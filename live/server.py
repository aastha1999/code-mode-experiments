"""MCP server for one live trial.

Environment selects the approach and the fixture size. Traditional mode lists
every registered tool. Discovery mode lists search until a search unlocks
matches. Code mode lists search and execute. Execute runs in Docker.
"""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import mcp.types as types
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server

from common.api import IssueAPI
from common.dataset import make_issues
from common.registry import build_registry, search_tools
from live.sandbox import run_program

MODE = os.environ["LIVE_MODE"]
N_TOOLS = int(os.environ["LIVE_N_TOOLS"])
N_ISSUES = int(os.environ["LIVE_N_ISSUES"])
PROVIDER_TOOL_LIMIT = 128

ISSUES = make_issues(N_ISSUES)
API = IssueAPI(ISSUES)
REGISTRY = build_registry(N_TOOLS)
BY_NAME = {tool["name"]: tool for tool in REGISTRY}
UNLOCKED: set[str] = set()

SEARCH = types.Tool(
    name="search_tools",
    description=(
        "Search the tool registry. The query matches when every word appears in "
        "the tool name or description. Returns the matching tool schemas."
    ),
    inputSchema={
        "type": "object",
        "properties": {"query": {"type": "string"}},
        "required": ["query"],
    },
)
EXECUTE = types.Tool(
    name="execute",
    description=(
        "Run a Python program in an isolated sandbox. The variable api is already "
        "defined. api.list_issues(owner, repo, state, page=1, per_page=100) returns "
        "one page of issues. api.count_open_issues(owner, repo) returns the open "
        "count. api.issue_age_days(issue, as_of) returns the age in days. Assign "
        "the final JSON-serializable answer to result. The sandbox has no network "
        "and no credentials."
    ),
    inputSchema={
        "type": "object",
        "properties": {"code": {"type": "string"}},
        "required": ["code"],
    },
)

server = Server("code-mode-live")


def _tool(schema: dict) -> types.Tool:
    return types.Tool(
        name=schema["name"],
        description=schema["description"],
        inputSchema=schema["input_schema"],
    )


@server.list_tools()
async def list_tools() -> list[types.Tool]:
    if MODE == "traditional":
        tools = [_tool(schema) for schema in REGISTRY]
        if len(tools) != N_TOOLS:
            raise RuntimeError(f"registry listed {len(tools)} tools, expected {N_TOOLS}")
        if len(tools) > PROVIDER_TOOL_LIMIT:
            raise RuntimeError(
                f"refusing to expose {len(tools)} tools; provider limit is {PROVIDER_TOOL_LIMIT}"
            )
        return tools
    if MODE == "dynamic_discovery":
        unlocked = [_tool(schema) for schema in REGISTRY if schema["name"] in UNLOCKED]
        return [SEARCH, *unlocked]
    if MODE == "code_mode":
        return [SEARCH, EXECUTE]
    raise RuntimeError(f"unknown mode {MODE}")


def _call_github(name: str, arguments: dict):
    if name == "github_list_issues":
        return API.list_issues(
            arguments["owner"],
            arguments["repo"],
            arguments["state"],
            arguments.get("page", 1),
            arguments.get("per_page", 100),
        )
    if name == "github_count_open_issues":
        return API.count_open_issues(arguments["owner"], arguments["repo"])
    if name == "github_get_issue":
        number = arguments["number"]
        for issue in ISSUES:
            if issue["number"] == number and issue["repo"] == f"{arguments['owner']}/{arguments['repo']}":
                return issue
        return {"error": "issue not found", "number": number}
    if name == "github_list_comments":
        return []
    return {"error": "filler tool has no data backend", "tool": name}


@server.call_tool()
async def call_tool(name: str, arguments: dict):
    arguments = arguments or {}
    if name == "search_tools":
        hits = search_tools(REGISTRY, arguments.get("query", ""))
        if MODE == "dynamic_discovery":
            UNLOCKED.update(hit["name"] for hit in hits)
        return {"result": {"tools": hits}}
    if name == "execute":
        if MODE != "code_mode":
            return {"error": "execute is not available in this mode"}
        return {"result": run_program(arguments.get("code", ""), ISSUES)}
    if name not in BY_NAME:
        return {"error": "unknown tool", "tool": name}
    if MODE == "dynamic_discovery" and name not in UNLOCKED:
        return {"error": "tool is not discovered yet", "tool": name}
    if MODE == "code_mode":
        return {"error": "call tools through execute in this mode", "tool": name}
    return {"result": _call_github(name, arguments)}


async def _serve() -> None:
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


def main() -> None:
    asyncio.run(_serve())


if __name__ == "__main__":
    main()
