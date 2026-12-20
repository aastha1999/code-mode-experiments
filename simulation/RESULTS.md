# Results

Generated 2026-12-20 12:36 UTC by `python run_experiment.py`. Tokenizer: tiktoken 0.14.0, encoding `cl100k_base`. Python 3.14.3. No language-model API was called.

## What these numbers are

Each row is a token count of a predefined trace over mock GitHub data. The traces are simulated interactions: the tool order and the program text were chosen in advance. The token counts of those concrete strings are measured.

`accounted_tokens` = `prompt_tokens` + `predefined_generation_tokens`. Prompt tokens are strings the trace places in the model context. Predefined generation tokens are strings the trace assumes the model writes (tool-call JSON, and the grouping answer when the model has to compose it). This is not a provider bill. It leaves out reasoning tokens, retries, chat-template framing, cached-prefix discounts, and prices. `accounted_tokens` counts each payload once. It is not the cumulative input of a multi-turn loop that re-sends the growing context on later calls. That distinction is stated again under Limitations.

When a tool's return value is already the task answer, the trace counts that payload once, as text the model reads. It does not also charge a second copy as an assistant message that repeats the answer.

Do not add `script_tokens` on top of `accounted_tokens`. For code mode, `script_tokens` is the raw program. `execute_call_tokens` is the JSON tool call that contains that program, and that call is already inside `predefined_generation_tokens`.

## Task and fixture

Reference date is frozen at 2026-12-20. An issue is selected when it is open and its age is greater than 30 days. Age is computed from a date, with no time of day. Closed issues, issues that are 30 days old, and issues that are 10 days old stay out of the grouped answer.

The grouping answer maps a null assignee to `unassigned`, sorts groups alphabetically with unassigned last, and sorts issue numbers inside each group. The count task returns the number of open issues in `acme/widgets`. List calls use pages of 100.

Every issue body is the same 329-character paragraph. Token growth with the dataset therefore comes from repeating that record, not from random text. The smaller registry is a prefix of the larger registry: the 10-tool list is the first 10 tools of the 1,000-tool list. The first four tools are GitHub tools. The rest are unrelated fillers whose text does not contain the search terms.

`n_tools` is the API registry. `search_tools` and `execute` are outside that count.

### Dataset produced by the generator

| Issues | Open | Closed | Selected for grouping | List calls | Trailing empty calls |
| --- | --- | --- | --- | --- | --- |
| 10 | 8 | 2 | 3 | 1 | 0 |
| 100 | 80 | 20 | 27 | 1 | 0 |
| 500 | 400 | 100 | 134 | 5 | 1 |
| 1,000 | 800 | 200 | 267 | 9 | 1 |

A trailing empty call happens when the number of open issues is a multiple of 100. The empty page serializes to 1 token (`[]`). Traditional and dynamic discovery place that page in the prompt. Code mode still makes the call, inside the program, and does not add it to the prompt.

### Grouped answer for 10 issues

This is the object all three traces match. Token counts use compact JSON with sorted keys; the listing below is indented only for reading.

```json
{
  "as_of": "2026-12-20",
  "older_than_days": 30,
  "repo": "acme/widgets",
  "groups": [
    {
      "assignee": "alice",
      "count": 1,
      "issue_numbers": [
        1
      ]
    },
    {
      "assignee": "carol",
      "count": 1,
      "issue_numbers": [
        7
      ]
    },
    {
      "assignee": "unassigned",
      "count": 1,
      "issue_numbers": [
        4
      ]
    }
  ]
}
```

Compact form: 72 tokens.

## Schema tokens

Tool definitions presented before the task. Independent of how many issues are fetched.

| Tools | Traditional | Dynamic discovery | Code mode |
| --- | --- | --- | --- |
| 10 | 821 | 75 | 157 |
| 50 | 4,073 | 75 | 157 |
| 100 | 8,138 | 75 | 157 |
| 500 | 40,658 | 75 | 157 |
| 1,000 | 81,308 | 75 | 157 |

