"""Checks that do not call the model API."""

import asyncio
import json
import sys
from pathlib import Path

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from common.api import IssueAPI
from common.dataset import make_issues
from common.registry import build_registry
from live.agent import server_env
from live.sandbox import docker_ready, run_program
from live.scoring import expected_answer, is_correct, parse_json_object
from live.usage import from_metadata

ROOT = Path(__file__).resolve().parents[1]
SERVER = Path(__file__).resolve().parent / "server.py"


class _Meta:
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)


def test_cached_tokens_are_not_added_to_prompt_or_total():
    meta = _Meta(
        prompt_token_count=1000,
        candidates_token_count=100,
        thoughts_token_count=50,
        cached_content_token_count=400,
        total_token_count=1150,
    )
    usage = from_metadata(meta)
    assert usage["input_tokens"] == 1000
    assert usage["cached_tokens"] == 400
    assert usage["api_total_tokens"] == 1150
    # 600 uncached input at $0.30, 400 cached at $0.03, 150 output at $2.50, per million.
    assert usage["estimated_cost_usd"] == pytest.approx(0.000567, abs=1e-9)


def test_thoughts_inside_candidates_are_not_billed_twice():
    meta = _Meta(
        prompt_token_count=100,
        candidates_token_count=80,
        thoughts_token_count=30,
        cached_content_token_count=0,
        total_token_count=180,
    )
    usage = from_metadata(meta)
    assert usage["thoughts_included_in_api_total"] is False
    assert usage["estimated_cost_usd"] == pytest.approx(100 / 1e6 * 0.30 + 80 / 1e6 * 2.50)


def test_count_reference_is_the_open_count():
    from common.dataset import make_issues
    answer = expected_answer("count_open_issues", make_issues(100))
    assert answer == {"repo": "acme/widgets", "open_count": 80}


def test_scoring_accepts_the_reference_shape():
    text = '{"repo": "acme/widgets", "open_count": 80, "note": "ignored extra key is ok"}'
    assert is_correct("count_open_issues", parse_json_object(text), {"repo": "acme/widgets", "open_count": 80})


async def _session(mode, n_tools, n_issues):
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(SERVER)],
        env=server_env(mode, n_tools, n_issues),
        cwd=str(ROOT),
    )
    async with stdio_client(params) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:
            await session.initialize()
            yield session


def _open(mode, n_tools, n_issues):
    return _session(mode, n_tools, n_issues)


def test_traditional_lists_the_full_registry():
    async def check():
        params = StdioServerParameters(
            command=sys.executable,
            args=[str(SERVER)],
            env=server_env("traditional", 50, 100),
            cwd=str(ROOT),
        )
        async with stdio_client(params) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                listed = await session.list_tools()
                names = [tool.name for tool in listed.tools]
                assert names == [tool["name"] for tool in build_registry(50)]
                filler = build_registry(50)[4]["name"]
                result = await session.call_tool(filler, {"record_id": "rec-1"})
                payload = result.structuredContent
                assert payload["result"]["error"] == "filler tool has no data backend"
                page = await session.call_tool(
                    "github_list_issues",
                    {"owner": "acme", "repo": "widgets", "state": "open", "page": 1, "per_page": 100},
                )
                expected = IssueAPI(make_issues(100)).list_issues("acme", "widgets", "open", 1, 100)
                assert page.structuredContent["result"] == expected

    asyncio.run(check())


def test_over_limit_registry_is_not_truncated():
    async def check():
        params = StdioServerParameters(
            command=sys.executable,
            args=[str(SERVER)],
            env=server_env("traditional", 200, 10),
            cwd=str(ROOT),
        )
        async with stdio_client(params) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                with pytest.raises(Exception):
                    await session.list_tools()

    asyncio.run(check())


def test_discovery_starts_with_search_and_then_unlocks():
    async def check():
        params = StdioServerParameters(
            command=sys.executable,
            args=[str(SERVER)],
            env=server_env("dynamic_discovery", 50, 100),
            cwd=str(ROOT),
        )
        async with stdio_client(params) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                initial = [tool.name for tool in (await session.list_tools()).tools]
                assert initial == ["search_tools"]
                found = await session.call_tool("search_tools", {"query": "list issue"})
                names = [tool["name"] for tool in found.structuredContent["result"]["tools"]]
                assert names == ["github_list_issues", "github_list_comments"]
                unlocked = [tool.name for tool in (await session.list_tools()).tools]
                assert unlocked == ["search_tools", "github_list_issues", "github_list_comments"]

    asyncio.run(check())


def test_code_mode_exposes_search_and_execute_only():
    async def check():
        params = StdioServerParameters(
            command=sys.executable,
            args=[str(SERVER)],
            env=server_env("code_mode", 50, 100),
            cwd=str(ROOT),
        )
        async with stdio_client(params) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                names = [tool.name for tool in (await session.list_tools()).tools]
                assert names == ["search_tools", "execute"]

    asyncio.run(check())


def test_sandbox_runs_model_code_without_the_api_key():
    ready, detail = docker_ready()
    if not ready:
        pytest.skip(detail)
    count = run_program(
        "result = api.count_open_issues('acme', 'widgets')",
        make_issues(100),
    )
    assert count["ok"] is True
    assert count["result"] == IssueAPI(make_issues(100)).count_open_issues("acme", "widgets")
    leaked = run_program("import os\nresult = 'GEMINI_API_KEY' in os.environ", make_issues(10))
    assert leaked["ok"] is True
    assert leaked["result"] is False
    offline = run_program(
        "import urllib.request\nurllib.request.urlopen('http://example.com', timeout=2)\nresult = 'network'",
        make_issues(10),
    )
    assert offline["ok"] is False


def test_server_source_does_not_execute_on_the_host():
    source = (SERVER).read_text(encoding="utf-8")
    runner = (Path(__file__).parent / "sandbox_runtime" / "runner.py").read_text(encoding="utf-8")
    assert "exec(" not in source
    assert "exec(" in runner
