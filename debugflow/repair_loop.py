from __future__ import annotations

from pathlib import Path
from typing import Any

from debugflow.adapters import BenchmarkAdapter, MemoryAdapter
from debugflow.agents import LocalizationAgent, PRAgent, PatchAgent
from debugflow.schemas import AttemptResult, BaselineMode, RepairRunResult


class DebugFlowRunner:
    def __init__(
        self,
        benchmark_root: str | Path = "benchmarks",
        max_attempts: int = 2,
        adapter: BenchmarkAdapter | None = None,
        memory: MemoryAdapter | None = None,
    ) -> None:
        self.benchmark_root = Path(benchmark_root)
        self.max_attempts = max_attempts
        self.adapter = adapter or BenchmarkAdapter(self.benchmark_root)
        self.memory = memory or MemoryAdapter()
        self.localization_agent = LocalizationAgent()
        self.patch_agent = PatchAgent(self.benchmark_root)
        self.pr_agent = PRAgent()

    def run_incident(
        self,
        incident: dict[str, Any],
        mode: BaselineMode = BaselineMode.DEBUGFLOW,
    ) -> RepairRunResult:
        context = self.adapter.build_context(incident, mode, self.benchmark_root)
        attempts: list[AttemptResult] = []
        failed_attempts: list[dict[str, Any]] = []
        pr_explanation: str | None = None

        for attempt_number in range(1, self.max_attempts + 1):
            localization = self.localization_agent.localize(incident, context)
            patch = self.patch_agent.generate_patch(
                incident,
                localization,
                context,
                failed_attempts=failed_attempts,
            )
            verification = self.adapter.verify_patch(incident, patch, self.benchmark_root)
            attempt = AttemptResult(
                attempt=attempt_number,
                localization=localization,
                patch=patch,
                verification=verification,
            )
            attempts.append(attempt)

            if attempt.passed:
                pr_explanation = self.pr_agent.explain(
                    incident,
                    localization,
                    patch,
                    verification,
                )
                self.memory.store_if_validated(
                    incident,
                    patch,
                    verification,
                    pr_explanation,
                )
                break

            failed_attempts.append(
                {
                    "attempt": attempt_number,
                    "patch_summary": patch.summary,
                    "verification": verification,
                }
            )
            context.setdefault("working_context", {})["test_results"] = verification
            context.setdefault("working_context", {})["next_action"] = "retry_patch"

        return RepairRunResult(
            incident_id=incident.get("incident_id", "unknown"),
            mode=mode,
            passed=bool(attempts and attempts[-1].passed),
            attempts=attempts,
            context_summary=context.get("context_summary", {}),
            pr_explanation=pr_explanation,
        )
