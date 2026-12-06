# Model Card: LabTrail Document Extraction & Guardrail Pipeline

**System:** LabTrail — Patient-Controlled Longitudinal Lab Record  
**Component:** Document Line Extraction, Extraction Agent, Normalization Proposal & Redaction Verification (`labtrail_agent.py`, `labtrail_extraction.py`, `labtrail_workflow.py`, `labtrail_redaction.py`)  
**Version / Ruleset:** `demo-units-2026.11` · Agent `labtrail-extraction-agent` v1 · Schema `v1`  
**Date:** December 2026 · reliability measurements updated 2 December 2026 (Tesseract 5.3.4)  

---

## 1. Component Overview & Intended Use

LabTrail uses a conservative, local document-intelligence pipeline to extract candidate laboratory rows from patient-uploaded reports (`PDF`, `PNG`, `JPEG`) and to verify that masked share pages do not leak ungranted text.

* **Primary Extraction Models / Engines:**
  1. **Embedded PDF Text Layer (`pdf-text-layer` via `pypdfium2`):** Extracts exact character coordinates and text lines on unrotated digital PDFs with at least 20 embedded characters (`_TEXT_LAYER_MIN_CHARS = 20`), splitting side-by-side header fields (`_FIELD_GAP_HEIGHTS = 2.5`) while keeping table rows intact.
  2. **Optical Character Recognition (`tesseract-ocr-line` via Tesseract OCR 5 / `pytesseract --psm 6`, plus a second pass):** Extracts text lines and bounding boxes from raster images, scanned PDFs, rotated PDF pages, and image regions not covered by a PDF text layer, after grayscale autocontrast, conditional Lanczos upscaling (`< 1100 px` width to `2200 px`), Gaussian illumination flattening, and row-profile deskewing (`±5.0°`). The second pass finds ink outside the first pass's word boxes (banner letterheads, small side columns, rotated margin strips, low-contrast type), re-reads those crops with local contrast and single-line or block segmentation (quarter-turns for tall narrow strips), and appends lines that do not repeat text already found. A low-confidence non-result line is dropped when the second pass re-reads the same ink.
  3. **Deterministic Line & Alias Parser (`_parse_result_line`, `suggest_analyte_code`):** Parses extracted lines into raw analyte name, value, unit, reference interval, and lab-printed flag (`H`, `L`, `HH`, `LL`, `A`, `*`), and proposes a match against a versioned 191-analyte catalog (`reference/lab_tests.csv`) using strict prefix-restricted fuzzy matching (`>= 0.88` similarity, `>= 0.03` margin).
  4. **Extraction agent (`labtrail-extraction-agent` v1, `labtrail_agent.py`):** The upload path. It inspects each page (text layer, raster width, skew, illumination spread), picks an ordered tool plan, runs that plan, then checks schema validity, value parse, unit lexicon (catalog-limited when the test name matches), catalog match, confidence floors, duplicate catalog hits, and row alignment. A failed check can revise unit spelling or re-read that crop (binarized first on a photo, single-line first on a scan). The budget is 12 steps and 20 seconds. Text-layer rows are not rewritten. The run's plan, steps, checks, retries, and stop reason are stored as a trace on the upload. There is no language model and no network call.
* **Intended Users:**
  * **Patients (`SH-01`):** Importing their own lab reports and reviewing every proposed row beside a cropped image of the source document.
  * **Treating Clinicians (`SH-02`):** Viewing scoped, read-only, patient-shared summaries and redacted source pages.
* **Out-of-Scope & Prohibited Uses:**
  * Clinical diagnosis, risk scoring, triage, prognosis, treatment/dosing recommendations, or characterizing any value as normal, abnormal, healthy, or concerning (`FR-13`, `NFR-07`, `NFR-16`).
  * Automated acceptance of any extracted value into the patient's longitudinal record (`FR-08`, `FR-09`).
  * Training or fine-tuning external or internal models on patient data (`NFR-01`).

---

## 2. Inputs, Outputs & Schema Contracts

