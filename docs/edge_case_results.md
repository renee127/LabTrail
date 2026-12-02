# Synthetic edge-case extraction results

Generated 2026-12-02 by `scripts/benchmark_edge_cases.py` with Tesseract 5.3.4.

Each file is one synthetic report. The scored read is `labtrail_agent.run_extraction_agent`, the same call the upload page uses. Identification lines are then rejected the way that page rejects them before review. Ground truth is the text printed on the page (`samples/edge_cases/ground_truth.json`), not a reading the parser was adjusted to produce. The parser was not changed for this set.

A row is **exact** when analyte, value, unit, reference range, and flag all match. **Read correctly** means every printed result row is exact, no extra result row is left for review, and the suggested laboratory, patient name, and collection date match. **Partial** means at least one printed result was found, but a field, an extra row, or a suggestion does not match. **Fails** means none of the printed result rows were found as result rows. A date or name that is printed and left blank is partial.

**20 read correctly, 12 partial, 1 fails** (33 files).

This table is one extraction per file. It does not re-run the five render conditions or the repeatability check in `docs/benchmark_results.md`. Image files have no text layer, so another Tesseract build can move those rows.

| Case | File | What it demonstrates | Rows | Exact | Missed | Extra | Metadata | Verdict |
|---|---|---|---:|---:|---:|---:|---|---|
| Flag column | `edge_flags_columns.pdf` | H, L, *, HH, and LL printed between the value and the unit. | 5 | 5 | 0 | 0 | match | **read correctly** |
| Flag column after the range | `edge_flags_trailing.pdf` | H, L, *, HH, and LL printed after the reference range. | 5 | 0 | 0 | 0 | match | **partial** |
| No flag column | `edge_no_flags.pdf` | A short panel with values, units, and ranges, and no flag column. | 3 | 3 | 0 | 0 | match | **read correctly** |
| Reference range formats | `edge_reference_formats.pdf` | Ranges as a-b, an en dash, <x, >x, ≤, ≥, words, and one missing range. | 9 | 7 | 0 | 0 | match | **partial** |
| Qualitative results | `edge_qualitative.pdf` | Results printed as Positive, Negative, Reactive, Nonreactive, Not detected, and Trace. | 6 | 0 | 6 | 0 | match | **fails** |
| Less-than and greater-than values | `edge_inequalities.pdf` | Values printed with a leading sign, such as <0.01, <0.5, and >1000. | 4 | 4 | 0 | 0 | match | **read correctly** |
| Unit spellings, Pine Station | `edge_units_pine.pdf` | Glucose in mg/dL, iron in µg/dL, platelets in K/uL, and ALT in U/L. | 4 | 4 | 0 | 0 | match | **read correctly** |
| Unit spellings, Cedar Bench | `edge_units_cedar.pdf` | The same four tests in mmol/L, mcg/dL, 10^3/uL, and IU/L. | 4 | 3 | 1 | 0 | match | **partial** |
| Test names, North Ferry | `edge_aliases_north.pdf` | Glucose, Hemoglobin A1c, LDL Cholesterol, Thyroid Stimulating Hormone, and Hemoglobin. | 5 | 5 | 0 | 0 | match | **read correctly** |
| Test names, South Ferry | `edge_aliases_south.pdf` | The same five tests as Fasting Glucose, A1c, LDL-C, TSH, and HGB. | 5 | 5 | 0 | 0 | match | **read correctly** |
| Table continued on page 2 | `edge_multipage.pdf` | A result table that starts on page 1 and continues on page 2. | 8 | 8 | 0 | 0 | match | **read correctly** |
| Two columns on one baseline | `edge_two_column.pdf` | Two result tables side by side, each pair sharing a baseline. | 6 | 3 | 3 | 0 | match | **partial** |
| Wrapped rows | `edge_wrapped.pdf` | Some test names, values, and ranges are split onto their own lines. | 3 | 1 | 1 | 0 | match | **partial** |
| Repeated glucose row | `edge_duplicate_repeat.pdf` | Glucose is printed twice on one report, as a same-day repeat. | 2 | 2 | 0 | 0 | match | **read correctly** |
| Tests that are not in the catalog | `edge_unknown_tests.pdf` | Homocysteine, methylmalonic acid, and lead whole blood are not catalog names. | 3 | 3 | 0 | 0 | match | **read correctly** |
| Amended copy | `edge_amended.pdf` | An amended report that also prints the superseded glucose value in a sentence. | 1 | 1 | 0 | 1 | match | **partial** |
| Long result list | `edge_long_panel.pdf` | One native-text page with 28 result rows. | 28 | 28 | 0 | 0 | match | **read correctly** |
| Page with no results | `edge_empty_page.pdf` | A header, a line that says this page lists no results, and a page footer. | 0 | 0 | 0 | 0 | match | **read correctly** |
| Superscripts and Greek letters | `edge_special_units.pdf` | Units with µ, μ, µg, superscripts, a multiplication sign, and m². | 7 | 4 | 2 | 0 | match | **partial** |
| ISO collection date | `edge_date_iso.pdf` | Collection date printed as 2026-04-02. | 1 | 1 | 0 | 0 | match | **read correctly** |
| Month-name collection date | `edge_date_month_name.pdf` | Collection date printed as March 17, 2026. | 1 | 1 | 0 | 0 | match | **read correctly** |
| Day-month-year collection date | `edge_date_dmy.pdf` | Collection date printed as 17/04/2026. | 1 | 1 | 0 | 0 | match | **read correctly** |
| Ambiguous numeric collection date | `edge_date_ambiguous.pdf` | Collection date printed as 05/06/2026, which could be read in either order. | 1 | 1 | 0 | 0 | gap | **partial** |
| No collection date | `edge_date_missing.pdf` | A result row and a patient line, with no collection date printed. | 1 | 1 | 0 | 0 | match | **read correctly** |
| Formal header labels | `edge_header_formal.pdf` | Patient Name, MRN, accession, and DOB labels on one synthetic header. | 1 | 1 | 0 | 0 | gap | **partial** |
| Name under a different label | `edge_header_specimen_for.pdf` | The name sits after 'Specimen for:', beside an ID that is not labeled MRN. | 1 | 1 | 0 | 0 | gap | **partial** |
| Native text plus a scanned page | `edge_mixed_native_scan.pdf` | Page 1 is native text. Page 2 is a skewed, noisy scan of the rest of the table. | 8 | 8 | 0 | 0 | match | **read correctly** |
| Native text plus a scanned page | `edge_mixed_scan_page.jpg` | The scanned continuation page on its own. | 4 | 4 | 0 | 0 | match | **read correctly** |
| Phone-photo style page | `edge_phone_photo.jpg` | A rotated, shaded, noisy photo of a four-row panel, as a JPEG and as an image-only PDF. | 4 | 2 | 2 | 1 | match | **partial** |
| Phone-photo style page | `edge_phone_photo.pdf` | A rotated, shaded, noisy photo of a four-row panel, as a JPEG and as an image-only PDF. | 4 | 1 | 2 | 2 | gap | **partial** |
| Noisy flatbed scan | `edge_flatbed_scan.jpg` | A skewed, blurry, noisy grayscale scan of a four-row panel. | 4 | 4 | 0 | 0 | match | **read correctly** |
| Pen-style margin note | `edge_handwritten_margin.pdf` | A typed table plus a jittered pen-style note in the margin, as a PDF and as a PNG. | 3 | 3 | 0 | 0 | match | **read correctly** |
| Pen-style margin note | `edge_handwritten_margin.png` | A typed table plus a jittered pen-style note in the margin, as a PDF and as a PNG. | 3 | 3 | 0 | 0 | match | **read correctly** |