Traditional schema tokens go from 821 at 10 tools to 81,308 at 1,000 tools (99.0x). Dynamic discovery stays at 75 (the `search_tools` schema). Code mode stays at 157 (`search_tools` and `execute`). At 1,000 tools, the code-mode schema is 0.19% of the traditional schema, which is a 99.81% reduction in schema tokens on this fixture.

That reduction is about definitions only. It is not the reduction in `accounted_tokens`, and it is not the Cloudflare API figure. Their measurement used their own OpenAPI corpus.

## Discovery responses

Grouping query: `list issue`. Count query: `count open issue`. A tool matches when every term is a substring of its name or description. This matcher is part of the fixture. The experiment does not measure search quality.

On the grouping task the matcher returns `github_list_issues` and `github_list_comments` at every registry size. The program calls only `github_list_issues`. `github_list_comments` is an extra schema the query happens to include. The discovery response is 199 tokens for both dynamic discovery and code mode, at every registry size and every issue count in the grid.

Individual schemas, counted as separate documents (they do not sum exactly to the combined response, because tokenization is not additive across boundaries):

| Matched tool | Tokens as its own document |
| --- | --- |
| github_list_issues | 130 |
| github_list_comments | 68 |

Sum of the separate documents: 198. Combined discovery response: 199. Boundary difference: 1 token.

The count task discovers only `github_count_open_issues`. That discovery response is 62 tokens.

## Intermediate data and the final answer

Intermediate data is the raw list-issues payload placed in the prompt. Code mode keeps those pages inside the program, so its intermediate count is zero. The needed-fields column recounts the same pages with only `number`, `state`, `created_at`, and `assignee`. It is a sensitivity check, not a fourth approach. Dynamic discovery matches the traditional intermediate column in every cell.

| Issues | Full pages | Needed fields only | Grouped answer | Code mode intermediate |
| --- | --- | --- | --- | --- |
| 10 | 817 | 189 | 72 | 0 |
| 100 | 8,143 | 1,863 | 133 | 0 |
| 500 | 40,713 | 9,313 | 347 | 0 |
| 1,000 | 81,425 | 18,625 | 613 | 0 |

At 1,000 issues, full pages are 81,425 tokens and the four-field projection is 18,625 tokens (22.9% of the full pages). The grouped answer is 613 tokens (0.8% of the full pages, 3.3% of the projected pages).

Two different cuts produce that drop. Dropping title, labels, and body is the move from the full page to the four-field page. The list call already asks for open issues, so closed issues are not in either column. At 1,000 generated issues the pages still contain all 800 open issues, and 267 of those are older than 30 days. The grouped answer keeps that smaller set and collapses it into assignee buckets. A list endpoint that returned only the four fields would capture the first cut and would still send every open issue through the model. Code mode, as defined here, captures both cuts, because the program returns the grouped object.

The grouped answer still lists every selected issue number, so it grows with the dataset. Code mode does not make the answer free. It stops sending the pages.

## Accounted tokens for the grouping task

| Tools | Issues | Traditional | Dynamic discovery | Code mode |
| --- | --- | --- | --- | --- |
| 10 | 10 | 1,741 | 1,207 | 767 |
| 50 | 10 | 4,993 | 1,207 | 767 |
| 100 | 10 | 9,058 | 1,207 | 767 |
| 500 | 10 | 41,578 | 1,207 | 767 |
| 1,000 | 10 | 82,228 | 1,207 | 767 |
| 10 | 100 | 9,128 | 8,594 | 828 |
| 50 | 100 | 12,380 | 8,594 | 828 |
| 100 | 100 | 16,445 | 8,594 | 828 |
| 500 | 100 | 48,965 | 8,594 | 828 |
| 1,000 | 100 | 89,615 | 8,594 | 828 |
| 10 | 500 | 42,036 | 41,502 | 1,042 |
| 50 | 500 | 45,288 | 41,502 | 1,042 |
| 100 | 500 | 49,353 | 41,502 | 1,042 |
| 500 | 500 | 81,873 | 41,502 | 1,042 |
| 1,000 | 500 | 122,523 | 41,502 | 1,042 |
| 10 | 1,000 | 83,138 | 82,604 | 1,308 |
| 50 | 1,000 | 86,390 | 82,604 | 1,308 |
| 100 | 1,000 | 90,455 | 82,604 | 1,308 |
| 500 | 1,000 | 122,975 | 82,604 | 1,308 |
| 1,000 | 1,000 | 163,625 | 82,604 | 1,308 |