* **Inputs:**
  * Single PDF, PNG, or JPEG file up to `25 MB` (`_MAX_UPLOAD_BYTES`) and `40,000,000` pixels (`MAX_RASTER_PIXELS`), rasterized at `150 DPI` by default.
* **Outputs:**
  * A schema-validated `CandidateExtractionResult` (`schemas/candidate_extraction_result_schema_v1.json`) containing:
    * `CandidateExtraction` items with `proposed_analyte_code="UNMAPPED"`, `routing_status="MANDATORY_EXCEPTION_REVIEW"`, `lifecycle_status="CANDIDATE"`, normalized bounding boxes (`[x_min, y_min, x_max, y_max]`), per-field confidences (`analyte`, `value`, `unit`, `region`), `model_identifier`, `model_version`, `prompt_hash`, and `extracted_at`.
    * `ExtractionPageInventory` items bound to `source_page_sha256` with `inventory_status="INCOMPLETE"` until the patient confirms page completeness after reviewing all rows.

---

## 3. Training & Evaluation Data

* **Pretrained Engine Basis:** Uses off-the-shelf Tesseract OCR 5 and PDFium text-layer extraction; no custom neural weights were trained on patient records (`NFR-01`, `NFR-18`).
* **Evaluation Dataset (`samples/`):**
  * Hand-labeled synthetic laboratory reports (`samples/ground_truth.json` generated by `scripts/make_synthetic_reports.py`) representing three fictional laboratories (`Harbor Reference Laboratory`, `St. Brigid Hospital Laboratory`, and a third clinic) across multiple formats, units (`mg/dL`, `mmol/L`, `%`, `mmol/mol`), and synthetic degradation conditions (clean digital PDF, H/L flag columns, simulated scans, and simulated phone photos).
  * **Privacy & Provenance (`NFR-18`):** 100% synthetic data (`Jordan Sample`); zero real patient or third-party Protected Health Information (PHI) was used in development, testing, or evaluation.

---

## 4. Quantitative Evaluation & Benchmark Results

Extraction accuracy and repeatability are evaluated with `scripts/benchmark_extraction.py` on hand-labeled synthetic reports. **Row exact** requires the extracted value, unit, and reference interval to match ground truth at once. **Same-bytes repeatability** is a second extraction of the identical file. **Perturbation agreement** compares ground-truth analytes across simulated scan or photo seeds; two identical misses count as agreement, so that figure is not an accuracy score.

Design targets (NFR-09) are ≥ 98% row exact for machine PDFs and ≥ 90% for scans and photos. A condition under its target is a **FAIL**. This card does not describe that condition as meeting the target.

Measured with Tesseract OCR **5.3.4** on 2026-12-02 (the Ubuntu 24.04 package, which is also what CI installs). The harness calls the extraction agent, which is the upload path. The "before" column is the same command on this build before the agent. Native PDF rows did not change. `docs/benchmark_baseline.md` (2026-11-12, Tesseract 5.5.4) is an earlier run: flagged PDF row exact 11%, scan 74%, photo 0%, flagged scan 11%. Do not cite that file, or an intermediate 44% photo figure, as this table. Image scores move with the OCR build.

| Evaluation Condition | Rows | Row exact before | Row exact with the agent | Repeatability | Verdict |
| :--- | ---: | ---: | ---: | ---: | :--- |
| Native PDF | 9 | 100% (9/9) | **100% (9/9)** | 100% (9/9) | **PASS** (≥ 98%) |
| Native PDF (H/L flag column) | 9 | 100% (9/9) | **100% (9/9)** | 100% (9/9) | **PASS** (≥ 98%) |
| Simulated scan | 27 | 89% (24/27) | **96% (26/27)** | 100% (27/27) | **PASS** (≥ 90%) |
| Simulated scan (H/L flag column) | 27 | 81% (22/27) | **100% (27/27)** | 100% (27/27) | **PASS** (≥ 90%) |
| Simulated phone photo | 27 | 26% (7/27) | **78% (21/27)** | 100% (25/25) | **FAIL** (target ≥ 90%) |

