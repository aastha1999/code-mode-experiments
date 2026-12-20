import json
issues = api.list_issues("acme", "widgets", "open", 1, 100)
print(len(issues))
for i in issues[:5]:
    print(i.get('number'), i.get('created_at'), i.get('assignee'))
