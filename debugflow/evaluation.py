from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


EXPECTED_ROOT_CAUSES = {
    "INC-DUP-001": "bugs/duplicate_event_pipeline.py",
    "INC-BQ-002": "bugs/bq_cost_query.py",
}


MODE_LABELS = {
    "single_agent": "Single",
    "rag_only": "RAG",
    "rag_graph": "RAG+Graph",
    "rag_constraints": "RAG+Constraints",
    "debugflow": "DebugFlow",
}


def generate_evaluation_artifacts(
    results_dir: str | Path = "debugflow_results_full",
    output_dir: str | Path | None = None,
) -> dict[str, Path]:
    results_path = Path(results_dir)
    out = Path(output_dir) if output_dir else results_path / "evaluation_artifacts"
    out.mkdir(parents=True, exist_ok=True)

    runs = _load_runs(results_path)
    aggregate_rows = _aggregate_by_mode(runs)
    incident_rows = _per_incident_rows(runs)
    failure_rows = _failure_rows(runs)

    aggregate_csv = out / "aggregate_metrics.csv"
    per_incident_csv = out / "per_incident_results.csv"
    failure_csv = out / "failure_taxonomy.csv"
    tables_md = out / "evaluation_tables.md"
    success_svg = out / "success_rate_by_mode.svg"
    attempts_svg = out / "avg_attempts_by_mode.svg"
    localization_svg = out / "localization_accuracy_by_mode.svg"

    _write_csv(aggregate_csv, aggregate_rows)
    _write_csv(per_incident_csv, incident_rows)
    _write_csv(failure_csv, failure_rows)
    tables_md.write_text(_render_markdown_tables(aggregate_rows, incident_rows, failure_rows))

    _write_bar_chart(
        success_svg,
        "Repair Success Rate by Mode",
        [(row["mode"], float(row["success_rate"])) for row in aggregate_rows],
        value_suffix="%",
        scale_to=100.0,
    )
    _write_bar_chart(
        attempts_svg,
        "Average Attempts by Mode",
        [(row["mode"], float(row["avg_attempts"])) for row in aggregate_rows],
        value_suffix="",
        scale_to=max(float(row["avg_attempts"]) for row in aggregate_rows) or 1.0,
    )
    _write_bar_chart(
        localization_svg,
        "Root-Cause Localization Accuracy by Mode",
        [(row["mode"], float(row["localization_accuracy"])) for row in aggregate_rows],
        value_suffix="%",
        scale_to=100.0,
    )

    return {
        "aggregate_csv": aggregate_csv,
        "per_incident_csv": per_incident_csv,
        "failure_csv": failure_csv,
        "tables_md": tables_md,
        "success_svg": success_svg,
        "attempts_svg": attempts_svg,
        "localization_svg": localization_svg,
    }


def _load_runs(results_path: Path) -> list[dict[str, Any]]:
    runs = []
    for path in sorted(results_path.glob("INC-*.json")):
        run = json.loads(path.read_text())
        run["_path"] = str(path)
        runs.append(run)
    return runs


