"""One live trial: Gemini talks to the MCP server and we record the API usage."""

from __future__ import annotations

import asyncio
import json
import os
import re
import sys
import time
from pathlib import Path

from google import genai
from google.genai import types
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from common.dataset import make_issues
from live.sandbox import docker_host
from live.scoring import TASKS, expected_answer, is_correct, parse_json_object
from live.usage import add_usage, empty_usage, from_metadata

SERVER = Path(__file__).resolve().parent / "server.py"
# gemini-2.5-flash returns 404 for this key ("no longer available to new users")
# and names gemini-3.5-flash-lite as the replacement. A direct probe on 2026-12-20
# showed that id accepts function calling and a thinking budget of 1024.
MODEL = "gemini-3.5-flash-lite"
TEMPERATURE = 0
# The output budget includes thinking tokens on this model. 4096 left the
# grouping JSON cut off after about 200 visible tokens. 16384 leaves room
# for the answer.
MAX_OUTPUT_TOKENS = 16384
MAX_ROUNDS = 8
PROVIDER_TOOL_LIMIT = 128

SECRET_KEYS = {"api_key", "authorization", "token", "gemini_api_key", "access_token"}


def server_env(mode: str, n_tools: int, n_issues: int) -> dict[str, str]:
    env = {}
    for key in ("PATH", "HOME", "USER", "TMPDIR"):
        if os.environ.get(key):
            env[key] = os.environ[key]
    host = docker_host()
    if host:
        env["DOCKER_HOST"] = host
    env.update(
        {
            "LIVE_MODE": mode,
            "LIVE_N_TOOLS": str(n_tools),
            "LIVE_N_ISSUES": str(n_issues),
            "PYTHONUNBUFFERED": "1",
        }
    )
    return env


