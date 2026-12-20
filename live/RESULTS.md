# Live experiment results

These numbers are provider usage metadata from Gemini. They are not the
scripted `accounted_tokens` in `simulation/results/measurements.csv`.
A live call re-sends earlier context, so its input total can be larger
than the simulation, which counts each payload once.

Model: `gemini-3.5-flash-lite`. Temperature: 0. Thinking budget: `1024`.
Output budget: 16384 tokens, shared with thinking. An earlier cap of 4096
cut six grouping answers off mid-JSON; those calls were replaced and are not
rows below. The kept rows sum to $0.3216. With the discarded calls and the
setup probe, the estimated charge is about $0.42 of the $15 cap.
Cost uses Gemini 3.5 Flash-Lite standard rates checked on 2026-12-20:
input $0.30/1M, cached input $0.03/1M, output including thinking $2.50/1M.
Cached tokens are subtracted from input before pricing. Reasoning tokens
are added to output only when the API total already lists them separately
from candidate tokens.

## Measurements

| task | tools | approach | trial | input | output | reasoning | cached | api total | rounds | tool calls | code failures | latency s | model s | sandbox s | correct | est. USD |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: |
| count_open_issues | 10 | code_mode | 1 | 4184 | 354 | 346 | 0 | 4884 | 6 | 5 | 0 | 11.093 | 9.689 | 1.093 | True | 0.0030052 |
| count_open_issues | 10 | code_mode | 2 | 552 | 72 | 0 | 0 | 624 | 2 | 1 | 0 | 4.815 | 4.212 | 0.242 | True | 0.0003456 |
| count_open_issues | 10 | code_mode | 3 | 552 | 72 | 0 | 0 | 624 | 2 | 1 | 0 | 4.343 | 3.744 | 0.219 | True | 0.0003456 |
| count_open_issues | 10 | dynamic_discovery | 1 | 1619 | 68 | 167 | 0 | 1854 | 3 | 2 | 0 | 7.022 | 6.694 | 0.0 | True | 0.0010732 |
| count_open_issues | 10 | dynamic_discovery | 2 | 2427 | 67 | 168 | 0 | 2662 | 3 | 2 | 0 | 3.206 | 2.865 | 0.0 | True | 0.0013156 |
| count_open_issues | 10 | dynamic_discovery | 3 | 2420 | 67 | 171 | 0 | 2658 | 3 | 2 | 0 | 3.15 | 2.826 | 0.0 | True | 0.0013210000000000001 |
| count_open_issues | 10 | traditional | 1 | 2508 | 51 | 166 | 0 | 2725 | 2 | 1 | 0 | 4.364 | 4.068 | 0.0 | True | 0.0012948999999999999 |
| count_open_issues | 10 | traditional | 2 | 2498 | 51 | 197 | 0 | 2746 | 2 | 1 | 0 | 5.877 | 5.557 | 0.0 | True | 0.0013694 |
| count_open_issues | 10 | traditional | 3 | 2518 | 50 | 265 | 0 | 2833 | 2 | 1 | 0 | 4.802 | 4.467 | 0.0 | True | 0.0015428999999999998 |
| count_open_issues | 50 | code_mode | 1 | 1277 | 186 | 219 | 0 | 1682 | 3 | 2 | 0 | 7.823 | 7.054 | 0.416 | True | 0.0013955999999999999 |
| count_open_issues | 50 | code_mode | 2 | 563 | 89 | 0 | 0 | 652 | 2 | 1 | 0 | 5.077 | 4.485 | 0.275 | True | 0.00039139999999999997 |
| count_open_issues | 50 | code_mode | 3 | 552 | 72 | 0 | 0 | 624 | 2 | 1 | 0 | 60.465 | 59.917 | 0.204 | True | 0.0003456 |
| count_open_issues | 50 | dynamic_discovery | 1 | 2522 | 86 | 123 | 0 | 2731 | 4 | 3 | 0 | 8.224 | 7.891 | 0.0 | True | 0.0012791 |
| count_open_issues | 50 | dynamic_discovery | 2 | 2306 | 67 | 110 | 0 | 2483 | 3 | 2 | 0 | 9.002 | 8.657 | 0.0 | True | 0.0011343 |
| count_open_issues | 50 | dynamic_discovery | 3 | 1628 | 68 | 233 | 0 | 1929 | 3 | 2 | 0 | 7.58 | 7.249 | 0.0 | True | 0.0012409 |
| count_open_issues | 50 | traditional | 1 | 11655 | 51 | 265 | 3764 | 11971 | 2 | 1 | 0 | 2.993 | 2.687 | 0.0 | True | 0.00327022 |
| count_open_issues | 50 | traditional | 2 | 11626 | 51 | 145 | 7530 | 11822 | 2 | 1 | 0 | 2.865 | 2.517 | 0.0 | True | 0.0019447000000000002 |
| count_open_issues | 50 | traditional | 3 | 11630 | 51 | 150 | 7684 | 11831 | 2 | 1 | 0 | 3.021 | 2.701 | 0.0 | True | 0.00191682 |
| group_old_issues | 10 | code_mode | 1 | 8973 | 1810 | 696 | 0 | 11479 | 5 | 4 | 1 | 10.177 | 9.058 | 0.771 | True | 0.0089569 |
| group_old_issues | 10 | code_mode | 2 | 9672 | 1705 | 751 | 0 | 12128 | 6 | 5 | 2 | 10.656 | 9.405 | 0.937 | True | 0.0090416 |
| group_old_issues | 10 | code_mode | 3 | 9423 | 377 | 339 | 0 | 10139 | 8 | 8 | 7 | 20.21 | 18.326 | 1.57 | False | 0.0046169 |
| group_old_issues | 10 | dynamic_discovery | 1 | 95688 | 517 | 3930 | 58034 | 100135 | 7 | 6 | 0 | 14.317 | 13.96 | 0.0 | True | 0.02415472 |
| group_old_issues | 10 | dynamic_discovery | 2 | 35613 | 412 | 5771 | 10544 | 41796 | 4 | 3 | 0 | 16.42 | 16.048 | 0.0 | True | 0.02329452 |
| group_old_issues | 10 | dynamic_discovery | 3 | 26687 | 409 | 5729 | 10667 | 32825 | 4 | 3 | 0 | 12.675 | 12.36 | 0.0 | True | 0.02047101 |
| group_old_issues | 10 | traditional | 1 | 12102 | 352 | 4799 | 0 | 17253 | 2 | 1 | 0 | 10.213 | 9.844 | 0.0 | False | 0.0165081 |
| group_old_issues | 10 | traditional | 2 | 12135 | 352 | 4904 | 0 | 17391 | 2 | 1 | 0 | 10.609 | 10.271 | 0.0 | True | 0.0167805 |
| group_old_issues | 10 | traditional | 3 | 26299 | 340 | 4940 | 10919 | 31579 | 3 | 2 | 0 | 13.871 | 13.535 | 0.0 | True | 0.01814157 |
| group_old_issues | 50 | code_mode | 1 | 6657 | 1152 | 1038 | 0 | 8847 | 5 | 4 | 2 | 17.712 | 16.782 | 0.619 | True | 0.007472100000000001 |
| group_old_issues | 50 | code_mode | 2 | 3127 | 815 | 590 | 0 | 4532 | 3 | 2 | 0 | 9.368 | 8.85 | 0.197 | True | 0.0044506 |
| group_old_issues | 50 | code_mode | 3 | 13003 | 1743 | 776 | 0 | 15522 | 8 | 7 | 4 | 26.564 | 24.979 | 1.252 | True | 0.0101984 |
| group_old_issues | 50 | dynamic_discovery | 1 | 58974 | 474 | 6927 | 28881 | 66375 | 6 | 5 | 0 | 30.224 | 29.902 | 0.0 | True | 0.028396829999999998 |
| group_old_issues | 50 | dynamic_discovery | 2 | 11598 | 369 | 3607 | 0 | 15574 | 3 | 2 | 0 | 14.747 | 14.441 | 0.0 | True | 0.0134194 |
| group_old_issues | 50 | dynamic_discovery | 3 | 25601 | 393 | 5027 | 10308 | 31021 | 4 | 3 | 0 | 17.958 | 17.63 | 0.0 | True | 0.01844714 |
| group_old_issues | 50 | traditional | 1 | 21282 | 357 | 5326 | 9820 | 26965 | 2 | 1 | 0 | 10.983 | 10.623 | 0.0 | True | 0.0179407 |
| group_old_issues | 50 | traditional | 2 | 123998 | 500 | 7915 | 84965 | 132413 | 6 | 5 | 0 | 81.829 | 81.45 | 0.0 | True | 0.03529635 |
| group_old_issues | 50 | traditional | 3 | 40791 | 384 | 5242 | 25229 | 46417 | 3 | 2 | 0 | 14.651 | 14.312 | 0.0 | True | 0.019490470000000003 |