def _aggregate_by_mode(runs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for run in runs:
        grouped[run["mode"]].append(run)

    rows = []
    for mode in _ordered_modes(grouped):
        mode_runs = grouped[mode]
        total = len(mode_runs)
        successes = sum(1 for run in mode_runs if run["passed"])
        localized = sum(1 for run in mode_runs if _localized_correctly(run))
        constraint_failures = sum(
            1 for run in mode_runs if _failure_reason(run) == "domain_constraint_failure"
        )
        rows.append(
            {
                "mode": mode,
                "n": total,
                "successes": successes,
                "success_rate": round(100 * successes / total, 1) if total else 0.0,
                "avg_attempts": round(
                    sum(run["num_attempts"] for run in mode_runs) / total, 2
                )
                if total
                else 0.0,
                "localization_accuracy": round(100 * localized / total, 1) if total else 0.0,
                "constraint_failures": constraint_failures,
            }
        )
    return rows


def _per_incident_rows(runs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows = []
    for run in runs:
        last_attempt = run["attempts"][-1] if run.get("attempts") else {}
        localization = last_attempt.get("localization", {})
        verification = last_attempt.get("verification", {})
        rows.append(
            {
                "incident_id": run["incident_id"],
                "mode": run["mode"],
                "passed": run["passed"],
                "num_attempts": run["num_attempts"],
                "localized_correctly": _localized_correctly(run),
                "root_cause_file": localization.get("root_cause_file", ""),
                "failure_reason": _failure_reason(run),
                "verification_summary": verification.get("summary", ""),
            }
        )
    return rows


def _failure_rows(runs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    counts: dict[str, Counter[str]] = defaultdict(Counter)
    for run in runs:
        if run["passed"]:
            continue
        counts[run["mode"]][_failure_reason(run)] += 1

    rows = []
    for mode in _ordered_modes(counts):
        for reason, count in sorted(counts[mode].items()):
            rows.append({"mode": mode, "failure_reason": reason, "count": count})
    return rows


def _localized_correctly(run: dict[str, Any]) -> bool:
    expected = EXPECTED_ROOT_CAUSES.get(run["incident_id"])
    if not expected or not run.get("attempts"):
        return False
    actual = run["attempts"][-1]["localization"].get("root_cause_file")
    return actual == expected


def _failure_reason(run: dict[str, Any]) -> str:
    if run["passed"]:
        return "passed"
    if not _localized_correctly(run):
        return "wrong_localization"

    last_attempt = run["attempts"][-1] if run.get("attempts") else {}
    verification = last_attempt.get("verification", {})
    domain_checks = verification.get("domain_checks", [])
    if any(not check.get("passed", False) for check in domain_checks):
        return "domain_constraint_failure"
    if not verification.get("pytest", {}).get("passed", False):
        return "test_failure"
    return "unknown_failure"


def _ordered_modes(grouped: dict[str, Any]) -> list[str]:
    order = ["single_agent", "rag_only", "rag_graph", "rag_constraints", "debugflow"]
    return [mode for mode in order if mode in grouped] + [
        mode for mode in sorted(grouped) if mode not in order
    ]


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        path.write_text("")
        return
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def _render_markdown_tables(
    aggregate_rows: list[dict[str, Any]],
    incident_rows: list[dict[str, Any]],
    failure_rows: list[dict[str, Any]],
) -> str:
    sections = [
        "# Evaluation Tables",
        "",
        "## Aggregate Metrics",
        _markdown_table(aggregate_rows),
        "",
        "## Per-Incident Results",
        _markdown_table(incident_rows),
        "",
        "## Failure Taxonomy",
        _markdown_table(failure_rows),
        "",
    ]
    return "\n".join(sections)


def _markdown_table(rows: list[dict[str, Any]]) -> str:
    if not rows:
        return "_No rows._"
    headers = list(rows[0].keys())
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(str(row.get(header, "")) for header in headers) + " |")
    return "\n".join(lines)


def _write_bar_chart(
    path: Path,
    title: str,
    values: list[tuple[str, float]],
    value_suffix: str,
    scale_to: float,
) -> None:
    width = 760
    height = 390
    margin_left = 130
    margin_top = 55
    bar_height = 34
    gap = 24
    max_bar_width = 520
    colors = ["#577590", "#43aa8b", "#f9c74f", "#f8961e", "#277da1"]

    rows = []
    for idx, (mode, value) in enumerate(values):
        y = margin_top + idx * (bar_height + gap)
        bar_width = 0 if scale_to == 0 else max_bar_width * value / scale_to
        label = MODE_LABELS.get(mode, mode)
        color = colors[idx % len(colors)]
        rows.append(
            f'<text x="24" y="{y + 23}" font-size="15" fill="#222">{label}</text>'
            f'<rect x="{margin_left}" y="{y}" width="{bar_width:.1f}" '
            f'height="{bar_height}" fill="{color}" />'
            f'<text x="{margin_left + bar_width + 10:.1f}" y="{y + 23}" '
            f'font-size="14" fill="#222">{value:g}{value_suffix}</text>'
        )

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
  <rect width="100%" height="100%" fill="#ffffff"/>
  <text x="24" y="32" font-size="22" font-family="Arial, sans-serif" font-weight="700" fill="#111">{title}</text>
  <g font-family="Arial, sans-serif">
    {''.join(rows)}
  </g>
</svg>
"""
    path.write_text(svg)


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate evaluation artifacts")
    parser.add_argument("--results-dir", default="debugflow_results_full")
    parser.add_argument("--output-dir", default=None)
    args = parser.parse_args()

    artifacts = generate_evaluation_artifacts(args.results_dir, args.output_dir)
    print(json.dumps({key: str(path) for key, path in artifacts.items()}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
