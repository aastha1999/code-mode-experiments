# Code mode experiments

Two separate experiments about the same fixture. They answer different questions and their numbers are not interchangeable.

| Directory | Question | What a token count means |
| --- | --- | --- |
| [simulation/](simulation/) | How large are the payloads in three scripted traces? | tiktoken counts of predefined strings. No model is called. |
| `live/` | How does one tool-capable model behave when it really selects tools or writes code? | Usage reported by the provider API. Not built in the restructuring commit. |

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

Not in this commit. It will use a real MCP server, one model API, and a Docker sandbox for model-written code. Its results will live under `live/` with their own runner, dependencies, traces, and write-up. Provider API usage will not be written into the simulation CSV.

The live design, prerequisites, and comparison risks are discussed before that code is added. In particular, `accounted_tokens` in the simulation counts each payload once. A live run reports cumulative input across model calls. Those series stay in separate files.
