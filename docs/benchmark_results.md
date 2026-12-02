# Extraction benchmark results

Generated 2026-12-02 by `scripts/benchmark_extraction.py` with Tesseract 5.3.4.

The extractor is `labtrail_extraction.py`: native PDFs are read from their embedded text layer (plus OCR for text drawn as images); scans and photos are read with OCR. Every report is synthetic (3 fictional labs × 3 results). Degraded conditions are rendered with seeds 1, 2, 3, so each covers 27 result rows; native PDF conditions cover 9. Each rendered file is extracted 2 times for same-bytes repeatability. Seeds of one report are the perturbed variants used for agreement.

**Row exact** means value, unit, and reference range all match ground truth. The design target (NFR-09) is ≥ 98% for machine PDFs and ≥ 90% for scans and photos. A condition under its target is a failure. This report does not call that condition a pass.

| Condition | Description | Rows | Found | Value | Unit | Ref. range | Row exact | Extra rows | Metadata |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `pdf` | Native PDF, 4-column table | 9 | 100% | 100% | 100% | 100% | **100%** | 0 | 100% |
| `pdf-flagged` | Native PDF, H/L flag column before units | 9 | 100% | 100% | 100% | 100% | **100%** | 0 | 100% |
| `scan` | Simulated scan: 200 dpi, ±1.5° skew, blur, noise, JPEG q70 | 27 | 100% | 96% | 93% | 100% | **89%** | 0 | 100% |
| `photo` | Simulated phone photo: 110 dpi, ±3.5° skew, shading, blur, JPEG q55 | 27 | 81% | 78% | 30% | 81% | **26%** | 3 | 81% |
| `scan-flagged` | Simulated scan of the flagged layout | 27 | 96% | 96% | 81% | 96% | **81%** | 0 | 100% |

## Reliability verdict

Each condition passes only when row exact reaches its design target and a second extraction of the same file matches the first. The repeatability fraction counts extracted result rows, not ground-truth rows. A row missed by both extractions is an accuracy miss, not a repeatability match. Perturbation agreement compares ground-truth analytes across simulated scan or photo variants, and two misses of the same analyte count as agreement. That number is not accuracy: a stable wrong reading still agrees. It does not change the verdict.

Design targets: **2 passed, 3 failed.**
Failed: `scan` 89% (24/27) vs 90%, `photo` 26% (7/27) vs 90%, `scan-flagged` 81% (22/27) vs 90%.
Required gates are native-PDF row exact and same-bytes repeatability on every condition. The command exits 0 when those gates hold. An image condition that misses 90% stays **FAIL** in the table; it is not relabeled as a pass. `--strict` also exits 1 when any condition misses its design target.

| Condition | Design target | Row exact | Same-bytes repeatability | Perturbation agreement | Verdict | Why |
|---|---:|---:|---:|---:|---|---|
| `pdf` | 98% | 100% (9/9) | 100% (9/9) | n/a | **PASS** | Meets the design target, and the second extraction matched the first. |
| `pdf-flagged` | 98% | 100% (9/9) | 100% (9/9) | n/a | **PASS** | Meets the design target, and the second extraction matched the first. |
| `scan` | 90% | 89% (24/27) | 100% (27/27) | 78% (21/27) | **FAIL** | row exact 89% (24/27) is below the 90% design target; this miss is recorded as a failure and is not counted as meeting the design target |
| `photo` | 90% | 26% (7/27) | 100% (25/25) | 7% (2/27) | **FAIL** | row exact 26% (7/27) is below the 90% design target; this miss is recorded as a failure and is not counted as meeting the design target |
| `scan-flagged` | 90% | 81% (22/27) | 100% (26/26) | 70% (19/27) | **FAIL** | row exact 81% (22/27) is below the 90% design target; this miss is recorded as a failure and is not counted as meeting the design target |

## Misses

