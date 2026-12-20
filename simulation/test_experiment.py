"""Correctness and accounting checks for the deterministic traces."""

from datetime import timedelta
from pathlib import Path

from harness import (
    AS_OF,
    BODY,
    COUNT_QUERY,
    GROUP_QUERY,
    OWNER,
    PER_PAGE,
    REPO,
    IssueAPI,
    Measurement,
    build_registry,
    code_mode_count,
    code_mode_group,
    count_obj,
    count_result,
    count_text,
    dataset_stats,
    group_issues,
    iter_measurements,
    list_issue_calls,
    make_issues,
    measure,
    program_source,
    search_tools,
)


def _issue(number, days_old, state, assignee):
    return {
        "number": number,
        "title": f"Issue {number}",
        "state": state,
        "created_at": (AS_OF - timedelta(days=days_old)).isoformat(),
        "assignee": assignee,
        "labels": ["bug"],
        "body": BODY,
    }


def test_age_boundary_assignee_and_closed_state():
    issues = [
        _issue(1, 31, "open", "alice"),
        _issue(2, 30, "open", "bob"),
        _issue(3, 10, "open", "carol"),
        _issue(4, 31, "closed", "alice"),
        _issue(5, 31, "open", None),
        _issue(6, 45, "open", "alice"),
    ]
    assert group_issues(issues)["groups"] == [
        {"assignee": "alice", "count": 2, "issue_numbers": [1, 6]},
        {"assignee": "unassigned", "count": 1, "issue_numbers": [5]},
    ]


def test_generated_dataset_rules_and_stability():
    issues = make_issues(15)
    assert issues == make_issues(15)
    by_number = {issue["number"]: issue for issue in issues}
    assert by_number[1]["created_at"] == (AS_OF - timedelta(days=31)).isoformat()
    assert by_number[2]["created_at"] == (AS_OF - timedelta(days=30)).isoformat()
    assert by_number[3]["created_at"] == (AS_OF - timedelta(days=10)).isoformat()
    assert by_number[5]["state"] == "closed"
    assert by_number[1]["assignee"] == "alice"
    assert by_number[4]["assignee"] is None
    stats = dataset_stats(issues)
    assert stats["n_closed"] == 3
    assert stats["n_open"] + stats["n_closed"] == 15


def test_pagination_returns_every_open_issue_and_stops():
    issues = []
    for number in range(1, 251):
        issues.append(_issue(number, 31, "open" if number % 2 else "closed", "alice"))
    calls = list_issue_calls(IssueAPI(issues))
    flat = [issue["number"] for batch in calls for issue in batch]
    assert flat == [number for number in range(1, 251) if number % 2]
    assert calls[-1]
    assert len(calls[-1]) < PER_PAGE


def test_full_page_makes_one_trailing_empty_call():
    issues = [_issue(number, 31, "open", "alice") for number in range(1, 101)]
    calls = list_issue_calls(IssueAPI(issues))
    assert len(calls) == 2
    assert len(calls[0]) == 100
    assert calls[1] == []


def test_code_mode_program_matches_reference_on_scaled_data():
    for n in (10, 100, 500, 1000):
        issues = make_issues(n)
        api = IssueAPI(issues)
        assert code_mode_group(api) == group_issues(issues)
        stats = dataset_stats(issues)
        assert code_mode_count(api) == count_result(stats["n_open"])


def test_smaller_registry_is_a_prefix_of_the_larger_one():
    assert build_registry(10) == build_registry(50)[:10]
    assert build_registry(50) == build_registry(1000)[:50]
    assert build_registry(10) == build_registry(1000)[:10]


def _tool_call(name: str, arguments: dict) -> int:
    return count_obj({"name": name, "arguments": arguments})


