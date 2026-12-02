# Extraction benchmark results

Generated 2026-12-02 by `scripts/benchmark_extraction.py` with Tesseract 5.3.4.

The extractor is the extraction agent in `labtrail_agent.py`. It plans from the file, then reads native PDFs from their embedded text layer (plus OCR for text drawn as images) and reads scans and photos with OCR. Rows that fail a check can be revised or re-read. Every report is synthetic (3 fictional labs × 3 results). Degraded conditions are rendered with seeds 1, 2, 3, so each covers 27 result rows; native PDF conditions cover 9. Each rendered file is extracted 2 times for same-bytes repeatability. Seeds of one report are the perturbed variants used for agreement.

**Row exact** means value, unit, and reference range all match ground truth. The design target (NFR-09) is ≥ 98% for machine PDFs and ≥ 90% for scans and photos. A condition under its target is a failure. This report does not call that condition a pass.

| Condition | Description | Rows | Found | Value | Unit | Ref. range | Row exact | Extra rows | Metadata |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `pdf` | Native PDF, 4-column table | 9 | 100% | 100% | 100% | 100% | **100%** | 0 | 100% |
| `pdf-flagged` | Native PDF, H/L flag column before units | 9 | 100% | 100% | 100% | 100% | **100%** | 0 | 100% |
| `scan` | Simulated scan: 200 dpi, ±1.5° skew, blur, noise, JPEG q70 | 27 | 100% | 96% | 100% | 100% | **96%** | 0 | 100% |
| `photo` | Simulated phone photo: 110 dpi, ±3.5° skew, shading, blur, JPEG q55 | 27 | 81% | 78% | 81% | 81% | **78%** | 3 | 81% |
| `scan-flagged` | Simulated scan of the flagged layout | 27 | 100% | 100% | 100% | 100% | **100%** | 0 | 100% |

## Reliability verdict

Each condition passes only when row exact reaches its design target and a second extraction of the same file matches the first. The repeatability fraction counts extracted result rows, not ground-truth rows. A row missed by both extractions is an accuracy miss, not a repeatability match. Perturbation agreement compares ground-truth analytes across simulated scan or photo variants, and two misses of the same analyte count as agreement. That number is not accuracy: a stable wrong reading still agrees. It does not change the verdict.

Design targets: **4 passed, 1 failed.**
Failed: `photo` 78% (21/27) vs 90%.
Required gates are native-PDF row exact and same-bytes repeatability on every condition. The command exits 0 when those gates hold. An image condition that misses 90% stays **FAIL** in the table; it is not relabeled as a pass. `--strict` also exits 1 when any condition misses its design target.

| Condition | Design target | Row exact | Same-bytes repeatability | Perturbation agreement | Verdict | Why |
|---|---:|---:|---:|---:|---|---|
| `pdf` | 98% | 100% (9/9) | 100% (9/9) | n/a | **PASS** | Meets the design target, and the second extraction matched the first. |
| `pdf-flagged` | 98% | 100% (9/9) | 100% (9/9) | n/a | **PASS** | Meets the design target, and the second extraction matched the first. |
| `scan` | 90% | 96% (26/27) | 100% (27/27) | 93% (25/27) | **PASS** | Meets the design target, and the second extraction matched the first. |
| `photo` | 90% | 78% (21/27) | 100% (25/25) | 59% (16/27) | **FAIL** | row exact 78% (21/27) is below the 90% design target; this miss is recorded as a failure and is not counted as meeting the design target |
| `scan-flagged` | 90% | 100% (27/27) | 100% (27/27) | 100% (27/27) | **PASS** | Meets the design target, and the second extraction matched the first. |

## Extraction agent

Scored rows come from `labtrail_agent.run_extraction_agent`, the same call the upload page uses. The primary read is still the text layer or Tesseract. The agent then checks rows and retries only rows that fail, inside a step and time budget. Counts below are the first extraction of each rendered file (the extraction that is scored). The second extraction is only for repeatability.

| Condition | Documents | Retry attempts | Rows revised | Rows flagged | Stop reasons |
|---|---:|---:|---:|---:|---|
| `pdf` | 3 | 0 | 0 | 0 | checks_passed 3 |
| `pdf-flagged` | 3 | 0 | 0 | 0 | checks_passed 3 |
| `scan` | 9 | 2 | 2 | 3 | checks_passed 9 |
| `photo` | 9 | 18 | 17 | 26 | checks_passed 7, no_further_tools 2 |
| `scan-flagged` | 9 | 5 | 5 | 6 | checks_passed 9 |


## Misses

- scan/st/seed3: LDL Cholesterol value expected “3.1” got “31”
- photo/harbor/seed2: LDL Cholesterol not found as a result row; OCR line: “LDL. Cholesterol”
- photo/harbor/seed3: Glucose not found as a result row; OCR line: “Glucose to4 ma/dt. 70-99”
- photo/st/seed2: LDL Cholesterol not found as a result row; OCR line: “LDL. Cholesterol”
- photo/st/seed3: LDL Cholesterol value expected “3.1” got “3.4”
- photo/coastal/seed2: LDL Cholesterol not found as a result row; OCR line: “LDL. Cholesterot”
- photo/coastal/seed3: Hemoglobin A1c not found as a result row; OCR line: “Hemoglobin Atc a4 mmol/mol 20-38”

## Repeatability mismatches

None.

## Perturbation disagreements

- scan/st/seed1 vs scan/st/seed3: Low-Density Lipoprotein (LDL) value scan/st/seed1 “3.1” vs scan/st/seed3 “31”
- scan/st/seed2 vs scan/st/seed3: Low-Density Lipoprotein (LDL) value scan/st/seed2 “3.1” vs scan/st/seed3 “31”
- photo/harbor/seed1 vs photo/harbor/seed2: Low-Density Lipoprotein (LDL) missing from photo/harbor/seed2
- photo/harbor/seed1 vs photo/harbor/seed3: Glucose missing from photo/harbor/seed3
- photo/harbor/seed2 vs photo/harbor/seed3: Glucose missing from photo/harbor/seed3
- photo/harbor/seed2 vs photo/harbor/seed3: Low-Density Lipoprotein (LDL) missing from photo/harbor/seed2
- photo/st/seed1 vs photo/st/seed2: Low-Density Lipoprotein (LDL) missing from photo/st/seed2
- photo/st/seed1 vs photo/st/seed3: Low-Density Lipoprotein (LDL) value photo/st/seed1 “3.1” vs photo/st/seed3 “3.4”
- photo/st/seed2 vs photo/st/seed3: Low-Density Lipoprotein (LDL) missing from photo/st/seed2
- photo/coastal/seed1 vs photo/coastal/seed2: Low-Density Lipoprotein (LDL) missing from photo/coastal/seed2
- photo/coastal/seed1 vs photo/coastal/seed3: Hemoglobin A1c missing from photo/coastal/seed3
- photo/coastal/seed2 vs photo/coastal/seed3: Hemoglobin A1c missing from photo/coastal/seed3
- photo/coastal/seed2 vs photo/coastal/seed3: Low-Density Lipoprotein (LDL) missing from photo/coastal/seed2

## Caveats

- Nine distinct result rows and one font; real reports vary far more.
- Scans and photos are simulated, not captured with real devices.
- Scores depend on the Tesseract build named above. Another build can move an image condition across the 90% line.
- Perturbation agreement counts two identical misses as agreement. It is reported next to accuracy and is not a second way to pass.
- Every extracted row still requires patient review, so misses become review work, not silent errors.
