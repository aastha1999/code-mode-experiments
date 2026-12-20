owner = "acme"
repo = "widgets"
count = api.count_open_issues(owner, repo)
result = {"repo": f"{owner}/{repo}", "open_count": count}
print(result)