def _plain(value):
    if isinstance(value, dict):
        return {str(key): _plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    if hasattr(value, "items") and not isinstance(value, (str, bytes)):
        return {str(key): _plain(item) for key, item in value.items()}
    return value


def _redact(value):
    if isinstance(value, dict):
        return {
            key: ("[redacted]" if key.lower() in SECRET_KEYS else _redact(item))
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_redact(item) for item in value]
    return value


def _declarations(tools) -> list[types.FunctionDeclaration]:
    declarations = []
    for tool in tools:
        declarations.append(
            types.FunctionDeclaration(
                name=tool.name,
                description=tool.description or "",
                parameters_json_schema=tool.inputSchema,
            )
        )
    return declarations


def _response_text(response) -> str:
    chunks = []
    for candidate in response.candidates or []:
        content = getattr(candidate, "content", None)
        if content is None:
            continue
        for part in content.parts or []:
            if getattr(part, "text", None):
                chunks.append(part.text)
    return "\n".join(chunks).strip()


def _tool_payload(result) -> dict:
    structured = getattr(result, "structuredContent", None)
    if isinstance(structured, dict):
        return structured
    text = "".join(getattr(block, "text", "") for block in (result.content or []))
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        parsed = {"result": text}
    if isinstance(parsed, dict):
        return parsed
    return {"result": parsed}


def _config(declarations, thinking_budget: int | None):
    kwargs = {
        "temperature": TEMPERATURE,
        "max_output_tokens": MAX_OUTPUT_TOKENS,
        "tools": [types.Tool(function_declarations=declarations)],
    }
    if thinking_budget is not None:
        kwargs["thinking_config"] = types.ThinkingConfig(thinking_budget=thinking_budget)
    return types.GenerateContentConfig(**kwargs)


async def run_trial(
    *,
    task: str,
    mode: str,
    n_tools: int,
    n_issues: int,
    trial: int,
    thinking_budget: int | None,
    spend: dict,
    spend_cap: float,
    trace_path: Path,
    program_dir: Path,
) -> dict:
    if n_tools > PROVIDER_TOOL_LIMIT:
        return _stopped(
            task, mode, n_tools, n_issues, trial, thinking_budget,
            "provider_tool_limit",
            f"refusing to send {n_tools} tools; documented limit is {PROVIDER_TOOL_LIMIT}",
        )
    started = time.perf_counter()
    usage = empty_usage()
    rounds = []
    programs = []
    tool_calls = 0
    code_failures = 0
    execute_calls = 0
    model_seconds = 0.0
    sandbox_seconds = 0.0
    stop_reason = "max_rounds"
    error = ""
    final_text = ""
    client = genai.Client()
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(SERVER)],
        env=server_env(mode, n_tools, n_issues),
        cwd=str(ROOT),
    )
    stderr_path = trace_path.with_suffix(".stderr")
    stderr_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with stderr_path.open("w", encoding="utf-8") as errlog:
            async with stdio_client(params, errlog=errlog) as (read_stream, write_stream):
                async with ClientSession(read_stream, write_stream) as session:
                    try:
                        await session.initialize()
                        contents: list = [
                            types.Content(role="user", parts=[types.Part(text=TASKS[task])])
                        ]
                        for round_index in range(1, MAX_ROUNDS + 1):
                            if spend["usd"] >= spend_cap:
                                stop_reason = "spend_cap"
                                break
                            listed = await session.list_tools()
                            if mode == "traditional" and len(listed.tools) != n_tools:
                                stop_reason = "truncated_registry"
                                error = f"server listed {len(listed.tools)} tools, expected {n_tools}"
                                break
                            declarations = _declarations(listed.tools)
                            model_started = time.perf_counter()
                            response = await asyncio.to_thread(
                                _generate, client, contents, declarations, thinking_budget
                            )
                            model_seconds += time.perf_counter() - model_started
                            item = from_metadata(response.usage_metadata)
                            add_usage(usage, item)
                            spend["usd"] += item["estimated_cost_usd"]
                            text = _response_text(response)
                            calls = list(response.function_calls or [])
                            finish = ""
                            if response.candidates:
                                finish = str(getattr(response.candidates[0], "finish_reason", "") or "")
                            round_record = {
                                "round": round_index,
                                "usage": item,
                                "finish_reason": finish,
                                "exposed_tools": [tool.name for tool in listed.tools],
                                "model_text": text,
                                "tool_calls": [],
                            }
                            if not calls:
                                final_text = text
                                stop_reason = "model_finished"
                                rounds.append(round_record)
                                break
                            content = response.candidates[0].content if response.candidates else None
                            if content is None:
                                stop_reason = "empty_model_response"
                                rounds.append(round_record)
                                break
                            contents.append(content)
                            response_parts = []
                            for call in calls:
                                tool_calls += 1
                                name = call.name or ""
                                arguments = _plain(call.args or {})
                                if name == "execute":
                                    execute_calls += 1
                                    programs.append(arguments.get("code", ""))
                                sandbox_started = time.perf_counter()
                                result = await session.call_tool(name, arguments)
                                if name == "execute":
                                    sandbox_seconds += time.perf_counter() - sandbox_started
                                payload = _tool_payload(result)
                                if name == "execute" and _execute_failed(payload):
                                    code_failures += 1
                                response_parts.append(
                                    types.Part.from_function_response(name=name, response=payload)
                                )
                                round_record["tool_calls"].append(
                                    {
                                        "name": name,
                                        "arguments": _redact(arguments),
                                        "result": _redact(payload),
                                    }
                                )
                            rounds.append(round_record)
                            contents.append(types.Content(role="user", parts=response_parts))
                        else:
                            stop_reason = "max_rounds"
                    except Exception as exc:
                        stop_reason = "error"
                        error = _public_error(exc)
                        if _tool_limit_error(error):
                            stop_reason = "provider_tool_limit"
    except Exception as exc:
        if not error:
            stop_reason = "error"
            error = _public_error(exc)
            if _tool_limit_error(error):
                stop_reason = "provider_tool_limit"
    latency = time.perf_counter() - started
    parsed = parse_json_object(final_text)
    expected = expected_answer(task, make_issues(n_issues))
    correct = is_correct(task, parsed, expected)
    record = {
        "task": task,
        "approach": mode,
        "n_tools": n_tools,
        "n_issues": n_issues,
        "trial": trial,
        "model": MODEL,
        "temperature": TEMPERATURE,
        "thinking_budget": thinking_budget if thinking_budget is not None else "",
        **usage,
        "round_trips": len(rounds),
        "tool_calls": tool_calls,
        "execute_calls": execute_calls,
        "code_execution_failures": code_failures,
        "code_retries": max(0, execute_calls - 1) if code_failures else 0,
        "latency_seconds": round(latency, 3),
        "model_latency_seconds": round(model_seconds, 3),
        "sandbox_latency_seconds": round(sandbox_seconds, 3),
        "correct": correct,
        "stop_reason": stop_reason,
        "error": error,
    }
    trace_path.parent.mkdir(parents=True, exist_ok=True)
    program_dir.mkdir(parents=True, exist_ok=True)
    saved_programs = []
    for index, code in enumerate(programs, start=1):
        path = program_dir / f"{_stem(record)}_{index}.py"
        path.write_text(code, encoding="utf-8")
        saved_programs.append(f"live/results/programs/{path.name}")
    trace = {
        "record": record,
        "expected": expected,
        "final_text": final_text,
        "parsed": parsed,
        "programs": saved_programs,
        "rounds": _redact(rounds),
    }
    trace_path.write_text(json.dumps(trace, indent=2, default=str), encoding="utf-8")
    return record


