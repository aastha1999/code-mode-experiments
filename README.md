# Code mode token experiment

A deterministic comparison of three ways an agent can use a tool registry. The figures in [RESULTS.md](RESULTS.md) and [results/measurements.csv](results/measurements.csv) are tiktoken counts of concrete strings. They come from scripted traces. This repository does not call a language model, and it does not report model latency, accuracy, or dollar cost.

The design follows two public posts:

- Anthropic, [Code execution with MCP](https://www.anthropic.com/research/code-execution-with-mcp): loading every tool definition up front, and passing intermediate tool results through the model, both consume context.
- Cloudflare, [Code Mode](https://blog.cloudflare.com/code-mode-mcp/): expose `search` and `execute`, discover the operation that is needed, and run the data-heavy work outside the model so only the return value comes back.

This repository measures that search-then-execute shape. It does not measure Anthropic's filesystem presentation (list a directory, then open a tool file).

## Scripted traces, not model runs

Each row is one predefined trace over mock GitHub data. The tool order and the program text were written by hand. tiktoken then counts those strings. A matching result means the handwritten program, the paged tool trace, and `group_issues` agree. It does not mean a model produced the program or chose the calls.

Nothing in `harness.py` evaluates a generated string. `code_mode_group` and `code_mode_count` are ordinary functions. Their source is counted, then the function is called directly.

## Architecture

The fixture has two parts.

- An in-process issue API for `acme/widgets`, with `list_issues` (page size 100) and `count_open_issues`.
- One tool registry. The first four entries are GitHub tools. The rest are unrelated fillers whose text does not contain the search terms. The smaller registry is a prefix of the larger registry: `build_registry(10)` is the first 10 tools of `build_registry(1000)`. `n_tools` counts that registry only. `search_tools` and `execute` sit outside it.

The three traces place different strings in front of the imagined model:

1. **Traditional.** The prompt contains every registry schema. The trace calls `github_list_issues` once per page, including a trailing empty page when the last full page has 100 issues. Every page is prompt text. The grouped answer is predefined text the trace treats as the model's write.
2. **Dynamic discovery.** The prompt starts with the `search_tools` schema. A lexical AND search returns the full schemas of the matches. The same list calls run, so the pages still enter the prompt.
3. **Code mode.** The prompt starts with `search_tools` and `execute`. The same search runs. The handwritten program pages, filters, and groups inside the process. The prompt receives the search result and the return value. The program is the `execute` argument.

```
traditional:   [all schemas] -> list pages -> grouped answer
discovery:     [search schema] -> matched schemas -> list pages -> grouped answer
code mode:     [search + execute schemas] -> matched schemas -> execute(program) -> grouped answer
                                                                         |
                                                                         pages stay in-process
```

Search is a fixture, not a retrieval experiment. The grouping query is `list issue`. It matches `github_list_issues` and `github_list_comments`. The program calls only `github_list_issues`. The count query is `count open issue`. It matches `github_count_open_issues`.

## Tasks

**Group old issues.** Open issues whose age is greater than 30 days, grouped by assignee. The reference date is frozen at 2026-12-20. Age is a whole number of days. A null assignee becomes `unassigned`. Groups are alphabetical, with unassigned last. Issue numbers inside a group are sorted.

The generator uses issue number `i` (starting at 1):

- `i % 3 == 0`: 10 days old, excluded
- `i % 3 == 1`: 31 days old, eligible if open
- `i % 3 == 2`: exactly 30 days old, excluded
- `i % 5 == 0`: closed, excluded
- assignee cycles through alice, bob, carol, and null

Every issue body is the same 329-character paragraph, so growth with the dataset is repetition, not random text. The list call asks for open issues, so closed issues are not in the page payload.

**Count open issues.** The endpoint returns the answer directly. There is no page payload to filter. The grid uses 100 generated issues and varies only the registry. This is the task where the execute call has the least work to move out of the prompt.

Registry sizes are 10, 50, 100, 500, and 1,000. Issue counts for the grouping task are 10, 100, 500, and 1,000.

## Methodology

Counts use tiktoken `cl100k_base`. JSON is compact, with sorted keys. The same serializer is used for every approach.

`accounted_tokens` = `prompt_tokens` + `predefined_generation_tokens`.

| Column | Role in the sum |
| --- | --- |
| `schema_tokens` | In the prompt. Traditional: the whole registry. Discovery: `search_tools` only. Code mode: `search_tools` and `execute`. |
| `discovery_response_tokens` | In the prompt for discovery and code mode. Zero for traditional. |
| `intermediate_data_tokens` | Raw list pages in the prompt. Zero for code mode, and zero for the count task. |
| `final_result_tokens` | The task answer, counted once. It is prompt text when a tool return is already the answer (code mode, and the count task). It is predefined generation when the grouping trace has to compose the answer from pages. |
| `predefined_generation_tokens` | Tool-call JSON the trace assumes is written, plus the grouped answer when that answer is not the tool return. |
| `script_tokens` | Raw program source. Not an addend. For code mode the program is already inside `execute_call_tokens`. |
| `execute_call_tokens` | The JSON `execute` call. Not an addend. It is already inside `predefined_generation_tokens`. |
| `intermediate_tokens_needed_fields` | The same pages reduced to number, state, created date, and assignee. A sensitivity check, not a fourth approach, and not part of `accounted_tokens`. |

Adding `script_tokens` or `intermediate_tokens_needed_fields` on top of `accounted_tokens` double-counts. Tests rebuild every trace from these pieces and check the sum.

The counted total leaves out reasoning tokens, retries, chat-template framing, cached-prompt discounts, and prices. It is not a provider bill.

## Reproduction

Python 3.11 or newer. The published results were produced with Python 3.14.3 and tiktoken 0.14.0. `requirements.txt` pins that environment, including transitive packages.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python run_experiment.py
python -m pytest
```

`python run_experiment.py` rewrites `RESULTS.md` and `results/measurements.csv`. Edit `report.py` to change wording, then rerun. Do not hand-edit the numbers. `pytest` checks the reference result, pagination, search matches, the registry prefix, the token sum, and that the committed CSV matches a fresh grid.

## Limitations

- The interaction is scripted. Accuracy, latency, retry rate, and dollar cost need a live model run, which this repository does not do.
- `cl100k_base` is not Claude's tokenizer, and it is not a price list. Absolute counts are encoding-specific.
- Provider message framing is omitted. It would add a small per-message overhead on top of these payloads.
- The search matcher succeeds on the two queries above. A real search can miss the tool or return a much larger set.
- The list payload includes title, labels, and body. An API that returned only the fields the task needs would shrink the traditional and discovery page column toward `intermediate_tokens_needed_fields`.
- One handwritten program is counted. A shorter or longer completion would move the execute call by about that difference. At 10 issues, that margin over dynamic discovery is a few hundred tokens.
- The program runs in-process. This is not a sandbox, and sandbox overhead is not measured.

## Layout

| File | Role |
| --- | --- |
| `harness.py` | Fixture, reference result, three traces, token counts |
| `run_experiment.py` | Grid runner. Writes the CSV and `RESULTS.md` |
| `report.py` | Turns the rows into `RESULTS.md` |
| `test_experiment.py` | Correctness, accounting, and the saved CSV |
| `results/measurements.csv` | One row per cell |
| `RESULTS.md` | Measured tables, methodology notes, and limits on what the numbers support |
