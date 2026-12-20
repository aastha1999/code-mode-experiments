"""Run the live grid and write only the measurements this process collected.

Smoke tests run first. The three-trial grid starts only when those trials
finish, and it stops before a trial that would cross the spend cap.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from google import genai

from live.agent import MODEL, probe_thinking_budget, run_trial

RESULTS = Path(__file__).resolve().parent / "results"
SPEND_CAP = 15.0
APPROACHES = ("traditional", "dynamic_discovery", "code_mode")
FIELDS = [
    "task", "approach", "n_tools", "n_issues", "trial", "model", "temperature",
    "thinking_budget", "input_tokens", "output_tokens", "reasoning_tokens",
    "cached_tokens", "tool_use_prompt_tokens", "api_total_tokens",
    "estimated_cost_usd", "round_trips", "tool_calls", "execute_calls",
    "code_execution_failures", "code_retries", "latency_seconds",
    "model_latency_seconds", "sandbox_latency_seconds", "correct", "stop_reason",
    "error",
]


def grid(trials: int) -> list[dict]:
    cells = []
    for task in ("group_old_issues", "count_open_issues"):
        for n_tools in (10, 50):
            for approach in APPROACHES:
                for trial in range(1, trials + 1):
                    cells.append(
                        {"task": task, "mode": approach, "n_tools": n_tools, "n_issues": 100, "trial": trial}
                    )
    return cells


def smoke_cells() -> list[dict]:
    return [cell for cell in grid(1) if cell["task"] == "group_old_issues" and cell["n_tools"] == 10]


async def _run(cells: list[dict], thinking_budget, spend: dict, checkpoint=None) -> list[dict]:
    records = []
    blocked = set()
    for cell in cells:
        key = (cell["mode"], cell["n_tools"])
        if key in blocked:
            records.append(_unrun(
                cell, thinking_budget, "provider_tool_limit",
                "skipped after an earlier tool-limit or truncation error",
            ))
            continue
        if spend["usd"] >= SPEND_CAP:
            records.append(_unrun(cell, thinking_budget, "spend_cap", "stopped before this trial"))
            continue
        print(
            f"trial {cell['task']} {cell['mode']} tools={cell['n_tools']} "
            f"#{cell['trial']} spent=${spend['usd']:.4f}",
            flush=True,
        )
        stem = f"{cell['task']}_{cell['n_tools']}_{cell['mode']}_trial{cell['trial']}"
        record = await run_trial(
            task=cell["task"],
            mode=cell["mode"],
            n_tools=cell["n_tools"],
            n_issues=cell["n_issues"],
            trial=cell["trial"],
            thinking_budget=thinking_budget,
            spend=spend,
            spend_cap=SPEND_CAP,
            trace_path=RESULTS / "traces" / f"{stem}.json",
            program_dir=RESULTS / "programs",
        )
        records.append(record)
        if record["stop_reason"] in {"provider_tool_limit", "truncated_registry"}:
            blocked.add(key)
        if checkpoint is not None:
            checkpoint(records)
        print(
            f"  correct={record['correct']} tokens={record['api_total_tokens']} "
            f"cost=${record['estimated_cost_usd']:.4f} stop={record['stop_reason']}",
            flush=True,
        )
    return records


def _unrun(cell, thinking_budget, reason, error) -> dict:
    return {
        "task": cell["task"],
        "approach": cell["mode"],
        "n_tools": cell["n_tools"],
        "n_issues": cell["n_issues"],
        "trial": cell["trial"],
        "model": MODEL,
        "temperature": 0,
        "thinking_budget": thinking_budget if thinking_budget is not None else "",
        "input_tokens": 0,
        "output_tokens": 0,
        "reasoning_tokens": 0,
        "cached_tokens": 0,
        "tool_use_prompt_tokens": 0,
        "api_total_tokens": 0,
        "estimated_cost_usd": 0,
        "round_trips": 0,
        "tool_calls": 0,
        "execute_calls": 0,
        "code_execution_failures": 0,
        "code_retries": 0,
        "latency_seconds": 0,
        "model_latency_seconds": 0,
        "sandbox_latency_seconds": 0,
        "correct": False,
        "stop_reason": reason,
        "error": error,
    }


def write_csv(records: list[dict]) -> None:
    RESULTS.mkdir(parents=True, exist_ok=True)
    records = sorted(
        records,
        key=lambda row: (row["task"], int(row["n_tools"]), row["approach"], int(row["trial"])),
    )
    with (RESULTS / "measurements.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(records)


def _simulation_lookup() -> dict:
    path = ROOT / "simulation" / "results" / "measurements.csv"
    found = {}
    with path.open(encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            if row["n_issues"] != "100" or row["n_tools"] not in {"10", "50"}:
                continue
            found[(row["task"], row["approach"], int(row["n_tools"]))] = int(row["accounted_tokens"])
    return found


def write_results(records: list[dict], thinking_budget, probe_cost: float) -> None:
    records = sorted(
        records,
        key=lambda row: (row["task"], int(row["n_tools"]), row["approach"], int(row["trial"])),
    )
    ran = [row for row in records if row["stop_reason"] != "spend_cap" or row["round_trips"]]
    spent = round(sum(float(row["estimated_cost_usd"]) for row in records) + probe_cost, 4)
    lookup = _simulation_lookup()
    lines = [
        "# Live experiment results",
        "",
        "These numbers are provider usage metadata from Gemini. They are not the",
        "scripted `accounted_tokens` in `simulation/results/measurements.csv`.",
        "A live call re-sends earlier context, so its input total can be larger",
        "than the simulation, which counts each payload once.",
        "",
        f"Model: `{MODEL}`. Temperature: 0. Thinking budget: `{thinking_budget}`.",
        f"Estimated spend, including the setup probe: ${spent:.4f} of a ${SPEND_CAP:.0f} cap.",
        "Cost uses Gemini 3.5 Flash-Lite standard rates checked on 2026-12-20:",
        "input $0.30/1M, cached input $0.03/1M, output including thinking $2.50/1M.",
        "Cached tokens are subtracted from input before pricing. Reasoning tokens",
        "are added to output only when the API total already lists them separately",
        "from candidate tokens.",
        "",
        "## Measurements",
        "",
        "| task | tools | approach | trial | input | output | reasoning | cached | api total | rounds | tool calls | code failures | latency s | model s | sandbox s | correct | est. USD |",
        "| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: |",
    ]
    for row in records:
        lines.append(
            "| {task} | {n_tools} | {approach} | {trial} | {input_tokens} | {output_tokens} | "
            "{reasoning_tokens} | {cached_tokens} | {api_total_tokens} | {round_trips} | "
            "{tool_calls} | {code_execution_failures} | {latency_seconds} | "
            "{model_latency_seconds} | {sandbox_latency_seconds} | {correct} | "
            "{estimated_cost_usd} |".format(**row)
        )
    lines.extend(["", "## Comparison with the simulation", ""])
    lines.append(
        "The simulation column is `accounted_tokens` for the same task, registry size, "
        "and 100 issues. It is a tiktoken count of one scripted trace. It is not API usage."
    )
    lines.append("")
    lines.append("| task | tools | approach | simulation accounted tokens | live api total, mean of completed trials | live correct |")
    lines.append("| --- | ---: | --- | ---: | ---: | --- |")
    seen = []
    for row in records:
        key = (row["task"], row["approach"], int(row["n_tools"]))
        if key in seen:
            continue
        seen.append(key)
        completed = [
            item for item in records
            if (item["task"], item["approach"], int(item["n_tools"])) == key
            and item["stop_reason"] != "error"
            and int(item["round_trips"])
        ]
        mean = (
            round(sum(int(item["api_total_tokens"]) for item in completed) / len(completed))
            if completed else "not run"
        )
        correct = f"{sum(1 for item in completed if item['correct'])}/{len(completed)}" if completed else "not run"
        simulated = lookup.get(key, "not in the 100-issue grid")
        lines.append(
            f"| {key[0]} | {key[2]} | {key[1]} | {simulated} | {mean} | {correct} |"
        )
    failures = [row for row in records if row["error"]]
    if failures:
        lines.extend(["", "## Errors", ""])
        for row in failures:
            lines.append(
                f"- {row['task']} / {row['approach']} / {row['n_tools']} tools / trial {row['trial']}: "
                f"{row['stop_reason']}: {row['error']}"
            )
    lines.append("")
    (Path(__file__).resolve().parent / "RESULTS.md").write_text("\n".join(lines), encoding="utf-8")


def _checkpoint(records, thinking_budget, probe_cost) -> None:
    write_csv(records)
    write_results(records, thinking_budget, probe_cost)


async def main_async(smoke_only: bool) -> None:
    if not os_getenv("GEMINI_API_KEY"):
        raise SystemExit("Set GEMINI_API_KEY before running the live experiment.")
    client = genai.Client()
    thinking_budget, probe_cost = probe_thinking_budget(client)
    spend = {"usd": probe_cost}
    print(f"probe ok model={MODEL} thinking_budget={thinking_budget} cost=${probe_cost:.6f}", flush=True)
    first = await _run(
        smoke_cells(), thinking_budget, spend,
        lambda rows: _checkpoint(rows, thinking_budget, probe_cost),
    )
    records = list(first)
    _checkpoint(records, thinking_budget, probe_cost)
    blocking = [
        row for row in first
        if row["approach"] != "code_mode"
        and row["stop_reason"] in {"error", "provider_tool_limit", "truncated_registry"}
    ]
    if smoke_only or blocking:
        if blocking:
            print("smoke failed; the three-trial grid was not started", flush=True)
        return
    blocked_code = any(
        row["approach"] == "code_mode" and row["stop_reason"] in {"error", "truncated_registry"}
        for row in first
    )
    remaining = [cell for cell in grid(3) if cell not in smoke_cells()]
    if blocked_code:
        remaining = [cell for cell in remaining if cell["mode"] != "code_mode"]
    records.extend(await _run(
        remaining, thinking_budget, spend,
        lambda rows: _checkpoint(records[:len(first)] + rows, thinking_budget, probe_cost),
    ))
    _checkpoint(records, thinking_budget, probe_cost)
    print(f"spent=${spend['usd']:.4f}", flush=True)


def os_getenv(name: str) -> str:
    import os
    return os.environ.get(name, "")


def _key(row: dict) -> tuple:
    return (row["task"], row.get("approach") or row.get("mode"), int(row["n_tools"]), int(row["trial"]))


def load_records() -> list[dict]:
    path = RESULTS / "measurements.csv"
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def rescore(records: list[dict]) -> list[dict]:
    """Recompute correctness from saved model text. Does not call the API."""
    from common.dataset import make_issues
    from live.scoring import expected_answer, is_correct, parse_json_object

    for row in records:
        trace_path = RESULTS / "traces" / (
            f"{row['task']}_{row['n_tools']}_{row['approach']}_trial{row['trial']}.json"
        )
        if not trace_path.exists():
            continue
        data = json.loads(trace_path.read_text(encoding="utf-8"))
        parsed = data.get("parsed")
        if not isinstance(parsed, dict):
            parsed = parse_json_object(data.get("final_text") or "")
        expected = expected_answer(row["task"], make_issues(int(row["n_issues"])))
        correct = is_correct(row["task"], parsed, expected)
        row["correct"] = correct
        data["parsed"] = parsed
        data["expected"] = expected
        data["record"]["correct"] = correct
        trace_path.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")
    return records


async def resume_async() -> None:
    if not os_getenv("GEMINI_API_KEY"):
        raise SystemExit("Set GEMINI_API_KEY before running the live experiment.")
    records = rescore(load_records())
    finished = {_key(row) for row in records if row["stop_reason"] != "error"}
    pending = [cell for cell in grid(3) if _key(cell) not in finished]
    spend = {"usd": sum(float(row["estimated_cost_usd"]) for row in records) + 0.000035}
    thinking_budget = 1024
    print(f"resume {len(pending)} trials, already spent=${spend['usd']:.4f}", flush=True)

    def combined(new_rows: list[dict]) -> list[dict]:
        fresh = {_key(row) for row in new_rows}
        kept = [row for row in records if _key(row) not in fresh]
        return kept + new_rows

    new_rows = await _run(
        pending, thinking_budget, spend,
        lambda rows: _checkpoint(combined(rows), thinking_budget, 0.000035),
    )
    _checkpoint(combined(new_rows), thinking_budget, 0.000035)
    print(f"spent=${spend['usd']:.4f}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--smoke-only", action="store_true")
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    if args.resume:
        asyncio.run(resume_async())
    else:
        asyncio.run(main_async(args.smoke_only))


if __name__ == "__main__":
    main()