### 10 tools, 10 issues

Traditional: prompt 1,638 = schema 821 + intermediate 817. Predefined generation 103 = list-issue calls 31 + final answer 72. Accounted 1,741.
Dynamic discovery: same intermediate and final answer, schema 75, discovery response 199, plus a search call of 13. Accounted 1,207.
Code mode: prompt 428 = schema 157 + discovery response 199 + final answer 72. Predefined generation 339 = search call 13 + execute call 326. The raw program is 272 tokens and is already inside the execute call, so it is not added again. Accounted 767.

Code mode is 974 tokens lower (55.9%) than traditional and 440 tokens lower (36.5%) than dynamic discovery. The margin over discovery is 440 tokens. The execute call is already 326 tokens. A handwritten program whose JSON call was longer by that margin would erase the win against discovery at 10 issues. The margin over traditional is 974 tokens, so the same program would still be ahead of the full-schema trace.

### 10 tools, 1,000 issues

Traditional: prompt 82,246 = schema 821 + intermediate 81,425. Predefined generation 892 = list-issue calls 279 + final answer 613. Accounted 83,138.
Dynamic discovery: same intermediate and final answer, schema 75, discovery response 199, plus a search call of 13. Accounted 82,604.
Code mode: prompt 969 = schema 157 + discovery response 199 + final answer 613. Predefined generation 339 = search call 13 + execute call 326. The raw program is 272 tokens and is already inside the execute call, so it is not added again. Accounted 1,308.

Code mode is 81,830 tokens lower (98.4%) than traditional and 81,296 tokens lower (98.4%) than dynamic discovery. The registry is small, so most of the gap is the page payload.

### 1,000 tools, 10 issues

Traditional: prompt 82,125 = schema 81,308 + intermediate 817. Predefined generation 103 = list-issue calls 31 + final answer 72. Accounted 82,228.
Dynamic discovery: same intermediate and final answer, schema 75, discovery response 199, plus a search call of 13. Accounted 1,207.
Code mode: prompt 428 = schema 157 + discovery response 199 + final answer 72. Predefined generation 339 = search call 13 + execute call 326. The raw program is 272 tokens and is already inside the execute call, so it is not added again. Accounted 767.

Code mode is 81,461 tokens lower (99.1%) than traditional and 440 tokens lower (36.5%) than dynamic discovery. The dataset is small, so most of the gap is the schema payload.

### 1,000 tools, 1,000 issues

Traditional: prompt 162,733 = schema 81,308 + intermediate 81,425. Predefined generation 892 = list-issue calls 279 + final answer 613. Accounted 163,625.
Dynamic discovery: same intermediate and final answer, schema 75, discovery response 199, plus a search call of 13. Accounted 82,604.
Code mode: prompt 969 = schema 157 + discovery response 199 + final answer 613. Predefined generation 339 = search call 13 + execute call 326. The raw program is 272 tokens and is already inside the execute call, so it is not added again. Accounted 1,308.

Code mode is 162,317 tokens lower (99.2%) than traditional and 81,296 tokens lower (98.4%) than dynamic discovery.

### Cells where the ranking flips

