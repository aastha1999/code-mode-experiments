import json
print(dir(api))
issues = api.list_issues('acme', 'widgets', 'open')
print(len(issues))
if issues:
    print(issues[0])
    print(api.issue_age_days(issues[0], '2026-12-20'))