Same-bytes repeatability was exact on every condition, including the photo condition that misses the accuracy target: the second read reproduced the first read's mistakes. Phone-photo perturbation agreement is 16 of 27 analyte pairs (it was 2 of 27 before the agent). The pass/fail rules are unit-tested in `tests/test_labtrail_reliability.py`. The full OCR harness is not a CI gate, because phone photos miss 90% on this Tesseract build and a different build changes the image percentages.

---

## 5. Safety Guardrails & Architectural Controls

Because OCR can produce plausible-looking digit substitutions (on the current run, scan LDL `3.1` read as `31`, and photo LDL `3.1` read as `3.4`; the older `3.1` read as `9.1` is only in `docs/benchmark_baseline.md`), LabTrail enforces structural guardrails around every extraction and share step:

1. **Mandatory Quarantine & Human Review (`FR-08`, `FR-09`, `NFR-06`):**
   * Every extracted line enters with `lifecycle_status="CANDIDATE"` and `routing_status="MANDATORY_EXCEPTION_REVIEW"`.
   * Nothing enters `AcceptedObservation` without an explicit patient `Accept` action (`accept_candidate`), which displays a cropped source-page image beside the editable fields and records `AS_EXTRACTED` vs. `CORRECTED_BY_PATIENT` provenance.
   * Non-numeric values (`<0.5`, `Negative`) and unsupported unit conversions (e.g., `HbA1c` in `mmol/mol`) are retained as `UNCONVERTIBLE_RETAINED` and listed rather than coerced or plotted.
2. **Conservative Analyte & Identification Filtering (`labtrail_workflow.py`):**
   * Fuzzy analyte matching requires an exact first-word match and a `>= 0.03` margin over competing tests so `HDL` and `LDL` (or `Troponin I` and `Troponin T`) are never conflated.
   * Identification/header lines (`name`, `date of birth`, `identifier`, `address`, `contact`, `report date`, `clinician`, `page footer`) are automatically marked `REJECTED` on upload to reduce review fatigue, while remaining visible and one-click restorable (`reopen_page_coverage`).
3. **Fail-Closed Redaction & Post-Mask OCR Verification (`labtrail_redaction.py`, `FR-19`, `FR-20`, `NFR-19`):**
   * Source pages are withheld (`WITHHELD`) unless the patient confirms page line coverage (`COMPLETE`), the raster SHA-256 matches, all bounding boxes meet `region_confidence_threshold` (`0.8`), and the `REDACTED` label fits inside every masked box.
   * `_verify_redacted_page_ocr` re-runs Tesseract OCR on the flattened RGB PNG and fails closed (`OCR_LEAK_DETECTED` or `OCR_VERIFICATION_FAILED`) if any masked text remains readable or any mask label is unreadable.
4. **Zero Clinical Interpretation Check (`labtrail_workflow.py`, `FR-13`, `NFR-07`):**
   * `find_interpretive_language` scans system-generated UI and share text against prohibited interpretive terms (`abnormal`, `elevated`, `risk`, `diagnosis`, `recommend`, `high`, `low`, etc.), enforced in automated UI tests (`test_app_smoke.py`).
5. **Extraction agent does not accept (`labtrail_agent.py`, `FR-08`):**
   * After every tool call the agent sets `lifecycle_status="CANDIDATE"` and `routing_status="MANDATORY_EXCEPTION_REVIEW"`. A tool that returned any other status is overwritten. A revised unit or a re-read row takes the same path.
   * Text-layer characters are not replaced by OCR. A unit spelling change is limited to a unique lexicon match, and to that test's known units when the printed name matches the catalog.
6. **Reliability measurement and traceable review (`labtrail_reliability.py`, `scripts/benchmark_extraction.py`):**
   * The harness repeats each synthetic extraction and compares perturbed scan and photo variants, then prints a pass/fail verdict per condition against the NFR-09 thresholds. A condition under 90% stays **FAIL**. On this build that is the phone-photo condition.
   * In the app, each review row shows the extraction method (`PDF text layer`, `OCR`, `OCR, second pass`, or `OCR, row retry`) and the confidence stored for value, unit, analyte, and region. A check note is added when the agent revised a unit or left a row flagged. Every row still requires an explicit decision. The review page expander **How this report was read** shows the trace.
   * The activity log records the methods used on upload and, when a share is prepared, which pages passed the OCR leak check and which were withheld, with the reason. The region-confidence floor shown in review is the same `0.8` floor `redact_source_page` uses.