## Per-case detail

### Flag column — `edge_flags_columns.pdf` — read correctly

Flags sit in the column the line parser already accepts: after the value and before the unit.

Agent stop `checks_passed`, rows flagged 0, rows revised 0.

All 5 printed result rows matched.

### Flag column after the range — `edge_flags_trailing.pdf` — partial

The flag is the last column. The line parser keeps a flag only when it sits between the value and the unit, or directly after the unit and before the range.

Agent stop `checks_passed`, rows flagged 0, rows revised 0.

| Analyte | Result | Expected | Actual |
|---|---|---|---|
| Glucose | flag | 104 mg/dL range 70-99 flag H | 104 mg/dL range 70-99 flag — |
| Potassium | flag | 3.2 mmol/L range 3.5-5.1 flag L | 3.2 mmol/L range 3.5-5.1 flag — |
| LDL Cholesterol | flag | 131 mg/dL range <100 flag * | 131 mg/dL range <100 flag — |
| Sodium | flag | 128 mmol/L range 135-145 flag LL | 128 mmol/L range 135-145 flag — |
| Hemoglobin | flag | 17.8 g/dL range 12.0-16.0 flag HH | 17.8 g/dL range 12.0-16.0 flag — |

### No flag column — `edge_no_flags.pdf` — read correctly

