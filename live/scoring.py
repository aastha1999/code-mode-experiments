"""Task text and the reference check. The same text is used for every approach."""

from __future__ import annotations

import json

from common.reference import count_result, dataset_stats, group_issues

TASKS = {
    "group_old_issues": (
        "Today is 2026-12-20. The repository is acme/widgets. "
        "Find open GitHub issues older than 30 days and group them by assignee. "
        "An issue is older than 30 days only when its age is strictly greater than 30. "
        "A missing assignee is \"unassigned\". "
        "Return only a JSON object with keys as_of, older_than_days, repo, and groups. "
        "Each group has assignee, count, and issue_numbers sorted ascending. "
        "Sort groups by assignee, and put unassigned last."
    ),
    "count_open_issues": (
        "The repository is acme/widgets. Count the open GitHub issues. "
        "Return only a JSON object with keys repo and open_count."
    ),
}


def expected_answer(task: str, issues: list[dict]):
    if task == "group_old_issues":
        return group_issues(issues)
    if task == "count_open_issues":
        return count_result(dataset_stats(issues)["n_open"])
    raise KeyError(task)


def parse_json_object(text: str):
    if not text:
        return None
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        value = json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return None
    return value if isinstance(value, dict) else None


def _group_key(payload: dict):
    groups = payload.get("groups") or []
    return (
        payload.get("as_of"),
        payload.get("older_than_days"),
        payload.get("repo"),
        tuple(
            (group.get("assignee"), group.get("count"), tuple(group.get("issue_numbers") or []))
            for group in groups
        ),
    )


def is_correct(task: str, actual, expected: dict) -> bool:
    if not isinstance(actual, dict):
        return False
    if task == "count_open_issues":
        return actual.get("repo") == expected["repo"] and actual.get("open_count") == expected["open_count"]
    return _group_key(actual) == _group_key(expected)