## Comparison with the simulation

The simulation column is `accounted_tokens` for the same task, registry size, and 100 issues. It is a tiktoken count of one scripted trace. It is not API usage.

| task | tools | approach | simulation accounted tokens | live api total, mean of completed trials | live correct |
| --- | ---: | --- | ---: | ---: | --- |
| count_open_issues | 10 | code_mode | 281 | 2044 | 3/3 |
| count_open_issues | 10 | dynamic_discovery | 182 | 2391 | 3/3 |
| count_open_issues | 10 | traditional | 852 | 2768 | 3/3 |
| count_open_issues | 50 | code_mode | 281 | 986 | 3/3 |
| count_open_issues | 50 | dynamic_discovery | 182 | 2381 | 3/3 |
| count_open_issues | 50 | traditional | 4104 | 11875 | 3/3 |
| group_old_issues | 10 | code_mode | 828 | 11249 | 2/3 |
| group_old_issues | 10 | dynamic_discovery | 8594 | 58252 | 3/3 |
| group_old_issues | 10 | traditional | 9128 | 22074 | 2/3 |
| group_old_issues | 50 | code_mode | 828 | 9634 | 3/3 |
| group_old_issues | 50 | dynamic_discovery | 8594 | 37657 | 3/3 |
| group_old_issues | 50 | traditional | 12380 | 68598 | 3/3 |

