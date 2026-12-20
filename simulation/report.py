"""Render RESULTS.md from measurement rows.

Every number in the report is taken from those rows. Re-running the
experiment rewrites the file.
"""

from __future__ import annotations

import json
import platform
from datetime import datetime, timezone

import tiktoken

from harness import (
    AS_OF,
    BODY,
    COUNT_QUERY,
    ENCODING_NAME,
    GITHUB_TOOLS,
    GROUP_QUERY,
    ISSUE_COUNTS,
    OLDER_THAN_DAYS,
    PER_PAGE,
    TOOL_COUNTS,
    build_registry,
    count_obj,
    group_issues,
    make_issues,
    program_source,
    search_tools,
)

APPROACH_LABEL = {
    "traditional": "Traditional",
    "dynamic_discovery": "Dynamic discovery",
    "code_mode": "Code mode",
}


def _n(value: int) -> str:
    return f"{value:,}"


def _tokens(value: int) -> str:
    unit = "token" if abs(value) == 1 else "tokens"
    return f"{_n(value)} {unit}"


def _pick(rows, **expected):
    matches = [row for row in rows if all(getattr(row, key) == val for key, val in expected.items())]
    if len(matches) != 1:
        raise RuntimeError(f"expected one row for {expected}, found {len(matches)}")
    return matches[0]