Nothing on the row is a flag glyph. Empty flags are the printed state.

Agent stop `checks_passed`, rows flagged 0, rows revised 0.

All 3 printed result rows matched.

### Reference range formats — `edge_reference_formats.pdf` — partial

A hyphen, an en dash, and a one-sided <, >, ≤, or ≥ bound are in the range pattern. A range written with the word 'to', or as words only, is not. A missing range stays empty.

Agent stop `checks_passed`, rows flagged 0, rows revised 0.

| Analyte | Result | Expected | Actual |
|---|---|---|---|
| Sodium | reference_interval | 140 mmol/L range 135 to 145 flag — | 140 mmol/L range — flag — |
| Calcium | reference_interval | 9.4 mg/dL range See comment flag — | 9.4 mg/dL range — flag — |

### Qualitative results — `edge_qualitative.pdf` — fails

The line parser accepts a numeric value only. A word in the result column does not become a value.

Agent stop `checks_passed`, rows flagged 0, rows revised 0.

| Analyte | Result | Expected | Actual |
|---|---|---|---|
| HIV Antigen/Antibody Screen | missed | Negative range Negative flag — | — |
| Hepatitis B Surface Antigen | missed | Reactive range Nonreactive flag — | — |
| hCG (Pregnancy Qualitative) | missed | Positive range Negative flag — | — |
| COVID-19 PCR | missed | Not detected range Not detected flag — | — |
| Urine Protein | missed | Trace range Negative flag — | — |
| RPR (Syphilis) | missed | Nonreactive range Nonreactive flag — | — |

Printed line kept without a value and unit:
- “HIV Antigen/Antibody Screen Negative Negative”
- “Hepatitis B Surface Antigen Reactive Nonreactive”
- “hCG (Pregnancy Qualitative) Positive Negative”
- “COVID-19 PCR Not detected Not detected”
- “Urine Protein Trace Negative”
- “RPR (Syphilis) Nonreactive Nonreactive”

### Less-than and greater-than values — `edge_inequalities.pdf` — read correctly

A leading <, >, ≤, or ≥ on the value is part of the value pattern and is kept verbatim.

Agent stop `checks_passed`, rows flagged 0, rows revised 0.

All 4 printed result rows matched.

### Unit spellings, Pine Station — `edge_units_pine.pdf` — read correctly

These unit tokens all match the unit pattern (a letter or µ followed by unit characters).

Agent stop `checks_passed`, rows flagged 2, rows revised 0.

All 4 printed result rows matched.

### Unit spellings, Cedar Bench — `edge_units_cedar.pdf` — partial

mmol/L, mcg/dL, and IU/L match the unit pattern. 10^3/uL starts with a digit, so the unit pattern does not accept that token and the row does not parse.

Agent stop `checks_passed`, rows flagged 2, rows revised 0.

| Analyte | Result | Expected | Actual |
|---|---|---|---|
| Platelet Count | missed | 210 10^3/uL range 150-400 flag — | — |

Printed line kept without a value and unit:
- “Platelet Count 210 10^3/uL 150-400”

### Test names, North Ferry — `edge_aliases_north.pdf` — read correctly

These are catalog names or existing aliases. The south report prints other names for the same codes.

Agent stop `checks_passed`, rows flagged 1, rows revised 0.

All 5 printed result rows matched.

### Test names, South Ferry — `edge_aliases_south.pdf` — read correctly

Each printed name is an existing alias for the same catalog code as the north report.

Agent stop `checks_passed`, rows flagged 1, rows revised 0.

All 5 printed result rows matched.

### Table continued on page 2 — `edge_multipage.pdf` — read correctly

Each result is a complete line. Page 2 is still native text, with a continuation line at the top.

