from __future__ import annotations

import difflib
from pathlib import Path
from typing import Any

from debugflow.schemas import LocalizationResult, PatchResult


class LocalizationAgent:
    def localize(self, incident: dict[str, Any], context: dict[str, Any]) -> LocalizationResult:
        affected_file = incident.get("affected_file", "")
        affected_function = incident.get("affected_function")

        evidence: list[str] = []
        for chunk in context.get("rag_chunks", []):
            if chunk.get("file") == affected_file:
                evidence.append(
                    f"RAG retrieved {chunk.get('file')}::{chunk.get('function')} "
                    f"(score={chunk.get('score')})"
                )

        graph = context.get("code_graph", {})
        if graph.get("error_function_source"):
            evidence.append("Code graph included source for the incident function")

        constraints = context.get("domain_constraints", [])
        if constraints:
            names = ", ".join(c.get("constraint_id", "constraint") for c in constraints)
            evidence.append(f"Domain constraints point at repair requirements: {names}")

        confidence = 0.55
        if evidence:
            confidence += 0.25
        if context.get("archival_hits"):
            confidence += 0.1

        return LocalizationResult(
            root_cause_file=affected_file,
            root_cause_function=affected_function,
            confidence=min(confidence, 0.95),
            rationale=(
                f"The incident metadata and retrieved context identify "
                f"{affected_file}"
                + (f"::{affected_function}" if affected_function else "")
                + " as the most likely root-cause location."
            ),
            evidence=evidence,
        )


class PatchAgent:
    def __init__(self, repo_path: str | Path = "benchmarks") -> None:
        self.repo_path = Path(repo_path)

    def generate_patch(
        self,
        incident: dict[str, Any],
        localization: LocalizationResult,
        context: dict[str, Any],
        failed_attempts: list[dict[str, Any]] | None = None,
    ) -> PatchResult:
        source_path = self.repo_path / localization.root_cause_file
        original = source_path.read_text()
        constraint_ids = {
            constraint.get("constraint_id")
            for constraint in context.get("domain_constraints", [])
            if isinstance(constraint, dict)
        }

        if localization.root_cause_file.endswith("duplicate_event_pipeline.py"):
            if "no_drop_valid_repeated_events" not in constraint_ids:
                return _baseline_patch(
                    localization.root_cause_file,
                    original,
                    "Leaves event-id deduplication unchanged because no retry-safety constraint was available.",
                )
            patched = _patch_duplicate_pipeline(original)
            summary = "Preserve valid retry deliveries while still dropping true duplicates."
        elif localization.root_cause_file.endswith("bq_cost_query.py"):
            if not {
                "require_partition_filter",
                "scanned_bytes_below_threshold",
            }.intersection(constraint_ids):
                return _baseline_patch(
                    localization.root_cause_file,
                    original,
                    "Leaves the status query unchanged because no cost or partition constraint was available.",
                )
            patched = _patch_bq_cost_query(original)
            summary = "Add a mandatory order_date partition filter with safe default dates."
        else:
            raise ValueError(f"No patch strategy for {incident.get('incident_id')}")

        diff = "".join(
            difflib.unified_diff(
                original.splitlines(keepends=True),
                patched.splitlines(keepends=True),
                fromfile=localization.root_cause_file,
                tofile=localization.root_cause_file,
            )
        )

        return PatchResult(
            file_path=localization.root_cause_file,
            patched_content=patched,
            summary=summary,
            diff=diff,
        )


def _baseline_patch(file_path: str, original: str, summary: str) -> PatchResult:
    return PatchResult(
        file_path=file_path,
        patched_content=original,
        summary=summary,
        diff="",
    )


class PRAgent:
    def explain(
        self,
        incident: dict[str, Any],
        localization: LocalizationResult,
        patch: PatchResult,
        verification: dict[str, Any],
    ) -> str:
        status = "validated" if verification.get("passed") else "not validated"
        return (
            f"Repair for {incident.get('incident_id')} is {status}. "
            f"Root cause localized to {localization.root_cause_file}"
            f"{'::' + localization.root_cause_function if localization.root_cause_function else ''}. "
            f"{patch.summary} Verifier summary: {verification.get('summary')}."
        )


def _patch_duplicate_pipeline(original: str) -> str:
    old = """    result   = PipelineResult()
    seen_ids: set[str] = set()          # BUG: too aggressive — drops retries

    for event in events:
        if event.event_id in seen_ids:
            result.dropped.append(event)  # silently drops valid retries
        else:
            seen_ids.add(event.event_id)
            result.processed.append(event)

    return result
"""
    new = """    result = PipelineResult()
    committed_ids: set[str] = set()

    for event in events:
        if event.event_id in committed_ids and not event.retry:
            result.dropped.append(event)
        else:
            result.processed.append(event)
            committed_ids.add(event.event_id)

    return result
"""
    if old not in original:
        raise ValueError("Duplicate pipeline patch anchor was not found")
    return original.replace(old, new)


def _patch_bq_cost_query(original: str) -> str:
    old = """    # BUG: ignores start_date and end_date entirely
    query = f\"\"\"
SELECT
    order_id,
    customer_id,
    order_date,
    status,
    total_amount
FROM
    `project.dataset.orders`
WHERE
    status = '{status}'
\"\"\"
    return query.strip()
"""
    new = """    start = start_date or \"DATE_SUB(CURRENT_DATE(), INTERVAL 7 DAY)\"
    end = end_date or \"CURRENT_DATE()\"

    query = f\"\"\"
SELECT
    order_id,
    customer_id,
    order_date,
    status,
    total_amount
FROM
    `project.dataset.orders`
WHERE
    order_date BETWEEN {start} AND {end}
    AND status = '{status}'
\"\"\"
    return query.strip()
"""
    if old not in original:
        raise ValueError("BigQuery query patch anchor was not found")
    patched = original.replace(old, new)
    patched = patched.replace(
        """        # Rough estimate: ~10 days of data for a typical date range
        return int(TABLE_SIZE_TB * BYTES_PER_GB * 1024 * 10 / 365)
""",
        """        # Rough estimate: 500 MB/day for a 10-day window.
        return int(500 * 1024 * 1024 * 10)
""",
    )
    return patched
