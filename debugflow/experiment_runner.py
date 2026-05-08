from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from debugflow.adapters import MemoryAdapter
from debugflow.repair_loop import DebugFlowRunner
from debugflow.schemas import BaselineMode


def run_experiments(
    benchmark_root: str | Path = "benchmarks",
    output_dir: str | Path = "debugflow_results",
    modes: list[BaselineMode] | None = None,
) -> list[dict]:
    benchmark = Path(benchmark_root)
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    selected_modes = modes or [
        BaselineMode.SINGLE_AGENT,
        BaselineMode.RAG_ONLY,
        BaselineMode.RAG_GRAPH,
        BaselineMode.RAG_CONSTRAINTS,
        BaselineMode.DEBUGFLOW,
    ]
    runner = DebugFlowRunner(
        benchmark_root=benchmark,
        memory=MemoryAdapter(out / "validated_memory.jsonl"),
    )

    rows: list[dict] = []
    for incident_path in sorted((benchmark / "incidents").glob("*.json")):
        incident = json.loads(incident_path.read_text())
        for mode in selected_modes:
            result = runner.run_incident(incident, mode=mode)
            result_path = out / f"{incident['incident_id']}_{mode.value}.json"
            result_path.write_text(json.dumps(result.to_dict(), indent=2))

            last_attempt = result.attempts[-1] if result.attempts else None
            rows.append(
                {
                    "incident_id": incident["incident_id"],
                    "mode": mode.value,
                    "passed": result.passed,
                    "num_attempts": len(result.attempts),
                    "root_cause_file": (
                        last_attempt.localization.root_cause_file if last_attempt else ""
                    ),
                    "verification_summary": (
                        last_attempt.verification.get("summary") if last_attempt else ""
                    ),
                    "result_path": str(result_path),
                }
            )

    csv_path = out / "summary.csv"
    with csv_path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else [])
        writer.writeheader()
        writer.writerows(rows)

    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description="Run DebugFlow experiments")
    parser.add_argument("--benchmark-root", default="benchmarks")
    parser.add_argument("--output-dir", default="debugflow_results")
    parser.add_argument(
        "--mode",
        choices=[mode.value for mode in BaselineMode],
        action="append",
        help="Mode to run. Repeat to run multiple modes. Defaults to all modes.",
    )
    args = parser.parse_args()

    modes = [BaselineMode(value) for value in args.mode] if args.mode else None
    rows = run_experiments(args.benchmark_root, args.output_dir, modes)
    print(json.dumps(rows, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
