# Extraction agent traces

These three traces are from the synthetic Harbor Reference Laboratory report
(`samples/harbor_reference_2026-02-10.pdf` and two simulated renderings of it).
They were produced by `labtrail_agent.run_extraction_agent` on 2026-12-02 with
Tesseract 5.3.4. Each file is the trace stored on an upload: inspection, plan,
steps, check results, retries, and stop reason.

The agent does not accept a row. `never_auto_accept` is true in every file, and
every candidate in the run stayed `CANDIDATE` with `MANDATORY_EXCEPTION_REVIEW`.
In the app, the same JSON is under **How this report was read** on the review page,
and a one-line summary is written to the activity log.

## What each file shows

| File | Input | Plan starts with | Steps | Retries | Stop reason |
| :--- | :--- | :--- | ---: | :--- | :--- |
| [harbor_pdf.json](harbor_pdf.json) | Native PDF | `read_text_layer` | 2 | none | `checks_passed` |
| [harbor_scan_seed2.json](harbor_scan_seed2.json) | Simulated scan, seed 2 | `preprocess_scan` | 3 | unit `mg/db` revised to `mg/dL` | `checks_passed` |
| [harbor_photo_seed2.json](harbor_photo_seed2.json) | Simulated phone photo, seed 2 | `preprocess_photo` | 3 | `mg/d.` revised to `mg/dL` (two rows); `y` revised to `%` | `checks_passed` |

The native PDF trace has eight text-layer lines, zero whole-page OCR lines kept,
and no flags. The text layer was not rewritten.

The scan trace shows the check that triggered the retry. The unit `mg/db` is one
edit from `mg/dL` and from no other lexicon unit, and LDL Cholesterol's catalog
units include `mg/dL`, so the spelling was revised. The row is still flagged
because its confidence is under 80%, and the note says the row was not accepted.

The photo trace uses the photo plan: narrow raster and uneven lighting, then a
binarized crop before a plain single-line re-read if a row still fails. On this
seed the unit revisions were enough, so no crop re-read was required. The three
revised rows stay flagged for review. On this same photo the benchmark still
misses LDL Cholesterol, because the line `LDL. Cholesterol` never parsed as a
value and unit. The agent does not invent that value.

## Benchmark, before and after

Same machine, Tesseract 5.3.4, `scripts/benchmark_extraction.py`. The before run
is the extractor without this agent. The after run is the agent on the upload path.
Row exact means value, unit, and reference range all match. Repeatability stayed
100% on every condition.

| Condition | Row exact before | Row exact after | Verdict before | Verdict after |
| :--- | ---: | ---: | :--- | :--- |
| Native PDF | 100% (9/9) | 100% (9/9) | PASS | PASS |
| Native PDF, flag column | 100% (9/9) | 100% (9/9) | PASS | PASS |
| Simulated scan | 89% (24/27) | 96% (26/27) | FAIL | PASS |
| Simulated scan, flag column | 81% (22/27) | 100% (27/27) | FAIL | PASS |
| Simulated phone photo | 26% (7/27) | 78% (21/27) | FAIL | FAIL |

The scan gain and the flagged-scan gain are unit-spelling revisions (`mg/dl`,
`mg/d.`, `mg/db`) plus, on the flagged layout, a row re-read that recovered a
line the first pass did not parse. The remaining scan miss is LDL Cholesterol
`3.1` read as `31`. That value parses, so the agent does not replace it.

Phone photos improved and still miss the 90% target. The remaining misses are
lines that never parsed (`LDL. Cholesterol`, `Glucose to4 ma/dt. 70-99`,
`Hemoglobin Atc a4 mmol/mol 20-38`) and one parsed digit substitution (`3.1`
read as `3.4`). Perturbation agreement moved with the same edits: scans 78% to
93%, flagged scans 70% to 100%, photos 7% to 59%. Agreement is not accuracy.
The full after-run report, including every remaining miss, is
[benchmark_results.md](../benchmark_results.md).
