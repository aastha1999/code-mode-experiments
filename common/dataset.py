"""Frozen synthetic GitHub issues. Both experiments must use this generator."""

from __future__ import annotations

from datetime import date, timedelta

AS_OF = date(2026, 12, 20)
OLDER_THAN_DAYS = 30
OWNER = "acme"
REPO = "widgets"
PER_PAGE = 100

BODY = (
    "Synthetic issue body used for token measurement. "
    "The reporter sees an intermittent failure when loading the dashboard. "
    "Retrying sometimes succeeds. Logs mention a timeout talking to the billing service. "
    "The assignee should confirm whether this still reproduces after the last deploy. "
    "No customer data is included in this fixture."
)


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