def _retry_seconds(message: str) -> float:
    match = re.search(r"retry in ([0-9.]+)", message, flags=re.IGNORECASE)
    if not match:
        return 5
    return min(float(match.group(1)) + 1, 70)


def _generate(client, contents, declarations, thinking_budget):
    config = _config(declarations, thinking_budget)
    for attempt in range(3):
        try:
            return client.models.generate_content(model=MODEL, contents=contents, config=config)
        except Exception as exc:
            message = str(exc)
            retryable = "429" in message or "503" in message or "UNAVAILABLE" in message
            if not retryable or attempt == 2:
                raise
            time.sleep(_retry_seconds(message))


def _execute_failed(payload: dict) -> bool:
    body = payload.get("result") if isinstance(payload.get("result"), dict) else payload
    if not isinstance(body, dict):
        return True
    return not body.get("ok") or body.get("result") is None


def _innermost(exc: BaseException) -> BaseException:
    nested = getattr(exc, "exceptions", None)
    if nested:
        return _innermost(nested[0])
    return exc


def _public_error(exc: BaseException) -> str:
    inner = _innermost(exc)
    message = f"{type(inner).__name__}: {inner}"
    for key in ("GEMINI_API_KEY", "API_KEY"):
        secret = os.environ.get(key)
        if secret:
            message = message.replace(secret, "[redacted]")
    return message[:2000]


def _tool_limit_error(message: str) -> bool:
    lowered = message.lower()
    return "function declaration" in lowered and ("too many" in lowered or "limit" in lowered or "exceed" in lowered)


def _stem(record: dict) -> str:
    return f"{record['task']}_{record['n_tools']}_{record['approach']}_trial{record['trial']}"


def _stopped(task, mode, n_tools, n_issues, trial, thinking_budget, reason, error) -> dict:
    return {
        "task": task,
        "approach": mode,
        "n_tools": n_tools,
        "n_issues": n_issues,
        "trial": trial,
        "model": MODEL,
        "temperature": TEMPERATURE,
        "thinking_budget": thinking_budget if thinking_budget is not None else "",
        **empty_usage(),
        "round_trips": 0,
        "tool_calls": 0,
        "execute_calls": 0,
        "code_execution_failures": 0,
        "code_retries": 0,
        "latency_seconds": 0,
        "model_latency_seconds": 0,
        "sandbox_latency_seconds": 0,
        "correct": False,
        "stop_reason": reason,
        "error": error,
    }


def probe_thinking_budget(client) -> tuple[int | None, float]:
    """Find one thinking setting the model accepts, then keep it for every trial."""
    last_error = None
    for budget in (1024, 0, None):
        kwargs = {"temperature": 0, "max_output_tokens": 16}
        if budget is not None:
            kwargs["thinking_config"] = types.ThinkingConfig(thinking_budget=budget)
        try:
            response = client.models.generate_content(
                model=MODEL,
                contents="Reply with the single word ready.",
                config=types.GenerateContentConfig(**kwargs),
            )
            return budget, from_metadata(response.usage_metadata)["estimated_cost_usd"]
        except Exception as exc:
            last_error = exc
    raise RuntimeError(f"{MODEL} rejected every thinking setting: {last_error}")