## Trace review

This section was written from the saved traces. No further model calls were made.

### Why 10-tool grouping discovery used more tokens than traditional

Discovery's mean API total is 58,252. Traditional's is 22,074. The gap is not the tool schemas. Discovery exposes one tool at first and three to five after search. Traditional exposes all ten on every call, and its first prompt is 1,255 tokens against discovery's 177.

The gap is repeated issue pages. Each later model call re-sends the whole conversation, and `input_tokens` counts that prompt again. Cached tokens are a subset of that prompt, not a second copy.

Traditional trial 1 listed open issues once (80 rows) and answered. Its prompts were 1,255 then 10,847. Discovery trial 1 did this instead:

| round | input | what the model did |
| ---: | ---: | --- |
| 1 | 177 | searched for "github issues" |
| 2 | 1,187 | listed open issues, 80 rows |
| 3 | 10,630 | counted open issues |
| 4 | 10,773 | listed the same 80 open issues again |
| 5 | 20,270 | asked for page 2 and got an empty page |
| 6 | 20,395 | listed `state=all`, which returned 100 issues |
| 7 | 32,256 | wrote the answer, with the earlier pages still in the prompt |

Those prompts sum to 95,688 input tokens. Trials 2 and 3 also fetched the open page twice before answering, so their last prompts were 23,870 and 14,635. Traditional's last prompt stayed near 11,000 unless it made an extra call.

### 10-tool grouping, round by round

Totals match the sum of the per-round provider metadata.

Traditional:

