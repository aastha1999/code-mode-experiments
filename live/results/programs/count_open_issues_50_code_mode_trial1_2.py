count = api.count_open_issues("acme", "widgets")
# If count is a dict or int, let's make sure:
if isinstance(count, dict):
    open_count = count.get("open_count", count.get("count", 0))
else:
    open_count = count

result = {"repo": "acme/widgets", "open_count": open_count}