---

## 6. Known Limitations & Failure Modes

* **Phone Photo & Skew Degradation:** On Tesseract 5.3.4, with the agent, row exact accuracy is **78% (21/27)** on simulated phone photos (26% or 7/27 without the agent), and perturbation agreement is **59% (16/27)**. The 90% design target is not met. Lines that never parse, and digit substitutions that still parse (`3.1` read as `3.4`), are left for review. Curved pages, heavy shadows, or oblique angles beyond `±5°` can still drop a line.
* **Parsed digit substitutions:** The agent does not replace a value that already parses. On this run, scan seed 3 reads LDL Cholesterol `3.1` as `31` (26/27, still a PASS). That row is left as read, and it still requires patient review.
* **Flag-Column and Plain-Scan Sensitivity:** On Tesseract 5.3.4 with the agent, plain scans are **96% (26/27)** and flagged scans are **100% (27/27)**. Without the agent those were 89% (24/27) and 81% (22/27). OCR build changes image scores; the verdict reports the build that produced them.
* **Unparsed Lines & Ratios:** Lines without both a numeric/censored value and a unit (such as unit-less ratios like `LDL / HDL 1.65` or text-only findings) are grouped under non-result lines rather than parsed automatically.
* **Unseen Text on Scans:** The second pass recovers many lines the whole-page pass skips. Ink that still yields no line above the recovery confidence floor (`70`) stays out of the inventory, and a recovered box too small for the `REDACTED` label withholds the page. Patient page-coverage confirmation before sharing remains the safeguard.
* **Non-Text Graphics:** Barcodes, QR codes, and handwritten signatures are not detected as text lines and are not masked by text-row redaction.

---

## 7. Verification Evidence (Command Outputs & Logs)

Commands run from the repository root on 2026-12-02 with Tesseract 5.3.4. Progress lines from the harness go to stderr and are not part of the report below.

### 7.1 Automated Test Suite (`python3 -m pytest -q`)

CI runs this same command. The reliability verdict tests and the extraction-agent tests are included. The OCR harness is not a CI job.

```text
$ python3 -m pytest -q
305 passed, 3 skipped in 52.29s
```

That log is the PR #3 body (2026-12-02), not the current total. Later pull requests added tests. This card was not refreshed with a new pytest run. CI on `main` after PR #10 (Actions run 46) succeeded; the summary line was not copied here. Do not quote 305 as the current count. `docs/implementation.md` §7 records the same limit.

### 7.2 Extraction reliability harness (`python3 scripts/benchmark_extraction.py`)

Exit code 0. Native-PDF gates and same-bytes repeatability held. Scans and flagged scans **PASS** the 90% target. Phone photos stay **FAIL**. The command writes the full stdout, including every remaining miss, to `docs/benchmark_results.md`. Verdict table from that file:

```text
| Condition | Design target | Row exact | Same-bytes repeatability | Perturbation agreement | Verdict |
| pdf | 98% | 100% (9/9) | 100% (9/9) | n/a | PASS |
| pdf-flagged | 98% | 100% (9/9) | 100% (9/9) | n/a | PASS |
| scan | 90% | 96% (26/27) | 100% (27/27) | 93% (25/27) | PASS |
| photo | 90% | 78% (21/27) | 100% (25/25) | 59% (16/27) | FAIL |
| scan-flagged | 90% | 100% (27/27) | 100% (27/27) | 100% (27/27) | PASS |
```

Before the agent, on this same Tesseract 5.3.4 build: scan 89% (24/27) FAIL, photo 26% (7/27) FAIL, scan-flagged 81% (22/27) FAIL. Native PDFs were 100% (9/9) PASS both times.
