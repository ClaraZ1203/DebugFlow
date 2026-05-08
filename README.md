# DebugFlow

Structured Multi-Agent Debugging for Incident Repair

DebugFlow is a lightweight Python system for evaluating structured, multi-agent software debugging workflows. Given an incident report, the system builds debugging context, localizes a likely root cause, proposes a minimal patch, verifies the patch with tests and domain checks, retries when validation fails, and stores only validated repairs in memory.

The repository includes a small benchmark environment with seeded incidents, toy buggy modules, retrieval/context construction, domain constraints, verification logic, experiment runners, and evaluation artifact generation.

## Workflow

DebugFlow runs the following repair loop:

```text
Incident report
  -> Context builder
  -> Localization Agent
  -> Patch Agent
  -> Verification Agent
  -> Retry with updated context if verification fails
  -> PR Agent explanation
  -> Memory Manager stores only validated repairs
```

The main evaluation compares several configurations:

```text
single_agent    = incident-only baseline
rag_only        = retrieval baseline without graph, memory, or constraints
rag_graph       = RAG plus code graph, but without memory or constraints
rag_constraints = RAG plus domain constraints, but without memory or graph
debugflow       = full workflow with memory, RAG, graph, constraints, and verification
```

## Repository Layout

```text
debugflow/
  adapters.py          Interfaces for context building, verification, and memory
  agents.py            Localization, patch, and PR explanation agents
  repair_loop.py       Multi-agent repair loop
  experiment_runner.py Experiment runner for all evaluation modes
  evaluation.py        Aggregate metrics, tables, and chart generation
  schemas.py           Dataclasses and mode definitions
  llm.py               Optional Gemini API wrapper

benchmarks/
  bugs/                Toy buggy modules and reference fixed modules
  incidents/           Incident reports
  context/             Memory, RAG retrieval, code graph, and context building
  constraints/         Domain constraints used by verification
  tests/               Pytest suites for the toy incidents
  verifier.py          Test and domain-constraint verifier
  evaluation/          Context/localization support metrics

tests/
  test_debugflow_smoke.py

debugflow_results_full/
  summary.csv          Latest experiment summary
  *.json               Per-incident, per-mode run logs
  validated_memory.jsonl
```

## Benchmark Incidents

The benchmark currently includes two seeded incidents:

1. `INC-DUP-001`: duplicate event retry pipeline silently drops valid retry events.
2. `INC-BQ-002`: BigQuery query builder causes a cost spike by omitting a partition filter.

Both incidents require constraint-aware repair:

- valid retry events must not be dropped;
- BigQuery queries must include an `order_date` partition filter;
- estimated scanned bytes must remain below the configured threshold.

## Interfaces

The repair loop consumes two core interfaces:

```python
build_context(incident: dict, repo_path: str) -> dict
verify_patch(repo_path: str, incident: dict, patch_content: str | None = None) -> dict
```

`debugflow.adapters.BenchmarkAdapter` wraps these interfaces so the agent loop can remain independent of benchmark implementation details.

## Setup

Create and activate a virtual environment:

```bash
python3 -m venv venv
source venv/bin/activate
```

Install test dependencies as needed:

```bash
pip install pytest
```

Optional Gemini support uses `google-genai`:

```bash
pip install google-genai
```

Set `GEMINI_API_KEY` or `GOOGLE_API_KEY` in the environment when using Gemini-backed agents. Local `.env` files are ignored by git.

## Running Tests

Run all tests:

```bash
python -m pytest tests benchmarks/tests -q
```

Expected current result:

```text
17 passed
```

## Running Experiments

Run the full comparison matrix:

```bash
python -m debugflow.experiment_runner --output-dir debugflow_results_full
```

This runs:

- all benchmark incidents;
- all modes: `single_agent`, `rag_only`, `rag_graph`, `rag_constraints`, `debugflow`;
- verification for each generated repair;
- JSON logging for every run;
- a summary CSV;
- validated-memory logging for successful repairs only.

The main summary file is:

```text
debugflow_results_full/summary.csv
```

Current expected outcome:

```text
INC-BQ-002   single_agent      failed
INC-BQ-002   rag_only          failed
INC-BQ-002   rag_graph         failed
INC-BQ-002   rag_constraints   passed
INC-BQ-002   debugflow         passed

INC-DUP-001  single_agent      failed
INC-DUP-001  rag_only          failed
INC-DUP-001  rag_graph         failed
INC-DUP-001  rag_constraints   passed
INC-DUP-001  debugflow         passed
```

## Evaluation Artifacts

Generate aggregate tables and charts from the experiment logs:

```bash
python -m debugflow.evaluation --results-dir debugflow_results_full
```

This writes:

```text
debugflow_results_full/evaluation_artifacts/aggregate_metrics.csv
debugflow_results_full/evaluation_artifacts/per_incident_results.csv
debugflow_results_full/evaluation_artifacts/failure_taxonomy.csv
debugflow_results_full/evaluation_artifacts/evaluation_tables.md
debugflow_results_full/evaluation_artifacts/success_rate_by_mode.svg
debugflow_results_full/evaluation_artifacts/avg_attempts_by_mode.svg
debugflow_results_full/evaluation_artifacts/localization_accuracy_by_mode.svg
```

The aggregate metrics include success rate, average attempts, localization accuracy, and constraint-failure counts by mode.

## Interpreting The Baselines

The evaluation modes differ by available context:

- `single_agent` receives the incident only.
- `rag_only` receives retrieved code chunks but not memory, graph context, or domain constraints.
- `rag_graph` receives retrieval plus structural code context, but not constraints.
- `rag_constraints` receives retrieval plus domain constraints.
- `debugflow` receives the full structured context.

On the current benchmark, localization is easy across modes, but validated repair requires constraint-aware context. RAG and graph context can identify the relevant file, while domain constraints determine whether the generated patch is actually acceptable.

## Gemini / Vertex AI

The current agents are deterministic for reproducibility. The same interfaces can be backed by Gemini or Vertex AI without changing the repair loop:

```python
LocalizationAgent.localize(incident, context) -> LocalizationResult
PatchAgent.generate_patch(incident, localization, context, failed_attempts) -> PatchResult
PRAgent.explain(incident, localization, patch, verification) -> str
```

`debugflow/llm.py` contains a small Gemini API wrapper that can be expanded for model-backed localization, patch generation, and explanation.
