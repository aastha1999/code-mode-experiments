import json
from collections import defaultdict

owner = "acme"
repo_name = "widgets"
as_of = "2026-12-20"

issues = []
page = 1
while True:
    batch = api.list_issues(owner, repo_name, "open", page, 100)
    if not batch:
        break
    issues.extend(batch)
    if len(batch) < 100:
        break
    page += 1

groups_map = defaultdict(list)

for issue in issues:
    age = api.issue_age_days(issue, as_of)
    if age > 30:
        assignee_raw = issue.get("assignee")
        if assignee_raw is None:
            assignee = "unassigned"
        elif isinstance(assignee_raw, dict):
            assignee = assignee_raw.get("login", "unassigned")
        elif isinstance(assignee_raw, str):
            assignee = assignee_raw if assignee_raw else "unassigned"
        else:
            assignee = str(assignee_raw)
        
        groups_map[assignee].append(issue.get("number"))

groups = []
for assignee, numbers in groups_map.items():
    numbers.sort()
    groups.append({
        "assignee": assignee,
        "count": len(numbers),
        "issue_numbers": numbers
    })

# Sort groups by assignee, and put unassigned last.
def sort_key(g):
    assignee = g["assignee"]
    if assignee == "unassigned":
        return (1, assignee)
    else:
        return (0, assignee)

groups.sort(key=sort_key)

result = {
    "as_of": as_of,
    "older_than_days": 30,
    "repo": "acme/widgets",
    "groups": groups
}

print(json.dumps(result, indent=2))