- scan/harbor/seed2: LDL Cholesterol unit expected “mg/dL” got “mg/db”
- scan/st/seed3: LDL Cholesterol value expected “3.1” got “31”
- scan/coastal/seed2: LDL Cholesterol unit expected “mg/dL” got “mg/db”
- photo/harbor/seed1: Glucose unit expected “mg/dL” got “mg/dl”
- photo/harbor/seed1: LDL Cholesterol unit expected “mg/dL” got “mg/d”
- photo/harbor/seed2: Glucose unit expected “mg/dL” got “mg/d.”
- photo/harbor/seed2: Hemoglobin A1c unit expected “%” got “y”
- photo/harbor/seed2: LDL Cholesterol not found as a result row; OCR line: “LDL. Cholesterol”
- photo/harbor/seed3: Glucose not found as a result row; OCR line: “Glucose to4 ma/dt. 70-99”
- photo/harbor/seed3: Hemoglobin A1c unit expected “%” got “Yo”
- photo/harbor/seed3: LDL Cholesterol unit expected “mg/dL” got “mofdL”
- photo/st/seed1: LDL Cholesterol unit expected “mmol/L” got “mmoVvL”
- photo/st/seed2: Glucose unit expected “mmol/L” got “mmol”
- photo/st/seed2: Hemoglobin A1c unit expected “%” got “y”
- photo/st/seed2: LDL Cholesterol not found as a result row; OCR line: “LDL. Cholesterol”
- photo/st/seed3: LDL Cholesterol value expected “3.1” got “3.4”
- photo/coastal/seed1: Glucose unit expected “mg/dL” got “mg/dl”
- photo/coastal/seed1: LDL Cholesterol unit expected “mg/dL” got “mg/dl”
- photo/coastal/seed2: Glucose unit expected “mg/dL” got “mg/d.”
- photo/coastal/seed2: Hemoglobin A1c unit expected “mmol/mol” got “mmol/moi”
- photo/coastal/seed2: LDL Cholesterol not found as a result row; OCR line: “LDL. Cholesterot”
- photo/coastal/seed3: Glucose unit expected “mg/dL” got “ma/dt.”
- photo/coastal/seed3: Hemoglobin A1c not found as a result row; OCR line: “Hemoglobin Atc a4 mmol/mol 20-38”
- scan-flagged/harbor/seed2: LDL Cholesterol unit expected “mg/dL” got “mg/dl”
- scan-flagged/harbor/seed3: LDL Cholesterol unit expected “mg/dL” got “mg/d.”
- scan-flagged/st/seed1: LDL Cholesterol not found as a result row; OCR line: “LDL Cholesterol 3:4 H mmol/L <2.6”
- scan-flagged/coastal/seed2: LDL Cholesterol unit expected “mg/dL” got “mg/dl”
- scan-flagged/coastal/seed3: LDL Cholesterol unit expected “mg/dL” got “mg/d.”

## Repeatability mismatches

None.

## Perturbation disagreements

