# LabTrail Documentation

| Document | What it covers |
| :--- | :--- |
| [Solution design report](labtrail_solution_design_report_a2_updated.md) | The full design: problem, stakeholders, requirements (FR/NFR), domain model, four-zone architecture, cryptographic protocol, state models, implementation plan, and traceability. |
| [What is built](implementation.md) | The working prototype: component, class, sequence, and state diagrams; changes from the design report and why; requirement-by-requirement coverage; validation and limitations. |
| [Project reference](project_reference.md) | One-page rules of the project: workflow, trust zones, security and privacy rules, non-negotiable behavior, and verification gates. Also used as context for AI-assisted work. |
| [Benchmark results](benchmark_results.md) | Current extraction accuracy per condition, with every miss listed. The harness calls the extraction agent. |
| [Edge-case results](edge_case_results.md) | Expected versus actual for the synthetic edge-case reports, including partial reads and misses. |
| [Agent traces](agent_traces/) | Example traces from the synthetic samples: plan, steps, checks, retries, and stop reason. |
| [Benchmark baseline](benchmark_baseline.md) | Earlier run, 2026-11-12, Tesseract 5.5.4, before the current agent scores. Not the current result. Current scores are [benchmark_results.md](benchmark_results.md). |
| [Archive](archive/) | Earlier drafts kept for history; each has been superseded. |

Start with **What is built** for the prototype, or the **design report** for the full system.