Code mode accounted tokens above traditional:

None. On this grouping grid, code mode's accounted total is below traditional in every cell.

Code mode accounted tokens above dynamic discovery:

None. On this grouping grid, code mode's accounted total is below dynamic discovery in every cell.

Dynamic discovery accounted tokens above traditional:

None. On this grouping grid, dynamic discovery's accounted total is below traditional in every cell.

## Projected discovery baseline

This baseline is calculated from the dynamic-discovery grouping rows. It is not a fourth trace and it is not in `results/measurements.csv` as its own approach. Full-page `intermediate_data_tokens` are replaced with `intermediate_tokens_needed_fields`. Schema tokens, the discovery response, the search call, the list-call arguments, and the grouped answer stay at their measured values.

`projected = accounted_tokens - intermediate_data_tokens + intermediate_tokens_needed_fields`. The substitution is valid because the full pages occur once, in the prompt.

For each issue count the projected total is the same at every registry size in the grid. Code mode's grouping total is also the same at every registry size. The comparison below is therefore one number per dataset size.

| Issues | Discovery, full pages | Discovery, projected fields | Code mode |
| --- | --- | --- | --- |
| 10 | 1,207 | 579 | 767 |
| 100 | 8,594 | 2,314 | 828 |
| 500 | 41,502 | 10,102 | 1,042 |
| 1,000 | 82,604 | 19,804 | 1,308 |

Projected discovery lower than code mode:

- 10 issues: projected discovery 579, code mode 767 (projected discovery lower by 188 tokens)

Code mode lower than projected discovery:

- 100 issues: code mode 828, projected discovery 2,314 (code mode lower by 1,486 tokens)
- 500 issues: code mode 1,042, projected discovery 10,102 (code mode lower by 9,060 tokens)
- 1,000 issues: code mode 1,308, projected discovery 19,804 (code mode lower by 18,496 tokens)

At 10 issues the four-field pages are 189 tokens and the grouped answer is 72 tokens. The execute call is 326 tokens at every issue count. At 1,000 issues the four-field pages are 18,625 tokens and the grouped answer is 613 tokens, against that same execute call.

Projected discovery still sends every open issue, reduced to four fields. Code mode sends the grouped answer and the fixed execute call. The ranking between those two totals is the comparison above; it is not assumed.

## Single-tool task

Task: return the open-issue count for a repository of 100 generated issues. The endpoint returns the answer directly, so intermediate data is zero for every approach. There is no page payload for code mode to filter. The remaining difference is schema size, the discovery response, the search call, and the execute call.

| Tools | Traditional schema | Traditional accounted | Dynamic discovery accounted | Code mode accounted | Raw count program |
| --- | --- | --- | --- | --- | --- |
| 10 | 821 | 852 | 182 | 281 | 24 |
| 50 | 4,073 | 4,104 | 182 | 281 | 24 |
| 100 | 8,138 | 8,169 | 182 | 281 | 24 |
| 500 | 40,658 | 40,689 | 182 | 281 | 24 |
| 1,000 | 81,308 | 81,339 | 182 | 281 | 24 |

At 10 tools, code mode is 571 tokens lower (67.0%) than traditional, and 99 tokens higher (54.4%) than dynamic discovery.
At 50 tools, code mode is 3,823 tokens lower (93.2%) than traditional, and 99 tokens higher (54.4%) than dynamic discovery.
At 100 tools, code mode is 7,888 tokens lower (96.6%) than traditional, and 99 tokens higher (54.4%) than dynamic discovery.
At 500 tools, code mode is 40,408 tokens lower (99.3%) than traditional, and 99 tokens higher (54.4%) than dynamic discovery.
At 1,000 tools, code mode is 81,058 tokens lower (99.7%) than traditional, and 99 tokens higher (54.4%) than dynamic discovery.

The counted program for this task is:

