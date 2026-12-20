"""In-process mock of the GitHub operations both experiments call."""

from __future__ import annotations

from common.dataset import OWNER, PER_PAGE, REPO
from common.reference import count_result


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