| trial | round | input | output | thinking | cached | tool | correct |
| ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |
| 1 | 1 | 1255 | 31 | 172 | 0 | list open issues, 80 rows | |
| 1 | 2 | 10847 | 321 | 4627 | 0 | final answer | no |
| 2 | 1 | 1255 | 31 | 205 | 0 | list open issues, 80 rows | |
| 2 | 2 | 10880 | 321 | 4699 | 0 | final answer | yes |
| 3 | 1 | 1255 | 31 | 232 | 0 | list open issues, 80 rows | |
| 3 | 2 | 10907 | 27 | 3173 | 0 | count open issues | |
| 3 | 3 | 14137 | 282 | 1535 | 10919 | final answer | yes |

Discovery:

| trial | round | input | output | thinking | cached | tool | correct |
| ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |
| 1 | 1 | 177 | 17 | 453 | 0 | search "github issues" | |
| 1 | 2 | 1187 | 31 | 23 | 0 | list open, 80 rows | |
| 1 | 3 | 10630 | 27 | 86 | 0 | count open | |
| 1 | 4 | 10773 | 39 | 69 | 8586 | list open again, 80 rows | |
| 1 | 5 | 20270 | 43 | 69 | 10804 | page 2, empty | |
| 1 | 6 | 20395 | 39 | 84 | 18220 | state=all, 100 rows | |
| 1 | 7 | 32256 | 321 | 3146 | 20424 | final answer | yes |
| 2 | 1 | 177 | 17 | 322 | 0 | search "github issues" | |
| 2 | 2 | 1056 | 31 | 34 | 0 | list open, 80 rows | |
| 2 | 3 | 10510 | 43 | 3928 | 0 | list open again, 80 rows | |
| 2 | 4 | 23870 | 321 | 1487 | 10544 | final answer | yes |
| 3 | 1 | 177 | 17 | 91 | 0 | search "github issue" | |
| 3 | 2 | 1221 | 31 | 13 | 0 | list open, 80 rows | |
| 3 | 3 | 10654 | 35 | 3933 | 0 | page 2, empty | |
| 3 | 4 | 14635 | 326 | 1692 | 10667 | final answer | yes |

Code mode:

| trial | round | input | output | thinking | cached | tool | correct |
| ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |
| 1 | 1 | 315 | 16 | 170 | 0 | search "issue" | |
| 1 | 2 | 977 | 517 | 118 | 0 | execute, failed | |
| 1 | 3 | 1726 | 482 | 76 | 0 | execute, answer set | |
| 1 | 4 | 2484 | 469 | 318 | 0 | execute, answer set | |
| 1 | 5 | 3471 | 326 | 14 | 0 | final answer | yes |
| 2 | 1 | 315 | 16 | 240 | 0 | search "issues" | |
| 2 | 2 | 847 | 193 | 113 | 0 | execute, result left unset | |
| 2 | 3 | 1169 | 395 | 32 | 0 | execute, exception | |
| 2 | 4 | 1712 | 394 | 88 | 0 | execute, answer set | |
| 2 | 5 | 2394 | 381 | 260 | 0 | execute, answer set | |
| 2 | 6 | 3235 | 326 | 18 | 0 | final answer | yes |
| 3 | 1–8 | 9423 total | 377 total | 339 total | 0 | search, then seven executes | no |

Trial 3 never assigned `result`. Rounds 2 through 8 were attempts to inspect `api` (`dir`, `inspect.getsource`). The runner stops at 8 model rounds, so the trial is unfinished and incorrect. Its 10,139 API tokens are included in the code-mode mean and in the 2/3 correctness count.

### Issue 67

Issue 67 is open, assigned to carol, and created on 2026-11-19. That is 31 days before 2026-12-20, so the reference includes it. The same created date is shared by carol's other selected issues: 7, 19, 31, 43, 79, and 91. Traditional trial 1 returned those six and dropped only 67. The tool result sent to the model contained issue 67. The answer ended with finish reason STOP, not a truncated JSON object. Trial 2, with the same page, included 67. This was a transcription miss, not a cutoff mistake.

### Programs

A successful program is `live/results/programs/group_old_issues_10_code_mode_trial1_2.py`. It pages `api.list_issues`, keeps ages strictly above 30 with `api.issue_age_days`, groups by assignee, and assigns the JSON object to `result`.

