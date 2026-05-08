from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class BaselineMode(str, Enum):
    SINGLE_AGENT = "single_agent"
    RAG_ONLY = "rag_only"
    RAG_GRAPH = "rag_graph"
    RAG_CONSTRAINTS = "rag_constraints"
    DEBUGFLOW = "debugflow"


@dataclass
class LocalizationResult:
    root_cause_file: str
    root_cause_function: str | None
    confidence: float
    rationale: str
    evidence: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "root_cause_file": self.root_cause_file,
            "root_cause_function": self.root_cause_function,
            "confidence": self.confidence,
            "rationale": self.rationale,
            "evidence": self.evidence,
        }


@dataclass
class PatchResult:
    file_path: str
    patched_content: str
    summary: str
    diff: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "file_path": self.file_path,
            "summary": self.summary,
            "diff": self.diff,
        }


@dataclass
class AttemptResult:
    attempt: int
    localization: LocalizationResult
    patch: PatchResult
    verification: dict[str, Any]

    @property
    def passed(self) -> bool:
        return bool(self.verification.get("passed", False))

    def to_dict(self) -> dict[str, Any]:
        return {
            "attempt": self.attempt,
            "localization": self.localization.to_dict(),
            "patch": self.patch.to_dict(),
            "verification": self.verification,
        }


@dataclass
class RepairRunResult:
    incident_id: str
    mode: BaselineMode
    passed: bool
    attempts: list[AttemptResult]
    context_summary: dict[str, Any]
    pr_explanation: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "incident_id": self.incident_id,
            "mode": self.mode.value,
            "passed": self.passed,
            "num_attempts": len(self.attempts),
            "attempts": [attempt.to_dict() for attempt in self.attempts],
            "context_summary": self.context_summary,
            "pr_explanation": self.pr_explanation,
        }
