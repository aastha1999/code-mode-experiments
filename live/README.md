# Live experiment

This directory calls one model. The measurements in `results/` are provider usage metadata. They are not the tiktoken counts in `../simulation/`. The trace review in [RESULTS.md](RESULTS.md) covers the 10-tool discovery token gap, the unfinished code-mode trial, the six discarded output-cap calls, and the check that thinking and cached tokens are not double-counted.

The question is how Gemini behaves under three tool patterns on the same fixture:

- Traditional tool calling sends every registered schema and returns the mock API response.
- Dynamic discovery starts with `search_tools` only. A search unlocks the matching schemas for later calls.
- Code mode exposes `search_tools` and `execute`. The model writes Python. That string runs in a container, and only the program output comes back.

The sandbox is `python:3.12-slim` with `--network none`, a read-only filesystem, no capabilities, and no API key. It can read the synthetic issues and call `api.list_issues`, `api.count_open_issues`, and `api.issue_age_days`. It does not contain the grouping solution. The host never executes the generated string.

## Prerequisites

- `GEMINI_API_KEY` in the environment. The key is not passed to the MCP server or the container.
- Docker, with `python:3.12-slim` pulled. Colima's socket is used when it exists. A stale `DOCKER_HOST` pointing at a missing socket is ignored.
- Model `gemini-3.5-flash-lite`. `gemini-2.5-flash` and `gemini-2.5-flash-lite` return 404 for this key and the error names `gemini-3.5-flash-lite` as the replacement. A probe on 2026-12-20 confirmed that it accepts function calls. Temperature is 0. One thinking budget is chosen by a setup probe and then frozen for every trial. The output budget is 16384 tokens. On this model that budget also covers thinking, and 4096 was not enough for the grouping answer. The runner sends 10 or 50 tools and does not drop tools to fit. A registry above 128 is refused before the call. The model's context window is about one million tokens, so these registries fit.

```bash
source ../.venv/bin/activate
pip install -r requirements.txt
python -m pytest live
python -m live.benchmark
```

`--smoke-only` runs the grouping task once at 10 tools and 100 issues for all three approaches. The full command runs that smoke first. If traditional or discovery fails there, the three-trial grid does not start. The grid is two tasks, 10 and 50 tools, 100 issues, three approaches, three trials. It stops before a trial that would cross an estimated spend of $15.

## What would make the comparison unfair

- The three approaches share the task text, model, temperature, and thinking budget. They do not share a hidden solution in the tool description.
- Google's function-calling guidance, updated 2026-12-18, still caps a request at 128 declarations and suggests that accuracy drops once the active set is much larger than 10–20. Fifty tools is sent in full. A worse traditional result at 50 tools is part of the measurement.
- Search is the same lexical fixture as the simulation. A poor query is a real outcome, not a retry with the scripted query.
- `issue_age_days` is available only inside the sandbox. That saves the model from writing date arithmetic and can favor code mode.
- End-to-end latency includes container startup. `model_latency_seconds` and `sandbox_latency_seconds` are recorded separately.
- Cached prompt tokens are a subset of input tokens. They are recorded and priced at the cache rate, not added on top of input.
- Reasoning tokens are billed as output only when the API total lists them separately from candidate tokens.
- Filler tools return an explicit "no backend" error if the model calls them. They are not removed.
- Three trials is a small sample. Prompt caching can make a later trial cheaper. Trial order is fixed and the trial index is stored. This key is on the Gemini free tier, whose generate-content cap is 15 requests per minute. A 429 waits for the suggested delay and retries. The dollar figure is a paid-rate estimate, not the free-tier invoice.
- Simulation `accounted_tokens` counts each payload once. Live input tokens accumulate across round trips. The comparison table in `RESULTS.md` keeps those labels apart.
- A code-mode failure and retry changes both cost and latency. Both are columns, not something to drop.

## Cost

Estimates use Gemini 3.5 Flash-Lite standard paid rates from the model page checked on 2026-12-20: input $0.30 per million tokens, context-cache read $0.03 per million, output including thinking $2.50 per million. This is an estimate, not an invoice.
