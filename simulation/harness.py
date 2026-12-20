"""Deterministic token comparison of three agent/tool patterns.

This module does not call a language model and does not execute generated
code. It builds mock GitHub data, runs handwritten traces, and counts tokens
in the concrete strings those traces would place in a model context.

Measured: tiktoken counts of those strings.
Simulated: the decision to call a particular tool, and the assumption that a
model emits the handwritten program. Those choices are fixed inputs, not
experimental outcomes.
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from datetime import date
from inspect import getsource
from pathlib import Path
from typing import Any

import tiktoken

_HERE = Path(__file__).resolve().parent
_REPO = _HERE if (_HERE / "common").is_dir() else _HERE.parent
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

from common.api import IssueAPI
from common.dataset import AS_OF, BODY, OLDER_THAN_DAYS, OWNER, PER_PAGE, REPO, make_issues
from common.reference import count_result, dataset_stats, group_issues
from common.registry import (
    COUNT_QUERY,
    GITHUB_TOOLS,
    GROUP_QUERY,
    build_registry,
    search_tools,
)

ENCODING_NAME = "cl100k_base"
ENCODER = tiktoken.get_encoding(ENCODING_NAME)

TOOL_COUNTS = (10, 50, 100, 500, 1000)
ISSUE_COUNTS = (10, 100, 500, 1000)
APPROACHES = ("traditional", "dynamic_discovery", "code_mode")
TASKS = ("group_old_issues", "count_open_issues")


def dumps(obj: Any) -> str:
    return json.dumps(obj, separators=(",", ":"), sort_keys=True, ensure_ascii=False)


def count_text(text: str) -> int:
    return len(ENCODER.encode(text))


def count_obj(obj: Any) -> int:
    return count_text(dumps(obj))


def code_mode_group(api: IssueAPI) -> dict:
    issues: list[dict] = []
    page = 1
    while True:
        batch = api.list_issues(OWNER, REPO, "open", page=page, per_page=PER_PAGE)
        if not batch:
            break
        issues.extend(batch)
        if len(batch) < PER_PAGE:
            break
        page += 1
    buckets: dict[str, list[int]] = {}
    for issue in issues:
        created = date.fromisoformat(issue["created_at"])
        if issue["state"] != "open":
            continue
        if (AS_OF - created).days <= OLDER_THAN_DAYS:
            continue
        key = issue["assignee"] or "unassigned"
        buckets.setdefault(key, []).append(issue["number"])
    groups = [
        {"assignee": name, "count": len(numbers), "issue_numbers": sorted(numbers)}
        for name, numbers in buckets.items()
    ]
    groups.sort(key=lambda group: (group["assignee"] == "unassigned", group["assignee"]))
    return {
        "as_of": AS_OF.isoformat(),
        "older_than_days": OLDER_THAN_DAYS,
        "repo": f"{OWNER}/{REPO}",
        "groups": groups,
    }


def code_mode_count(api: IssueAPI) -> dict:
    return api.count_open_issues(OWNER, REPO)


SEARCH_TOOL = {
    "name": "search_tools",
    "description": (
        "Search the tool registry by name and description. "
        "Every term in the query must appear. Returns the full JSON schema of each match. "
        "Does not call the matched tools."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "Space-separated terms matched against tool name and description.",
            }
        },
        "required": ["query"],
    },
}

EXECUTE_TOOL = {
    "name": "execute",
    "description": (
        "Run the repository program against the mock GitHub API. "
        "Issue payloads stay inside the program. Only the return value is sent back. "
        "This experiment runs a predefined trusted function and only counts this schema."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "code": {
                "type": "string",
                "description": "Program text. Counted as a tool argument. Not evaluated from this string.",
            }
        },
        "required": ["code"],
    },
}

def needed_fields(issue: dict) -> dict:
    """Fields required to filter by age and group by assignee."""
    return {
        "assignee": issue["assignee"],
        "created_at": issue["created_at"],
        "number": issue["number"],
        "state": issue["state"],
    }


def list_issue_calls(api: IssueAPI) -> list[list[dict]]:
    """Same loop the trusted program uses, including a trailing empty page.

    A short final page ends the loop. A full final page requires one more
    call that returns an empty list, which is what a page-number loop does
    when the server does not send a next-page link.
    """
    calls = []
    page = 1
    while True:
        batch = api.list_issues(OWNER, REPO, "open", page=page, per_page=PER_PAGE)
        calls.append(batch)
        if len(batch) < PER_PAGE:
            break
        page += 1
    return calls


def program_source(task: str) -> str:
    fn = code_mode_group if task == "group_old_issues" else code_mode_count
    return getsource(fn)


@dataclass(frozen=True)
class Measurement:
    task: str
    approach: str
    n_tools: int
    n_issues: int
    n_open: int
    n_selected: int
    api_calls: int
    tools_discovered: int
    discovered_names: str
    schema_tokens: int
    discovery_response_tokens: int
    intermediate_data_tokens: int
    intermediate_tokens_needed_fields: int
    final_result_tokens: int
    script_tokens: int
    execute_call_tokens: int
    prompt_tokens: int
    predefined_generation_tokens: int
    accounted_tokens: int
    results_match: bool

    @property
    def encoding(self) -> str:
        return ENCODING_NAME


def _schema_tokens(approach: str, registry: list[dict]) -> int:
    # n_tools is the API registry only. search/execute are harness tools and
    # are not counted inside that registry.
    if approach == "traditional":
        return count_obj(registry)
    if approach == "dynamic_discovery":
        return count_obj([SEARCH_TOOL])
    if approach == "code_mode":
        return count_obj([SEARCH_TOOL, EXECUTE_TOOL])
    raise ValueError(approach)


def _tool_call(name: str, arguments: dict) -> int:
    return count_obj({"name": name, "arguments": arguments})


def measure(task: str, approach: str, n_tools: int, n_issues: int) -> Measurement:
    """Token volume of one predefined trace.

    ``prompt_tokens`` are strings the model would read.
    ``predefined_generation_tokens`` are strings the trace assumes the model writes.
    ``accounted_tokens`` is their sum.

    When a tool return value is already the task answer, the trace does not
    charge that answer a second time as a rewritten assistant message.
    Reasoning tokens, retries, prose, and provider message framing are not included.
    """
    if task not in TASKS:
        raise ValueError(task)
    if approach not in APPROACHES:
        raise ValueError(approach)

    registry = build_registry(n_tools)
    issues = make_issues(n_issues)
    api = IssueAPI(issues)
    stats = dataset_stats(issues)
    query = GROUP_QUERY if task == "group_old_issues" else COUNT_QUERY
    discovered = [] if approach == "traditional" else search_tools(registry, query)
    script = program_source(task)

    if task == "group_old_issues":
        calls = list_issue_calls(api)
        paged = [issue for batch in calls for issue in batch]
        canonical = group_issues(issues)
        from_program = code_mode_group(api)
        open_numbers = [issue["number"] for issue in issues if issue["state"] == "open"]
        # Group equality alone can hide a dropped page of recent issues.
        # Require the paged trace to have returned every open issue.
        results_match = (
            canonical == from_program == group_issues(paged)
            and [issue["number"] for issue in paged] == open_numbers
        )
        final_obj = canonical
        page_tokens = sum(count_obj(batch) for batch in calls)
        needed_tokens = sum(
            count_obj([needed_fields(issue) for issue in batch]) for batch in calls
        )
        data_call_tokens = sum(
            _tool_call(
                "github_list_issues",
                {
                    "owner": OWNER,
                    "repo": REPO,
                    "state": "open",
                    "page": index,
                    "per_page": PER_PAGE,
                },
            )
            for index, _batch in enumerate(calls, start=1)
        )
        api_calls = len(calls)
        # Code mode's tool return value is the grouped answer, not the pages.
        model_sees_pages = approach != "code_mode"
        model_reads_answer_as_tool_result = approach == "code_mode"
    else:
        canonical = api.count_open_issues(OWNER, REPO)
        results_match = canonical == code_mode_count(api) == count_result(stats["n_open"])
        final_obj = canonical
        # The count endpoint returns the answer itself, so there is no
        # separate intermediate payload to filter.
        page_tokens = 0
        needed_tokens = 0
        data_call_tokens = _tool_call(
            "github_count_open_issues",
            {"owner": OWNER, "repo": REPO},
        )
        api_calls = 1
        model_sees_pages = False
        model_reads_answer_as_tool_result = True

    final_tokens = count_obj(final_obj)
    schema_tokens = _schema_tokens(approach, registry)
    discovery_tokens = 0 if approach == "traditional" else count_obj(discovered)
    script_tokens = count_text(script) if approach == "code_mode" else 0
    intermediate_tokens = page_tokens if model_sees_pages else 0
    needed_intermediate = needed_tokens if model_sees_pages else 0

    search_call = _tool_call("search_tools", {"query": query})
    execute_call = _tool_call("execute", {"code": script})

    # Prompt = strings read. Generation = predefined strings written.
    # If the tool result is already the answer, it is counted once, as prompt
    # text, and not again as a rewritten assistant message.
    if approach == "traditional":
        prompt = schema_tokens + intermediate_tokens
        if model_reads_answer_as_tool_result:
            prompt += final_tokens
        generation = data_call_tokens + (0 if model_reads_answer_as_tool_result else final_tokens)
    elif approach == "dynamic_discovery":
        prompt = schema_tokens + discovery_tokens + intermediate_tokens
        if model_reads_answer_as_tool_result:
            prompt += final_tokens
        generation = (
            search_call
            + data_call_tokens
            + (0 if model_reads_answer_as_tool_result else final_tokens)
        )
    else:
        # script_tokens are the raw program. predefined generation below counts
        # the JSON tool call that contains that program, so the two figures
        # overlap and must not be added together.
        prompt = schema_tokens + discovery_tokens + final_tokens
        generation = search_call + execute_call

    return Measurement(
        task=task,
        approach=approach,
        n_tools=n_tools,
        n_issues=n_issues,
        n_open=stats["n_open"],
        n_selected=stats["n_selected"] if task == "group_old_issues" else stats["n_open"],
        api_calls=api_calls,
        tools_discovered=len(discovered),
        discovered_names="|".join(tool["name"] for tool in discovered),
        schema_tokens=schema_tokens,
        discovery_response_tokens=discovery_tokens,
        intermediate_data_tokens=intermediate_tokens,
        intermediate_tokens_needed_fields=needed_intermediate,
        final_result_tokens=final_tokens,
        script_tokens=script_tokens,
        execute_call_tokens=execute_call if approach == "code_mode" else 0,
        prompt_tokens=prompt,
        predefined_generation_tokens=generation,
        accounted_tokens=prompt + generation,
        results_match=results_match,
    )


def iter_measurements():
    for n_tools in TOOL_COUNTS:
        for n_issues in ISSUE_COUNTS:
            for approach in APPROACHES:
                yield measure("group_old_issues", approach, n_tools, n_issues)
    # The count task does not depend on paging through issues. One dataset
    # size is enough to show the schema-overhead trade-off.
    for n_tools in TOOL_COUNTS:
        for approach in APPROACHES:
            yield measure("count_open_issues", approach, n_tools, 100)
