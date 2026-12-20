# Code mode experiments

Two separate experiments about the same fixture. They answer different questions and their numbers are not interchangeable.

| Directory | Question | What a token count means |
| --- | --- | --- |
| [simulation/](simulation/) | How large are the payloads in three scripted traces? | tiktoken counts of predefined strings. No model is called. |
| [live/](live/) | How does one tool-capable model behave when it really selects tools or writes code? | Usage reported by the Gemini API. |

The shared fixture is in [common/](common/): the frozen issue generator, the mock GitHub API, the tool registry, and the reference answers. The smaller registry is a prefix of the larger one.

## Simulation

Scripted traditional, discovery, and code-mode traces. Code mode counts a handwritten function. It does not run model-generated code.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r simulation/requirements.txt
python simulation/run_experiment.py
python -m pytest simulation
```

Published tables: [simulation/RESULTS.md](simulation/RESULTS.md) and [simulation/results/measurements.csv](simulation/results/measurements.csv). Methodology and limits are in [simulation/README.md](simulation/README.md).

## Live experiment

A stdio MCP server, a Gemini client, and a network-free Docker sandbox for model-written Python. The server reuses the fixture in `common/`. Traditional mode lists every registered tool. Discovery mode lists search until a search unlocks matches. Code mode lists search and execute. The generated program is not replaced with the simulation's handwritten function.

```bash
source .venv/bin/activate
pip install -r live/requirements.txt
python -m pytest live
GEMINI_API_KEY=... python -m live.benchmark
```

Requirements, the spend cap, and the ways this comparison can be unfair are in [live/README.md](live/README.md). Measurements and the trace review are in `live/results/` and [live/RESULTS.md](live/RESULTS.md). They are not written into the simulation CSV.

`accounted_tokens` in the simulation counts each payload once. A live run reports cumulative input across model calls. Those series stay in separate files.
