owner = "acme"
repo = "widgets"
count = api.count_open_issues(owner, repo)
print("count type:", type(count), count)
result = {"repo": f"{owner}/{repo}", "open_count": count}
