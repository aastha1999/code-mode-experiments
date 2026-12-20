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

print(f"Total open issues: {len(issues)}")
filtered = []
for issue in issues:
    age = api.issue_age_days(issue, as_of)
    print(f"Issue #{issue.get('number')}: age={age}, assignee={issue.get('assignee')}")
    if age > older_than:
        filtered.append(issue)

print(f"Filtered count: {len(filtered)}")
