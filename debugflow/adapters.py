from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from debugflow.schemas import BaselineMode, PatchResult


class BenchmarkAdapter:
    """Thin boundary around the benchmark implementation."""

    def __init__(self, benchmark_root: str | Path = "benchmarks") -> None:
        self.benchmark_root = Path(benchmark_root).resolve()

    def load_incident(self, incident_path: str | Path) -> dict[str, Any]:
        return json.loads(Path(incident_path).read_text())

    def build_context(
        self,
        incident: dict[str, Any],
        mode: BaselineMode,
        repo_path: str | Path | None = None,
    ) -> dict[str, Any]:
        repo = Path(repo_path or self.benchmark_root).resolve()

        if mode == BaselineMode.SINGLE_AGENT:
            return {
                "incident_id": incident.get("incident_id"),
                "incident": incident,
                "working_context": {},
                "rag_chunks": [],
                "code_graph": {},
                "domain_constraints": [],
                "context_summary": {
                    "mode": mode.value,
                    "rag_chunks": 0,
                    "constraints": 0,
                    "has_hypothesis": False,
                },
            }

        with _temporary_import_path(self.benchmark_root):
            from context.builder import build_context

            context = build_context(
                incident=incident,
                repo_path=str(repo),
                recall_dir=str(repo / "memory" / "recall"),
                archival_db=str(repo / "memory" / "archival.json"),
            )

        if mode in {BaselineMode.RAG_ONLY, BaselineMode.RAG_GRAPH}:
            context["recall_hits"] = []
            context["archival_hits"] = []
            context["patch_patterns"] = []
            context["file_history"] = []
            context["domain_constraints"] = []
            if mode == BaselineMode.RAG_ONLY:
                context["code_graph"] = {}
                context["graph_summary"] = {}
            summary = dict(context.get("context_summary", {}))
            summary.update(
                {
                    "mode": mode.value,
                    "recall_hits": 0,
                    "archival_hits": 0,
                    "patch_patterns": 0,
                    "constraints": 0,
                    "graph_disabled": mode == BaselineMode.RAG_ONLY,
                }
            )
            context["context_summary"] = summary
        elif mode == BaselineMode.RAG_CONSTRAINTS:
            context["recall_hits"] = []
            context["archival_hits"] = []
            context["patch_patterns"] = []
            context["file_history"] = []
            context["code_graph"] = {}
            context["graph_summary"] = {}
            summary = dict(context.get("context_summary", {}))
            summary.update(
                {
                    "mode": mode.value,
                    "recall_hits": 0,
                    "archival_hits": 0,
                    "patch_patterns": 0,
                    "graph_disabled": True,
                }
            )
            context["context_summary"] = summary
        else:
            context.setdefault("context_summary", {})["mode"] = mode.value

        return context

    def verify_patch(
        self,
        incident: dict[str, Any],
        patch: PatchResult,
        repo_path: str | Path | None = None,
    ) -> dict[str, Any]:
        repo = Path(repo_path or self.benchmark_root).resolve()

        with tempfile.TemporaryDirectory(prefix="debugflow-verify-") as tmp:
            work_repo = Path(tmp) / "repo"
            shutil.copytree(
                repo,
                work_repo,
                ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", "outputs"),
            )

            target = work_repo / patch.file_path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(patch.patched_content)

            fixed_target = _fixed_module_path(target)
            fixed_target.write_text(patch.patched_content)

            with _temporary_import_path(work_repo):
                sys.modules.pop("verifier", None)
                from verifier import verify_patch

                result = verify_patch(
                    repo_path=str(work_repo),
                    incident=incident,
                    patch_content=patch.diff,
                    test_filter="Fixed",
                )
                return _repair_pytest_plugin_failure(result, work_repo)


class MemoryAdapter:
    """Stores only verified repairs in a project-local JSONL log."""

    def __init__(self, output_path: str | Path = "debugflow_results/validated_memory.jsonl") -> None:
        self.output_path = Path(output_path)

    def store_if_validated(
        self,
        incident: dict[str, Any],
        patch: PatchResult,
        verification: dict[str, Any],
        pr_explanation: str,
    ) -> bool:
        if not verification.get("passed", False):
            return False

        self.output_path.parent.mkdir(parents=True, exist_ok=True)
        entry = {
            "incident_id": incident.get("incident_id"),
            "title": incident.get("title"),
            "patch_summary": patch.summary,
            "verification_summary": verification.get("summary"),
            "pr_explanation": pr_explanation,
        }
        with self.output_path.open("a") as f:
            f.write(json.dumps(entry) + "\n")
        return True


class _temporary_import_path:
    def __init__(self, path: str | Path) -> None:
        self.path = str(Path(path).resolve())

    def __enter__(self) -> None:
        sys.path.insert(0, self.path)

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        try:
            sys.path.remove(self.path)
        except ValueError:
            pass


def _fixed_module_path(path: Path) -> Path:
    return path.with_name(f"{path.stem}_fixed{path.suffix}")


def _repair_pytest_plugin_failure(result: dict[str, Any], repo_path: Path) -> dict[str, Any]:
    pytest_result = result.get("pytest", {})
    if pytest_result.get("return_code") != 4:
        return result

    completed = subprocess.run(
        [sys.executable, "-m", "pytest", "tests/", "-v", "--tb=short", "-k", "Fixed"],
        cwd=repo_path,
        capture_output=True,
        text=True,
    )

    tests_passed = []
    tests_failed = []
    for line in completed.stdout.splitlines():
        if " PASSED" in line:
            tests_passed.append(line.strip())
        elif " FAILED" in line:
            tests_failed.append({"name": line.strip(), "reason": ""})

    result["pytest"] = {
        "passed": completed.returncode == 0,
        "return_code": completed.returncode,
        "tests_passed": tests_passed,
        "tests_failed": tests_failed,
        "n_passed": len(tests_passed),
        "n_failed": len(tests_failed),
        "stdout": completed.stdout[-2000:] if completed.stdout else "",
        "stderr": completed.stderr[-2000:] if completed.stderr else "",
    }
    result["passed"] = result["pytest"]["passed"] and all(
        check.get("passed", False) for check in result.get("domain_checks", [])
    )
    result["summary"] = "All checks passed" if result["passed"] else result.get("summary")
    return result

