import json
from datetime import datetime, timezone

owner = "acme"
repo = "widgets"
as_of_str = "2026-12-20"
as_of_date = datetime.strptime(as_of_str, "%Y-%m-%d").date()

issues = []
page = 1
while True:
    batch = api.list_issues(owner, repo, "open", page=page, per_page=100)
    if not batch:
        break
    issues.extend(batch)
    if len(batch) < 100:
        break
    page += 1

print(f"Total open issues: {len(issues)}")
for i in issues[:5]:
    print(i)