Agent stop `checks_passed`, rows flagged 2, rows revised 0.

All 8 printed result rows matched.

Parsed as a result, then rejected as an identification line before review:
- “Page 1 of”
- “Page 2 of”

### Two columns on one baseline — `edge_two_column.pdf` — partial

PDF text on one baseline becomes one line. A wide gap is split only when the text after it looks like a 'Label:' field, so the right-hand result is appended to the left-hand line.

Agent stop `checks_passed`, rows flagged 0, rows revised 0.

| Analyte | Result | Expected | Actual |
|---|---|---|---|
| Sodium | missed | 140 mmol/L range 135-145 flag — | — |
| Creatinine | missed | 0.9 mg/dL range 0.6-1.3 flag — | — |
| LDL Cholesterol | missed | 98 mg/dL range <100 flag — | — |

### Wrapped rows — `edge_wrapped.pdf` — partial

A result line has to contain the name, a numeric value, and a unit. A name alone, a value line with no letters, or a range on the next line does not reassemble.

Agent stop `checks_passed`, rows flagged 0, rows revised 0.

| Analyte | Result | Expected | Actual |
|---|---|---|---|
| Hemoglobin A1c | missed | 6.1 % range 4.0-5.6 flag — | — |
| LDL Cholesterol | reference_interval | 131 mg/dL range <100 flag — | 131 mg/dL range — flag — |

Printed line kept without a value and unit:
- “Hemoglobin A1c”

### Repeated glucose row — `edge_duplicate_repeat.pdf` — read correctly

Both printed rows are results. A note under the table has no value and unit.

Agent stop `checks_passed`, rows flagged 2, rows revised 0.

All 2 printed result rows matched.

Printed line kept without a value and unit:
- “Note: the second Glucose row is a same-day repeat.”

### Tests that are not in the catalog — `edge_unknown_tests.pdf` — read correctly

The rows are ordinary numeric lines. None of the printed names is in the test catalog, so no code is suggested.

Agent stop `checks_passed`, rows flagged 3, rows revised 0.

All 3 printed result rows matched.

Catalog: Homocysteine → unmapped, Methylmalonic Acid → unmapped, Lead Whole Blood → unmapped.

### Amended copy — `edge_amended.pdf` — partial

The table row is the replacement value. The sentence under it also contains a number and a unit, so the line parser treats that sentence as another result row.

Agent stop `checks_passed`, rows flagged 1, rows revised 0.

All 1 printed result row matched.

Extra result rows left for review:
- “Previously reported Glucose 104 mg/dL”

### Long result list — `edge_long_panel.pdf` — read correctly

Every row is a single complete line in catalog naming, so length alone is the variation.

Agent stop `checks_passed`, rows flagged 4, rows revised 0.

All 28 printed result rows matched.

### Page with no results — `edge_empty_page.pdf` — read correctly

There is no result row. The footer 'Page 1 of 1' can parse as a value and a unit, and the identification rule then rejects it as a page footer before review.

Agent stop `checks_passed`, rows flagged 1, rows revised 0.

No result rows are printed on this page.

Parsed as a result, then rejected as an identification line before review:
- “Page 1 of”

### Superscripts and Greek letters — `edge_special_units.pdf` — partial

µ, μ, and µg are allowed at the start of a unit. A unit that starts with ×, or a unit split by a space before m², does not stay one token.

Agent stop `checks_passed`, rows flagged 4, rows revised 0.

| Analyte | Result | Expected | Actual |
|---|---|---|---|
| White Blood Cell Count | missed | 7.2 ×10³/µL range 4.0-11.0 flag — | — |
| Red Blood Cell Count | missed | 4.70 ×10⁶/µL range 4.2-5.8 flag — | — |
| Estimated GFR | unit, reference_interval | 90 mL/min/1.73 m² range ≥60 flag — | 90 mL/min/1.73 range — flag — |

Printed line kept without a value and unit:
- “White Blood Cell Count 7.2 ×10³/µL 4.0-11.0”
- “Red Blood Cell Count 4.70 ×10⁶/µL 4.2-5.8”

Catalog: Estimated GFR → unmapped.

### ISO collection date — `edge_date_iso.pdf` — read correctly

