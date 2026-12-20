import json

owner, repo = "acme", "widgets"
as_of = "2026-12-20"

issues = []
page = 1
while True:
    page_issues = api.list_issues(owner, repo, "open", page=page, per_page=100)
    if not page_issues:
        break
    issues.extend(page_issues)
    page += 1

groups_dict = {}

for issue in issues:
    age = api.issue_age_days(issue, as_of)
    if age > 30:
        assignee = issue.get('assignee')
        if not assignee:
            assignee = "unassigned"
        
        if assignee not in groups_dict:
            groups_dict[assignee] = []
        groups_dict[assignee].append(issue['number'])

groups = []
# Sort groups by assignee, put unassigned last
assignees = sorted([a for a in groups_dict.keys() if a != "unassigned"])
if "unassigned" in groups_dict:
    assignees.append("unassigned")

for assignee in assignees:
    nums = sorted(groups_dict[assignee])
    groups.append({
        "assignee": assignee,
        "count": len(nums),
        "issue_numbers": nums
    })

result = {
    "as_of": as_of,
    "older_than_days": older_than_days,
    "repo": f"{owner}/{repo}",
    "groups": groups
}

print(json.dumps(result, indent=2))
