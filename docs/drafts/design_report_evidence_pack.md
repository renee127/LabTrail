# Design report evidence pack

> Finish list, with current line numbers: [HOW_TO_FINISH.md](HOW_TO_FINISH.md) and [STUDENT_TODO.md](STUDENT_TODO.md). Line numbers below are from before CL-42. Do not paste this file into the report.

Working notes for `docs/labtrail_solution_design_report_a2_updated.md`. Do not paste these bullets into the report. Documentation Quality (30) marks unedited GenAI prose down. Number tables below are data and may be copied.

Checked against commit `7228174` (main after PR #9). The report file is 1104 lines, dated **11/13/26**, course line **CEN 5035**. The final-project brief is **CEN 4010** and is marked work in progress.

Sibling file `docs/labtrail_solution_design_report_111326_updated.md` was **not** updated in PR #8. Its FR-22 row still says "separate out-of-band second factor." If the PDF is built from the wrong file, the same-channel revision disappears. `docs/README.md` points graders at the `a2_updated` file.

`docs/implementation.md` is the source for what runs. `docs/drafts/prototype_section_outline.md` is older (237 tests, photo 44%, second OCR listed as future). Do not copy it.

Line numbers below are the `a2_updated` file.

---

## Only you can do these

- Stakeholder interview or discovery session. Problem Reality (20) wants a real stakeholder, not only a student scenario. §2.1 is written as clinical and family experience. Only you can say who you spoke to, what they do today, and what you changed because of it.
- The narrative. Every heading below ends in a prompt. Write that paragraph yourself. This file is evidence and questions.
- Demo video or live path, and the presentation (problem, stakeholder value, architecture, AI help, validation, limits, next steps). The README links one GitHub video. This session did not play it. Confirm it shows bulk confirm, the Outbox, and the vault form.
- Deadline, course number, and rubric. The brief says it can change until official release. The report header still says CEN 5035 and 11/13/26.
- Anything you tried that is not in the repo (a real-format report, a classmate walking the share). Do not invent that evidence from this file.
- Which design claims you still stand behind as the *planned* system, versus what the prototype actually does. The report currently reads as one system.

---

## Index — largest mismatches

1. §1.3 and §3.5 still assign classification and extraction to generative AI. The upload path is Tesseract, the PDF text layer, a deterministic line parser, and `run_extraction_agent` with no language model.
2. Figure 3 labels CMP-13 "Candidate Row Extractor (VLM/OCR)" inside an ephemeral Z4 worker. Upload never leaves the Streamlit process.
3. Appendix B.2 still says the prototype and the labeled benchmark are not done. Both exist. Phone photos fail the 90% target on the current run.
4. Figure 5 has only per-candidate accept or reject. The UI also has **Confirm all reports** and **Review all and confirm all labs**, each behind a checkbox and the same refuse rules.
5. Component, increment, and traceability tables do not name the second OCR pass, the extraction agent, the reliability harness, or `labtrail_delivery.py`.
6. FR-22, DR-03, CL-41, SC-04, and parts of Figure 7 were updated for email or SMS of the link and the code together. CL-10, CL-22, IF-05, Figure 6, exception rows 29–30, and Increment 3 still say out-of-band 2FA. OQ-09 and Figure 7 still decrypt in the browser from a URL fragment. The app uses `?share=&k=` and an Outbox when no provider is configured.
7. NFR-08 requires a generative model id and a prompt hash. Code stores engine names. `prompt_hash` is SHA-256 of empty bytes.
8. Exception row 14 withholds a region under confidence 0.85. The code floor is 0.80.
9. DR-01 selects a server extraction worker and rejects a client vision model. The prototype uses neither. It runs local OCR.
10. There is no planned-versus-built section. Header date is still the 11/13/26 cryptography revision. Course line does not match the CEN 4010 brief.

---

## Benchmark tables (copy allowed)

Source: `docs/benchmark_results.md`, generated 2026-12-02 by `scripts/benchmark_extraction.py`, Tesseract 5.3.4. The scored call is `labtrail_agent.run_extraction_agent`. Row exact means value, unit, and reference range match `samples/ground_truth.json`. This session did not re-run the harness (Tesseract and pytest were not installed).

Design targets: native PDF ≥ 98%, scans and photos ≥ 90% (NFR-09). **4 passed, 1 failed.** Failed: `photo` 78% (21/27) vs 90%. Command exits 0 when native-PDF row exact and same-bytes repeatability hold. `--strict` also fails the process on the photo miss.

| Condition | Rows | Row exact | Repeatability | Perturbation agreement | Extra rows | Metadata | Verdict |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- |
| `pdf` Native PDF, 4-column | 9 | 100% (9/9) | 100% (9/9) | n/a | 0 | 100% | PASS |
| `pdf-flagged` Native PDF, flag column | 9 | 100% (9/9) | 100% (9/9) | n/a | 0 | 100% | PASS |
| `scan` Simulated scan | 27 | 96% (26/27) | 100% (27/27) | 93% (25/27) | 0 | 100% | PASS |
| `scan-flagged` Simulated scan, flag column | 27 | 100% (27/27) | 100% (27/27) | 100% (27/27) | 0 | 100% | PASS |
| `photo` Simulated phone photo | 27 | 78% (21/27) | 100% (25/25) | 59% (16/27) | 3 | 81% | FAIL |

Agent activity on the first extraction of each rendered file (`docs/benchmark_results.md`, Extraction agent):

| Condition | Documents | Retry attempts | Rows revised | Rows flagged | Stop reasons |
| :--- | ---: | ---: | ---: | ---: | :--- |
| `pdf` | 3 | 0 | 0 | 0 | checks_passed 3 |
| `pdf-flagged` | 3 | 0 | 0 | 0 | checks_passed 3 |
| `scan` | 9 | 2 | 2 | 3 | checks_passed 9 |
| `photo` | 9 | 18 | 17 | 26 | checks_passed 7, no_further_tools 2 |
| `scan-flagged` | 9 | 5 | 5 | 6 | checks_passed 9 |

Before the agent, same Tesseract 5.3.4 build (README and `docs/agent_traces/README.md`, not a separate results file): scan 89% (24/27), flagged scan 81% (22/27), photo 26% (7/27), both native PDFs 100%.

Current misses:

- scan/st/seed3: LDL Cholesterol expected 3.1, got 31 (parses, so the agent keeps it)
- photo/harbor/seed2: LDL not a result row; OCR `LDL. Cholesterol`
- photo/harbor/seed3: Glucose not a result row; OCR `Glucose to4 ma/dt. 70-99`
- photo/st/seed2: LDL not a result row; OCR `LDL. Cholesterol`
- photo/st/seed3: LDL expected 3.1, got 3.4
- photo/coastal/seed2: LDL not a result row; OCR `LDL. Cholesterot`
- photo/coastal/seed3: Hemoglobin A1c not a result row; OCR `Hemoglobin Atc a4 mmol/mol 20-38`

Not current: `docs/benchmark_baseline.md` (2026-11-12, Tesseract 5.5.4) has flagged PDF 11%, scan 74%, photo 0%, flagged scan 11%, and a 3.1 → 9.1 miss. Model card §5 still uses 3.1 → 9.1 as an illustration. Model card §7.1 still prints `305 passed`.

Edge-case set, source `docs/edge_case_results.md`, same date and Tesseract build, command `scripts/benchmark_edge_cases.py` (also `scripts/benchmark_extraction.py --edge-cases`). Exact means analyte, value, unit, reference range, and flag. **20 read correctly, 12 partial, 1 fails.** 33 files, 30 cases. Not a pass/fail gate. Parser was not changed to make a case pass.

| Case | File | Rows | Exact | Missed | Extra | Metadata | Verdict |
| :--- | :--- | ---: | ---: | ---: | ---: | :--- | :--- |
| Flag column | `edge_flags_columns.pdf` | 5 | 5 | 0 | 0 | match | read correctly |
| Flag column after the range | `edge_flags_trailing.pdf` | 5 | 0 | 0 | 0 | match | partial |
| No flag column | `edge_no_flags.pdf` | 3 | 3 | 0 | 0 | match | read correctly |
| Reference range formats | `edge_reference_formats.pdf` | 9 | 7 | 0 | 0 | match | partial |
| Qualitative results | `edge_qualitative.pdf` | 6 | 0 | 6 | 0 | match | fails |
| Less-than / greater-than values | `edge_inequalities.pdf` | 4 | 4 | 0 | 0 | match | read correctly |
| Units, Pine Station | `edge_units_pine.pdf` | 4 | 4 | 0 | 0 | match | read correctly |
| Units, Cedar Bench | `edge_units_cedar.pdf` | 4 | 3 | 1 | 0 | match | partial |
| Aliases, North Ferry | `edge_aliases_north.pdf` | 5 | 5 | 0 | 0 | match | read correctly |
| Aliases, South Ferry | `edge_aliases_south.pdf` | 5 | 5 | 0 | 0 | match | read correctly |
| Table continued on page 2 | `edge_multipage.pdf` | 8 | 8 | 0 | 0 | match | read correctly |
| Two columns on one baseline | `edge_two_column.pdf` | 6 | 3 | 3 | 0 | match | partial |
| Wrapped rows | `edge_wrapped.pdf` | 3 | 1 | 1 | 0 | match | partial |
| Repeated glucose row | `edge_duplicate_repeat.pdf` | 2 | 2 | 0 | 0 | match | read correctly |
| Tests not in the catalog | `edge_unknown_tests.pdf` | 3 | 3 | 0 | 0 | match | read correctly |
| Amended copy | `edge_amended.pdf` | 1 | 1 | 0 | 1 | match | partial |
| Long result list | `edge_long_panel.pdf` | 28 | 28 | 0 | 0 | match | read correctly |
| Page with no results | `edge_empty_page.pdf` | 0 | 0 | 0 | 0 | match | read correctly |
| Superscripts and Greek letters | `edge_special_units.pdf` | 7 | 4 | 2 | 0 | match | partial |
| ISO collection date | `edge_date_iso.pdf` | 1 | 1 | 0 | 0 | match | read correctly |
| Month-name collection date | `edge_date_month_name.pdf` | 1 | 1 | 0 | 0 | match | read correctly |
| Day-month-year collection date | `edge_date_dmy.pdf` | 1 | 1 | 0 | 0 | match | read correctly |
| Ambiguous numeric date | `edge_date_ambiguous.pdf` | 1 | 1 | 0 | 0 | gap | partial |
| No collection date | `edge_date_missing.pdf` | 1 | 1 | 0 | 0 | match | read correctly |
| Formal header labels | `edge_header_formal.pdf` | 1 | 1 | 0 | 0 | gap | partial |
| Name under a different label | `edge_header_specimen_for.pdf` | 1 | 1 | 0 | 0 | gap | partial |
| Native text plus a scanned page | `edge_mixed_native_scan.pdf` | 8 | 8 | 0 | 0 | match | read correctly |
| Scanned continuation alone | `edge_mixed_scan_page.jpg` | 4 | 4 | 0 | 0 | match | read correctly |
| Phone-photo style page | `edge_phone_photo.jpg` | 4 | 2 | 2 | 1 | match | partial |
| Phone-photo style page | `edge_phone_photo.pdf` | 4 | 1 | 2 | 2 | gap | partial |
| Noisy flatbed scan | `edge_flatbed_scan.jpg` | 4 | 4 | 0 | 0 | match | read correctly |
| Pen-style margin note | `edge_handwritten_margin.pdf` | 3 | 3 | 0 | 0 | match | read correctly |
| Pen-style margin note | `edge_handwritten_margin.png` | 3 | 3 | 0 | 0 | match | read correctly |

`docs/implementation.md` §6 status, for the planned-versus-built writeup: **14 Built, 10 Partial, none marked Not built.** Built: FR-01, FR-05, FR-07, FR-08, FR-09, FR-10, FR-12, FR-13, FR-14, FR-15, FR-16, FR-19, FR-20, FR-22. Partial: FR-02, FR-03, FR-04, FR-06, FR-11, FR-17, FR-18, FR-21, FR-23, FR-24. Re-read that table before you summarize a gap in a sentence. The test count in §7 (382, 3 skipped) was not re-run here. This tree has 201 `test_` functions, 26 of them parametrized; pytest would expand that.

---

## Planned versus built

Use this as the data table. Source column is `docs/implementation.md` §5 unless noted. Add a column in your own words for why you accepted the gap.

| Topic | Report (planned) | Built | Evidence |
| :--- | :--- | :--- | :--- |
| Where it runs | Four zones, browser client, hosted Z3, ephemeral Z4 | One local Streamlit app | `app.py`. `streamlit run app.py`. implementation.md Figure 1 |
| Extraction | GenAI / VLM in Z4 classifies and extracts | PDF text layer (`pypdfium2`) or Tesseract, then deterministic `_parse_result_line`, then the agent | `labtrail_extraction.py`, `labtrail_agent.py`. No LLM call |
| Second pass | Not in CMP-12–14 | Raster only. Model id `tesseract-ocr-second-pass`. Floor 70 | PR #1. `_recover_uncovered_lines` |
| Agent | Not named | Plan, check, retry. 12 steps, 20 s. Never accepts | PR #3. `run_extraction_agent` |
| Reliability harness | NFR-09 written as a release / CI gate (§8.3.2) | Local script. Not a CI job. Photo FAIL is kept | `scripts/benchmark_extraction.py`. `tests.yml` lines 40–45 |
| Page coverage | Extractor declares the page complete | Patient confirms after every line is decided | `confirm_page_coverage`. implementation.md §5 |
| Redaction leak check | Any masked token anywhere fails the page | Tokens inside granted rows ignored; text inside masks still fails | implementation.md §5 |
| Region confidence | Exception row 14: under 0.85 | Floor 0.80 | `REGION_CONFIDENCE_FLOOR = 0.8` |
| Review | Figure 5: one accept or reject per candidate | Same, plus **Review all and confirm all labs** after a checkbox | PR #5. `accept_candidate` |
| Report confirm | Figure 5 identity hold, then pending review | Per report, or **Confirm all reports** after a checkbox. Does not accept rows | PR #7 |
| Share key placement | URL fragment `#` | Query `?share=&k=` | `app.py` link builder. `labtrail_sharing.py` lines 20–22 |
| Recipient check | FR-22 text now: email + 6-digit code, may travel together | Same check. Outbox if no provider. Mailto fallback is not sent by LabTrail | PR #8. `labtrail_delivery.py` |
| Revocation | Distributed lease, ≤ 5.0 s, fail closed 503 | In-process destroy of `Server_Share`. Refresh loses access | `ShareServer.revoke`. No lease TTL in the app |
| Record key | PMK, login wrap, 24-word recovery | Passphrase file, Argon2id + AES-256-GCM. No recovery phrase | `labtrail_vault.py`. FR-23 Partial |
| Delivery adapters | Not a component | SMTP, Resend, SendGrid, Twilio, or demo outbox | `labtrail_delivery.py` |
| Codes | LOINC-aligned | 191-row CSV, internal codes, patient-added names | `reference/lab_tests.csv` |
| Printable summary | FR-17 | Not built | implementation.md FR-17 |
| Retraction of a sent share | FR-24 regenerates the bundle | Timeline and new shares drop it. Sent share stays until revoke | implementation.md FR-24 |
| Accounts, MFA, caregiver, steward | SH-03, NFR-04, CMP-07 | Not built | implementation.md Figure 1 dashed boxes |

[Write in your own words: which rows are a deliberate prototype cut, and which report sentences are now wrong?]

- Where will this table sit so a reader sees it before Figure 3?
- Which cut was yours (local app, no model, passphrase file)?
- What planned sentence must stay, because it is the target even though the demo does not do it yet?

---

## Header

**(a) Heading:** the title block (lines 1–10).

**(b)** Identifies the document, you, the course, and the date. Documentation Quality. A stale date makes the later benchmark look like it is not part of this report.

**(c)**

- L6: `Course: CEN 5035 — Software Engineering`. Brief title is CEN 4010.
- L9: `Date: 11/13/26 *(Cryptographic & Security Revision)*`. Prototype PRs merged 2026-12-02. Benchmark date in `docs/benchmark_results.md` is 2026-12-02.
- L5: `Author: Renee Raven`. Leave the name as yours.

**(d)** [Write in your own words: what revision is this report now?]

- Is the course line CEN 4010 or CEN 5035 on the submission you were given?
- What date should a reader use for the prototype numbers?
- One sentence on what changed after 11/13/26, in your wording.

---

## §1.1 The Business Problem

**(a) Heading:** 1.1 The Business Problem (L16).

**(b)** Problem Reality. No implementation claim in this section. Do not replace it with a generated restatement.

**(c)** No clash with the code. The prototype's README About section describes the same split across labs, units, and portals. Your discovery evidence is not in the repo.

**(d)** [Write in your own words: who has this problem, and how do you know?]

- Who did you talk to, and what did they show you?
- What did you leave out of §1.1 because you could not verify it?
- What sentence is yours already and should stay?

---

## §1.2 Proposed Solution Direction

**(a) Heading:** 1.2 Proposed Solution Direction (L22).

**(b)** Originality and Technical Quality. This paragraph currently describes the hosted design as if it were the product.

**(c)**

- L24: "built as a zero-knowledge hosted service with a trusted client (`Z1`)." Built: local Streamlit. implementation.md §1 and §5.
- L24: pipeline "classifies each document, extracts individual result rows." No classifier. `specimen_type` is always `None` (`labtrail_extraction.py`). Rows come from `_parse_result_line`.
- L26: bundles "encrypted directly on the patient's device." Built: `cryptography` in the Streamlit process. `labtrail_sharing.send_share`. Not Web Crypto. Hosted deploy warning in the README: processing is on the host.

The human review sentence (only accepted or corrected values enter the record) still matches FR-08, including bulk confirm, which uses `accept_candidate`. Identification lines are auto-rejected and restorable (`auto_reject_identification_lines`). That is a reject, not an accept.

**(d)** [Write in your own words: what does the prototype do on one machine, and what is still the larger design?]

- What is the one path you can demo?
- What does "zero-knowledge" mean for this demo, given Streamlit holds the process?
- What did you refuse to let the software decide?

---

## §1.3 Architectural Positioning & Capability Boundary

**(a) Heading:** 1.3 Architectural Positioning & Capability Boundary (L28).

**(b)** Originality. This is the sentence that still says generative AI extracts the rows. The brief allows retrieval, agentic workflows, or model adaptation only when they fit and you can validate them.

**(c)**

- L30: "strict structural separation between non-deterministic AI extraction (`Z4`) and deterministic normalization."
- L30: "Generative AI is restricted exclusively to document classification and candidate row extraction."
- Built extractors: `pdf-text-layer` (used when the page has at least `_TEXT_LAYER_MIN_CHARS = 20` embedded characters), else Tesseract `--psm 6` plus second pass. Agent tools are those plus a unit lexicon. PR #3: no language model, no API key.
- Normalization stays deterministic: `normalize_value`, `CONVERSION_FACTORS`, `compare_adjacent_observations`. DR-05's rejection of LLM unit conversion matches the code. Keep that decision. Fix the extract stage, not this one.
- Canonical Document Intelligence guide: GenAI extraction service and GenAI report service. LabTrail's work product is the timeline and the scoped share, not a generated report.

**(d)** [Write in your own words: what kind of "agent" is this, and what is it forbidden to do?]

- If there is no model, what is the AI feature a grader is supposed to credit?
- Why is a vision-language model a bad fit for a number that must stay tied to a crop?
- What did you keep from the Document Intelligence pattern (review before the record, source link) without copying its GenAI boxes?

---

## §2.1 Discovery Basis & Operating Context

**(a) Heading:** 2.1 Discovery Basis & Operating Context (L36).

**(b)** Problem Reality. Only you can vouch for this section.

**(c)** No code clash. Two anecdotes (acute-care missing outside result; multi-specialty folder). No interview notes, dates, or quotes in the repo.

**(d)** [Write in your own words: what did a real person tell you, and what did you change because of it?]

- If you have not interviewed someone, what will you do before you claim discovery?
- Which sentence is specific enough that a grader can see a workflow, not a theme?
- What must you remove if you cannot stand behind it?

---

## §2.2 Current Workflow Reference Model

**(a) Heading:** 2.2 and Figure 1 (L45–L75).

**(b)** Problem Reality. This figure is the world before LabTrail.

**(c)** No claim that LabTrail sends faxes. L52 includes "fax" as a channel labs use today. Do not describe that box as a built LabTrail gateway.

**(d)** [Write in your own words: where does your prototype pick up this workflow?]

- Which marker (units, no timeline, all-or-nothing sharing) does the demo actually change?
- What in Figure 1 is still true after a patient uses the prototype?

---

## §2.3 Capability Boundary

**(a) Heading:** 2.3 and Figure 2 (L77–L113).

**(b)** Originality and Technical Quality. The inside/outside split still matches the code's non-goals.

**(c)** Aligned on the prohibitions: no interpretation, no diagnosis, no portal scraping, no messaging. `find_interpretive_language` plus `tests/test_labtrail_workflow.py::test_interpretive_language_is_detected` and `tests/test_app_smoke.py`. Inside the box, I4 says "accept, correct, reject" and does not mention the two bulk actions. Those actions still require the patient (checkbox, same refuse rules). I2 says "candidate extraction" without naming OCR.

**(d)** [Write in your own words: what is inside the prototype, and what is still refused?]

- Where does a bulk confirm sit on this figure without looking like an automatic accept?
- Which outside item are you most careful about in the demo script?

---

## §2.4 Stakeholders & Authority Boundaries

**(a) Heading:** 2.4 (L115–L125).

**(b)** Problem Reality. The table is a design roster. Several roles have no screen.

**(c)**

- SH-01 patient: Upload, Review, Timeline, Share, vault. Matches.
- SH-02 clinician: recipient view, no account. Matches `page_recipient`. Cannot edit.
- SH-03 caregiver: no delegation UI.
- SH-04 source lab: no integration. Matches C-05. Reports are stored as uploaded bytes for the session and inside the vault.
- SH-05 steward and SH-06 privacy reviewer: no accounts. The catalog file is in git (`reference/lab_tests.csv`), not a signed service.

**(d)** [Write in your own words: who can actually do something in the demo?]

- Which stakeholders are real for you, and which are design roles?
- What authority does the patient keep that the agent does not get?

---

## §3.1 Functional Requirements (FR-01–FR-24)

**(a) Heading:** 3.1 (L130–L159).

**(b)** Technical Quality. The brief wants the report to separate the requirement from the observed prototype. This section is still a single "must" column.

**(c)** L132 correctly points at CL-41 for same-channel delivery. FR-22 (L157) matches the revised rule: `grant_id`, recipient email, 6-digit code not in the URL, link and code may be sent together, reusable until lock, expiry, or revoke. That text matches `open_share` and `deliver`. It does not mention the Outbox or the query parameter. Those are prototype facts, not requirement text.

Rows whose validation column describes behavior the prototype does not have (details in implementation.md §6):

- FR-02 (L138): report date, ordering clinician, report type. Not suggested. Collection date is suggested, including ISO, month name, and unambiguous numeric dates. Ambiguous `05/06/2026` is a metadata gap on `edge_date_ambiguous.pdf`.
- FR-03 (L139): specimen type. Always `None`.
- FR-04 (L140): LOINC-aligned. Internal codes, 191 tests. Unmapped names can be added by the patient.
- FR-06 (L142): identical file skipped with a warning, not a patient override dialog. Duplicate results flagged on the timeline.
- FR-08 (L144): "100% of accepted values have an explicit patient acceptance event" still matches, including batch confirm. Lines can leave the queue by auto-reject of identification text without an accept. They are listed and restorable.
- FR-09 (L145): prior/new values "encrypted on Z1 before entering the Z3 log." Activity log is local session text, not a server envelope.
- FR-11 (L147): create notes. No edit.
- FR-17 (L152): printable summary. Not built.
- FR-18 (L153): full JSON/CSV plus source files. Built slice is share JSON (schema v1) and the `.vault` file.
- FR-21 (L156): `ConfirmedIdentity` not stored as its own record. Confirm-all-labs mode does not ask for each printed name.
- FR-23 (L158): 24-word phrase. Not built.
- FR-24 (L159): regenerate active bundles on retraction. Not built.

**(d)** [Write in your own words: for each partial requirement, what can a grader see, and what is still only specified?]

- Will you add a status column, or a short subsection after the table?
- Which partial gap are you willing to demo on purpose (qualitative results, photo miss, no recovery phrase)?
- Does FR-22 as written match what you want, including the tradeoff that one inbox holds both secrets?

---

## §3.2 Non-Functional Requirements

**(a) Heading:** 3.2 (L161–L184).

**(b)** Technical Quality. Several NFRs describe a hosted service. One describes a generative model.

**(c)**

- NFR-08 (L172): "Generative models execute only in Classify and Extract stages; model ID, version, and prompt hash are logged on every candidate." Built fields exist, but they are not a generative log. Identifiers: `pdf-text-layer`, `tesseract-ocr-line`, `tesseract-ocr-second-pass`, `tesseract-ocr-agent-retry`. Text-layer version `pdfium-{build}`. OCR version from `pytesseract.get_tesseract_version()`. `prompt_hash = sha256(b"").hexdigest()` for both paths.
- NFR-09 (L173): ≥ 98% machine PDF, ≥ 90% scan or photo, "before release." Current run: PDFs pass, scans pass, photo 78% fails. The report does not show that table. §8.3.2 still calls it a CI gate. It is not in `tests.yml`.
- NFR-03 (L167): client-side AES-256-GCM before upload, TLS 1.3. Built: AES-256-GCM in process. No TLS terminator. No upload to a blind store.
- NFR-04 (L168): patient MFA, 15-minute lock, recipient second factor. Recipient code and email exist. Patient accounts and WebAuthn do not.
- NFR-11 (L175): ≤ 60 s extract, ≤ 2.0 s timeline at 500 points. No latency table in `docs/`.
- NFR-12 (L176): ≤ 5.0 s from `t_ack` with leases. Local revoke is immediate. No distributed measurement.
- NFR-01 (L165) and NFR-18 (L182): no secondary use, no model training, synthetic data. These match the prototype rules. Keep them when you explain why there is no fine-tune.

**(d)** [Write in your own words: which numbers were measured, and which are still targets?]

- How will you show the photo FAIL without calling the project a failure of the whole NFR?
- What does "model id" mean if the model is Tesseract?
- Which NFRs will you mark not measured?

---

## §3.3 Architectural Constraints

**(a) Heading:** 3.3 (L186–L195).

**(b)** Technical Quality. C-02 and C-06 match the code. C-08 describes a host the demo does not have.

**(c)**

- C-02, C-03, C-05, C-06: still the rules the tests enforce (no interpretation, no automatic grant, manual import, deterministic conversion).
- C-08 (L195): hosted Z3 cannot read records; PMK; recipient share in the URL fragment. Prototype deviations are listed in `labtrail_sharing.py` lines 20–22 and implementation.md §5.

**(d)** [Write in your own words: which constraints the demo keeps, and which it only illustrates?]

- What can the process that stores the ciphertext also see, in this demo?
- Why did you still split the key if the server is inside the same app?

---

## §3.4 Representative Scenarios

**(a) Heading:** 3.4 (L197–L203).

**(b)** Technical Quality. Scenarios should match the demo script.

**(c)**

- SC-01 (L199): "`Z4` classifies and extracts." No classifier. Demo path is the three sample PDFs, text layer, then review.
- SC-02 (L200): unit conversion, comparability, OCR digit error, unconvertible unit. This one matches the three samples if you use St. Brigid glucose 6.3 mmol/L, Coastal HbA1c 44 mmol/mol, and the known 3.1 → 31 miss on a simulated scan (not on the native PDF).
- SC-04 (L202): updated in PR #8 to deliver the fragment URL and the access code together by email or SMS. The demo delivers a query URL, and with no provider the message stays in the Outbox. Revoke is local, not a measured ≤ 5.0 s distributed deny.
- SC-05 (L203): auto-match of a later report from the same lab rendering. implementation.md FR-21: confirmed once per lab and printed name; `ConfirmedIdentity` not persisted separately. Confirm-all-labs mode skips per-report names.

**(d)** [Write in your own words: which scenario will you run in the demo, using which file?]

- Will you show the native PDF path and the scan miss as two different stories?
- What will the grader see for SC-04 if you do not configure SMTP?

---

## §3.5 AI-Assisted Operating Context

**(a) Heading:** 3.5 (L205–L213).

**(b)** Originality and Technical Quality. This table is the operating rule for AI. It still describes a model pipeline.

**(c)** The table's five stages:

- Classify (L209): "Classify uploaded document as a laboratory report." No `NON_LAB_DOCUMENT` path in code. Unsupported types fail at the uploader (`pdf`, `png`, `jpg`, `jpeg` only) or at parse.
- Extract (L210): "Extract candidate analyte, value, unit…" The prohibition on inferring missing digits matches the agent (it does not replace 3.1 read as 31). The actor is OCR plus a parser, not a model that could infer.
- Normalize (L211): "Propose candidate analyte code mapping for novel strings" and "never via LLM/ML." Code: `suggest_analyte_code` keeps scores `>= 0.88` and rejects a margin under `0.03` (`labtrail_workflow.py`). Unit conversion is the table. This row matches.
- Assemble (L212): duplicates and missing fields. Partial. No narrative summary. Matches FR-13.
- Verify (L213): human only. Matches, including bulk confirm. The agent sets `never_auto_accept`.

**(d)** [Write in your own words: rewrite the stage table so the actor on each row is the thing that actually runs.]

- What replaces "generative classify"?
- What is the agent allowed to change (unit spelling, a re-read) and what must it leave for you?
- Where does the reliability harness sit, since it is not a sixth stage that accepts rows?

---

## §4 Domain Model

**(a) Heading:** 4 and Figure 4 (L217).

**(b)** Technical Quality. The class diagram is the full design. The prototype uses a subset.

**(c)** implementation.md Figure 2: running objects include candidates, page inventory, accepted observations, context notes, share grant, redaction result. `models.py` also defines `PatientAccount`, `ConfirmedIdentity`, `SourceReport`, `GrantRecord`, and `AuditEvent`. Those are tested and not used by the demo, because accounts and a server audit chain are not built. The share access log that does run is `ShareServer.events` / `verify_event_chain` in `labtrail_sharing.py`, hash-chained per grant, shown to the patient. L377 says each candidate copies model identifier, model version, prompt hash. Those fields are filled as in §3.2 above, not from a prompt.

**(d)** [Write in your own words: which classes exist on screen, and which are only in the model?]

- Will you mark the unused classes on Figure 4, or point at implementation.md Figure 2?
- What does the access log in the demo actually record?

---

## §5 Architectural Overview & Trust Zones

**(a) Heading:** 5.1, Figure 3, and the CMP table (L393–L464).

**(b)** Technical Quality and Documentation Quality. This is the picture a grader will compare to the app. It still shows a vision model and four deployed zones.

**(c)**

- L397: four zones so the operator never sees persistent records, while Z4 extracts.
- L400: Z2 "strips any accidental query parameters." The demo's key is a query parameter on purpose.
- L402: Z4 "executes Document Intelligence classification and candidate row extraction (`CMP-12`, `CMP-13`)" and purges memory. Built path does not start a worker and does not wipe a remote disk.
- L428: `CMP-13: Candidate Row Extractor (VLM/OCR)`.
- CMP-12 (L462): "classifies lab report type." Not built.
- CMP-13 (L463): extraction and boxes. The behavior exists locally, under different names: `extract_document_ocr_line_candidates`, `run_extraction_agent`.
- CMP-14 (L464): schema gate and prohibited tokens. Schema check is `schema_check` in the agent and `schemas/candidate_extraction_result_schema_v1.json`. Prohibited-language scan is `find_interpretive_language` in the workflow, not a Z4 filter.
- Missing from the CMP table: second OCR pass, extraction agent, `labtrail_reliability.py`, `scripts/benchmark_extraction.py`, `labtrail_delivery.py`.
- CMP-01 recovery phrase and CMP-07 patient MFA: not built.
- CMP-05 (L455): reads `#<Recipient_Share>` and uses the fragment. Built recipient view reads `st.query_params` `share` and `k`.

**(d)** [Write in your own words: what should Figure 3 show for the prototype, and what stays as the planned deployment?]

- Will you add a second figure (implementation.md Figure 1 is already drawn) instead of replacing Figure 3?
- Where do the agent and the harness sit relative to CMP-13?
- Where does the Outbox sit relative to CMP-05?

---

## §6 Assumptions, Open Questions, Risks

**(a) Heading:** 6.1–6.3 (L468–L501).

**(b)** Technical Quality. "Resolved" must not mean "built."

**(c)**

- A-01 through A-04 (L472–L475): assumptions, not measurements. A-04 (Web Crypto and Canvas latency) is not how the app renders. Redaction uses Pillow and Tesseract (`labtrail_redaction.py`).
- OQ-07 (L483): resolved as Z4. The demo's answer is local extraction. The zero-knowledge problem is not solved by a worker that does not exist. Say that plainly.
- OQ-08 (L484): resolved as a 24-word phrase. Not built. A lost passphrase has no reset.
- OQ-09 (L485): updated in PR #8 to email + access code. Still says the browser extracts `#<Recipient_Share>` and decrypts with Web Crypto. Built: query parameter, `open_share` in Python, form fields for email and code.
- R-01 (L491): mis-extraction. Still the right risk. Current evidence is 3.1 → 31, not a generic claim.
- R-06 (L496): review fatigue. Bulk confirm is the mitigation you added, with a checkbox, counts, and skip rules. The risk row does not mention it.
- R-09 (L499): text-layer leak. Built control is flatten plus OCR leak check, plus patient page confirm. Second pass was added so skipped letterhead ink can be masked. Ink that still yields no line is not masked.
- R-10 (L500): post-retrieval retention. Still true. The mitigation line still says "per-session 2FA (`FR-22`)" and points the disclosure at Section 7.5.5. The verbatim notice is in §7.5.6. The app checkbox is `I understand what sharing and revoking can and cannot do`. Compare that wording to the verbatim paragraphs before you claim the disclosure is word-for-word.

**(d)** [Write in your own words: which open questions are resolved in the design, and which are resolved in the demo?]

- For OQ-09, what does a clinician actually type, and where is the key?
- For OQ-08, what do you tell a patient who loses the passphrase?
- Does the on-screen consent match the verbatim text, or do you need to say it is shortened?

---

## §7.1 End-to-end flows

**(a) Heading:** 7.1 (L506).

**(b)** Technical Quality. The numbered flow is the hosted design.

**(c)** L508: upload over TLS to Z2, Z4 extracts, Z4 zeroizes, Z1 encrypts under PMK and stores in Z3. Built: `ingest` → `run_extraction_agent` → session state. Optional later: `encrypt_record` to a downloaded file. L511 was updated so the recipient submits email and access code. The URL in that sentence is still `https://app.labtrail.example/share/<grant_id>#<Recipient_Share>`.

**(d)** [Write in your own words: one paragraph that is the path you can run, then one that is still the design?]

- What is the first function that sees the file?
- What never happens to the file in the demo (no TLS upload, no remote wipe)?

---

## §7.2 Interface contracts (IF-01–IF-05)

**(a) Heading:** 7.2 (L513).

**(b)** Technical Quality. Contracts describe HTTP between zones. The demo has function calls.

**(c)** IF-05 (L521): "Request: `grant_id`, `second_factor_proof`, `session_nonce`." Does not name the recipient email. `open_share` requires grant id, recipient share, email, and access code. Lock at 5 failures matches. There is no `session_nonce` in the retrieve call. Status codes 403 and 503 are the design. The UI shows sentences (`That email address or code is not correct.`, `This link is locked…`, `The patient has revoked this share.`).

**(d)** [Write in your own words: which interfaces are real function calls, and which are still a future HTTP API?]

- What arguments does open actually take?
- Will you keep IF-01–IF-05 as the planned API and add a sentence that the prototype does not expose them?

---

## §7.3 Schemas

**(a) Heading:** 7.3 (L523).

**(b)** Technical Quality. The candidate schema is real. The story around it is not.

**(c)** `schemas/candidate_extraction_result_schema_v1.json` and `schemas/share_payload_schema_v1.json` exist. Tests: `tests/test_candidate_extraction_schema.py`, `tests/test_share_payload_schema.py`. The report schema text (around L377 and §7.3.1) requires model identifier, model version, and prompt hash. Those fields are populated as in §3.2. `proposed_analyte_code` starts `UNMAPPED` until the patient or `suggest_analyte_code` supplies one. Page inventory starts `INCOMPLETE` until the patient confirms.

**(d)** [Write in your own words: what is the prompt hash field doing in a system with no prompt?]

- Will you keep the field for schema stability and say it is an empty hash?
- What should a reader infer from `model_identifier`?

---

## §7.4 Exception matrix

**(a) Heading:** 7.4.2 (L691).

**(b)** Technical Quality. 35 rows. Many are the hosted design. A few contradict the code.

**(c)** Rows that do not match the build:

- Row 03 (L697): reject over 25 MB or 30 pages. Size cap is `_MAX_UPLOAD_BYTES = 25 * 1024 * 1024`. Pixel cap `MAX_RASTER_PIXELS = 40_000_000`. No 30-page limit found in the Python.
- Row 05 (L699): Z4 timeout at 60 s returns 504. Agent budget is 20 s and 12 steps, then it stops and returns the rows it has, flagged. It does not return HTTP 504.
- Row 06 (L700): Z4 circuit breaker returns 503. No remote extractor.
- Row 07 (L701): non-lab document routed as `NON_LAB_DOCUMENT`. Not in the code.
- Row 13 (L707): illegible value emitted as null, never guessed. Aligned with the agent. A wrong digit that still parses is not null. That case is the 3.1 → 31 miss, and this row does not describe it.
- Row 14 (L708): region confidence under 0.85 clears the box. Code floor is 0.80, and a low-confidence box can still be stored and shown to the patient. The share withholds the page. It does not null the box at 0.85.
- Row 35 (L729): 24-word recovery prompt. Not built.
- Rows 29–30 (L723–L724): "second factor" and 5 failures. The lockout matches. The wording does not say email plus code, and does not mention the same-channel send.

Rows that match closely enough to keep: unconvertible unit (row 17), prohibited phrase (row 20), missing expiry (row 22), redaction mask (row 25), revoke destroys the server share (later rows; local rather than leased).

**(d)** [Write in your own words: which exception rows did you implement, and which are still the hosted design?]

- How will you mark a row that is specified but not built, without deleting the design?
- What row should you add for "OCR returned a different number that still parses"?
- Why is the share threshold 80%, and where is that visible in review?

---

## §7.5 Cryptographic design

**(a) Heading:** 7.5 (L733–L803).

**(b)** Technical Quality. The protocol is the design. The demo uses the same algorithms with different placement.

**(c)** What matches: AES-256-GCM, fresh key and 96-bit nonce, AAD of `grant_id` plus `schema_version`, XOR split, server half destroyed on revoke, expiry, and lock. Tests in `tests/test_labtrail_sharing.py` and `tests/test_labtrail_vault.py`.

What does not match the running app:

- §7.5.1 (L737–L741): Web Crypto PMK, Argon2id login wrap, WebAuthn, 24-word BIP-39, HKDF info string `LabTrail/PMK-recovery/v1:…`. Vault: passphrase to key with Argon2id, then AES-256-GCM of the whole record. No PMK hierarchy. Minimum passphrase length 10.
- §7.5.2 step 5 (L759–L763): URL fragment. The next bullet was updated: link and code together by email or SMS, code not in the URL, email checked, five failures, revoke and expiry destroy `Server_Share`. That bullet matches PR #8. The fragment bullet above it does not match the app.
- §7.5.3 (L767–L772): `window.location.hash`, `history.replaceState`, `crypto.subtle.decrypt`. Not the recipient page.
- §7.5.4 (L779): updated to allow same-channel delivery and to state the inbox tradeoff. Still describes fragment scrubbing.
- §7.5.5 (L781–L791): lease TTL 2.0 s, skew 0.5 s, 503 if the primary is unreachable. Not built. `test_unreachable_share_database_shows_advice_instead_of_crashing` shows advice when the database is down. It is not a 5-second lease test.
- §7.5.6 (L793–L802): verbatim three-paragraph disclosure. The app uses a shorter checkbox label and `DELIVERY_NOTICE` / `FOOTER_NOTE` in `labtrail_delivery.py`. Read both before you claim they are the same text.

**(d)** [Write in your own words: what did you implement from this section, and what is still the paper protocol?]

- Which sentence in §7.5.2 is true of the demo after PR #8?
- What will you tell a reader who looks for the fragment in the link you copied?
- How close is the on-screen warning to the verbatim consent?

---

## §7.6 State models

**(a) Heading:** 7.6.1 Figure 5 and 7.6.2 Figure 6 (L806–L857).

**(b)** Technical Quality and Documentation Quality. Figure 5 is the review picture. It is behind the UI. The patient must stay the one who moves a row to accepted.

**(c)** Figure 5 (L811–L836):

- `UPLOADED → EXTRACTING` via `IF-02` to Z4. Built: `ingest` calls the agent in process.
- `IDENTITY_HOLD` until the patient confirms. Built as the confirm step, including **Confirm all reports**. The diagram has no bulk transition. A bulk confirm is still a patient event: checkbox, then the same save as **Confirm report**. Reports that button would refuse do not move.
- `PENDING_REVIEW → ACCEPTED` on patient accept or correct. Built, including **Review all and confirm all labs**. Same rule: checkbox, `accept_candidate` on each ready row, edited fields kept, refused rows stay, rejected rows stay. Provenance `AS_EXTRACTED` or `CORRECTED_BY_PATIENT` matches the caption under the figure.
- No state for auto-rejected identification lines. They are `REJECTED` with a stored reason and can return to review (`Restore`).
- `RETRACTED_BY_PATIENT` exists for accepted values. Sent bundles are not regenerated.

Figure 6 (L841–L855):

- `ACTIVE → LOCKED` at 5 failed attempts, key destroyed. Matches.
- Labels still say "2FA", not email plus code.
- `BUNDLE_REFRESHED` on FR-24. Not built.
- No state for "delivery demo / not sent." A demo outbox share can still be `ACTIVE`.

Figure caption L836: no transition to `ACCEPTED` without a patient event. Keep that sentence. Bulk confirm is that event, once, for many rows.

**(d)** [Write in your own words: how does confirming many rows stay an explicit patient action?]

- What does the patient have to check before the button enables?
- What still cannot be confirmed in bulk?
- Do you extend Figure 5, or add a note under it and point at implementation.md Figure 4?

---

## §7.7 Sequence diagram (Figure 7)

**(a) Heading:** 7.7 Figure 7 (L861–L914).

**(b)** Technical Quality. PR #8 updated the send steps. The rest of the figure is still Z2/Z4/fragment/Web Crypto.

**(c)** Updated lines:

- L889: display URL `https://.../share/grant_id#Recipient_Share` and access code.
- L890–L891: patient confirms email or SMS; deliver URL and code together (FR-22).
- L896: clinician enters email and access code.

Still not the demo:

- L876–L878: IF-01 upload to Z2, IF-02 to Z4, IF-03 back, Z4 wipes RAM.
- L894: fragment stays in the browser. L895: scrub `window.location.hash`.
- No alt for "no provider → Outbox, not sent."
- L898: "Verify 2FA" and a bounded lease.
- L908: best-effort invalidation push. Built: recipient refresh checks status and clears the view.
- No bulk confirm steps. implementation.md Figure 3a and 3b are the diagrams that match the app, including bulk confirm and the outbox alt.

**(d)** [Write in your own words: what will you change on Figure 7 so it matches the link you copy during the demo?]

- Will you keep Figure 7 as the planned sequence and add the implementation.md sequence beside it?
- Where should the Outbox appear so a grader does not think an email was sent?
- Which arrow still says Z4, and what function replaces it?

---

## §7.8 Design decision records

**(a) Heading:** 7.8 DR-01–DR-05 (L918–L926).

**(b)** Originality. These rows are where you show you chose, not just generated options.

**(c)**

- DR-01 (L922): selected server Z4 worker; rejected client WASM VLM for size, and rejected persistent server plaintext. The prototype rejected the worker and the VLM. It uses local Tesseract and the text layer. Native PDF row exact is 100% on the current run without a model. The rationale "meets NFR-09 on mobile browsers" is not what the photo result shows (78%, FAIL).
- DR-02 (L923): flattened PNG masks. Built in `redact_source_page`, with the leak-check adjustment in implementation.md §5 (granted-row tokens may repeat). Not HTML5 Canvas.
- DR-03 (L924): updated in PR #8. Selected: AES-256-GCM, XOR split, fragment, email plus 6-digit code, link and code may travel together. Rejected alternative named in the row: mandatory separate channel, rejected in CL-41, because a clinician needs both in one message; remaining controls are email check, 5-attempt lockout, expiry, revoke; anyone who can read that inbox holds both. The fragment half of the selected option is not how the demo carries the key. The together-delivery half is.
- DR-04 (L925): 5-second leases and the consent text. Lease design not built. The honesty that revoke cannot erase a saved copy matches the README warning.
- DR-05 (L926): versioned tables, no LLM conversion. This matches the code. Keep it. It is the decision that supports "no fine-tune and no RAG for the number."

**(d)** [Write in your own words: what did you decide when the paper said "use a model in Z4"?]

- Why local OCR instead of the selected DR-01 option?
- Why was sending the code with the link acceptable, and what risk did you accept on purpose?
- What did you refuse even though a model could have papered over the 3.1 → 31 miss?

---

## §8.1 Implementation plan

**(a) Heading:** 8.1 Increments 0–6 (L932–L943).

**(b)** Technical Quality. The plan is not the build order. The prototype is a vertical slice across parts of increments 0–4.

**(c)**

- Inc 0: recovery phrase, MFA, SRI. Not built. CI exists (`.github/workflows/tests.yml`). Vault exists without recovery.
- Inc 1: Z4, benchmark ≥ 98% / ≥ 90%, memory wipe. Benchmark exists and does not meet 90% on photos. No Z4 wipe test.
- Inc 2: catalog, conversion, timeline, prohibited-phrase scan. Largely built. Not a separate reference service.
- Inc 3: redaction, XOR split, recipient view, FR-22. Built, with the deviations above. The increment line (L939) still says "`FR-22` 2FA verification" and does not name delivery adapters or the Outbox.
- Inc 4: leases, 5.0 s measurement, partition 503, FR-24 bundle refresh. Revoke, lockout, and the hash chain are built locally. The rest is not.
- Inc 5 and Inc 6: export bundle, WCAG, SH-06 sign-off. Not built.
- L943: "Prototype cut line: Increments 0 through 4." The running slice is narrower than that sentence. implementation.md §5 says why (one local app, no accounts).

**(d)** [Write in your own words: what slice did you build, and which increment exit tests you did not run?]

- Why a vertical slice instead of finishing Increment 0 first?
- Which exit gate failed on purpose (photo accuracy) and what did you do instead of lowering the target?

---

## §8.2 AI-assisted development boundaries

**(a) Heading:** 8.2 (L945–L949).

**(b)** Documentation Quality. The brief wants the assistance record in the report, not only in git.

**(c)** L947 limits permitted assistance to boilerplate, schema, synthetic fixtures, and test scaffolding. The merged PRs also contain the extractor, the agent, sharing, and delivery. L949 says crypto and the prohibited-intent filter must be line-reviewed by a person before merge. The PR record shows merge to `main`. It does not show your review notes. Appendix B stops at 15 design-phase rows and does not list PRs #1–#9.

**(d)** [Write in your own words: what did you let an agent draft, and what did you check yourself?]

- Use the README outline's PR list as facts, then say what you verified.
- Which cryptographic test convinced you the split key fails closed?
- What agent output did you refuse or narrow?

---

## §8.3 Traceability matrices

**(a) Heading:** 8.3.1–8.3.3 (L951–L1016).

**(b)** Technical Quality. The matrices point at CMP ids and increments. They do not point at the modules a grader can open.

**(c)** Add, without deleting the CMP column, the built names:

- FR-01, FR-03: `app.ingest`, `extract_document_ocr_line_candidates`, `run_extraction_agent`, second pass `_recover_uncovered_lines`. Tests: `tests/test_labtrail_extraction.py`, `tests/test_labtrail_agent.py`, `tests/test_text_layer_and_metadata.py`. Benchmark: `scripts/benchmark_extraction.py`.
- FR-08, FR-09: `run_extraction_agent` forces review; `accept_candidate`; bulk path in `app.py`; tests `test_batch_review.py`, `test_agent_never_accepts_even_when_a_tool_marks_a_row_accepted`.
- FR-13: `find_interpretive_language`.
- FR-19, FR-20: `redact_source_page`. Tests `tests/test_labtrail_redaction.py`.
- FR-22 (L978): the row was updated to email or SMS and a delivery test with no lab values. It still lists only CMP-05, CMP-07, CMP-09. Missing: `labtrail_delivery.deliver`, `tests/test_labtrail_delivery.py`, Outbox status `demo`.
- FR-23: still "24-word BIP-39" and Inc 0. Built test file is `tests/test_labtrail_vault.py` and `tests/test_vault_open_ui.py`, and they do not restore a phrase.
- NFR-08 (L993): "model version tags." See the empty prompt hash.
- NFR-09 (L994): "CI benchmark gate (≥ 98% PDF, ≥ 90% image)." False for CI. Photo is 78%.
- SH-03 (L1013): delegated auth. No module.

**(d)** [Write in your own words: how does a reader get from a requirement id to a file?]

- Will you add a "prototype" column that cites implementation.md §6, or fold those paths into this matrix?
- Which row is now wrong if someone follows it into CI?

---

## Appendix A — change log, especially CL-41 versus earlier FR-22 lines

**(a) Heading:** Appendix A (L1020–L1073).

**(b)** Documentation Quality. A change log that contradicts itself is hard to grade.

**(c)** PR #8 added Part D.

- CL-41 (L1073): code need not travel on a separate channel. Link and code may go together by email or SMS. Still required: the link, the code, the recipient email, 5-attempt lockout, expiry, revoke. Tradeoff stated: the inbox or phone holds both. Code stays out of the URL.
- These were edited in the same PR to agree with CL-41: FR-22 row, the L132 intro, SC-04, OQ-09 (email and code, but still fragment and Web Crypto), §7.1 step 4, §7.5.2 step 5's delivery bullet, §7.5.3 step 2, §7.5.4, DR-03, the FR-22 trace row, Figure 7 send and open steps.
- These still say out-of-band or "2FA" and do not mention CL-41:
  - CL-10 (L1033): "out-of-band second-factor."
  - CL-22 (L1048): "per-session out-of-band second-factor."
  - NFR-04, Z2 text (L400), Figure 3 CMP-07 (L416), CMP-07 row (L457), R-10 (L500), IF-05 (L521), exception rows 29–30, Figure 6 (L845–L846), Figure 7 verify step (L898), Increment 3 (L939), NFR-04 trace row (L989).
- CL-37 (L1066) uses "out-of-band" for the fragment itself (HTTP isolation is not an out-of-band channel). That use is about the key half, not about CL-41. Don't merge the two meanings when you edit.
- The 111326 file has none of the CL-41 edits.

**(d)** [Write in your own words: what changed in FR-22, and which older sentences are historical?]

- Will you mark CL-10 and CL-22 as superseded by CL-41, or rewrite them?
- What is the one sentence you want a grader to remember about sending the code with the link?
- Did you check the sequence diagram and OQ-09 yourself after the PR, or only the FR-22 row?

---

## Appendix B.1 Record of AI Assistance

**(a) Heading:** B.1 (L1079–L1097).

**(b)** Documentation Quality. Fifteen rows cover design help. The implementation PRs are absent. The right-hand column has to be your verification, not a restatement of the agent.

**(c)** Rows 01–15 cite pipeline framing, the capability figure, stakeholders, redaction, units, identity, four zones, the XOR split, the fragment, leases, consent, JSON schema, the 35-row matrix, Mermaid, and the traceability matrices. None name Tesseract, the agent, the harness, bulk confirm, or delivery. Row 07 says you verified that a zero-retention Z4 worker resolves OQ-07. The prototype did not build that worker.

**(d)** [Write in your own words: add rows only for help you can personally describe.]

- What did the agent draft, and what did you change?
- What test or screen convinced you the row was right?
- Which design-row claim (especially row 07 and row 15) is no longer accurate?

Suggested fact rows to cover, in your words, not these:

- Local extraction instead of Z4 (PRs #1 and #3).
- Harness and the decision to keep a FAIL as a FAIL (PR #2).
- Edge cases scored without retuning the parser (PR #4).
- Bulk confirm still uses the single-row checks (PRs #5 and #7).
- Same-channel delivery and the Outbox (PR #8).
- Vault form and the flaky `104` test (PR #9).

---

## Appendix B.2 Remaining limitations & next steps

**(a) Heading:** B.2 (L1099–L1104).

**(b)** Technical Quality. This is the section that is most obviously behind the repo.

**(c)**

- Item 1 (L1101): the 7-increment plan and the latency targets "await empirical benchmarking in Increments 1–4." Extraction accuracy has a benchmark. Latency (NFR-11) and distributed revocation (NFR-12) do not. The prototype exists.
- Item 2 (L1102): NFR-09 "require assembling and validating" a synthetic corpus. The corpus is `samples/` and `samples/edge_cases/`. Results are in `docs/benchmark_results.md` and `docs/edge_case_results.md`. Photo condition does not meet 90%.
- Item 3 (L1103): clinician timed test "remains scheduled." No such notes in the repo. Still open unless you have done it.
- Item 4 (L1104): no portal import. Still true (`C-05`).
- Missing from this list, and true today: second-pass leftovers, parsed digit swaps, ratio rows, no recovery phrase, no printable summary, query parameter instead of fragment, Outbox instead of a configured provider, sent shares not refreshed after retraction, barcodes not masked. Roadmap in the README is the checklist.

**(d)** [Write in your own words: what is done, what missed its number, and what you will not build for this course?]

- What number will you put next to item 2, and what will you say about the photo row?
- What limit is acceptable because a person still reviews the crop?
- What is the next slice, in one sentence you would say out loud?

---

## Related files that will mislead a copy

- `docs/labtrail_solution_design_report_111326_updated.md` — pre-CL-41 FR-22.
- `docs/drafts/prototype_section_outline.md` — old benchmark and old test count.
- `docs/benchmark_baseline.md` — 2026-11-12, Tesseract 5.5.4, not the current scores.
- `docs/labtrail_model_extraction_card.md` §5 example `3.1` → `9.1`, and §7.1 `305 passed`. The card's current tables in §4 match the December benchmark. Use §4, not §7.1, for counts.
- `.github/workflows/tests.yml` comment lines 40–45 — says plain scans and flagged scans miss 90%. Current results: only `photo` fails.
- `docs/project_reference.md` — still the four-zone rules for assistants, including fragment key and recovery phrase. It is a design brief, not a description of the app.