The collection line is a form the date suggester accepts, and it is not split into a value and a unit.

Agent stop `checks_passed`, rows flagged 0, rows revised 0.

All 1 printed result row matched.

### Month-name collection date — `edge_date_month_name.pdf` — read correctly

The collection line is a form the date suggester accepts, and it is not split into a value and a unit.

Agent stop `checks_passed`, rows flagged 0, rows revised 0.

All 1 printed result row matched.

### Day-month-year collection date — `edge_date_dmy.pdf` — read correctly

The collection line is a form the date suggester accepts, and it is not split into a value and a unit.

Agent stop `checks_passed`, rows flagged 0, rows revised 0.

All 1 printed result row matched.

### Ambiguous numeric collection date — `edge_date_ambiguous.pdf` — partial

Day and month are both 12 or under, so 05/06/2026 is left for the patient to enter.

Agent stop `checks_passed`, rows flagged 0, rows revised 0.

Metadata:
- printed date “05/06/2026” was not suggested

All 1 printed result row matched.

### No collection date — `edge_date_missing.pdf` — read correctly

There is no collection line, so the suggestion stays empty.

Agent stop `checks_passed`, rows flagged 0, rows revised 0.

All 1 printed result row matched.

### Formal header labels — `edge_header_formal.pdf` — partial

Patient Name is a label the suggester accepts. MRN, accession, and DOB are identification lines. Collected: 02 Apr 2026 is split into a value and the month name, so the year drops off and no date is suggested.

Agent stop `checks_passed`, rows flagged 2, rows revised 0.

Metadata:
- printed date “02 Apr 2026” was not suggested

All 1 printed result row matched.

Parsed as a result, then rejected as an identification line before review:
- “DOB: 15 Mar”
- “Collected: 02 Apr”

### Name under a different label — `edge_header_specimen_for.pdf` — partial

The name suggester looks for Patient, Name, or a salutation. 'Specimen for:' is none of those.

Agent stop `checks_passed`, rows flagged 0, rows revised 0.

Metadata:
- printed name “Demo Patient Zero” was not suggested

All 1 printed result row matched.

### Native text plus a scanned page — `edge_mixed_native_scan.pdf` — read correctly

Page 1 is a text layer. Page 2 is an embedded JPEG with no text layer, so that page is OCR. The JPEG is that scanned page by itself.

Agent stop `checks_passed`, rows flagged 1, rows revised 1.

All 8 printed result rows matched.

### Native text plus a scanned page — `edge_mixed_scan_page.jpg` — read correctly

Page 1 is a text layer. Page 2 is an embedded JPEG with no text layer, so that page is OCR. The JPEG is that scanned page by itself.

Agent stop `checks_passed`, rows flagged 0, rows revised 0.

All 4 printed result rows matched.

### Phone-photo style page — `edge_phone_photo.jpg` — partial

The JPEG and the PDF contain the same degraded picture and no text layer. Deskew, lighting correction, and OCR are the only read. Seed 20260305.

Agent stop `no_further_tools`, rows flagged 4, rows revised 1.

| Analyte | Result | Expected | Actual |
|---|---|---|---|
| Hemoglobin A1c | missed | 5.8 % range 4.0-5.6 flag — | — |
| TSH | missed | 1.8 uIU/mL range 0.40-4.50 flag — | — |

Extra result rows left for review:
- “Hemogiobin Aic 5.8 % 40-56”

Printed line kept without a value and unit:
- “TSH 1.8 ulUimi, 0.46-4.50”

### Phone-photo style page — `edge_phone_photo.pdf` — partial

The JPEG and the PDF contain the same degraded picture and no text layer. Deskew, lighting correction, and OCR are the only read. Seed 20260305.

Agent stop `no_further_tools`, rows flagged 7, rows revised 2.

Metadata:
- lab suggested “nee eT EE TT esr asia a Ua aaa a %”, printed “Glassworks Community Lab”
- name suggested “Riley Synthetic q”, expected “Riley Synthetic”

| Analyte | Result | Expected | Actual |
|---|---|---|---|
| Glucose | unit | 110 mg/dL range 70-99 flag — | 110 mgt range 70-99 flag — |
| Hemoglobin A1c | missed | 5.8 % range 4.0-5.6 flag — | — |
| TSH | missed | 1.8 uIU/mL range 0.40-4.50 flag — | — |

