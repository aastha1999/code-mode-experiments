import json
from datetime import datetime

owner = "acme"
repo = "widgets"
as_of = "2026-12-20"
older_than_days = 30

issues = []
page = 1
while True:
    page_issues = api.list_issues(owner, repo, "open", page=page, per_page=100)
    if not page_issues:
        break
    issues.extend(page_issues)
    page += 1

filtered_groups = {}

for issue in issues:
    age = api.issue_age_days(issue, as_of)
    if age > older_than_days:
        assignee = issue.get("assignee")
        if not assignee:
            assignee = "unassigned"
        else:
            # assignee might be a dict or string? Let's check what issue["assignee"] is.
            if isinstance(assignee, dict):
                assignee = assignee.get("login") or str(assignee)
        
        if assignee not in filtered_groups:
            filtered_groups[assignee] = []
        filtered_groups[assignee].append(issue["number"])

groups = []
for assignee, nums in filtered_groups.items():
    nums.sort()
    groups.append({
        "assignee": assignee,
        "count": len(nums),
        "issue_numbers": nums
    })

# Sort groups by assignee, and put unassigned last.
def sort_key(g):
    if g["assignee"] == "unassigned":
        return (1, "")
    return (0, g["assignee"])

groups.sort(key=sort_key)

result = {
    "as_of": as_of,
    "older_than_days": older_than_days,
    "repo": f"{owner}/{repo}",
    "groups": groups
}

print(json.dumps(result, indent=2))
