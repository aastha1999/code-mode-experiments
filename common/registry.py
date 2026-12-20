"""Fixed tool registry. The smaller registry is a prefix of the larger one."""

from __future__ import annotations

GROUP_QUERY = "list issue"
COUNT_QUERY = "count open issue"

GITHUB_TOOLS = [
    {
        "name": "github_list_issues",
        "description": (
            "List issues in a GitHub repository. Filter by state. "
            "Results are paginated and include title, state, created_at, assignee, labels, and body."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "owner": {"type": "string", "description": "Repository owner."},
                "repo": {"type": "string", "description": "Repository name."},
                "state": {
                    "type": "string",
                    "enum": ["open", "closed", "all"],
                    "description": "Issue state filter.",
                },
                "page": {"type": "integer", "description": "1-based page number."},
                "per_page": {"type": "integer", "description": "Page size. Maximum 100."},
            },
            "required": ["owner", "repo", "state"],
        },
    },
    {
        "name": "github_get_issue",
        "description": "Fetch a single GitHub issue by its number, including assignee and body.",
        "input_schema": {
            "type": "object",
            "properties": {
                "owner": {"type": "string", "description": "Repository owner."},
                "repo": {"type": "string", "description": "Repository name."},
                "number": {"type": "integer", "description": "Issue number."},
            },
            "required": ["owner", "repo", "number"],
        },
    },
    {
        "name": "github_list_comments",
        "description": "List comments posted on a GitHub issue.",
        "input_schema": {
            "type": "object",
            "properties": {
                "owner": {"type": "string", "description": "Repository owner."},
                "repo": {"type": "string", "description": "Repository name."},
                "number": {"type": "integer", "description": "Issue number."},
            },
            "required": ["owner", "repo", "number"],
        },
    },
    {
        "name": "github_count_open_issues",
        "description": "Count open GitHub issues in a repository and return that count.",
        "input_schema": {
            "type": "object",
            "properties": {
                "owner": {"type": "string", "description": "Repository owner."},
                "repo": {"type": "string", "description": "Repository name."},
            },
            "required": ["owner", "repo"],
        },
    },
]


def filler_tool(index: int) -> dict:
    """Unrelated tools used only to grow the registry.

    Descriptions avoid the search terms used by the two tasks so a larger
    registry does not accidentally return more matches.
    """
    domains = (
        "billing",
        "calendar",
        "dns",
        "mailbox",
        "crm",
        "storage",
        "chat",
        "monitor",
        "deploy",
        "payroll",
    )
    domain = domains[index % len(domains)]
    return {
        "name": f"{domain}_operation_{index:04d}",
        "description": (
            f"Run {domain} operation {index} for record type R{index % 11}. "
            "Returns the status and the record identifier."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "record_id": {
                    "type": "string",
                    "description": f"Identifier of the {domain} record.",
                },
                "mode": {
                    "type": "string",
                    "enum": ["read", "write"],
                    "description": "Whether to read or update the record.",
                },
            },
            "required": ["record_id"],
        },
    }


def build_registry(n_tools: int) -> list[dict]:
    """Return the first ``n_tools`` entries of one fixed registry.

    The smaller registry is a prefix of the larger registry.
    ``build_registry(10) == build_registry(1000)[:10]``.
    """
    if n_tools < len(GITHUB_TOOLS):
        raise ValueError(f"n_tools must be at least {len(GITHUB_TOOLS)}")
    tools = list(GITHUB_TOOLS)
    for index in range(len(GITHUB_TOOLS), n_tools):
        tools.append(filler_tool(index))
    return tools


def search_tools(tools: list[dict], query: str) -> list[dict]:
    """Lexical AND search. This is a fixture, not a claim about retrieval quality."""
    terms = [term.lower() for term in query.split() if term]
    hits = []
    for tool in tools:
        haystack = f"{tool['name']} {tool['description']}".lower()
        if all(term in haystack for term in terms):
            hits.append(tool)
    return hits