```python
def code_mode_count(api: IssueAPI) -> dict:
    return api.count_open_issues(OWNER, REPO)
```

Its raw source is 24 tokens. The JSON `execute` call that wraps it is 36 tokens.

### Where the count task flips

Inside the requested grid, dynamic discovery stays at 182 accounted tokens and code mode stays at 281. The gap is 99 tokens at every registry size. 82 tokens of that gap come from schema: code mode sends `execute` as well as `search_tools` (157 against 75). The other 17 tokens come from generation: the execute call is 36 tokens, and the discovery trace calls `github_count_open_issues` instead. There is no page payload for that overhead to remove.

Traditional's count-task total is its schema plus 31 tokens (12 tokens for the answer and 19 tokens for the count call). That total is below code mode's 281 when the schema is under 250 tokens, and below discovery's 182 when the schema is under 151 tokens. The smallest schema in the grid is 821, so traditional stays above both there.

Two smaller registries, measured as schema documents and combined with that overhead, sit on either side of the line. `github_count_open_issues` alone is 62 tokens, so a one-tool traditional trace would be 93 tokens. The four GitHub tools together are 332 tokens, so a four-tool traditional trace would be 363 tokens. Discovery would stay at 182 and code mode at 281, as long as the search still returns only the count tool. These two registries are not rows in `results/measurements.csv`.

| Registry | Traditional accounted | Dynamic discovery | Code mode |
| --- | --- | --- | --- |
| Count tool only (calculated) | 93 | 182 | 281 |
| Four GitHub tools (calculated) | 363 | 182 | 281 |
| 10 tools (measured row) | 852 | 182 | 281 |

On a one-tool registry, sending the schema is smaller than searching for it. On the four-tool registry, discovery is the smallest of the three and code mode is still below traditional. From 10 tools upward, traditional's schema dominates the count task.

## Program text counted for the grouping task

Raw source: 272 tokens. JSON `execute` call: 326 tokens. The call is larger because the source is embedded in a JSON string.

```python
def code_mode_group(api: IssueAPI) -> dict:
    issues: list[dict] = []
    page = 1
    while True:
        batch = api.list_issues(OWNER, REPO, "open", page=page, per_page=PER_PAGE)
        if not batch:
            break
        issues.extend(batch)
        if len(batch) < PER_PAGE:
            break
        page += 1
    buckets: dict[str, list[int]] = {}
    for issue in issues:
        created = date.fromisoformat(issue["created_at"])
        if issue["state"] != "open":
            continue
        if (AS_OF - created).days <= OLDER_THAN_DAYS:
            continue
        key = issue["assignee"] or "unassigned"
        buckets.setdefault(key, []).append(issue["number"])
    groups = [
        {"assignee": name, "count": len(numbers), "issue_numbers": sorted(numbers)}
        for name, numbers in buckets.items()
    ]
    groups.sort(key=lambda group: (group["assignee"] == "unassigned", group["assignee"]))
    return {
        "as_of": AS_OF.isoformat(),
        "older_than_days": OLDER_THAN_DAYS,
        "repo": f"{OWNER}/{REPO}",
        "groups": groups,
    }
```

This is one handwritten function, not a standalone program a model generated. The counted source calls `api.list_issues` and reads the harness names `OWNER`, `REPO`, `PER_PAGE`, `AS_OF`, and `OLDER_THAN_DAYS`. The count-task function calls `api.count_open_issues(OWNER, REPO)`. Those helpers and constants are supplied by the runtime. Their definitions are not in the counted source. The token count is the size of this function, not the size of a self-contained script. It is also not evidence of what a model would emit. A shorter or longer completion would move `execute_call_tokens` by the size of that difference.

## Observations worth using in the article

These follow from the tables above. They describe this fixture and these traces.