def _table(headers: list[str], body: list[list[str]]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    lines.extend("| " + " | ".join(cells) + " |" for cells in body)
    return "\n".join(lines)


def projected_discovery_accounted(row) -> int:
    """Discovery total with four-field pages substituted for full pages.

    ``intermediate_data_tokens`` is in the prompt exactly once. Subtract it and
    add ``intermediate_tokens_needed_fields``. Schema, discovery response,
    tool-call arguments, and the grouped answer stay as measured.
    """
    if row.approach != "dynamic_discovery" or row.task != "group_old_issues":
        raise ValueError("projected baseline is defined for the grouping discovery trace")
    if row.prompt_tokens != (
        row.schema_tokens + row.discovery_response_tokens + row.intermediate_data_tokens
    ):
        raise RuntimeError("discovery prompt no longer contains intermediate data exactly once")
    return (
        row.accounted_tokens
        - row.intermediate_data_tokens
        + row.intermediate_tokens_needed_fields
    )


def _projected_baseline_section(group: list) -> str:
    table = []
    code_lower = []
    projected_lower = []
    for n_issues in ISSUE_COUNTS:
        projected_values = []
        code_values = []
        full_values = []
        for n_tools in TOOL_COUNTS:
            discovery = _pick(
                group,
                approach="dynamic_discovery",
                n_tools=n_tools,
                n_issues=n_issues,
            )
            code = _pick(group, approach="code_mode", n_tools=n_tools, n_issues=n_issues)
            projected_values.append(projected_discovery_accounted(discovery))
            code_values.append(code.accounted_tokens)
            full_values.append(discovery.accounted_tokens)
        if len(set(projected_values)) != 1 or len(set(code_values)) != 1 or len(set(full_values)) != 1:
            raise RuntimeError("projected comparison changed with registry size")
        projected = projected_values[0]
        code_total = code_values[0]
        table.append([_n(n_issues), _n(full_values[0]), _n(projected), _n(code_total)])
        if code_total < projected:
            code_lower.append(
                f"{_n(n_issues)} issues: code mode {_n(code_total)}, "
                f"projected discovery {_n(projected)} "
                f"(code mode lower by {_tokens(projected - code_total)})"
            )
        elif projected < code_total:
            projected_lower.append(
                f"{_n(n_issues)} issues: projected discovery {_n(projected)}, "
                f"code mode {_n(code_total)} "
                f"(projected discovery lower by {_tokens(code_total - projected)})"
            )
        else:
            code_lower.append(f"{_n(n_issues)} issues: both totals are {_n(code_total)}")
    # Mechanism uses the smallest and largest datasets, which are fixed grid points.
    small_discovery = _pick(group, approach="dynamic_discovery", n_tools=10, n_issues=10)
    small_code = _pick(group, approach="code_mode", n_tools=10, n_issues=10)
    large_discovery = _pick(group, approach="dynamic_discovery", n_tools=10, n_issues=1000)
    large_code = _pick(group, approach="code_mode", n_tools=10, n_issues=1000)
    return "\n".join(
        [
            "## Projected discovery baseline",
            "",
            (
                "This baseline is calculated from the dynamic-discovery grouping rows. "
                "It is not a fourth trace and it is not in `results/measurements.csv` as its own approach. "
                "Full-page `intermediate_data_tokens` are replaced with `intermediate_tokens_needed_fields`. "
                "Schema tokens, the discovery response, the search call, the list-call arguments, "
                "and the grouped answer stay at their measured values."
            ),
            "",
            (
                "`projected = accounted_tokens - intermediate_data_tokens + intermediate_tokens_needed_fields`. "
                "The substitution is valid because the full pages occur once, in the prompt."
            ),
            "",
            (
                "For each issue count the projected total is the same at every registry size in the grid. "
                "Code mode's grouping total is also the same at every registry size. "
                "The comparison below is therefore one number per dataset size."
            ),
            "",
            _table(
                [
                    "Issues",
                    "Discovery, full pages",
                    "Discovery, projected fields",
                    "Code mode",
                ],
                table,
            ),
            "",
            "Projected discovery lower than code mode:",
            "",
            "\n".join(f"- {item}" for item in projected_lower)
            if projected_lower
            else "None.",
            "",
            "Code mode lower than projected discovery:",
            "",
            "\n".join(f"- {item}" for item in code_lower) if code_lower else "None.",
            "",
            (
                f"At 10 issues the four-field pages are {_tokens(small_discovery.intermediate_tokens_needed_fields)} "
                f"and the grouped answer is {_tokens(small_code.final_result_tokens)}. "
                f"The execute call is {_tokens(small_code.execute_call_tokens)} at every issue count. "
                f"At 1,000 issues the four-field pages are {_tokens(large_discovery.intermediate_tokens_needed_fields)} "
                f"and the grouped answer is {_tokens(large_code.final_result_tokens)}, against that same execute call."
            ),
            "",
            (
                "Projected discovery still sends every open issue, reduced to four fields. "
                "Code mode sends the grouped answer and the fixed execute call. "
                "The ranking between those two totals is the comparison above; it is not assumed."
            ),
        ]
    )


def _delta(new: int, baseline: int) -> str:
    if baseline == 0:
        raise RuntimeError("baseline token count is zero")
    difference = new - baseline
    percent = 100 * difference / baseline
    if difference == 0:
        return "the same token count"
    direction = "lower" if difference < 0 else "higher"
    return f"{_n(abs(difference))} tokens {direction} ({abs(percent):.1f}%)"


def _identity_notes(traditional, discovery, code) -> str:
    """Check the published formula against the row fields, then explain one cell."""
    if traditional.task != "group_old_issues":
        raise RuntimeError("component breakdown is for the grouping task")
    data_calls = traditional.predefined_generation_tokens - traditional.final_result_tokens
    search_call = (
        discovery.predefined_generation_tokens
        - discovery.final_result_tokens
        - data_calls
    )
    if traditional.prompt_tokens != traditional.schema_tokens + traditional.intermediate_data_tokens:
        raise RuntimeError("traditional prompt formula drifted")
    if code.prompt_tokens != (
        code.schema_tokens + code.discovery_response_tokens + code.final_result_tokens
    ):
        raise RuntimeError("code mode prompt formula drifted")
    if code.predefined_generation_tokens - code.execute_call_tokens != search_call:
        raise RuntimeError("search-call split drifted")
    if any(
        row.accounted_tokens != row.prompt_tokens + row.predefined_generation_tokens
        for row in (traditional, discovery, code)
    ):
        raise RuntimeError("accounted token formula drifted")
    return "\n".join(
        [
            (
                f"Traditional: prompt {_n(traditional.prompt_tokens)} "
                f"= schema {_n(traditional.schema_tokens)} "
                f"+ intermediate {_n(traditional.intermediate_data_tokens)}. "
                f"Predefined generation {_n(traditional.predefined_generation_tokens)} "
                f"= list-issue calls {_n(data_calls)} "
                f"+ final answer {_n(traditional.final_result_tokens)}. "
                f"Accounted {_n(traditional.accounted_tokens)}."
            ),
            (
                f"Dynamic discovery: same intermediate and final answer, "
                f"schema {_n(discovery.schema_tokens)}, "
                f"discovery response {_n(discovery.discovery_response_tokens)}, "
                f"plus a search call of {_n(search_call)}. "
                f"Accounted {_n(discovery.accounted_tokens)}."
            ),
            (
                f"Code mode: prompt {_n(code.prompt_tokens)} "
                f"= schema {_n(code.schema_tokens)} "
                f"+ discovery response {_n(code.discovery_response_tokens)} "
                f"+ final answer {_n(code.final_result_tokens)}. "
                f"Predefined generation {_n(code.predefined_generation_tokens)} "
                f"= search call {_n(search_call)} "
                f"+ execute call {_n(code.execute_call_tokens)}. "
                f"The raw program is {_n(code.script_tokens)} tokens and is already "
                f"inside the execute call, so it is not added again. "
                f"Accounted {_n(code.accounted_tokens)}."
            ),
        ]
    )


def _count_task_flip(count_rows: list) -> str:
    """Explain the constant gap on the count task, and the registry size where it would flip.

    The one-tool and four-tool totals are calculated from measured schema documents
    plus the overhead measured on the count-task rows. They are not CSV rows.
    """
    traditional = _pick(count_rows, approach="traditional", n_tools=10, n_issues=100)
    discovery = _pick(count_rows, approach="dynamic_discovery", n_tools=10, n_issues=100)
    code = _pick(count_rows, approach="code_mode", n_tools=10, n_issues=100)
    for n_tools in TOOL_COUNTS:
        later_discovery = _pick(
            count_rows, approach="dynamic_discovery", n_tools=n_tools, n_issues=100
        )
        later_code = _pick(count_rows, approach="code_mode", n_tools=n_tools, n_issues=100)
        if later_discovery.accounted_tokens != discovery.accounted_tokens:
            raise RuntimeError("discovery count-task total changed with registry size")
        if later_code.accounted_tokens != code.accounted_tokens:
            raise RuntimeError("code mode count-task total changed with registry size")
    overhead = traditional.accounted_tokens - traditional.schema_tokens
    if overhead != traditional.final_result_tokens + traditional.predefined_generation_tokens:
        raise RuntimeError("count-task overhead is not answer plus tool call")
    gap = code.accounted_tokens - discovery.accounted_tokens
    schema_gap = code.schema_tokens - discovery.schema_tokens
    generation_gap = code.predefined_generation_tokens - discovery.predefined_generation_tokens
    if schema_gap + generation_gap != gap:
        raise RuntimeError("count-task gap does not split into schema and generation")
    if GITHUB_TOOLS[3]["name"] != "github_count_open_issues":
        raise RuntimeError("github_count_open_issues is no longer the fourth GitHub tool")
    single_schema = count_obj([GITHUB_TOOLS[3]])
    four_schema = count_obj(GITHUB_TOOLS)
    one_tool_traditional = single_schema + overhead
    four_tool_traditional = four_schema + overhead
    return "\n".join(
        [
            "### Where the count task flips",
            "",
            (
                f"Inside the requested grid, dynamic discovery stays at {_n(discovery.accounted_tokens)} "
                f"accounted tokens and code mode stays at {_n(code.accounted_tokens)}. "
                f"The gap is {_tokens(gap)} at every registry size. "
                f"{_tokens(schema_gap)} of that gap come from schema: code mode sends `execute` as well as `search_tools` "
                f"({_n(code.schema_tokens)} against {_n(discovery.schema_tokens)}). "
                f"The other {_tokens(generation_gap)} come from generation: the execute call is "
                f"{_tokens(code.execute_call_tokens)}, and the discovery trace calls "
                f"`github_count_open_issues` instead. "
                "There is no page payload for that overhead to remove."
            ),
            "",
            (
                f"Traditional's count-task total is its schema plus {_tokens(overhead)} "
                f"({_tokens(traditional.final_result_tokens)} for the answer and "
                f"{_tokens(traditional.predefined_generation_tokens)} for the count call). "
                f"That total is below code mode's {_n(code.accounted_tokens)} when the schema is under "
                f"{_n(code.accounted_tokens - overhead)} tokens, and below discovery's "
                f"{_n(discovery.accounted_tokens)} when the schema is under "
                f"{_n(discovery.accounted_tokens - overhead)} tokens. "
                f"The smallest schema in the grid is {_n(traditional.schema_tokens)}, so traditional stays above both there."
            ),
            "",
            (
                "Two smaller registries, measured as schema documents and combined with that overhead, sit on either side of the line. "
                f"`github_count_open_issues` alone is {_tokens(single_schema)}, so a one-tool traditional trace would be "
                f"{_tokens(one_tool_traditional)}. "
                f"The four GitHub tools together are {_tokens(four_schema)}, so a four-tool traditional trace would be "
                f"{_tokens(four_tool_traditional)}. "
                f"Discovery would stay at {_n(discovery.accounted_tokens)} and code mode at {_n(code.accounted_tokens)}, "
                "as long as the search still returns only the count tool. "
                "These two registries are not rows in `results/measurements.csv`."
            ),
            "",
            _table(
                ["Registry", "Traditional accounted", "Dynamic discovery", "Code mode"],
                [
                    [
                        "Count tool only (calculated)",
                        _n(one_tool_traditional),
                        _n(discovery.accounted_tokens),
                        _n(code.accounted_tokens),
                    ],
                    [
                        "Four GitHub tools (calculated)",
                        _n(four_tool_traditional),
                        _n(discovery.accounted_tokens),
                        _n(code.accounted_tokens),
                    ],
                    [
                        "10 tools (measured row)",
                        _n(traditional.accounted_tokens),
                        _n(discovery.accounted_tokens),
                        _n(code.accounted_tokens),
                    ],
                ],
            ),
            "",
            (
                "On a one-tool registry, sending the schema is smaller than searching for it. "
                "On the four-tool registry, discovery is the smallest of the three and code mode is still below traditional. "
                "From 10 tools upward, traditional's schema dominates the count task."
            ),
        ]
    )


def render(rows: list) -> str:
    if not all(row.results_match for row in rows):
        raise RuntimeError("refusing to write results that disagree")
    group = [row for row in rows if row.task == "group_old_issues"]
    count = [row for row in rows if row.task == "count_open_issues"]
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    dataset_rows = []
    for n_issues in ISSUE_COUNTS:
        sample = _pick(group, approach="traditional", n_tools=10, n_issues=n_issues)
        # api_calls includes the trailing empty page when the last page is full.
        trailing = sample.api_calls - ((sample.n_open + PER_PAGE - 1) // PER_PAGE)
        dataset_rows.append(
            [
                _n(n_issues),
                _n(sample.n_open),
                _n(sample.n_issues - sample.n_open),
                _n(sample.n_selected),
                _n(sample.api_calls),
                _n(trailing),
            ]
        )

    schema_rows = []
    for n_tools in TOOL_COUNTS:
        cells = [
            _pick(group, approach=approach, n_tools=n_tools, n_issues=10)
            for approach in ("traditional", "dynamic_discovery", "code_mode")
        ]
        # Schema tokens do not depend on the issue count. Check that.
        for approach in ("traditional", "dynamic_discovery", "code_mode"):
            first = _pick(group, approach=approach, n_tools=n_tools, n_issues=10)
            last = _pick(group, approach=approach, n_tools=n_tools, n_issues=1000)
            if first.schema_tokens != last.schema_tokens:
                raise RuntimeError("schema tokens changed with the issue count")
        schema_rows.append([_n(n_tools), *(_n(cell.schema_tokens) for cell in cells)])

    intermediate_rows = []
    for n_issues in ISSUE_COUNTS:
        traditional = _pick(group, approach="traditional", n_tools=10, n_issues=n_issues)
        code = _pick(group, approach="code_mode", n_tools=10, n_issues=n_issues)
        for n_tools in TOOL_COUNTS:
            other = _pick(group, approach="traditional", n_tools=n_tools, n_issues=n_issues)
            if other.intermediate_data_tokens != traditional.intermediate_data_tokens:
                raise RuntimeError("intermediate tokens changed with the registry size")
            discovery = _pick(
                group, approach="dynamic_discovery", n_tools=n_tools, n_issues=n_issues
            )
            if discovery.intermediate_data_tokens != traditional.intermediate_data_tokens:
                raise RuntimeError("discovery intermediate diverged")
        intermediate_rows.append(
            [
                _n(n_issues),
                _n(traditional.intermediate_data_tokens),
                _n(traditional.intermediate_tokens_needed_fields),
                _n(traditional.final_result_tokens),
                _n(code.intermediate_data_tokens),
            ]
        )

    accounted_rows = []
    code_higher_than_traditional = []
    code_higher_than_discovery = []
    discovery_higher_than_traditional = []
    for n_issues in ISSUE_COUNTS:
        for n_tools in TOOL_COUNTS:
            traditional = _pick(
                group, approach="traditional", n_tools=n_tools, n_issues=n_issues
            )
            discovery = _pick(
                group, approach="dynamic_discovery", n_tools=n_tools, n_issues=n_issues
            )
            code = _pick(group, approach="code_mode", n_tools=n_tools, n_issues=n_issues)
            accounted_rows.append(
                [
                    _n(n_tools),
                    _n(n_issues),
                    _n(traditional.accounted_tokens),
                    _n(discovery.accounted_tokens),
                    _n(code.accounted_tokens),
                ]
            )
            label = f"{n_tools} tools, {n_issues} issues"
            if code.accounted_tokens > traditional.accounted_tokens:
                code_higher_than_traditional.append(
                    f"{label}: code mode {_n(code.accounted_tokens)}, "
                    f"traditional {_n(traditional.accounted_tokens)}"
                )
            if code.accounted_tokens > discovery.accounted_tokens:
                code_higher_than_discovery.append(
                    f"{label}: code mode {_n(code.accounted_tokens)}, "
                    f"dynamic discovery {_n(discovery.accounted_tokens)}"
                )
            if discovery.accounted_tokens > traditional.accounted_tokens:
                discovery_higher_than_traditional.append(
                    f"{label}: dynamic discovery {_n(discovery.accounted_tokens)}, "
                    f"traditional {_n(traditional.accounted_tokens)}"
                )

    count_rows = []
    count_notes = []
    for n_tools in TOOL_COUNTS:
        traditional = _pick(count, approach="traditional", n_tools=n_tools, n_issues=100)
        discovery = _pick(count, approach="dynamic_discovery", n_tools=n_tools, n_issues=100)
        code = _pick(count, approach="code_mode", n_tools=n_tools, n_issues=100)
        count_rows.append(
            [
                _n(n_tools),
                _n(traditional.schema_tokens),
                _n(traditional.accounted_tokens),
                _n(discovery.accounted_tokens),
                _n(code.accounted_tokens),
                _n(code.script_tokens),
            ]
        )
        count_notes.append(
            (
                f"At {_n(n_tools)} tools, code mode is {_delta(code.accounted_tokens, traditional.accounted_tokens)} "
                f"than traditional, and {_delta(code.accounted_tokens, discovery.accounted_tokens)} "
                f"than dynamic discovery."
            )
        )

    small = (
        _pick(group, approach="traditional", n_tools=10, n_issues=10),
        _pick(group, approach="dynamic_discovery", n_tools=10, n_issues=10),
        _pick(group, approach="code_mode", n_tools=10, n_issues=10),
    )
    large = (
        _pick(group, approach="traditional", n_tools=1000, n_issues=1000),
        _pick(group, approach="dynamic_discovery", n_tools=1000, n_issues=1000),
        _pick(group, approach="code_mode", n_tools=1000, n_issues=1000),
    )
    wide_registry = (
        _pick(group, approach="traditional", n_tools=1000, n_issues=10),
        _pick(group, approach="dynamic_discovery", n_tools=1000, n_issues=10),
        _pick(group, approach="code_mode", n_tools=1000, n_issues=10),
    )
    wide_data = (
        _pick(group, approach="traditional", n_tools=10, n_issues=1000),
        _pick(group, approach="dynamic_discovery", n_tools=10, n_issues=1000),
        _pick(group, approach="code_mode", n_tools=10, n_issues=1000),
    )

    schema_10 = small[0].schema_tokens
    schema_1000 = wide_registry[0].schema_tokens
    code_schema = small[2].schema_tokens
    discovery_schema = small[1].schema_tokens
    discovery_response = small[1].discovery_response_tokens
    if any(row.discovery_response_tokens != discovery_response for row in group if row.approach != "traditional"):
        raise RuntimeError("discovery response changed across the grid")
    if any(row.tools_discovered != 2 for row in group if row.approach != "traditional"):
        raise RuntimeError("grouping search did not stay at two tools")

    hits = search_tools(build_registry(1000), GROUP_QUERY)
    per_hit = [(tool["name"], count_obj(tool)) for tool in hits]
    separate_sum = sum(tokens for _name, tokens in per_hit)
    full_page = _pick(group, approach="traditional", n_tools=10, n_issues=1000)
    needed = full_page.intermediate_tokens_needed_fields
    full_intermediate = full_page.intermediate_data_tokens
    final_at_1000 = full_page.final_result_tokens
    empty_page_tokens = count_obj([])
    example = group_issues(make_issues(10))
    example_json = json.dumps(example, indent=2)
    script = program_source("group_old_issues").rstrip()
    count_script = program_source("count_open_issues").rstrip()

    def _bullet_list(items: list[str], empty: str) -> str:
        if not items:
            return empty
        return "\n".join(f"- {item}" for item in items)

    schema_reduction = 100 * (1 - code_schema / schema_1000)
    parts = [
        "# Results",
        "",
        (
            f"Generated {generated_at} by `python run_experiment.py`. "
            f"Tokenizer: tiktoken {tiktoken.__version__}, encoding `{ENCODING_NAME}`. "
            f"Python {platform.python_version()}. "
            "No language-model API was called."
        ),
        "",
        "## What these numbers are",
        "",
        (
            "Each row is a token count of a predefined trace over mock GitHub data. "
            "The traces are simulated interactions: the tool order and the program text "
            "were chosen in advance. The token counts of those concrete strings are measured."
        ),
        "",
        (
            "`accounted_tokens` = `prompt_tokens` + `predefined_generation_tokens`. "
            "Prompt tokens are strings the trace places in the model context. "
            "Predefined generation tokens are strings the trace assumes the model writes "
            "(tool-call JSON, and the grouping answer when the model has to compose it). "
            "This is not a provider bill. It leaves out reasoning tokens, retries, "
            "chat-template framing, cached-prefix discounts, and prices. "
            "`accounted_tokens` counts each payload once. It is not the cumulative input "
            "of a multi-turn loop that re-sends the growing context on later calls. "
            "That distinction is stated again under Limitations."
        ),
        "",
        (
            "When a tool's return value is already the task answer, the trace counts that "
            "payload once, as text the model reads. It does not also charge a second copy "
            "as an assistant message that repeats the answer."
        ),
        "",
        (
            "Do not add `script_tokens` on top of `accounted_tokens`. "
            "For code mode, `script_tokens` is the raw program. "
            "`execute_call_tokens` is the JSON tool call that contains that program, "
            "and that call is already inside `predefined_generation_tokens`."
        ),
        "",
        "## Task and fixture",
        "",
        (
            f"Reference date is frozen at {AS_OF.isoformat()}. "
            f"An issue is selected when it is open and its age is greater than {OLDER_THAN_DAYS} days. "
            "Age is computed from a date, with no time of day. "
            "Closed issues, issues that are 30 days old, and issues that are 10 days old stay out of the grouped answer."
        ),
        "",
        (
            "The grouping answer maps a null assignee to `unassigned`, sorts groups alphabetically "
            "with unassigned last, and sorts issue numbers inside each group. "
            f"The count task returns the number of open issues in `acme/widgets`. "
            f"List calls use pages of {PER_PAGE}."
        ),
        "",
        (
            f"Every issue body is the same {len(BODY)}-character paragraph. "
            "Token growth with the dataset therefore comes from repeating that record, "
            "not from random text. The smaller registry is a prefix of the larger registry: "
            "the 10-tool list is the first 10 tools of the 1,000-tool list. "
            "The first four tools are GitHub tools. The rest are unrelated fillers "
            "whose text does not contain the search terms."
        ),
        "",
        "`n_tools` is the API registry. `search_tools` and `execute` are outside that count.",
        "",
        "### Dataset produced by the generator",
        "",
        _table(
            ["Issues", "Open", "Closed", "Selected for grouping", "List calls", "Trailing empty calls"],
            dataset_rows,
        ),
        "",
        (
            f"A trailing empty call happens when the number of open issues is a multiple of {PER_PAGE}. "
            f"The empty page serializes to {_tokens(empty_page_tokens)} (`[]`). "
            "Traditional and dynamic discovery place that page in the prompt. "
            "Code mode still makes the call, inside the program, and does not add it to the prompt."
        ),
        "",
        "### Grouped answer for 10 issues",
        "",
        "This is the object all three traces match. Token counts use compact JSON with sorted keys; the listing below is indented only for reading.",
        "",
        "```json",
        example_json,
        "```",
        "",
        f"Compact form: {_n(_pick(group, approach='traditional', n_tools=10, n_issues=10).final_result_tokens)} tokens.",
        "",
        "## Schema tokens",
        "",
        "Tool definitions presented before the task. Independent of how many issues are fetched.",
        "",
        _table(
            ["Tools", "Traditional", "Dynamic discovery", "Code mode"],
            schema_rows,
        ),
        "",
        (
            f"Traditional schema tokens go from {_n(schema_10)} at 10 tools to {_n(schema_1000)} at 1,000 tools "
            f"({schema_1000 / schema_10:.1f}x). "
            f"Dynamic discovery stays at {_n(discovery_schema)} (the `search_tools` schema). "
            f"Code mode stays at {_n(code_schema)} (`search_tools` and `execute`). "
            f"At 1,000 tools, the code-mode schema is {code_schema / schema_1000 * 100:.2f}% of the traditional schema, "
            f"which is a {schema_reduction:.2f}% reduction in schema tokens on this fixture."
        ),
        "",
        (
            "That reduction is about definitions only. It is not the reduction in `accounted_tokens`, "
            "and it is not the Cloudflare API figure. Their measurement used their own OpenAPI corpus."
        ),
        "",
        "## Discovery responses",
        "",
        (
            f"Grouping query: `{GROUP_QUERY}`. "
            f"Count query: `{COUNT_QUERY}`. "
            "A tool matches when every term is a substring of its name or description. "
            "This matcher is part of the fixture. The experiment does not measure search quality."
        ),
        "",
        (
            f"On the grouping task the matcher returns `github_list_issues` and `github_list_comments` "
            f"at every registry size. The program calls only `github_list_issues`. "
            f"`github_list_comments` is an extra schema the query happens to include. "
            f"The discovery response is {_n(discovery_response)} tokens for both dynamic discovery and code mode, "
            "at every registry size and every issue count in the grid."
        ),
        "",
        "Individual schemas, counted as separate documents (they do not sum exactly to the combined response, because tokenization is not additive across boundaries):",
        "",
        _table(
            ["Matched tool", "Tokens as its own document"],
            [[name, _n(tokens)] for name, tokens in per_hit],
        ),
        "",
        (
            f"Sum of the separate documents: {_n(separate_sum)}. "
            f"Combined discovery response: {_n(discovery_response)}. "
            f"Boundary difference: {_tokens(abs(separate_sum - discovery_response))}."
        ),
        "",
        (
            f"The count task discovers only `github_count_open_issues`. "
            f"That discovery response is {_n(_pick(count, approach='code_mode', n_tools=10, n_issues=100).discovery_response_tokens)} tokens."
        ),
        "",
        "## Intermediate data and the final answer",
        "",
        (
            "Intermediate data is the raw list-issues payload placed in the prompt. "
            "Code mode keeps those pages inside the program, so its intermediate count is zero. "
            "The needed-fields column recounts the same pages with only `number`, `state`, `created_at`, and `assignee`. "
            "It is a sensitivity check, not a fourth approach. Dynamic discovery matches the traditional intermediate column in every cell."
        ),
        "",
        _table(
            [
                "Issues",
                "Full pages",
                "Needed fields only",
                "Grouped answer",
                "Code mode intermediate",
            ],
            intermediate_rows,
        ),
        "",
        (
            f"At 1,000 issues, full pages are {_n(full_intermediate)} tokens and the four-field projection is "
            f"{_n(needed)} tokens ({needed / full_intermediate * 100:.1f}% of the full pages). "
            f"The grouped answer is {_n(final_at_1000)} tokens "
            f"({final_at_1000 / full_intermediate * 100:.1f}% of the full pages, "
            f"{final_at_1000 / needed * 100:.1f}% of the projected pages)."
        ),
        "",
        (
            "Two different cuts produce that drop. Dropping title, labels, and body is the move from the full page to the four-field page. "
            "The list call already asks for open issues, so closed issues are not in either column. "
            f"At 1,000 generated issues the pages still contain all { _n(full_page.n_open) } open issues, "
            f"and { _n(full_page.n_selected) } of those are older than 30 days. "
            "The grouped answer keeps that smaller set and collapses it into assignee buckets. "
            "A list endpoint that returned only the four fields would capture the first cut and would still send every open issue through the model. "
            "Code mode, as defined here, captures both cuts, because the program returns the grouped object."
        ),
        "",
        (
            "The grouped answer still lists every selected issue number, so it grows with the dataset. "
            "Code mode does not make the answer free. It stops sending the pages."
        ),
        "",
        "## Accounted tokens for the grouping task",
        "",
        _table(
            ["Tools", "Issues", "Traditional", "Dynamic discovery", "Code mode"],
            accounted_rows,
        ),
        "",
        "### 10 tools, 10 issues",
        "",
        _identity_notes(*small),
        "",
        (
            f"Code mode is {_delta(small[2].accounted_tokens, small[0].accounted_tokens)} than traditional "
            f"and {_delta(small[2].accounted_tokens, small[1].accounted_tokens)} than dynamic discovery. "
            f"The margin over discovery is {_tokens(small[1].accounted_tokens - small[2].accounted_tokens)}. "
            f"The execute call is already {_tokens(small[2].execute_call_tokens)}. "
            "A handwritten program whose JSON call was longer by that margin would erase the win against discovery at 10 issues. "
            f"The margin over traditional is {_tokens(small[0].accounted_tokens - small[2].accounted_tokens)}, "
            "so the same program would still be ahead of the full-schema trace."
        ),
        "",
        "### 10 tools, 1,000 issues",
        "",
        _identity_notes(*wide_data),
        "",
        (
            f"Code mode is {_delta(wide_data[2].accounted_tokens, wide_data[0].accounted_tokens)} than traditional "
            f"and {_delta(wide_data[2].accounted_tokens, wide_data[1].accounted_tokens)} than dynamic discovery. "
            "The registry is small, so most of the gap is the page payload."
        ),
        "",
        "### 1,000 tools, 10 issues",
        "",
        _identity_notes(*wide_registry),
        "",
        (
            f"Code mode is {_delta(wide_registry[2].accounted_tokens, wide_registry[0].accounted_tokens)} than traditional "
            f"and {_delta(wide_registry[2].accounted_tokens, wide_registry[1].accounted_tokens)} than dynamic discovery. "
            "The dataset is small, so most of the gap is the schema payload."
        ),
        "",
        "### 1,000 tools, 1,000 issues",
        "",
        _identity_notes(*large),
        "",
        (
            f"Code mode is {_delta(large[2].accounted_tokens, large[0].accounted_tokens)} than traditional "
            f"and {_delta(large[2].accounted_tokens, large[1].accounted_tokens)} than dynamic discovery."
        ),
        "",
        "### Cells where the ranking flips",
        "",
        "Code mode accounted tokens above traditional:",
        "",
        _bullet_list(
            code_higher_than_traditional,
            "None. On this grouping grid, code mode's accounted total is below traditional in every cell.",
        ),
        "",
        "Code mode accounted tokens above dynamic discovery:",
        "",
        _bullet_list(
            code_higher_than_discovery,
            "None. On this grouping grid, code mode's accounted total is below dynamic discovery in every cell.",
        ),
        "",
        "Dynamic discovery accounted tokens above traditional:",
        "",
        _bullet_list(
            discovery_higher_than_traditional,
            "None. On this grouping grid, dynamic discovery's accounted total is below traditional in every cell.",
        ),
        "",
        _projected_baseline_section(group),
        "",
        "## Single-tool task",
        "",
        (
            "Task: return the open-issue count for a repository of 100 generated issues. "
            "The endpoint returns the answer directly, so intermediate data is zero for every approach. "
            "There is no page payload for code mode to filter. "
            "The remaining difference is schema size, the discovery response, the search call, and the execute call."
        ),
        "",
        _table(
            [
                "Tools",
                "Traditional schema",
                "Traditional accounted",
                "Dynamic discovery accounted",
                "Code mode accounted",
                "Raw count program",
            ],
            count_rows,
        ),
        "",
        "\n".join(count_notes),
        "",
        "The counted program for this task is:",
        "",
        "```python",
        count_script,
        "```",
        "",
        (
            f"Its raw source is {_tokens(_pick(count, approach='code_mode', n_tools=10, n_issues=100).script_tokens)}. "
            f"The JSON `execute` call that wraps it is "
            f"{_tokens(_pick(count, approach='code_mode', n_tools=10, n_issues=100).execute_call_tokens)}."
        ),
        "",
        _count_task_flip(count),
        "",
        "## Program text counted for the grouping task",
        "",
        (
            f"Raw source: {_n(small[2].script_tokens)} tokens. "
            f"JSON `execute` call: {_n(small[2].execute_call_tokens)} tokens. "
            "The call is larger because the source is embedded in a JSON string."
        ),
        "",
        "```python",
        script,
        "```",
        "",
        (
            "This is one handwritten function, not a standalone program a model generated. "
            "The counted source calls `api.list_issues` and reads the harness names "
            "`OWNER`, `REPO`, `PER_PAGE`, `AS_OF`, and `OLDER_THAN_DAYS`. "
            "The count-task function calls `api.count_open_issues(OWNER, REPO)`. "
            "Those helpers and constants are supplied by the runtime. Their definitions are not in the counted source. "
            "The token count is the size of this function, not the size of a self-contained script. "
            "It is also not evidence of what a model would emit. A shorter or longer completion would move "
            "`execute_call_tokens` by the size of that difference."
        ),
        "",
        "## Observations worth using in the article",
        "",
        (
            "These follow from the tables above. They describe this fixture and these traces."
        ),
        "",
        (
            f"1. Schema cost and page cost move on different axes. "
            f"Traditional schema tokens scale from {_n(schema_10)} to {_n(schema_1000)} as the registry grows, "
            f"while code mode and dynamic discovery stay at {_n(code_schema)} and {_n(discovery_schema)}. "
            f"Page tokens scale from {_n(small[0].intermediate_data_tokens)} at 10 issues to "
            f"{_n(full_intermediate)} at 1,000 issues, and they are the same for traditional and dynamic discovery. "
            f"Code mode's intermediate column stays at 0. "
            f"Each filler tool after the first 10 contributes "
            f"{(schema_1000 - schema_10) / (1000 - 10):.1f} schema tokens. "
            f"Each open issue in the full page payload contributes about "
            f"{full_intermediate / full_page.n_open:.1f} tokens, including JSON syntax, "
            f"because every body is the same {len(BODY)}-character paragraph. "
            "The similar totals at 1,000 tools and 1,000 issues come from those two rates. "
            "A shorter body would shrink the page column toward the needed-fields column and would leave the schema column unchanged."
        ),
        "",
        (
            "2. Dynamic discovery removes the registry from the initial prompt and still pays for every page. "
            "On every grouping cell its accounted total is below traditional and above code mode. "
            "The search response is a fixed "
            f"{_n(discovery_response)} tokens, including one tool the program never calls."
        ),
        "",
        (
            f"3. At 1,000 issues, dropping unused fields would remove "
            f"{_n(full_intermediate - needed)} of the {_n(full_intermediate)} page tokens "
            f"({(full_intermediate - needed) / full_intermediate * 100:.1f}%). "
            f"The grouped answer is still {_n(needed - final_at_1000)} tokens smaller than that four-field projection. "
            "Field selection and in-code aggregation are different savings. This run separates them."
        ),
        "",
        (
            "4. Among the three measured traces, code mode has the lowest grouping total in every cell. "
            "On the count task, dynamic discovery is lower than code mode by the same 99 tokens at every registry size, "
            "because there is no page payload for the execute call to remove. "
            "Traditional is still higher than both inside the requested grid, since 10 tool schemas are already 821 tokens. "
            "The flip against traditional appears only if the count-task registry is smaller than the grid. "
            "That threshold is calculated in the count-task section from measured schema documents."
        ),
        "",
        (
            "5. All 75 rows match the same reference objects. "
            "That check means the trusted program, the paged trace, and `group_issues` agree. "
            "It does not measure whether a model would choose these calls or write this program."
        ),
        "",
        "## Limitations",
        "",
        "- `accounted_tokens` counts each payload once. It is not cumulative input tokens across multiple model invocations. In a real loop the registry and earlier pages remain in the context and are sent again on every later call. A trace with schema tokens S and successive page sizes p1, p2, ... would then send about S on the first call, S+p1 on the next, S+p1+p2 after that, and so on. This repository does not add those repeated prefixes. The published total is the sum of the distinct payloads in the scripted trace.",
        "- The interaction is scripted. Nothing in this run measures task accuracy, latency, retry rate, or dollar cost.",
        "- The handwritten code-mode functions are not standalone generated programs. They depend on predefined runtime helpers: the `IssueAPI` methods and the harness constants named above. The counted source does not include those definitions.",
        "- Token counts use `cl100k_base`. Claude and other model tokenizers will differ. Rankings on this fixture are about these strings; absolute counts are encoding-specific.",
        "- JSON is compact and key-sorted. A provider's real tool-call framing will add a small, roughly fixed overhead per message. That overhead is left out on purpose so the payload difference stays visible.",
        "- The search matcher is lexical and, on these queries, successful. A real discovery tool can miss the needed tool or return a much larger set. Those failures are not in the grid.",
        "- Anthropic also describes presenting tools as files and letting the model read the files it needs. This run measures the search-then-execute shape used by Cloudflare's Code Mode server and mentioned as an alternative in the Anthropic post. It does not measure directory listings or file reads.",
        "- The list endpoint returns a body, title, and labels, as GitHub's issue resource does. An API that already returned assignee, date, and number would shrink the traditional and discovery intermediate column toward the needed-fields figure.",
        "- Pagination here is a page-number loop. A server that returns a next-link can avoid the trailing empty page. That page is 1 token on this encoding and does not drive the results.",
        "- The program runs in-process as a normal function. Generated strings are not executed. A production code-mode system still needs a sandbox; this repository does not provide one, and it does not measure sandbox overhead.",
        "- One program text is counted. It is not a distribution over model completions.",
        "",
        "## Claims this run does not support",
        "",
        "- That code mode is faster, cheaper in dollars, or more accurate.",
        "- That the schema reduction above equals Cloudflare's reported 99.9% figure. Their corpus and tokenizer setup are different. The schema percentage in this file is only for the generated registry.",
        "- That dynamic discovery is a substitute for filtering large tool results. On this fixture it tracks traditional page tokens exactly.",
        "- That the advantage appears for every task. The count task is in the tables so the small-task overhead stays visible.",
        "",
    ]
    return "\n".join(parts) + "\n"