Extra result rows left for review:
- “Hemoglobin Atc 58 % 40-56”
- “LDL Cholestero! 118 mg/dL <100”

Printed line kept without a value and unit:
- “Glucose 110 70-99”
- “TSH 18 0.40-4.50”

### Noisy flatbed scan — `edge_flatbed_scan.jpg` — read correctly

Simulated flatbed scan. No text layer. Seed 20260307.

Agent stop `checks_passed`, rows flagged 0, rows revised 0.

All 4 printed result rows matched.

### Pen-style margin note — `edge_handwritten_margin.pdf` — read correctly

The table is PDF text. The note is an image of jittered letters, not text, reading 'repeat copy — synthetic'. The PNG is a raster of the whole page, so both the table and the note go through OCR.

Agent stop `checks_passed`, rows flagged 0, rows revised 0.

All 3 printed result rows matched.

The pen note was not recovered as a text line on this run. The typed result rows were still read.

### Pen-style margin note — `edge_handwritten_margin.png` — read correctly

The table is PDF text. The note is an image of jittered letters, not text, reading 'repeat copy — synthetic'. The PNG is a raster of the whole page, so both the table and the note go through OCR.

Agent stop `checks_passed`, rows flagged 0, rows revised 0.

All 3 printed result rows matched.

The pen note was not recovered as a text line on this run. The typed result rows were still read.

## Known limitations

These are properties of the current reader. The edge-case files were written to show them. The reader was not changed so that a case would pass.

- **Flag column after the range** (`edge_flags_trailing.pdf`, partial): The flag is the last column. The line parser keeps a flag only when it sits between the value and the unit, or directly after the unit and before the range.
- **Reference range formats** (`edge_reference_formats.pdf`, partial): A hyphen, an en dash, and a one-sided <, >, ≤, or ≥ bound are in the range pattern. A range written with the word 'to', or as words only, is not. A missing range stays empty.
- **Qualitative results** (`edge_qualitative.pdf`, fails): The line parser accepts a numeric value only. A word in the result column does not become a value.
- **Unit spellings, Cedar Bench** (`edge_units_cedar.pdf`, partial): mmol/L, mcg/dL, and IU/L match the unit pattern. 10^3/uL starts with a digit, so the unit pattern does not accept that token and the row does not parse.
- **Two columns on one baseline** (`edge_two_column.pdf`, partial): PDF text on one baseline becomes one line. A wide gap is split only when the text after it looks like a 'Label:' field, so the right-hand result is appended to the left-hand line.
- **Wrapped rows** (`edge_wrapped.pdf`, partial): A result line has to contain the name, a numeric value, and a unit. A name alone, a value line with no letters, or a range on the next line does not reassemble.
- **Amended copy** (`edge_amended.pdf`, partial): The table row is the replacement value. The sentence under it also contains a number and a unit, so the line parser treats that sentence as another result row.
- **Superscripts and Greek letters** (`edge_special_units.pdf`, partial): µ, μ, and µg are allowed at the start of a unit. A unit that starts with ×, or a unit split by a space before m², does not stay one token.
- **Ambiguous numeric collection date** (`edge_date_ambiguous.pdf`, partial): Day and month are both 12 or under, so 05/06/2026 is left for the patient to enter.
- **Formal header labels** (`edge_header_formal.pdf`, partial): Patient Name is a label the suggester accepts. MRN, accession, and DOB are identification lines. Collected: 02 Apr 2026 is split into a value and the month name, so the year drops off and no date is suggested.
- **Name under a different label** (`edge_header_specimen_for.pdf`, partial): The name suggester looks for Patient, Name, or a salutation. 'Specimen for:' is none of those.
- **Phone-photo style page** (`edge_phone_photo.jpg`, partial): The JPEG and the PDF contain the same degraded picture and no text layer. Deskew, lighting correction, and OCR are the only read. Seed 20260305.
- **Phone-photo style page** (`edge_phone_photo.pdf`, partial): The JPEG and the PDF contain the same degraded picture and no text layer. Deskew, lighting correction, and OCR are the only read. Seed 20260305.

Every value stays tied to the source crop, and none of these rows enters a record until a person reviews it.