def test_accounted_tokens_count_each_payload_once():
    """Rebuild each trace from its pieces.

    ``accounted_tokens`` is prompt text plus predefined generation.
    ``script_tokens`` and ``intermediate_tokens_needed_fields`` are reported
    beside that sum. They are not extra addends.
    """
    for row in iter_measurements():
        query = GROUP_QUERY if row.task == "group_old_issues" else COUNT_QUERY
        script = program_source(row.task)
        search_call = _tool_call("search_tools", {"query": query})
        execute_call = _tool_call("execute", {"code": script})
        count_call = _tool_call(
            "github_count_open_issues",
            {"owner": OWNER, "repo": REPO},
        )
        list_calls = sum(
            _tool_call(
                "github_list_issues",
                {
                    "owner": OWNER,
                    "repo": REPO,
                    "state": "open",
                    "page": page,
                    "per_page": PER_PAGE,
                },
            )
            for page in range(1, row.api_calls + 1)
        )
        assert row.accounted_tokens == row.prompt_tokens + row.predefined_generation_tokens
        if row.task == "group_old_issues" and row.approach == "traditional":
            assert row.discovery_response_tokens == 0
            assert row.prompt_tokens == row.schema_tokens + row.intermediate_data_tokens
            assert row.predefined_generation_tokens == list_calls + row.final_result_tokens
        elif row.task == "group_old_issues" and row.approach == "dynamic_discovery":
            assert row.prompt_tokens == (
                row.schema_tokens + row.discovery_response_tokens + row.intermediate_data_tokens
            )
            assert row.predefined_generation_tokens == (
                search_call + list_calls + row.final_result_tokens
            )
        elif row.task == "group_old_issues" and row.approach == "code_mode":
            assert row.intermediate_data_tokens == 0
            assert row.intermediate_tokens_needed_fields == 0
            assert row.script_tokens == count_text(script)
            assert row.execute_call_tokens == execute_call
            assert row.prompt_tokens == (
                row.schema_tokens + row.discovery_response_tokens + row.final_result_tokens
            )
            assert row.predefined_generation_tokens == search_call + execute_call
            assert row.accounted_tokens != (
                row.prompt_tokens + row.predefined_generation_tokens + row.script_tokens
            )
        elif row.task == "count_open_issues" and row.approach == "traditional":
            assert row.intermediate_data_tokens == 0
            assert row.discovery_response_tokens == 0
            assert row.prompt_tokens == row.schema_tokens + row.final_result_tokens
            assert row.predefined_generation_tokens == count_call
        elif row.task == "count_open_issues" and row.approach == "dynamic_discovery":
            assert row.intermediate_data_tokens == 0
            assert row.prompt_tokens == (
                row.schema_tokens + row.discovery_response_tokens + row.final_result_tokens
            )
            assert row.predefined_generation_tokens == search_call + count_call
        elif row.task == "count_open_issues" and row.approach == "code_mode":
            assert row.intermediate_data_tokens == 0
            assert row.script_tokens == count_text(script)
            assert row.execute_call_tokens == execute_call
            assert row.prompt_tokens == (
                row.schema_tokens + row.discovery_response_tokens + row.final_result_tokens
            )
            assert row.predefined_generation_tokens == search_call + execute_call
            assert row.accounted_tokens != (
                row.prompt_tokens + row.predefined_generation_tokens + row.script_tokens
            )
        else:
            raise AssertionError(f"uncovered trace {row.task} {row.approach}")
        if row.intermediate_tokens_needed_fields:
            assert row.accounted_tokens != (
                row.prompt_tokens
                + row.predefined_generation_tokens
                + row.intermediate_tokens_needed_fields
            )


def test_search_hits_the_intended_tools_and_ignores_fillers():
    registry = build_registry(1000)
    grouped = [tool["name"] for tool in search_tools(registry, GROUP_QUERY)]
    counted = [tool["name"] for tool in search_tools(registry, COUNT_QUERY)]
    assert grouped == ["github_list_issues", "github_list_comments"]
    assert counted == ["github_count_open_issues"]
    assert search_tools(registry, GROUP_QUERY) == search_tools(build_registry(10), GROUP_QUERY)


def test_three_approaches_agree_and_code_mode_hides_pages():
    for n_tools in (10, 1000):
        for n_issues in (10, 1000):
            rows = [
                measure("group_old_issues", approach, n_tools, n_issues)
                for approach in ("traditional", "dynamic_discovery", "code_mode")
            ]
            assert all(row.results_match for row in rows)
            assert len({row.final_result_tokens for row in rows}) == 1
            traditional, discovery, code_mode = rows
            assert traditional.intermediate_data_tokens == discovery.intermediate_data_tokens
            assert traditional.intermediate_data_tokens > 0
            assert code_mode.intermediate_data_tokens == 0
            assert discovery.discovery_response_tokens == code_mode.discovery_response_tokens
            assert discovery.discovery_response_tokens > 0
            assert traditional.discovery_response_tokens == 0
            assert code_mode.schema_tokens == measure(
                "group_old_issues", "code_mode", 10, n_issues
            ).schema_tokens


