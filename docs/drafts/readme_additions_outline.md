# README additions — outline only

> Finish list, with line numbers: [HOW_TO_FINISH.md](HOW_TO_FINISH.md) and [STUDENT_TODO.md](STUDENT_TODO.md). Do not paste this file into the README.

Working notes for new or rewritten parts of `README.md`. Do not paste these bullets into the README. The grading rubric (Documentation Quality, 30) treats unedited GenAI prose as a miss. Tables of measured numbers are data and may be copied.

Target file: `README.md` (do not edit it from this draft).
Checked against the tree at commit `7228174` (merge of PR #9, 2026-12-02).
Rubric: Problem Reality 20, Originality 20, Documentation Quality 30, Technical Quality 30.
Brief: CEN 4010 final project, marked work in progress. Document Intelligence is the fitting canonical pattern. LabTrail does not implement that pattern's GenAI extraction service or GenAI report service.

Where these sections go:

- AI-assisted development record: new section. The brief requires it in the README. Today the only line is Acknowledgments (`README.md` around the "Developed with AI assistance" sentence), which points at Appendix B of the design report.
- Demo path: the Usage section already walks the three samples. This outline is the grader path, including edge cases, revoke, reopen, tests, and the benchmark.
- Where to see the AI features: Reliability and Testing, and Agentic Workflow, already exist. The missing piece is an honest note on RAG and fine-tuning.
- Known limitations: section exists. Use this outline when rewriting it.
- Future expansion: Roadmap exists. This outline adds only items already listed there, plus one fax idea that is **not** in the repo (see that section).

Older scaffold `docs/drafts/prototype_section_outline.md` still says 237 tests, phone photos at 44%, and a second OCR pass as future work. Those figures are not current. Do not copy that file.

---

## AI-assisted development record

**(a) Heading:** AI-assisted development record

**(b) Job of the section.** Say how coding agents were used, what was reviewed before merge, what CI checked, and which calls were yours. Serves Documentation Quality (brief: record material AI assistance, rejected or revised outputs, and known limits; human authority over repository changes) and Technical Quality (the work has to match the problem, not a pasted architecture essay).

**(c) Evidence**

- Nine merged PRs, all 2026-12-02, all into `main`. Author login on the PR API: `renee127`.
- PR #1 — Second OCR pass — https://github.com/renee127/LabTrail/pull/1 — merged 2026-12-02T03:28:57Z
- PR #2 — Reliability harness — https://github.com/renee127/LabTrail/pull/2 — merged 2026-12-02T04:18:57Z
- PR #3 — Extraction agent — https://github.com/renee127/LabTrail/pull/3 — merged 2026-12-02T04:50:44Z
- PR #4 — Edge-case set — https://github.com/renee127/LabTrail/pull/4 — merged 2026-12-02T18:53:23Z
- PR #5 — Bulk row confirm — https://github.com/renee127/LabTrail/pull/5 — merged 2026-12-02T20:04:20Z
- PR #6 — One edge-case load button — https://github.com/renee127/LabTrail/pull/6 — merged 2026-12-02T21:51:00Z
- PR #7 — Bulk report confirm — https://github.com/renee127/LabTrail/pull/7 — merged 2026-12-02T22:26:37Z
- PR #8 — Link and code in one email or text — https://github.com/renee127/LabTrail/pull/8 — merged 2026-12-02T23:02:30Z
- PR #9 — Vault open and flaky test — https://github.com/renee127/LabTrail/pull/9 — merged 2026-12-02T23:51:29Z
- CI: `.github/workflows/tests.yml`. On push and pull_request. Job `pytest`: Ubuntu 24.04, Python 3.13, `packages.txt` (Tesseract), `requirements-dev.txt`, Postgres 16, `LABTRAIL_TEST_DATABASE_URL`, command `python -m pytest -q`. Job `deploy-check`: runtime deps only, Streamlit AppTest loads `app.py` and clicks the sample button, expects 3 reports.
- The harness is not a CI job. Comment in `tests.yml` (lines 40–45) still says plain scans and flagged scans miss 90%. Current `docs/benchmark_results.md` says only `photo` fails. Do not quote the workflow comment as the current score.
- `docs/implementation.md` §7 says **382** automated tests, 3 skipped. This environment had no pytest, so that count was not re-run. PR bodies cite older counts (PR #2: 287 passed; PR #3: 305 passed). `docs/labtrail_model_extraction_card.md` §7.1 still prints `305 passed`. Do not use 305 as the current total.
- PR bodies were written with a Cursor agent footer (`CURSOR_AGENT_PR_BODY`). Treat them as a record of what was proposed and merged, not as sentences for the README.

Decisions stated in the PR descriptions (one feature per PR):

- PR #1 second OCR pass. Whole-page Tesseract `--psm 6` drops ink outside its block (letterhead, side column, rotated margin, low-contrast). Second pass runs only on raster OCR. Native PDF text layer unchanged. Text-layer lines still win; overlapping OCR lines dropped. Recovery confidence floor `_RECOVERY_MIN_LINE_CONFIDENCE = 70` in `labtrail_extraction.py`. A recovered box too small for the `REDACTED` label withholds the page. Does not split a line the first pass already merged. Tests: `test_second_ocr_pass_recovers_text_the_whole_page_pass_misses`, `test_recovered_lines_are_masked_and_do_not_leak`, `test_second_pass_merge_drops_repeats_and_keeps_new_lines`, `test_second_pass_replaces_a_weak_banner_read_when_the_reread_overlaps_it` in `tests/test_labtrail_extraction.py`. Functions: `_recover_uncovered_lines`, `_merge_ocr_lines`, model id `tesseract-ocr-second-pass`.
- PR #2 reliability harness. Stated scope: measure the local extractor; no retrieval, no prompted model, no fine-tuning. `labtrail_reliability.py`. Targets: native PDF row exact ≥ 98%, scans and photos ≥ 90%, same-bytes repeatability 100%. Perturbation agreement counts two identical misses as agreement and cannot turn a wrong reading into a pass. Exit 0 when native-PDF gates and repeatability hold. Image misses stay **FAIL**. `--strict` also exits 1 on a design-target miss. Verdict logic tested by `tests/test_labtrail_reliability.py`. The numbers in that PR body are the pre-agent run (scan 89% 24/27, flagged scan 81% 22/27, photo 26% 7/27). Current numbers are in the table below.
- PR #3 agentic extraction. `labtrail_agent.run_extraction_agent` is what `app.py` calls on upload and what `scripts/benchmark_extraction.py` scores. No language model and no API key. Tools: PDF text layer, Tesseract, unit lexicon. Plan from inspection, then check, then retry failed rows. Budget `max_steps = 12`, `max_seconds = 20.0`. Stop reasons: `checks_passed`, `budget_steps`, `budget_time`, `no_further_tools`. Every candidate stays `CANDIDATE` / `MANDATORY_EXCEPTION_REVIEW`. Text-layer rows are not rewritten. A value that already parses is not replaced when a second read disagrees. Trace on the review page: expander **How this report was read**. Examples: `docs/agent_traces/`. Tests: `tests/test_labtrail_agent.py` (plan, unit revise, row reread, budgets, `test_agent_never_accepts_even_when_a_tool_marks_a_row_accepted`).
- PR #4 edge-case set. 30 cases, 33 files under `samples/edge_cases/`. Names and values synthetic. Parser not changed to force a pass. Regenerate: `python3 scripts/make_edge_case_reports.py`. Score: `python3 scripts/benchmark_edge_cases.py` or `python3 scripts/benchmark_extraction.py --edge-cases`. Both write `docs/edge_case_results.md`. That file: **20 read correctly, 12 partial, 1 fails** (Tesseract 5.3.4, 2026-12-02). The one fail is `edge_qualitative.pdf` (word results; parser accepts a numeric value only).
- PR #5 bulk review confirm. UI: **Review all and confirm all labs** at the bottom of Review (`app.py`). Not a blind accept. Counts waiting, edited, confidence under 80%, unmapped, already rejected. Checkbox required. Uses the same accept path as the per-row button (`accept_candidate`). A row Accept would refuse stays waiting. Rejected rows stay rejected. One activity-log line. Judgement calls in the PR: fields taken out of a per-row Streamlit form so a bottom button sees the edited text; confidence under 80% can still be confirmed because a single Accept does not refuse those rows; wording is "under 80%" rather than "low". Test: `tests/test_batch_review.py::test_batch_confirm_saves_edits_skips_blocked_rows_and_leaves_rejections`.
- PR #6 one button for the edge-case set. Label **Load synthetic lab result edge cases**, under **Load 3 synthetic sample reports**, column **Demo data**. Same `ingest` path. Second click skips identical bytes (SHA-256), one warning not one per file. Expander **What's in the edge-case set?**. Tests: `tests/test_edge_cases.py` (`test_edge_cases_load_from_one_button_under_the_samples`, `test_edge_case_button_loads_every_file_once`). PR text: load about a minute; confirm lists 33 reports.
- PR #7 bulk report confirm. UI: **Confirm all reports** at the top of the confirm list. Checkbox. Saves laboratory and collection date now in the fields. Skips a report **Confirm report** would refuse and lists the reason. Already-confirmed reports unchanged. Does not accept result rows. Empty collection date is refused (PR: the field used to fall back to today). Button label counts reports the click will confirm. Test: `tests/test_bulk_confirm.py`.
- PR #8 send link and code together. After **Send now**, **Email the link and code** or **Text the link and code**, then preview, then **Confirm and send**. Message: LabTrail, synthetic data, link, 6-digit code, expiry. No lab values and no interpretation (`tests/test_labtrail_delivery.py::test_message_contains_the_link_and_code_and_no_lab_values`). No provider keys in the repo: status `demo`, on-screen **Outbox**, activity log, Sent shares shows demo outbox. Mailto fallback: **Or open this in your email app (not sent by LabTrail)**. Second click on the same channel within 60 seconds refused (`RESEND_COOLDOWN`). Revoked, expired, or locked shares are not sent. Design-report edits named in the PR: FR-22, DR-03, Figure 7, §§7.5.2–7.5.4, FR-22 trace row, SC-04, OQ-09, CL-41. Module: `labtrail_delivery.py` (`deliver`). Providers if configured: SMTP, Resend, SendGrid, Twilio.
- PR #9 vault open. Passphrase and **Open record** / **Encrypt record** are in Streamlit forms with `required=True`, so Tab or Enter submits the text on screen. After a good open, sidebar counts reports, accepted results, and notes. Wrong passphrase, missing file, and damaged or unknown version are different messages. Older files without `sent_shares`, `custom_analytes`, `auto_rejected` still open. Format version still 1. Share test no longer treats a random id that happens to contain `104` as a leaked lab value. `actions/checkout` v5, `actions/setup-python` v6. `requirements.txt`: `streamlit>=1.68`. Tests: `tests/test_vault_open_ui.py`.

**(d) Placeholder**

[Write in your own words: how did you use coding agents, and what did you personally accept or reject?]

- Which of the calls above did you actually decide, and which did you only merge?
- What did you check before merging (a test run, a click-through, a number you did not believe)?
- Name one output you sent back or narrowed. PR #1's second pass and PR #3's "do not replace a parsed digit" are examples you can confirm or correct from your own review.

---

## Demo path for graders

**(a) Heading:** Demo path for graders

**(b) Job of the section.** A reviewer who is not you can run the prototype and walk one normal path and one exception path. Serves Technical Quality (show what works, including failure cases) and Documentation Quality (run instructions and a demonstration path, required by the brief).

**(c) Evidence — setup**

- Python 3.13. Tesseract OCR 5. `packages.txt` lists `tesseract-ocr`.
- `python3 -m pip install -r requirements-dev.txt`
- Optional regenerate: `python3 scripts/make_synthetic_reports.py` then `python3 scripts/make_edge_case_reports.py`
- `streamlit run app.py` or `python3 -m streamlit run app.py`. Local URL `http://localhost:8501`.
- Sidebar radio **Step**: Upload, Review, Timeline, Share (`app.py`).
- Three sample PDFs: `samples/harbor_reference_2026-02-10.pdf` (Harbor Reference Laboratory, collected 2026-02-10), `samples/st_brigid_hospital_2026-05-18.pdf` (St. Brigid Hospital Laboratory, 2026-05-18), `samples/coastal_specialty_2026-09-03.pdf` (Coastal Specialty Clinic Lab, 2026-09-03). Patient name on all three: Jordan Sample. Ground truth: `samples/ground_truth.json`.
- Glucose 6.3 mmol/L is St. Brigid (reference 3.9–5.5). Hemoglobin A1c 44 mmol/mol is Coastal (reference 20–38). LDL 3.1 mmol/L is St. Brigid. Factor used for glucose mmol/L → mg/dL: `18.016` in `CONVERSION_FACTORS` (`labtrail_workflow.py`). The README does not print the converted glucose number; do not invent one.
- No UI screenshots are committed. Sample images in `samples/edge_cases/` are synthetic pages, not app screenshots. README Usage embeds one GitHub video (`user-attachments/assets/aaee10de-607d-4196-93d9-17bcaa1f2155`). Confirm it still matches this UI before you cite it. PR pages link Cursor agent artifacts (not in the git tree).

**(c) Evidence — clicks, three samples**

1. Upload. Header **1 · Upload and confirm reports**. Button label is built as `Load {n} synthetic sample reports` (`n` is the PDF count in `samples/`, currently 3).
2. Selectbox: **Confirm the name associated with each individual lab** or **Confirm all labs belong to me**.
3. Per report: check laboratory and collection date (and printed name if that mode is on). **Confirm report**. Or, at the top, check the acknowledgement, then **Confirm all reports** / **Confirm all N reports**. Empty laboratory or empty collection date stays unconfirmed, with the reason. Nothing is accepted as a result on this page.
4. Sidebar **Review**. Header **2 · Review extracted results**. Each row sits by a crop captioned `Source: page …`. Accept, correct, or reject one row. Or open **Review all and confirm all labs**, read the counts, open **Review all rows still waiting**, check the box, **Confirm all labs**.
5. Identification lines (name, DOB, MRN, address, and similar) are already rejected. Expander text starts `{n} identification lines rejected automatically`. **Restore** puts one back. Optional: **Confirm page {n} is complete** (needed before a masked page can be shared).
6. Sidebar **Timeline**. Header **3 · Timeline**. Pick Glucose: St. Brigid's mmol/L is the converted point; the chart is mg/dL with the other labs. Comparability markers when lab, unit, or reference range changes. Pick Hemoglobin A1c: 44 mmol/mol is listed, not plotted (`test_ifcc_hba1c_is_retained_not_converted`). **Source** on a row opens the crop.
7. Sidebar **Share**. Header **4 · Share with a clinician**. Keep Glucose. **Prepare share**. Masked pages and share JSON. Checkbox **I understand what sharing and revoking can and cannot do**. **Send now**. Page shows the link and the 6-digit code.
8. **Email the link and code**. Read recipient and preview. **Confirm and send**. With no secrets, the Outbox warning is `Outbox — not actually sent…` and the message is on the page. Sent-shares line uses the demo provider. **Text the link and code** is the same pattern.
9. Link shape from `app.py`: `{base}/?share={grant_id}&k={base64url recipient share}`. Open that URL in a new tab. Form **open-share**: **Your email address (the one the patient shared with)** = `clinician@example.org` (that string is the default on the patient share form), **Access code from the patient**, button **Open**.
10. Back on the patient tab, **Revoke** on that share. Refresh the recipient tab. Expected error: `The patient's access for this link has ended (revoked or expired).`
11. Sidebar expander **🔒 Save or open your record**. Passphrase at least 10 characters (`MIN_PASSPHRASE_LENGTH`). **Encrypt record**, then **Download encrypted record** (`labtrail-record.vault`). Later: upload the file, type the passphrase, **Open record**. Sidebar should say how many reports, accepted results, and notes loaded. A wrong passphrase and a damaged file use different messages (`tests/test_vault_open_ui.py`).

**(c) Evidence — edge cases, tests, benchmark**

- Edge cases: same Upload page, button **Load synthetic lab result edge cases** (33 files). Then confirm and review as above. Expander **What's in the edge-case set?**. Measured read: `docs/edge_case_results.md`. A second click does not duplicate files.
- Tests: `python3 -m pytest -q` from the repo root. Postgres tests run when `LABTRAIL_TEST_DATABASE_URL` is set (CI sets it). Locally, without that variable, those tests skip (PR #6 text: 3 skipped).
- Benchmark: `python3 scripts/benchmark_extraction.py` writes `docs/benchmark_results.md`. Exit 0 here means native-PDF gates and repeatability held, not that every condition passed. `python3 scripts/benchmark_extraction.py --strict` exits 1 if any condition misses its target (photo does). Edge scores are not a pass/fail gate.
- End-to-end test that drives the UI: `tests/test_app_smoke.py::test_upload_confirm_review_timeline_share`. Vault UI: `test_encrypted_record_round_trip_through_the_ui`.

**(d) Placeholder**

[Write in your own words: what should a grader click, and what should they expect to see when something is wrong?]

- Which path will you show live, and which path is "run this command"?
- What should the grader notice on the photo or qualitative report so the demo is not only the happy path?
- If your recorded video is older than PRs #5–#9, what will you re-record?

---

## Where to see the AI features

**(a) Heading:** Where to see the AI features

**(b) Job of the section.** Point at the two features the course asked for a bounded AI prototype to show, and say plainly why retrieval (RAG) and fine-tuning are not in this build. Serves Originality (a distinct approach, not a generic chatbot) and Technical Quality (AI only where you can validate it). Canonical pattern: Document Intelligence (ingest, extract, associate, human review, work product). The guide's GenAI extraction service and GenAI report service are not what this prototype runs.

**(c) Evidence — Reliability / Testing**

- README section **Reliability and Testing**.
- Code: `labtrail_reliability.py`. Harness: `scripts/benchmark_extraction.py`. Results: `docs/benchmark_results.md` (generated 2026-12-02, Tesseract 5.3.4).
- UI: each review row caption comes from `describe_candidate_reliability` (method plus value, unit, analyte, and region confidence). Methods shown: `PDF text layer`, `OCR`, `OCR, second pass`, `OCR, row retry` (`METHOD_LABELS` in `labtrail_reliability.py`). A region under 80% is called out. The same 0.80 floor withholds a page from a share (`REGION_CONFIDENCE_FLOOR` in `labtrail_reliability.py`; `redact_source_page` in `labtrail_redaction.py`).
- Activity log: extraction methods on upload; on share prepare, which pages passed the OCR leak check and which were withheld, with the reason.
- Tests: `tests/test_labtrail_reliability.py` (includes `test_photo_miss_stays_a_failure_and_strict_mode_exits_nonzero` and `test_scan_just_under_90_percent_fails_and_is_not_a_pass`).
- Not a CI job. Reason in the README: image scores move between Tesseract builds, and phone photos miss 90% on Ubuntu 24.04's Tesseract 5.3.4.

Current verdict table (copy allowed; source `docs/benchmark_results.md`):

| Condition | Design target | Row exact | Same-bytes repeatability | Perturbation agreement | Verdict |
| :--- | ---: | ---: | ---: | ---: | :--- |
| Native PDF | ≥ 98% | 100% (9/9) | 100% (9/9) | n/a | PASS |
| Native PDF, H/L flag column | ≥ 98% | 100% (9/9) | 100% (9/9) | n/a | PASS |
| Simulated scan | ≥ 90% | 96% (26/27) | 100% (27/27) | 93% (25/27) | PASS |
| Simulated scan, flag column | ≥ 90% | 100% (27/27) | 100% (27/27) | 100% (27/27) | PASS |
| Simulated phone photo | ≥ 90% | 78% (21/27) | 100% (25/25) | 59% (16/27) | FAIL |

Same file, agent retry counts on the first extraction: pdf 0 retries; pdf-flagged 0; scan 2 retries, 2 rows revised, stop `checks_passed` on all 9; scan-flagged 5 retries, 5 revised, `checks_passed` on all 9; photo 18 retries, 17 revised, 26 flagged, stop `checks_passed` 7 and `no_further_tools` 2.

Before the agent, same machine, Tesseract 5.3.4 (README Agentic Workflow and `docs/agent_traces/README.md`): scan 89% (24/27) FAIL, flagged scan 81% (22/27) FAIL, photo 26% (7/27) FAIL, native PDFs 100% both times. Repeatability stayed 100%.

Do not mix in `docs/benchmark_baseline.md` (2026-11-12, Tesseract 5.5.4, before later OCR work: flagged PDF row exact 11%, scan 74%, photo 0%, flagged scan 11%). That file is a baseline, not the current run.

**(c) Evidence — Agentic workflow**

- README section **Agentic Workflow**.
- Entry point: `labtrail_agent.run_extraction_agent`. Called from upload (`app.ingest`) and from the benchmark. Not a side demo.
- Review: expander **How this report was read**. Activity log gets `agent_activity_line`.
- Example traces: `docs/agent_traces/harbor_pdf.json` (plan starts `read_text_layer`, 2 steps, stop `checks_passed`), `harbor_scan_seed2.json` (unit `mg/db` revised to `mg/dL`, row still flagged, confidence under 80%), `harbor_photo_seed2.json` (photo plan; `mg/d.` → `mg/dL`, `y` → `%`). `never_auto_accept` is true in those files.
- Validators in the agent: schema, parsed value, unit lexicon (catalog units when the name matches), catalog match, 80% confidence floor, duplicate catalog hits on one page, row alignment. Failed check can revise unit spelling or re-read that row. Text-layer rows are not rewritten.
- Tests named above in `tests/test_labtrail_agent.py`.

**(c) Evidence — why RAG and fine-tuning are not used**

- No retrieval index, no embedding store, no prompt, and no network call on the extract path. `run_extraction_agent` docstring behavior is local tools only (PR #3; `docs/labtrail_model_extraction_card.md` §1: "There is no language model and no network call").
- `prompt_hash` on each candidate is `sha256` of empty bytes (`labtrail_extraction.py`). It is not a hash of a prompt. Model ids that are real: `pdf-text-layer`, `tesseract-ocr-line`, `tesseract-ocr-second-pass`, `tesseract-ocr-agent-retry`. OCR `model_version` is the Tesseract version string. Text-layer `model_version` is `pdfium-{build}`.
- Principles already in the repo: no interpretation (`FR-13`, `find_interpretive_language`, `C-02`); synthetic data only (`NFR-18`, README Limitations, sidebar notice); no training on patient data (`NFR-01` "no … model training"; model card §1 prohibits "Training or fine-tuning … on patient data").
- Document Intelligence guide: a knowledge store associates candidates, and a GenAI report service writes the work product. LabTrail keeps candidates in the review queue and draws the timeline with versioned unit rules (`CONVERSION_FACTORS`, `plan_chart`). It does not compose a narrative.
- Fine-tuning would need a training set. The only labeled sets in the repo are synthetic (`samples/ground_truth.json`, `samples/edge_cases/ground_truth.json`). The agent still does not accept a row when OCR is wrong.

**(d) Placeholder**

[Write in your own words: where does a grader see each AI feature, and why did you not add RAG or a fine-tune?]

- What will you click so the reliability numbers and the agent trace are visible without reading the code?
- Which project rule made a language model the wrong tool for reading a lab value?
- What would you have had to validate before a retrieved paragraph or a fine-tuned model could be allowed near a result?

---

## Known limitations

**(a) Heading:** Known limitations

**(b) Job of the section.** State what the prototype does not do and which measured misses remain, so claims in the demo match the evidence. Serves Technical Quality (limitations are part of the grade) and Documentation Quality (the brief requires known limitations in the README).

**(c) Evidence**

- Scope: no accounts, no separate grant server. `ShareServer` runs in the app. Without `LABTRAIL_DATABASE_URL`, shares are a local folder and a hosted restart drops them (`README.md` Limitations; `labtrail_sharing.py` module note).
- Hosted Streamlit processes uploads, OCR, decryption, and the link key on the host. The design wanted those on the patient device.
- Link key is query parameter `k`, not the URL fragment. `labtrail_sharing.py` lines 20–22: Streamlit cannot read fragments; the grant service still never receives the recipient half; Python does not reliably zero key material.
- Email and SMS leave the machine only when secrets are set. Otherwise Outbox. Twilio trial: verified numbers only. US A2P 10DLC required before texting arbitrary US numbers (README). Anyone who can open that inbox or phone has both the link and the code. Email is still checked at open. Five wrong codes lock the share and destroy the server key half (`test_wrong_code_or_email_is_denied_and_locks_after_five`).
- Revoke stops later opens. It does not erase a page the recipient already saved (README Security note; design `R-10`).
- OCR: second pass recovers some skipped ink. Strokes that still produce no line are absent from the mask list. Patient page confirmation is the safeguard. Recovery floor 70. A too-small recovered box withholds the page.
- Current misses, Tesseract 5.3.4, agent on (`docs/benchmark_results.md` Misses):
  - `scan/st/seed3`: LDL Cholesterol expected `3.1`, got `31`. That token parses, so the agent does not replace it (`docs/implementation.md` §8; PR #3 limitations).
  - `photo/st/seed3`: LDL expected `3.1`, got `3.4` (also a parsed digit change).
  - Photos also drop rows that never parse: `LDL. Cholesterol`, `Glucose to4 ma/dt. 70-99`, `LDL. Cholesterot`, `Hemoglobin Atc a4 mmol/mol 20-38`.
- Phone photos 78% (21/27) vs 90% target. Verdict **FAIL**. Repeatability on that condition 100% (25/25): the same mistakes come back.
- The older miss `3.1` → `9.1` is in `docs/benchmark_baseline.md` (scan/st/seed1, Tesseract 5.5.4, 2026-11-12), not in the current miss list. The model card §5 still uses `3.1` as `9.1` as an example. Use the current miss list if you name a digit.
- Edge cases (`docs/edge_case_results.md`): 20 read correctly, 12 partial, 1 fails. Fail: qualitative words (Positive, Negative, Reactive, and the rest) stay text. Partials include trailing flags, ranges written with "to" or words, `10^3/uL`, two-column right side, wrapped rows, superseded sentence kept as an extra row, some special units, ambiguous date `05/06/2026` left as a metadata gap, header name labels that do not match, phone-photo pages.
- Barcodes and QR codes are images and are not masked (README Limitations).
- Benchmark is one font and simulated scans. Nine distinct result rows in the main set.
- Agent budget 12 steps and 20 seconds per document. Unit spelling changes only on a unique lexicon near-match. Text-layer characters are not rewritten.
- No recovery phrase. A lost passphrase cannot be reset (`FR-23` is Partial in `docs/implementation.md`).
- No printable recipient summary (`FR-17` Partial).
- A retracted value leaves the timeline and new shares. An already-sent share is not rebuilt (`FR-24` Partial).
- Ratio rows such as `LDL / HDL 1.65` are not parsed as results (model card §6; Roadmap unchecked).
- `docs/implementation.md` §7's test total (382) was not re-run in this session.

**(d) Placeholder**

[Write in your own words: what should a grader not trust this prototype to do?]

- Which limit matters most for a patient, and which matters most for the accuracy claim?
- The scan can read 3.1 as 31 and still look like a number. What do you want the reader to conclude about automatic acceptance?
- Are any limits from your own trials (a real layout, a person trying the share) that are not in these files?

---

## Future expansion

**(a) Heading:** Future expansion

**(b) Job of the section.** Separate the next slice from the prototype so the report does not sound like an unfinished platform. Serves Originality (the bounded approach is intentional) and Technical Quality (the brief: what remains out of scope).

**(c) Evidence — already unchecked on the README Roadmap**

- Review unit-less ratio rows (example in the Roadmap: `LDL / HDL 1.65`) and text results on unparsed lines. Same gap as qualitative `edge_qualitative.pdf` and model card §6.
- Recovery phrase for the record key. Design: 24-word phrase, `FR-23`, `OQ-08`. Prototype: passphrase file only (`labtrail_vault.py`).
- Hosted deployment with the link key in the URL fragment.
- Printable recipient summary. Design `FR-17` includes one. `app.page_recipient` has values, chart, notes, and redacted pages; implementation.md marks printable summary as not built.
- Refresh sent shares after a retraction. Today: revoke and send again (`FR-24` Partial).
- LOINC-aligned test codes. Catalog is `reference/lab_tests.csv`, 191 rows, columns `Analyte Code` and `Test Name`. Codes are internal. Patients can add a name (`add_custom_analyte`); it stays in the encrypted record.

**(c) Evidence — fax, not in the repo**

- No fax sender, no fax gateway, and no "test mode" fax in `labtrail_delivery.py`, the Roadmap, or the design report. Figure 1 of the design report mentions fax only as a way labs release results today.
- Closest built piece: `deliver()` chooses SMTP, Resend, SendGrid, or Twilio, or returns status `demo` (Outbox) when that channel has no keys.
- A share link can be revoked (`ShareServer.revoke` destroys `Server_Share`). A fax, email, or SMS that has already left cannot be pulled back. README already says this for viewed or saved shares. It is also the limit you would have to state if a later gateway sent a fax to a provider.

**(d) Placeholder**

[Write in your own words: what is the next slice, and what must stay true if you add it?]

- Which Roadmap item would you build next, and what evidence would you want before calling it done?
- If you mention fax, how would a test mode show the message without dialing, and what would you tell the patient about a fax that cannot be revoked?
- What will you keep out on purpose (no diagnosis, no training on patient data, no automatic accept)?
