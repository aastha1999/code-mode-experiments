import json
from datetime import datetime

owner = "acme"
repo = "acme/widgets".split("/")[1]
as_of = "2026-12-20"

issues = []
page = 1
while True:
    batch = api.list_issues(owner, repo, "open", page, 100)
    if not batch:
        break
    issues.extend(batch)
    if len(batch) < 100:
        break
    page += 1

filtered_issues = []
for issue in issues:
    age = api.issue_age_days(issue, as_of)
    if age > 30:
        assignee = issue.get("assignee")
        if not assignee:
            assignee = "unassigned"
        else:
            # assignee might be a dict or string? Let's check what issue["assignee"] is
            pass
        filtered_issues.append((issue, age, assignee))

print(len(issues), len(filtered_issues))
if issues:
    print("Sample assignee:", type(issues[0].get("assignee")), issues[0].get("assignee"))
