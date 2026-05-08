# Evaluation Tables

## Aggregate Metrics
| mode | n | successes | success_rate | avg_attempts | localization_accuracy | constraint_failures |
| --- | --- | --- | --- | --- | --- | --- |
| single_agent | 2 | 0 | 0.0 | 2.0 | 100.0 | 2 |
| rag_only | 2 | 0 | 0.0 | 2.0 | 100.0 | 2 |
| rag_graph | 2 | 0 | 0.0 | 2.0 | 100.0 | 2 |
| rag_constraints | 2 | 2 | 100.0 | 1.0 | 100.0 | 0 |
| debugflow | 2 | 2 | 100.0 | 1.0 | 100.0 | 0 |

## Per-Incident Results
| incident_id | mode | passed | num_attempts | localized_correctly | root_cause_file | failure_reason | verification_summary |
| --- | --- | --- | --- | --- | --- | --- | --- |
| INC-BQ-002 | debugflow | True | 1 | True | bugs/bq_cost_query.py | passed | All checks passed |
| INC-BQ-002 | rag_constraints | True | 1 | True | bugs/bq_cost_query.py | passed | All checks passed |
| INC-BQ-002 | rag_graph | False | 2 | True | bugs/bq_cost_query.py | domain_constraint_failure | FAILED — 2 blocker(s): Query scans 184320.0 GB ($900.0) — exceeds 10 GB threshold; Query scans 184320.0 GB ($900.0) — exceeds 10 GB threshold |
| INC-BQ-002 | rag_only | False | 2 | True | bugs/bq_cost_query.py | domain_constraint_failure | FAILED — 2 blocker(s): Query scans 184320.0 GB ($900.0) — exceeds 10 GB threshold; Query scans 184320.0 GB ($900.0) — exceeds 10 GB threshold |
| INC-BQ-002 | single_agent | False | 2 | True | bugs/bq_cost_query.py | domain_constraint_failure | FAILED — 2 blocker(s): Query scans 184320.0 GB ($900.0) — exceeds 10 GB threshold; Query scans 184320.0 GB ($900.0) — exceeds 10 GB threshold |
| INC-DUP-001 | debugflow | True | 1 | True | bugs/duplicate_event_pipeline.py | passed | All checks passed |
| INC-DUP-001 | rag_constraints | True | 1 | True | bugs/duplicate_event_pipeline.py | passed | All checks passed |
| INC-DUP-001 | rag_graph | False | 2 | True | bugs/duplicate_event_pipeline.py | domain_constraint_failure | FAILED — 1 blocker(s): Retry event was dropped — 1 events lost. Constraint: do not drop valid repeated events. |
| INC-DUP-001 | rag_only | False | 2 | True | bugs/duplicate_event_pipeline.py | domain_constraint_failure | FAILED — 1 blocker(s): Retry event was dropped — 1 events lost. Constraint: do not drop valid repeated events. |
| INC-DUP-001 | single_agent | False | 2 | True | bugs/duplicate_event_pipeline.py | domain_constraint_failure | FAILED — 1 blocker(s): Retry event was dropped — 1 events lost. Constraint: do not drop valid repeated events. |

## Failure Taxonomy
| mode | failure_reason | count |
| --- | --- | --- |
| single_agent | domain_constraint_failure | 2 |
| rag_only | domain_constraint_failure | 2 |
| rag_graph | domain_constraint_failure | 2 |