- scan/harbor/seed1 vs scan/harbor/seed2: Low-Density Lipoprotein (LDL) unit scan/harbor/seed1 “mg/dL” vs scan/harbor/seed2 “mg/db”
- scan/harbor/seed2 vs scan/harbor/seed3: Low-Density Lipoprotein (LDL) unit scan/harbor/seed2 “mg/db” vs scan/harbor/seed3 “mg/dL”
- scan/st/seed1 vs scan/st/seed3: Low-Density Lipoprotein (LDL) value scan/st/seed1 “3.1” vs scan/st/seed3 “31”
- scan/st/seed2 vs scan/st/seed3: Low-Density Lipoprotein (LDL) value scan/st/seed2 “3.1” vs scan/st/seed3 “31”
- scan/coastal/seed1 vs scan/coastal/seed2: Low-Density Lipoprotein (LDL) unit scan/coastal/seed1 “mg/dL” vs scan/coastal/seed2 “mg/db”
- scan/coastal/seed2 vs scan/coastal/seed3: Low-Density Lipoprotein (LDL) unit scan/coastal/seed2 “mg/db” vs scan/coastal/seed3 “mg/dL”
- photo/harbor/seed1 vs photo/harbor/seed2: Glucose unit photo/harbor/seed1 “mg/dl” vs photo/harbor/seed2 “mg/d.”
- photo/harbor/seed1 vs photo/harbor/seed2: Hemoglobin A1c unit photo/harbor/seed1 “%” vs photo/harbor/seed2 “y”
- photo/harbor/seed1 vs photo/harbor/seed2: Low-Density Lipoprotein (LDL) missing from photo/harbor/seed2
- photo/harbor/seed1 vs photo/harbor/seed3: Glucose missing from photo/harbor/seed3
- photo/harbor/seed1 vs photo/harbor/seed3: Hemoglobin A1c unit photo/harbor/seed1 “%” vs photo/harbor/seed3 “Yo”
- photo/harbor/seed1 vs photo/harbor/seed3: Low-Density Lipoprotein (LDL) unit photo/harbor/seed1 “mg/d” vs photo/harbor/seed3 “mofdL”
- photo/harbor/seed2 vs photo/harbor/seed3: Glucose missing from photo/harbor/seed3
- photo/harbor/seed2 vs photo/harbor/seed3: Hemoglobin A1c unit photo/harbor/seed2 “y” vs photo/harbor/seed3 “Yo”
- photo/harbor/seed2 vs photo/harbor/seed3: Low-Density Lipoprotein (LDL) missing from photo/harbor/seed2
- photo/st/seed1 vs photo/st/seed2: Glucose unit photo/st/seed1 “mmol/L” vs photo/st/seed2 “mmol”
- photo/st/seed1 vs photo/st/seed2: Hemoglobin A1c unit photo/st/seed1 “%” vs photo/st/seed2 “y”
- photo/st/seed1 vs photo/st/seed2: Low-Density Lipoprotein (LDL) missing from photo/st/seed2
- photo/st/seed1 vs photo/st/seed3: Low-Density Lipoprotein (LDL) value photo/st/seed1 “3.1” vs photo/st/seed3 “3.4”, unit photo/st/seed1 “mmoVvL” vs photo/st/seed3 “mmol/L”
- photo/st/seed2 vs photo/st/seed3: Glucose unit photo/st/seed2 “mmol” vs photo/st/seed3 “mmol/L”
- photo/st/seed2 vs photo/st/seed3: Hemoglobin A1c unit photo/st/seed2 “y” vs photo/st/seed3 “%”
- photo/st/seed2 vs photo/st/seed3: Low-Density Lipoprotein (LDL) missing from photo/st/seed2
- photo/coastal/seed1 vs photo/coastal/seed2: Glucose unit photo/coastal/seed1 “mg/dl” vs photo/coastal/seed2 “mg/d.”
- photo/coastal/seed1 vs photo/coastal/seed2: Hemoglobin A1c unit photo/coastal/seed1 “mmol/mol” vs photo/coastal/seed2 “mmol/moi”
- photo/coastal/seed1 vs photo/coastal/seed2: Low-Density Lipoprotein (LDL) missing from photo/coastal/seed2
- photo/coastal/seed1 vs photo/coastal/seed3: Glucose unit photo/coastal/seed1 “mg/dl” vs photo/coastal/seed3 “ma/dt.”
- photo/coastal/seed1 vs photo/coastal/seed3: Hemoglobin A1c missing from photo/coastal/seed3
- photo/coastal/seed1 vs photo/coastal/seed3: Low-Density Lipoprotein (LDL) unit photo/coastal/seed1 “mg/dl” vs photo/coastal/seed3 “mg/dL”
- photo/coastal/seed2 vs photo/coastal/seed3: Glucose unit photo/coastal/seed2 “mg/d.” vs photo/coastal/seed3 “ma/dt.”
- photo/coastal/seed2 vs photo/coastal/seed3: Hemoglobin A1c missing from photo/coastal/seed3
- photo/coastal/seed2 vs photo/coastal/seed3: Low-Density Lipoprotein (LDL) missing from photo/coastal/seed2
- scan-flagged/harbor/seed1 vs scan-flagged/harbor/seed2: Low-Density Lipoprotein (LDL) unit scan-flagged/harbor/seed1 “mg/dL” vs scan-flagged/harbor/seed2 “mg/dl”
- scan-flagged/harbor/seed1 vs scan-flagged/harbor/seed3: Low-Density Lipoprotein (LDL) unit scan-flagged/harbor/seed1 “mg/dL” vs scan-flagged/harbor/seed3 “mg/d.”
- scan-flagged/harbor/seed2 vs scan-flagged/harbor/seed3: Low-Density Lipoprotein (LDL) unit scan-flagged/harbor/seed2 “mg/dl” vs scan-flagged/harbor/seed3 “mg/d.”
- scan-flagged/st/seed1 vs scan-flagged/st/seed2: Low-Density Lipoprotein (LDL) missing from scan-flagged/st/seed1
- scan-flagged/st/seed1 vs scan-flagged/st/seed3: Low-Density Lipoprotein (LDL) missing from scan-flagged/st/seed1
- scan-flagged/coastal/seed1 vs scan-flagged/coastal/seed2: Low-Density Lipoprotein (LDL) unit scan-flagged/coastal/seed1 “mg/dL” vs scan-flagged/coastal/seed2 “mg/dl”
- scan-flagged/coastal/seed1 vs scan-flagged/coastal/seed3: Low-Density Lipoprotein (LDL) unit scan-flagged/coastal/seed1 “mg/dL” vs scan-flagged/coastal/seed3 “mg/d.”
- scan-flagged/coastal/seed2 vs scan-flagged/coastal/seed3: Low-Density Lipoprotein (LDL) unit scan-flagged/coastal/seed2 “mg/dl” vs scan-flagged/coastal/seed3 “mg/d.”

## Caveats

- Nine distinct result rows and one font; real reports vary far more.
- Scans and photos are simulated, not captured with real devices.
- Scores depend on the Tesseract build named above. Another build can move an image condition across the 90% line.
- Perturbation agreement counts two identical misses as agreement. It is reported next to accuracy and is not a second way to pass.
- Every extracted row still requires patient review, so misses become review work, not silent errors.
