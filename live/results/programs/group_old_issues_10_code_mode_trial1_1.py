import json

owner = "acme"
repo = "widgets"
as_of = "2026-12-20"

issues = []
page = 1
while True:
    page_issues = api.list_issues(owner, repo, "open", page=page, per_page=100)
    if not page_issues:
        break
    issues.extend(page_issues)
    page += 1

print(f"Total open issues: {len(issues)}")

filtered = []
for iss in issues:
    age = api.issue_age_days(iss, as_of)
    if age > 30:
        filtered.append((iss, age))

print(f"Issues older than 30 days: {len(filtered)}")

from collections import defaultdict
groups_dict = defaultdict(list)

for iss, age in filtered:
    assignee = iss.get("assignee")
    if not assignee:
        assignee_key = "unassigned"
    else:
        # assignee might be a dict or string or what? Let's inspect
        assignee_key = assignee if isinstance(assignee, str) else assignee.get("login") or str(assignee)
    groups_dict[assignee_key].append(iss["number"])

groups = []
for assignee, numbers in sorted([k for k in groups_dict.keys() if k != "unassigned"]):
    numbers_sorted = sorted(numbers)
    groups.append({
        "assignee": assignee,
        "count": len(numbers_sorted),
        "issue_numbers": numbers_sorted
    })

if "unassigned" in groups_dict:
    numbers_sorted = sorted(groups_dict["unassigned"])
    groups.append({
        "assignee": "unassigned",
        "count": len(numbers_sorted),
        "issue_numbers": numbers_sorted
    })

result = {
    "as_of": as_of,
    "older_than_days": 30,
    "repo": f"{owner}/{repo}",
    "groups": groups
}

print(json.dumps(result, indent=2))
