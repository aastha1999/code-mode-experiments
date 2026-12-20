owner = "acme"
repo = "widgets"
c = api.count_open_issues(owner, repo)
result = {"repo": f"{owner}/{repo}", "open_count": c}
