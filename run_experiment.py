"""Write results/measurements.csv and RESULTS.md from the deterministic grid."""

from __future__ import annotations

import csv
from pathlib import Path

from harness import ENCODING_NAME, Measurement, iter_measurements
from report import render

ROOT = Path(__file__).parent
CSV_PATH = ROOT / "results" / "measurements.csv"
RESULTS_PATH = ROOT / "RESULTS.md"

COLUMNS = [
    "task",
    "approach",
    "n_tools",
    "n_issues",
    "n_open",
    "n_selected",
    "api_calls",
    "tools_discovered",
    "discovered_names",
    "schema_tokens",
    "discovery_response_tokens",
    "intermediate_data_tokens",
    "intermediate_tokens_needed_fields",
    "final_result_tokens",
    "script_tokens",
    "execute_call_tokens",
    "prompt_tokens",
    "predefined_generation_tokens",
    "accounted_tokens",
    "results_match",
    "encoding",
]


def row_dict(measurement: Measurement) -> dict[str, str]:
    values = {column: getattr(measurement, column) for column in COLUMNS}
    values["results_match"] = "true" if measurement.results_match else "false"
    values["encoding"] = ENCODING_NAME
    return {key: str(values[key]) for key in COLUMNS}


def write_csv(measurements: list[Measurement]) -> None:
    CSV_PATH.parent.mkdir(parents=True, exist_ok=True)
    with CSV_PATH.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(row_dict(measurement) for measurement in measurements)


def main() -> None:
    measurements = list(iter_measurements())
    if not measurements or not all(item.results_match for item in measurements):
        raise SystemExit("at least one trace did not match the reference result")
    write_csv(measurements)
    RESULTS_PATH.write_text(render(measurements))
    group = [item for item in measurements if item.task == "group_old_issues"]
    print(f"wrote {CSV_PATH} ({len(measurements)} rows)")
    print(f"wrote {RESULTS_PATH}")
    print(f"group rows: {len(group)}")
    for n_tools, n_issues in ((10, 10), (10, 1000), (1000, 10), (1000, 1000)):
        cells = [
            item
            for item in group
            if item.n_tools == n_tools and item.n_issues == n_issues
        ]
        summary = ", ".join(
            f"{item.approach}={item.accounted_tokens}" for item in cells
        )
        print(f"group tools={n_tools} issues={n_issues}: {summary}")


if __name__ == "__main__":
    main()
