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
from dataclasses import dataclass
from datetime import date, timedelta
from inspect import getsource
from typing import Any

import tiktoken

ENCODING_NAME = "cl100k_base"
ENCODER = tiktoken.get_encoding(ENCODING_NAME)

# Frozen so a rerun tomorrow counts the same strings.
AS_OF = date(2026, 12, 20)
OLDER_THAN_DAYS = 30
OWNER = "acme"
REPO = "widgets"
PER_PAGE = 100

# Realistic list-issue payloads include a body. Kept identical for every
# issue so token growth comes from record count, not from random text.
BODY = (
    "Synthetic issue body used for token measurement. "
    "The reporter sees an intermittent failure when loading the dashboard. "
    "Retrying sometimes succeeds. Logs mention a timeout talking to the billing service. "
    "The assignee should confirm whether this still reproduces after the last deploy. "
    "No customer data is included in this fixture."
)

GROUP_QUERY = "list issue"
COUNT_QUERY = "count open issue"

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


def is_older_than_cutoff(created_at: str) -> bool:
    """True when the issue age is strictly greater than 30 days."""
    created = date.fromisoformat(created_at)
    return (AS_OF - created).days > OLDER_THAN_DAYS


def group_issues(issues: list[dict]) -> dict:
    """Open issues older than 30 days, grouped by assignee.

    Null assignees are reported as the string ``unassigned``. Groups are
    ordered alphabetically, with unassigned last. This is the task output
    every approach must match.
    """
    buckets: dict[str, list[int]] = {}
    for issue in issues:
        if issue["state"] != "open":
            continue
        if not is_older_than_cutoff(issue["created_at"]):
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


def count_result(open_count: int) -> dict:
    return {"open_count": open_count, "repo": f"{OWNER}/{REPO}"}


class IssueAPI:
    """In-process stand-in for the GitHub endpoints the traces call."""

    def __init__(self, issues: list[dict], per_page: int = PER_PAGE):
        self.issues = issues
        self.per_page = per_page

    def list_issues(
        self,
        owner: str,
        repo: str,
        state: str,
        page: int = 1,
        per_page: int | None = None,
    ) -> list[dict]:
        if owner != OWNER or repo != REPO:
            raise ValueError(f"unknown repo {owner}/{repo}")
        size = self.per_page if per_page is None else per_page
        matched = [issue for issue in self.issues if state == "all" or issue["state"] == state]
        start = (page - 1) * size
        return matched[start : start + size]

    def count_open_issues(self, owner: str, repo: str) -> dict:
        if owner != OWNER or repo != REPO:
            raise ValueError(f"unknown repo {owner}/{repo}")
        open_count = sum(1 for issue in self.issues if issue["state"] == "open")
        return count_result(open_count)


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


def make_issues(n: int) -> list[dict]:
    """Build ``n`` issues with a fixed mix of age, state, and assignee.

    Index rules, with issue numbers starting at 1:
    - number % 3 == 0: 10 days old (kept out of the grouped result)
    - number % 3 == 1: 31 days old (eligible)
    - number % 3 == 2: exactly 30 days old (kept out; age is not *greater* than 30)
    - number % 5 == 0: closed (kept out even if old)
    - assignee cycles through alice, bob, carol, and null
    """
    if n < 1:
        raise ValueError("n must be positive")
    assignees = ("alice", "bob", "carol", None)
    ages = {0: 10, 1: 31, 2: 30}
    issues = []
    for number in range(1, n + 1):
        created = AS_OF - timedelta(days=ages[number % 3])
        issues.append(
            {
                "number": number,
                "title": f"Issue {number}: synthetic defect in module {number % 17}",
                "state": "closed" if number % 5 == 0 else "open",
                "created_at": created.isoformat(),
                "assignee": assignees[(number - 1) % 4],
                "labels": ["bug"] if number % 2 == 0 else ["enhancement"],
                "body": BODY,
            }
        )
    return issues


