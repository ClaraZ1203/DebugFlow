import json
from pathlib import Path

from debugflow.adapters import MemoryAdapter
from debugflow.repair_loop import DebugFlowRunner
from debugflow.schemas import BaselineMode


def test_debugflow_repairs_duplicate_incident(tmp_path):
    incident = json.loads(Path("benchmarks/incidents/duplicate_retry.json").read_text())
    runner = DebugFlowRunner(
        benchmark_root="benchmarks",
        memory=MemoryAdapter(tmp_path / "memory.jsonl"),
        max_attempts=1,
    )

    result = runner.run_incident(incident, mode=BaselineMode.DEBUGFLOW)

    assert result.passed is True
    assert result.attempts[0].localization.root_cause_file == "bugs/duplicate_event_pipeline.py"


def test_debugflow_repairs_bq_incident(tmp_path):
    incident = json.loads(Path("benchmarks/incidents/bq_cost_spike.json").read_text())
    runner = DebugFlowRunner(
        benchmark_root="benchmarks",
        memory=MemoryAdapter(tmp_path / "memory.jsonl"),
        max_attempts=1,
    )

    result = runner.run_incident(incident, mode=BaselineMode.DEBUGFLOW)

    assert result.passed is True
    assert result.attempts[0].localization.root_cause_file == "bugs/bq_cost_query.py"


def test_baselines_fail_without_constraints_but_debugflow_passes(tmp_path):
    incident = json.loads(Path("benchmarks/incidents/bq_cost_spike.json").read_text())
    runner = DebugFlowRunner(
        benchmark_root="benchmarks",
        memory=MemoryAdapter(tmp_path / "memory.jsonl"),
        max_attempts=1,
    )

    single_agent = runner.run_incident(incident, mode=BaselineMode.SINGLE_AGENT)
    rag_only = runner.run_incident(incident, mode=BaselineMode.RAG_ONLY)
    debugflow = runner.run_incident(incident, mode=BaselineMode.DEBUGFLOW)

    assert single_agent.passed is False
    assert rag_only.passed is False
    assert debugflow.passed is True
