"""Reference answers. A live trace is correct when it matches these objects."""

from __future__ import annotations

from datetime import date

from common.dataset import AS_OF, OLDER_THAN_DAYS, OWNER, REPO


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


def dataset_stats(issues: list[dict]) -> dict[str, int]:
    open_issues = [issue for issue in issues if issue["state"] == "open"]
    selected = [issue for issue in open_issues if is_older_than_cutoff(issue["created_at"])]
    return {
        "n_issues": len(issues),
        "n_open": len(open_issues),
        "n_closed": len(issues) - len(open_issues),
        "n_selected": len(selected),
    }