def dataset_stats(issues: list[dict]) -> dict[str, int]:
    open_issues = [issue for issue in issues if issue["state"] == "open"]
    selected = [
        issue
        for issue in open_issues
        if is_older_than_cutoff(issue["created_at"])
    ]
    return {
        "n_issues": len(issues),
        "n_open": len(open_issues),
        "n_closed": len(issues) - len(open_issues),
        "n_selected": len(selected),
    }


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

GITHUB_TOOLS = [
    {
        "name": "github_list_issues",
        "description": (
            "List issues in a GitHub repository. Filter by state. "
            "Results are paginated and include title, state, created_at, assignee, labels, and body."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "owner": {"type": "string", "description": "Repository owner."},
                "repo": {"type": "string", "description": "Repository name."},
                "state": {
                    "type": "string",
                    "enum": ["open", "closed", "all"],
                    "description": "Issue state filter.",
                },
                "page": {"type": "integer", "description": "1-based page number."},
                "per_page": {"type": "integer", "description": "Page size. Maximum 100."},
            },
            "required": ["owner", "repo", "state"],
        },
    },
    {
        "name": "github_get_issue",
        "description": "Fetch a single GitHub issue by its number, including assignee and body.",
        "input_schema": {
            "type": "object",
            "properties": {
                "owner": {"type": "string", "description": "Repository owner."},
                "repo": {"type": "string", "description": "Repository name."},
                "number": {"type": "integer", "description": "Issue number."},
            },
            "required": ["owner", "repo", "number"],
        },
    },
    {
        "name": "github_list_comments",
        "description": "List comments posted on a GitHub issue.",
        "input_schema": {
            "type": "object",
            "properties": {
                "owner": {"type": "string", "description": "Repository owner."},
                "repo": {"type": "string", "description": "Repository name."},
                "number": {"type": "integer", "description": "Issue number."},
            },
            "required": ["owner", "repo", "number"],
        },
    },
    {
        "name": "github_count_open_issues",
        "description": "Count open GitHub issues in a repository and return that count.",
        "input_schema": {
            "type": "object",
            "properties": {
                "owner": {"type": "string", "description": "Repository owner."},
                "repo": {"type": "string", "description": "Repository name."},
            },
            "required": ["owner", "repo"],
        },
    },
]


def filler_tool(index: int) -> dict:
    """Unrelated tools used only to grow the registry.

    Descriptions avoid the search terms used by the two tasks so a larger
    registry does not accidentally return more matches.
    """
    domains = (
        "billing",
        "calendar",
        "dns",
        "mailbox",
        "crm",
        "storage",
        "chat",
        "monitor",
        "deploy",
        "payroll",
    )
    domain = domains[index % len(domains)]
    return {
        "name": f"{domain}_operation_{index:04d}",
        "description": (
            f"Run {domain} operation {index} for record type R{index % 11}. "
            "Returns the status and the record identifier."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "record_id": {
                    "type": "string",
                    "description": f"Identifier of the {domain} record.",
                },
                "mode": {
                    "type": "string",
                    "enum": ["read", "write"],
                    "description": "Whether to read or update the record.",
                },
            },
            "required": ["record_id"],
        },
    }


def build_registry(n_tools: int) -> list[dict]:
    """Return the first ``n_tools`` entries of one fixed registry.

    The smaller registry is a prefix of the larger registry.
    ``build_registry(10) == build_registry(1000)[:10]``.
    """
    if n_tools < len(GITHUB_TOOLS):
        raise ValueError(f"n_tools must be at least {len(GITHUB_TOOLS)}")
    tools = list(GITHUB_TOOLS)
    for index in range(len(GITHUB_TOOLS), n_tools):
        tools.append(filler_tool(index))
    return tools


def search_tools(tools: list[dict], query: str) -> list[dict]:
    """Lexical AND search. This is a fixture, not a claim about retrieval quality."""
    terms = [term.lower() for term in query.split() if term]
    hits = []
    for tool in tools:
        haystack = f"{tool['name']} {tool['description']}".lower()
        if all(term in haystack for term in terms):
            hits.append(tool)
    return hits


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