1. Schema cost and page cost move on different axes. Traditional schema tokens scale from 821 to 81,308 as the registry grows, while code mode and dynamic discovery stay at 157 and 75. Page tokens scale from 817 at 10 issues to 81,425 at 1,000 issues, and they are the same for traditional and dynamic discovery. Code mode's intermediate column stays at 0. Each filler tool after the first 10 contributes 81.3 schema tokens. Each open issue in the full page payload contributes about 101.8 tokens, including JSON syntax, because every body is the same 329-character paragraph. The similar totals at 1,000 tools and 1,000 issues come from those two rates. A shorter body would shrink the page column toward the needed-fields column and would leave the schema column unchanged.

2. Dynamic discovery removes the registry from the initial prompt and still pays for every page. On every grouping cell its accounted total is below traditional and above code mode. The search response is a fixed 199 tokens, including one tool the program never calls.

3. At 1,000 issues, dropping unused fields would remove 62,800 of the 81,425 page tokens (77.1%). The grouped answer is still 18,012 tokens smaller than that four-field projection. Field selection and in-code aggregation are different savings. This run separates them.

4. Among the three measured traces, code mode has the lowest grouping total in every cell. On the count task, dynamic discovery is lower than code mode by the same 99 tokens at every registry size, because there is no page payload for the execute call to remove. Traditional is still higher than both inside the requested grid, since 10 tool schemas are already 821 tokens. The flip against traditional appears only if the count-task registry is smaller than the grid. That threshold is calculated in the count-task section from measured schema documents.

5. All 75 rows match the same reference objects. That check means the trusted program, the paged trace, and `group_issues` agree. It does not measure whether a model would choose these calls or write this program.

## Limitations

- `accounted_tokens` counts each payload once. It is not cumulative input tokens across multiple model invocations. In a real loop the registry and earlier pages remain in the context and are sent again on every later call. A trace with schema tokens S and successive page sizes p1, p2, ... would then send about S on the first call, S+p1 on the next, S+p1+p2 after that, and so on. This repository does not add those repeated prefixes. The published total is the sum of the distinct payloads in the scripted trace.
- The interaction is scripted. Nothing in this run measures task accuracy, latency, retry rate, or dollar cost.
- The handwritten code-mode functions are not standalone generated programs. They depend on predefined runtime helpers: the `IssueAPI` methods and the harness constants named above. The counted source does not include those definitions.
- Token counts use `cl100k_base`. Claude and other model tokenizers will differ. Rankings on this fixture are about these strings; absolute counts are encoding-specific.
- JSON is compact and key-sorted. A provider's real tool-call framing will add a small, roughly fixed overhead per message. That overhead is left out on purpose so the payload difference stays visible.
- The search matcher is lexical and, on these queries, successful. A real discovery tool can miss the needed tool or return a much larger set. Those failures are not in the grid.
- Anthropic also describes presenting tools as files and letting the model read the files it needs. This run measures the search-then-execute shape used by Cloudflare's Code Mode server and mentioned as an alternative in the Anthropic post. It does not measure directory listings or file reads.
- The list endpoint returns a body, title, and labels, as GitHub's issue resource does. An API that already returned assignee, date, and number would shrink the traditional and discovery intermediate column toward the needed-fields figure.
- Pagination here is a page-number loop. A server that returns a next-link can avoid the trailing empty page. That page is 1 token on this encoding and does not drive the results.
- The program runs in-process as a normal function. Generated strings are not executed. A production code-mode system still needs a sandbox; this repository does not provide one, and it does not measure sandbox overhead.
- One program text is counted. It is not a distribution over model completions.

## Claims this run does not support

- That code mode is faster, cheaper in dollars, or more accurate.
- That the schema reduction above equals Cloudflare's reported 99.9% figure. Their corpus and tokenizer setup are different. The schema percentage in this file is only for the generated registry.
- That dynamic discovery is a substitute for filtering large tool results. On this fixture it tracks traditional page tokens exactly.
- That the advantage appears for every task. The count task is in the tables so the small-task overhead stays visible.

