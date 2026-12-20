import json

owner, repo = 'acme', 'widgets'
as_of = '2026-12-20'
older_than = 30

issues = []
page = 1
while True:
    page_issues = api.list_issues(owner, repo, 'open', page=page, per_page=100)
    if not page_issues:
        break
    issues.extend(page_issues)
    if len(page_issues) < 100:
        break
    page += 1

assignee_groups = {}

for issue in issues:
    age = api.issue_age_days(issue, as_of)
    if age > older_than:
        assignee = issue.get('assignee')
        if not assignee:
            assignee = 'unassigned'
        
        num = issue.get('number')
        if assignee not in assignee_groups:
            assignee_groups[assignee] = []
        assignee_groups[assignee].append(num)

groups = []
for assignee, numbers in assignee_groups.items():
    numbers.sort()
    groups.append({
        "assignee": assignee,
        "count": len(numbers),
        "issue_numbers": numbers
    })

# Sort groups by assignee, and put unassigned last.
def sort_key(g):
    if g['assignee'] == 'unassigned':
        return (1, '')
    else:
        return (0, g['assignee'])

groups.sort(key=sort_key)

result = {
    "as_of": as_of,
    "older_than_days": older_than,
    "repo": repo, # wait, prompt says repo: "acme/widgets" or "widgets"? Let's check prompt: "repo: acme/widgets"
    "groups": groups
}
result["repo"] = "acme/widgets"

print(json.dumps(result, indent=2))