def test_schema_grows_only_for_the_traditional_trace():
    small = measure("group_old_issues", "traditional", 10, 10)
    large = measure("group_old_issues", "traditional", 1000, 10)
    added = (large.schema_tokens - small.schema_tokens) / (1000 - 10)
    assert added > 20
    assert (
        measure("group_old_issues", "dynamic_discovery", 10, 10).schema_tokens
        == measure("group_old_issues", "dynamic_discovery", 1000, 10).schema_tokens
    )


def test_intermediate_grows_with_issues_and_needed_fields_are_smaller():
    small = measure("group_old_issues", "traditional", 10, 10)
    large = measure("group_old_issues", "traditional", 10, 1000)
    assert large.intermediate_data_tokens > small.intermediate_data_tokens * 50
    assert 0 < large.intermediate_tokens_needed_fields < large.intermediate_data_tokens


def test_count_task_has_no_intermediate_payload():
    row = measure("count_open_issues", "traditional", 50, 100)
    code = measure("count_open_issues", "code_mode", 50, 100)
    assert row.intermediate_data_tokens == 0
    assert code.intermediate_data_tokens == 0
    assert row.final_result_tokens == code.final_result_tokens
    assert row.results_match and code.results_match


def test_unknown_repo_is_rejected():
    api = IssueAPI(make_issues(3))
    try:
        api.list_issues("other", REPO, "open")
    except ValueError:
        pass
    else:
        raise AssertionError("expected ValueError")
    assert OWNER == "acme"


def test_results_markdown_matches_every_csv_figure():
    """RESULTS.md must be the report rendered from the committed CSV rows.

    The generated-at timestamp is the only line allowed to differ. Every other
    number in the report, including the projected discovery baseline, is
    checked against results/measurements.csv.
    """
    import csv
    import re
    from dataclasses import fields

    from report import render

    path = Path(__file__).resolve().parent / "results" / "measurements.csv"
    measurements = []
    string_fields = {"task", "approach", "discovered_names"}
    with path.open() as handle:
        for raw in csv.DictReader(handle):
            values = {}
            for field in fields(Measurement):
                text = raw[field.name]
                if field.name == "results_match":
                    values[field.name] = text == "true"
                elif field.name in string_fields:
                    values[field.name] = text
                else:
                    values[field.name] = int(text)
            measurements.append(Measurement(**values))
    fresh = render(measurements)
    saved = (Path(__file__).resolve().parent / "RESULTS.md").read_text()
    stamp = re.compile(r"Generated .*? by `python run_experiment.py`")
    assert stamp.search(saved) and stamp.search(fresh)
    assert stamp.sub("Generated TIMESTAMP by `python run_experiment.py`", saved) == stamp.sub(
        "Generated TIMESTAMP by `python run_experiment.py`", fresh
    )
    # The projected baseline is a formula over CSV columns, not a stored approach.
    from report import projected_discovery_accounted

    for row in measurements:
        if row.task == "group_old_issues" and row.approach == "dynamic_discovery":
            projected = projected_discovery_accounted(row)
            assert projected == (
                row.accounted_tokens
                - row.intermediate_data_tokens
                + row.intermediate_tokens_needed_fields
            )
            assert f"{projected:,}" in saved


def test_saved_csv_matches_a_fresh_grid():
    path = Path(__file__).resolve().parent / "results" / "measurements.csv"
    assert path.exists(), "run python run_experiment.py before the suite"
    saved_lines = path.read_text().strip().splitlines()
    fresh = list(iter_measurements())
    assert len(saved_lines) == len(fresh) + 1
    import csv

    with path.open() as handle:
        saved = list(csv.DictReader(handle))
    assert len(saved) == len(fresh)
    for got, expected in zip(saved, fresh):
        assert got["task"] == expected.task
        assert got["approach"] == expected.approach
        assert int(got["n_tools"]) == expected.n_tools
        assert int(got["accounted_tokens"]) == expected.accounted_tokens
        assert int(got["schema_tokens"]) == expected.schema_tokens
        assert int(got["intermediate_data_tokens"]) == expected.intermediate_data_tokens
        assert int(got["final_result_tokens"]) == expected.final_result_tokens
        assert got["results_match"] == "true"


def test_sources_do_not_evaluate_strings():
    root = Path(__file__).parent
    for name in ("harness.py", "run_experiment.py", "report.py"):
        source = (root / name).read_text()
        assert "eval(" not in source
        assert "exec(" not in source
        assert "subprocess" not in source