The first program in that trial, `group_old_issues_10_code_mode_trial1_1.py`, computed the same groups but crashed: it unpacked assignee names as if they were `(assignee, numbers)` pairs, and it printed the JSON instead of assigning `result`.

The failed trial's second program was `import dir` / `print(dir(api))`, which raised `ModuleNotFoundError`. Later programs printed `dir(api)` and `type(api)` and never set `result`. The runner treats a completed program with `result is None` as a failed execution.

### Sandbox and MCP

The model never contacts Docker. It calls the MCP tool `execute`. The stdio server handles that call in-process: it writes the synthetic issues and the generated source to a scratch directory, then starts `python:3.12-slim` with `--network none`, a read-only root, no capabilities, and no API key. The container sees four read-only files: `issues.json`, `program.py`, `api.py`, and `runner.py`. `runner.py` builds `Api` from the file and runs the program. The only bytes that return to the model are the program's stdout JSON.

The container has no channel back to the MCP server. `api.list_issues` and `api.count_open_issues` read the mounted file. They are a second copy of the mock operations, not a network call to the server. Traditional and discovery calls use `IssueAPI` inside the server and return the raw JSON to the model.

### `issue_age_days`

The execute description tells the model that `api.issue_age_days(issue, as_of)` exists. The other two arms only receive `created_at` and have to do the date arithmetic themselves. That showed up as thinking tokens: the traditional answer rounds spent about 4,600 to 4,700 thinking tokens, while the successful code-mode answer rounds spent 14 and 18. The helper does not group, sort, or decide the cutoff. The model still wrote that logic. It is an advantage for code mode, limited to age arithmetic, and the token comparison includes it.

### Discarded calls

Six grouping calls used an output budget of 4,096. On this model that budget includes thinking. Those answers stopped mid-JSON after about 200 visible tokens and were scored incorrect. The same trial slots were run again at 16,384. The replacements are the rows above. The discarded traces were overwritten, so they are not in `live/results/traces/`. Their provider totals, recorded before replacement, were:

| task | tools | approach | trial | input | output | thinking | cached | api total | rounds | est. USD |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| group | 10 | traditional | 1 | 12115 | 193 | 4115 | 0 | 16423 | 2 | 0.0144045 |
| group | 10 | traditional | 2 | 129003 | 384 | 5176 | 95963 | 134563 | 8 | 0.02669089 |
| group | 10 | traditional | 3 | 12151 | 194 | 4150 | 0 | 16495 | 2 | 0.0145053 |
| group | 10 | discovery | 1 | 11368 | 210 | 4093 | 0 | 15671 | 3 | 0.0141679 |
| group | 50 | traditional | 1 | 21219 | 192 | 4076 | 5968 | 25487 | 2 | 0.01542434 |
| group | 50 | traditional | 2 | 21333 | 202 | 4180 | 7798 | 25715 | 2 | 0.01524944 |

Those six estimates sum to $0.1004. They are not in the comparison means. The kept rows sum to $0.3216. Kept rows, discarded calls, and the setup probe are about $0.42.

### What enters the reported means

A trial enters the mean and the correctness count when it has at least one model round and its stop reason is not `error`. That includes incorrect answers and the unfinished code-mode trial that hit the 8-round cap. Replaced rows and rate-limit failures that were rerun are not in the means. Cached tokens are not added to input. Thinking tokens are not added on top of the API total.

### Token accounting check

For every round in all 36 kept traces, `api_total_tokens = input_tokens + output_tokens + reasoning_tokens`. The trial record equals the sum of its rounds. `cached_tokens` never exceeds `input_tokens`, and `tool_use_prompt_tokens` was 0 throughout, so it was not added. The cost formula bills `input - cached` at $0.30/1M, `cached` at $0.03/1M, and `output + thinking` at $2.50/1M, because the API total lists thinking separately from candidate tokens. Discovery trial 1 checks out: 37,654 uncached input, 58,034 cached input, and 4,447 output-side tokens cost $0.02415472, the value in the table.
