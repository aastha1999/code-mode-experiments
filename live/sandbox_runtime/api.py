"""Mock GitHub operations available inside the code-mode sandbox.

This file is copied into the container. It can read the mounted issue file and
nothing else. It does not group issues or decide which rows answer the task.
"""

from __future__ import annotations

import json
from datetime import date


class Api:
    def __init__(self, issues_path: str):
        with open(issues_path, encoding="utf-8") as handle:
            self.issues = json.load(handle)

    def list_issues(self, owner, repo, state, page=1, per_page=100):
        if (owner, repo) != ("acme", "widgets"):
            raise ValueError(f"unknown repository {owner}/{repo}")
        rows = [issue for issue in self.issues if issue["state"] == state]
        rows.sort(key=lambda issue: issue["number"])
        start = (page - 1) * per_page
        return rows[start : start + per_page]

    def count_open_issues(self, owner, repo):
        if (owner, repo) != ("acme", "widgets"):
            raise ValueError(f"unknown repository {owner}/{repo}")
        count = sum(1 for issue in self.issues if issue["state"] == "open")
        return {"repo": f"{owner}/{repo}", "open_count": count}

    def issue_age_days(self, issue, as_of):
        created = date.fromisoformat(issue["created_at"][:10])
        return (date.fromisoformat(as_of) - created).days
