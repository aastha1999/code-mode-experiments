import json
issues = api.list_issues("acme", "widgets", "state=open" if False else "open", 1, 100)
print(type(issues))
if issues:
    print(issues[0])
