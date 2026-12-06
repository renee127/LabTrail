# LabTrail — AI activity record and documentation advice

Record and checklist only. Do not paste this file into `README.md` or the design report. Documentation Quality marks unedited GenAI prose down. Measured numbers in the tables may be copied. Narrative, the stakeholder story, and the presentation have to be written by the student.

Checked 2026-12-06 against `main` at `2646f80` (merge of PR #10). Times below are `America/New_York` (EST, UTC−5 in December 2026), taken from `git log` author dates on the merge commits. GitHub `merged_at` is the same instant in UTC, off by at most one second. Implementation commits on these PRs are authored `Cursor Agent`. Merge commits are authored `Renee Raven`, committer `GitHub`.

Line numbers for `docs/labtrail_solution_design_report_a2_updated.md` were re-read on this commit (1104 lines). PR #10 did not change that file or the code. The earlier drafts `docs/drafts/design_report_evidence_pack.md` and `docs/drafts/readme_additions_outline.md` were written against `7228174` (after PR #9). Where they disagree with this file, use this file.

Pytest was not installed in the environment that wrote this note, so suite totals were not re-run. Counts marked "PR body" are what that pull request wrote. Counts marked "CI" are GitHub Actions conclusions. `def test_` counts were counted from the tree at each merge and are not the pytest total, because 26 tests are parametrized.

---

## 1. Overview

LabTrail is a patient-controlled longitudinal lab record. A patient uploads a PDF or image, reviews each extracted row beside the crop it came from, and can share a scoped, expiring, revocable encrypted link. The README states the rules the prototype is built around:

- Nothing enters the record until the patient accepts or corrects it beside the source region (`README.md` lines 91–92). Bulk confirm uses that same accept path after a checkbox.
- Every timeline value opens the crop it was read from (lines 93–94).
- The app marks lab, unit, or reference-range changes. It does not say a value is good or bad (lines 95–96). `find_interpretive_language` fails the build if interpretive words appear.
- Synthetic data only (lines 101–102; `NFR-18`). Sample names are fictional (`Jordan Sample` and similar).
- No credentials in the repo. `.gitignore` ignores `.streamlit/secrets.toml`. The committed file is `.streamlit/secrets.toml.example` with placeholders.
- No training on patient data. Model card §1 prohibits training or fine-tuning on patient data and cites `NFR-01`.

Extraction is local: PDF text layer (`pypdfium2`) when a page has at least 20 embedded characters, otherwise Tesseract, plus a second OCR pass on raster ink the first pass missed, plus deterministic parsers, plus `run_extraction_agent`. There is no language model and no retrieval index. `prompt_hash` on candidates is `sha256` of empty bytes (`labtrail_extraction.py`).

How the December work was done, as the student described it for this record: the assistant scoped each feature, a Cursor cloud agent implemented it on a branch, the pull request included tests and CI, and the student reviewed and merged it herself. Git supports the last two steps (merge author `Renee Raven`; CI on `.github/workflows/tests.yml`). The name "Grok Bot" is not a git author. See §3 for what is not in the repo.

Earlier history, before these ten PRs: student commits from 2026-11-01 through 2026-11-28 (domain model, sharing, vault, README, design report). Three November commits are authored `Copilot`. `README.md` line 752 still names GitHub Copilot and Claude only. Appendix B.1 of the design report has 15 design-phase rows and does not list PRs #1–#10.

---

## 2. Chronological activity log

Ten pull requests, all merged to `main`. No other PRs exist on the repo.

| PR | Merged (ET) | Title | `def test_` after merge | CI on the PR head | CI on `main` after merge |
| ---: | :--- | :--- | ---: | :--- | :--- |
| [#1](https://github.com/renee127/LabTrail/pull/1) | 2026-12-01 22:28:57 | Second OCR pass for text whole-page scans miss | 132 | First commit red, fix green | [run 19](https://github.com/renee127/LabTrail/actions/runs/46802867776) green |
| [#2](https://github.com/renee127/LabTrail/pull/2) | 2026-12-01 23:18:56 | Add an extraction reliability harness with pass/fail verdicts | 148 | green | [run 22](https://github.com/renee127/LabTrail/actions/runs/46808969838) green |
| [#3](https://github.com/renee127/LabTrail/pull/3) | 2026-12-01 23:50:44 | Add a bounded extraction agent to the upload path | 166 | green | [run 25](https://github.com/renee127/LabTrail/actions/runs/46812777074) green |
| [#4](https://github.com/renee127/LabTrail/pull/4) | 2026-12-02 13:53:22 | Add synthetic lab result edge cases | 170 | green | [run 28](https://github.com/renee127/LabTrail/actions/runs/46947610083) green |
| [#5](https://github.com/renee127/LabTrail/pull/5) | 2026-12-02 15:04:20 | Confirm ready lab rows together after review | 171 | green | [run 31](https://github.com/renee127/LabTrail/actions/runs/46959181574) green |
| [#6](https://github.com/renee127/LabTrail/pull/6) | 2026-12-02 16:51:00 | Load synthetic edge cases from one upload button | 172 | green | [run 34](https://github.com/renee127/LabTrail/actions/runs/46978784984) green |
| [#7](https://github.com/renee127/LabTrail/pull/7) | 2026-12-02 17:26:37 | Confirm ready reports together after review | 174 | green | [run 37](https://github.com/renee127/LabTrail/actions/runs/46985015980) **red** (pytest only) |
| [#8](https://github.com/renee127/LabTrail/pull/8) | 2026-12-02 18:02:29 | Send the share link and access code together by email or text | 194 | green | [run 40](https://github.com/renee127/LabTrail/actions/runs/46990872468) green |
| [#9](https://github.com/renee127/LabTrail/pull/9) | 2026-12-02 18:51:28 | Fix opening a saved record and the flaky test on main | 201 | green | [run 43](https://github.com/renee127/LabTrail/actions/runs/46998367183) green |
| [#10](https://github.com/renee127/LabTrail/pull/10) | 2026-12-03 09:57:58 | Add evidence drafts for the final README and design report | 201 | green | [run 46](https://github.com/renee127/LabTrail/actions/runs/47132835701) green |

CI is `.github/workflows/tests.yml` on push and pull_request. Job `pytest`: Ubuntu 24.04, Python 3.13, Tesseract from `packages.txt`, Postgres 16, `python -m pytest -q`. Job `deploy-check`: runtime deps only, Streamlit AppTest loads the three sample PDFs. The OCR harness is not a CI job (comment at lines 40–45; that comment is stale, see §5).

`main` was already red before PR #1. Actions run 14 (2026-11-29, commit `c72c935`, "Bias Detection & Evaluation Metrics") failed. The same collection error was read from the PR #1 log (below).

### PR #1 — second OCR pass

- **Why.** Whole-page Tesseract (`--psm 6`) drops ink outside its block: banner letterheads, side columns, rotated margin notes, low-contrast lines. Those lines never reached review or masking. Student request: a second pass for scans, keep a line only at confidence ≥ 70.
- **What changed.** Second pass runs only on raster OCR. It finds uncovered ink, re-reads crops, and appends lines that are not repeats. Native PDF text layer is unchanged. Text-layer lines still win.
- **Key files.** `labtrail_extraction.py` (`_RECOVERY_MIN_LINE_CONFIDENCE = 70.0`, `_recover_uncovered_lines`, model id `tesseract-ocr-second-pass`), `tests/test_labtrail_extraction.py`, `tests/test_explanation_audit.py`. Also small edits to `README.md`, `docs/implementation.md`, `docs/labtrail_model_extraction_card.md`. Diff: 6 files, +786 / −64.
- **Results.** On Tesseract 5.3.4, row-exact did not change (PR body): native PDF 100%, flagged PDF 100%, scan 89%, flagged scan 81%, phone photo 26% (3 extra rows, metadata 81%). The second pass does not rewrite result rows. Those numbers are the pre-agent scores. Current scores are in PR #3.
- **Tests.** PR body, after the fix: 271 passed, 3 skipped.
- **CI.** Commit `ed8e0a7` failed [run 15](https://github.com/renee127/LabTrail/actions/runs/46801041945) and [run 16](https://github.com/renee127/LabTrail/actions/runs/46801067762). Pytest job log: `ModuleNotFoundError: No module named 'labtrail_explanation_audit'` while collecting `tests/test_explanation_audit.py`. `deploy-check` passed. The import was already on `main`; this PR did not add it. Commit `60cc82b` ("Skip explanation-audit tests until their module exists") made [run 17](https://github.com/renee127/LabTrail/actions/runs/46801897059) and [run 18](https://github.com/renee127/LabTrail/actions/runs/46801901702) green.
- **Still true.** A file named `labtrail_explanation_audit` (no `.py`) has been in the tree since `c72c935` (2026-11-28 23:53:40 ET). Python cannot import it. The three tests still skip. `import labtrail_explanation_audit` still raises `ModuleNotFoundError` on this checkout.

### PR #2 — Reliability / Testing harness

- **Why.** Course AI feature: measure the local extractor. Stated scope in the PR: no retrieval, no prompted model, no fine-tuning.
- **What changed.** `scripts/benchmark_extraction.py` scores row-exact against hand-labeled ground truth, extracts each file twice, and compares scan/photo seeds. `labtrail_reliability.py` holds the targets and the pass/fail verdict. Review shows method and per-field confidence. Activity log records methods on upload and, when a share is prepared, which pages passed the OCR leak check and which were withheld, with the reason.
- **Rules.** Native PDF row-exact ≥ 98%. Scans and photos ≥ 90%. Same-bytes repeatability must be 100%. Perturbation agreement counts two identical misses as agreement, so it cannot turn a wrong reading into a pass. Exit 0 when native-PDF gates and repeatability hold. `--strict` also exits 1 on any design-target miss. The harness is not a CI job. `tests/test_labtrail_reliability.py` covers the verdict logic.
- **Key files.** `labtrail_reliability.py`, `scripts/benchmark_extraction.py`, `docs/benchmark_results.md`, `app.py`, `tests/test_labtrail_reliability.py`, `.github/workflows/tests.yml`. Diff: 12 files, +1326 / −109.
- **Results (Tesseract 5.3.4, before the agent, PR body).** These are the "before" column. Do not quote them as the current score.

| Condition | Target | Row exact | Repeatability | Perturbation agreement | Verdict |
| :--- | ---: | ---: | ---: | ---: | :--- |
| Native PDF | ≥ 98% | 100% (9/9) | 100% (9/9) | n/a | PASS |
| Native PDF, flag column | ≥ 98% | 100% (9/9) | 100% (9/9) | n/a | PASS |
| Simulated scan | ≥ 90% | 89% (24/27) | 100% (27/27) | 78% (21/27) | FAIL |
| Simulated scan, flag column | ≥ 90% | 81% (22/27) | 100% (26/26) | 70% (19/27) | FAIL |
| Simulated phone photo | ≥ 90% | 26% (7/27) | 100% (25/25) | 7% (2/27) | FAIL |

- **Tests.** PR body: 287 passed, 3 skipped. Command `python3 scripts/benchmark_extraction.py` exit 0.
- **CI.** Green on the PR and on `main`.

### PR #3 — agentic extraction workflow

- **Why.** Second course AI feature: plan, act, validate, retry failing rows on the real upload path. The agent never accepts a row.
- **What changed.** `labtrail_agent.run_extraction_agent` is what `app.py` calls on upload and what the benchmark scores. No language model and no API key. Tools: PDF text layer, Tesseract, unit lexicon.
  1. Plan from inspection (text layer vs scan vs photo).
  2. Act with the existing pipeline, including the second OCR pass.
  3. Check schema, parsed value, unit lexicon, catalog match, 80% confidence floor, duplicate catalog hits, row alignment.
  4. Retry only failing rows. Budget: `max_steps = 12`, `max_seconds = 20.0`. Stop reasons: `checks_passed`, `budget_steps`, `budget_time`, `no_further_tools`.
- A value that already parses is not replaced when a second read disagrees. Text-layer characters are not rewritten. Every candidate stays `CANDIDATE` / `MANDATORY_EXCEPTION_REVIEW`.
- Trace is stored on the upload. Review expander: **How this report was read** (`app.py` line 1058). Examples in `docs/agent_traces/` (`harbor_pdf.json`, `harbor_scan_seed2.json`, `harbor_photo_seed2.json`).
- **Key files.** `labtrail_agent.py`, `tests/test_labtrail_agent.py`, `app.py`, `scripts/benchmark_extraction.py`, `docs/benchmark_results.md`, `docs/agent_traces/`. Diff: 14 files, +2400 / −280.
- **Results, same machine, Tesseract 5.3.4 (PR body and current `docs/benchmark_results.md`).** Row exact means value, unit, and reference range all match.

| Condition | Before | After | Verdict after |
| :--- | ---: | ---: | :--- |
| Native PDF | 100% (9/9) | 100% (9/9) | PASS |
| Native PDF, flag column | 100% (9/9) | 100% (9/9) | PASS |
| Simulated scan | 89% (24/27) | 96% (26/27) | PASS |
| Simulated scan, flag column | 81% (22/27) | 100% (27/27) | PASS |
| Simulated phone photo | 26% (7/27) | 78% (21/27) | FAIL (target 90%) |

Repeatability stayed 100% on every condition. Perturbation agreement moved with the edits (scans 78% → 93%, flagged scans 70% → 100%, photos 7% → 59%). Agreement is not accuracy. Exit code 0. `--strict` exits 1 because of the photo row.

Known limit, still in `docs/benchmark_results.md`: a misread digit that still parses is kept. Scan seed 3 reads LDL Cholesterol `3.1` as `31`. Photo seed 3 reads `3.1` as `3.4`. Photo lines that never parse stay missing (`LDL. Cholesterol`, `Glucose to4 ma/dt. 70-99`, `LDL. Cholesterot`, `Hemoglobin Atc a4 mmol/mol 20-38`).

Agent activity on the first extraction (`docs/benchmark_results.md`): pdf 0 retries; pdf-flagged 0; scan 2 retries, 2 revised, `checks_passed` on all 9; scan-flagged 5 retries, 5 revised, `checks_passed` on all 9; photo 18 retries, 17 revised, 26 flagged, stop `checks_passed` 7 and `no_further_tools` 2.

- **Tests.** PR body: 305 passed, 3 skipped. Includes `test_agent_never_accepts_even_when_a_tool_marks_a_row_accepted`.
- **CI.** Green on the PR and on `main`.

### PR #4 — synthetic edge-case set

- **Why.** A labeled set of awkward layouts, separate from the three demo samples, scored without changing the parser to force a pass.
- **What changed.** 30 fictional cases, 33 files under `samples/edge_cases/` (JPEG/PNG twins where the case is a scan, a photo, or a pen note), plus `manifest.json` and `ground_truth.json`. Generator: `python3 scripts/make_edge_case_reports.py`. Score: `python3 scripts/benchmark_edge_cases.py` or `python3 scripts/benchmark_extraction.py --edge-cases`. Both write `docs/edge_case_results.md`. Upload page originally listed the cases one by one (PR #6 later collapsed that).
- **Key files.** `scripts/make_edge_case_reports.py`, `scripts/benchmark_edge_cases.py`, `samples/edge_cases/`, `docs/edge_case_results.md`, `tests/test_edge_cases.py`, `app.py`. Diff: 43 files, +6354 / −5.
- **Results.** `docs/edge_case_results.md`, Tesseract 5.3.4, 2026-12-02: **20 read correctly, 12 partial, 1 fails.** The fail is `edge_qualitative.pdf` (Positive, Negative, Reactive, and the rest). The parser accepts a numeric value only. Not a pass/fail gate.
- **Tests.** PR body: 341 passed, 3 skipped.
- **CI.** Green on the PR and on `main`.

### PR #5 — review all and confirm all labs

- **Why.** Confirm every ready result row from the bottom of Review, still with the same refuse rules as one-row Accept.
- **What changed.** Subheader **Review all and confirm all labs** (`app.py` line 836). Counts waiting, edited, confidence under 80%, unmapped, already rejected. Checkbox required. Uses `accept_candidate`. A row Accept would refuse stays waiting. Rejected rows stay rejected. One activity-log line. Fields were taken out of a per-row Streamlit form so a button at the bottom can see the edited text. Confidence under 80% can still be confirmed, because a single Accept does not refuse those rows. The share withholds a page under 80% region confidence. That is a different gate.
- **Key files.** `app.py`, `tests/test_batch_review.py`, `docs/implementation.md`, `docs/project_reference.md`, `README.md`. Diff: 5 files, +603 / −79.
- **Check named in the PR.** On `edge_long_panel.pdf` (28 rows): glucose edited 96 → 95, sodium value cleared. After the checkbox, 27 accepted (1 edited), sodium skipped, 2 rejected rows stayed rejected.
- **Tests.** PR body: "358 collected with the Postgres backend, 3 skipped." It does not say "358 passed." Not re-run here. `def test_` at this merge is 171.
- **CI.** Green on the PR and on `main`.

### PR #6 — one button for the edge-case set

- **Why.** Thirty separate load cards were too many. One button, plus a way to see what the set contains.
- **What changed.** Button **Load synthetic lab result edge cases**, under **Load 3 synthetic sample reports**, column **Demo data**. Same ingest path. Second click skips identical bytes (SHA-256) and reports that once. Expander **What's in the edge-case set?** (`app.py` line 554).
- **Key files.** `app.py`, `tests/test_edge_cases.py`, `scripts/make_edge_case_reports.py`, `README.md`. Diff: 4 files, +176 / −53.
- **Tests.** PR body: 343 passed, 3 skipped, and it calls those three skips Postgres tests that run only when `LABTRAIL_TEST_DATABASE_URL` is set. That parenthetical does not match the code. The three skips are `tests/test_explanation_audit.py` (module not importable). Postgres is not a skip: `tests/test_labtrail_sharing.py` adds `postgres` to the server fixture's parameter list only when that variable is set, so a run with it collects more cases. 343 is also lower than PR #5's "358 collected" even though this branch contains PR #5 (`def test_` went from 171 to 172). Both numbers are left as written. They were not re-run.
- **CI.** Green on the PR and on `main`.

### PR #7 — confirm all reports; collection dates no longer auto-filled

- **Why.** Confirm every ready report from the top of the report list. Stop filling a blank collection date with today.
- **What changed.** Subheader **Confirm all reports** (`app.py` line 381). Button label counts reports the click will confirm (`Confirm all N reports`). Checkbox required. Saves the laboratory and collection date now in the fields. Skips a report **Confirm report** would refuse and lists the reason. Already-confirmed reports stay as they are. Does not accept result rows. One activity-log line. Diff of `9ec161d` removes `value=s.collected or date.today()` on the collection-date field. An empty date is refused ("Enter the collection date.").
- **Key files.** `app.py`, `tests/test_bulk_confirm.py`, `docs/implementation.md`, `docs/project_reference.md`, `README.md`. Diff: 7 files, +566 / −64.
- **Tests.** PR body: "The suite collects 348 tests (3 skipped)." Not re-run here. `def test_` at this merge is 174.
- **CI.** PR checks green ([run 35](https://github.com/renee127/LabTrail/actions/runs/46984557293), [run 36](https://github.com/renee127/LabTrail/actions/runs/46984603407)). After merge, [run 37](https://github.com/renee127/LabTrail/actions/runs/46985015980) on `ac50f5d`: `pytest` failed, `deploy-check` passed. Cause is the flake fixed in PR #9, not a bulk-confirm assertion. The PR was green and `main` was not.

### PR #8 — email or text the link and the code together

- **Why.** Student decision, called option C in the request for this file (that label is not in the repo): send the link and the 6-digit code together by default, and revise FR-22. FR-22 originally required an out-of-band second factor. See §3.
- **What changed.** After **Send now**, **Email the link and code** or **Text the link and code**, then a preview, then **Confirm and send**. The message says a patient shared lab results through LabTrail, that the data are synthetic, and it includes the link, the code, and the expiry. No lab values and no interpretation (`tests/test_labtrail_delivery.py`). No provider keys in the repo. With none configured, status is `demo`, the message is an on-screen **Outbox**, the activity log records the attempt, and Sent shares shows `demo outbox (not actually sent)`. Mailto fallback remains: **Or open this in your email app (not sent by LabTrail)** (`app.py` lines 1431–1433). LabTrail does not send that one. Same channel again within 60 seconds is refused (`RESEND_COOLDOWN`). Revoked, expired, or locked shares are not sent. Real sending uses Streamlit secrets or the same environment names (SMTP, Resend, SendGrid, Twilio). Example: `.streamlit/secrets.toml.example`.
- Design-report edits in this PR: `docs/labtrail_solution_design_report_a2_updated.md` — FR-22, the line 132 intro, SC-04, OQ-09, §7.1 step 4, §7.5.2 delivery bullet, §7.5.3 step 2, §7.5.4, DR-03, the FR-22 trace row, Figure 7 send and open steps, CL-41. `docs/labtrail_solution_design_report_111326_updated.md` was not edited. It has no CL-41.
- The sentence "nothing is emailed automatically" was removed from `app.py` in this PR (it was at line 1463 of `ac50f5d`, the share note). The only remaining hit is the negative assertion in `tests/test_app_smoke.py` line 136.
- **Key files.** `labtrail_delivery.py`, `tests/test_labtrail_delivery.py`, `app.py`, `.streamlit/secrets.toml.example`, `.gitignore`, `README.md`, `docs/implementation.md`, the a2 design report. Diff: 10 files, +1662 / −47.
- **Tests.** PR body: 382 collected, 379 passed, 3 skipped. This is the figure `docs/implementation.md` §7 still prints. `def test_` at this merge is 194.
- **CI.** Green on the PR and on `main`. Run 37 was still the last red `main` run; this merge did not fix that flake.

### PR #9 — vault open, and the flake on main

- **Why.** Two separate defects.
  1. Opening a saved record: the passphrase box and **Open record** did not submit together. Streamlit sends the passphrase when the box loses focus. Tab from the box lands on the show/hide icon, which is still inside the box, so Open record ran with an empty passphrase and said the passphrase was wrong.
  2. `main` after PR #7: the share test searched the stored grant for the digits `104` (the synthetic lab value). A random grant id that happened to contain `104` failed the test. PR checks had passed.
- **What changed.** **Open record** and **Encrypt record** each sit in a form with a required passphrase box, so Tab or Enter submits the text on screen. Whitespace around the passphrase is ignored. After a good open, the sidebar counts reports, accepted results, and notes. Wrong passphrase, missing file, and damaged or unknown version are different messages. Older files without `sent_shares`, `custom_analytes`, or `auto_rejected` still open. Format version is still 1. Encryption was not changed in a way that rejects older files. The share test ignores random ids and hashes and uses grant id `52f09822-4104-4b57-a6e1-ab530b60e0e1`, which contains `104` on purpose (`tests/test_labtrail_sharing.py` lines 79–84). `actions/checkout` v5, `actions/setup-python` v6 (drops the Node.js 20 deprecation warning). `requirements.txt`: `streamlit>=1.68` because the passphrase box uses `required`.
- **Key files.** `app.py`, `labtrail_vault.py`, `tests/test_vault_open_ui.py`, `tests/test_labtrail_vault.py`, `tests/test_labtrail_sharing.py`, `tests/test_app_smoke.py`, `.github/workflows/tests.yml`, `requirements.txt`. Diff: 8 files, +371 / −52. Does not change `labtrail_delivery.py`.
- **Tests.** PR body does not give a pytest total. This merge adds 7 `def test_` functions (194 → 201). Not re-run here.
- **CI.** Green on the PR and on `main` ([run 43](https://github.com/renee127/LabTrail/actions/runs/46998367183)). The assertion text of run 37 was not re-read from the Actions log (the fetched tail was container cleanup). The cause above is the PR body plus the test as it stands now.

### PR #10 — README outline and design-report evidence pack

- **Why.** Scaffolding for the CEN 4010 write-up. The README and the design report stay unedited so the student writes the narrative.
- **What changed.** Added `docs/drafts/readme_additions_outline.md` and `docs/drafts/design_report_evidence_pack.md`. No code. Diff: 2 files, +1046.
- **Tests.** No new tests. `def test_` stays 201.
- **CI.** Green on the PR and on `main` ([run 46](https://github.com/renee127/LabTrail/actions/runs/47132835701)), both `pytest` and `deploy-check`. The pytest summary line was not in the fetched log tail.
- **Correction to the outline.** It says all nine PRs merged on 2026-12-02. That is the UTC date. In Eastern time, PRs #1–#3 merged on the evening of 2026-12-01. The outline also stops at PR #9, because this PR is #10.

---

## 3. Decisions and investigations that did not produce code

### Assignment scope

Recorded from the student's instruction for this file. Not found in the repo, and not found as a named rejection in the uploaded CEN 4010 brief.

- The student limited the AI-feature assignment to the CEN 4010 files plus the teacher's feature table. CodePath Unit 8 and the Applied AI instructions were set aside.
- The teacher's table, as the student named it: RAG, Agentic Workflow, Fine-Tuned/Specialized Model, Reliability/Testing System.
- The uploaded brief (`CEN4010-Final-Project`, marked "WORK IN PROGRESS – FOR PREVIEW ONLY") says to use retrieval, agentic workflows, or model adaptation only when they fit and the student can validate them. It does not print that four-row table. Confirm the table against the copy the instructor actually issued (§6).

What the repo shows: two of those four were built.

| Feature | In this repo |
| :--- | :--- |
| Reliability / Testing | Built. PR #2. `labtrail_reliability.py`, `scripts/benchmark_extraction.py`. README section "Reliability and Testing". |
| Agentic workflow | Built. PR #3. `labtrail_agent.run_extraction_agent`. No language model. README section "Agentic Workflow". |
| RAG | Not built. No retrieval index, no embedding store, no prompt on the extract path. |
| Fine-tuned / specialized model | Not built. Off-the-shelf Tesseract and PDFium. Model card §1 prohibits training or fine-tuning on patient data. |

Reasons recorded for this file, matched to requirements that are in the report:

- A clinical chat or an interpreter would characterize values. That conflicts with `FR-13`, `C-02`, and the README rule that the app never says a value is good or bad.
- RAG would retrieve text into the extract or review path. `NFR-08` (design report line 172) still says generative models run only in Classify and Extract and that every candidate logs a model id, version, and prompt hash. There is no such model. Adding retrieval would mean amending `NFR-08` and showing that a retrieved paragraph cannot change a number. That amendment was not made.
- Fine-tuning on patient data is prohibited (`NFR-01`, model card §1). The only labeled sets in the repo are synthetic.

### Email, before PR #8

Verified in git. Before PR #8, **Send now** created the encrypted link and the 6-digit code, and the share page offered a `mailto:` link (`st.link_button`, "Email the link (opens your email app)"). That opened a draft in the patient's mail app. There was no SMTP, Resend, SendGrid, or Twilio call. Encrypt, link, code, five-failure lockout, revoke, and expiry already worked (`labtrail_sharing.py`, from the November commits). The share note said the key was "in a query parameter instead of the URL fragment, and nothing is emailed automatically." PR #8 removed that sentence and added real delivery plus the Outbox.

### Fax to a provider

Evaluated and deferred. The vendor notes (Twilio Programmable Fax discontinued; Telnyx, Documo, Sinch as alternatives) are the student's investigation. They are not in the repo. Do not state them as something the code comments say.

What is in the repo:

- No fax sender, no fax gateway, and no fax test mode in `labtrail_delivery.py`, the README Roadmap, or the design report.
- Design-report Figure 1 mentions fax as a channel labs use today. That is the world before LabTrail, not a built gateway.
- `deliver()` chooses SMTP, Resend, SendGrid, or Twilio, or returns status `demo`.
- A share link can be revoked (`ShareServer.revoke` destroys `Server_Share`). A fax, email, or SMS that has already left cannot be pulled back. The README already says this for a page the recipient saved.

If fax is mentioned later: a pluggable gateway with a test mode that shows the message and does not dial; say that a sent fax cannot be revoked or expired; real PHI would need a HIPAA business associate agreement. None of that is built.

### Same-channel delivery (the choice called option C)

The label "option C" is not in the repo. The decision is. CL-41 (design report line 1073) revises FR-22 so the code does not have to travel on a separate channel. The patient may send the link and the code together by email or SMS. Still required: the link, the code, the recipient email, five-attempt lockout, expiry, revoke. The tradeoff is written in the changelog: the inbox or phone holds both pieces. The code stays out of the URL.

Older sentences were not all updated. See §5.

---

## 4. AI features map

| Feature | Status | Where in the UI | Files | Command | Evidence |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Reliability / Testing | Built. Photo condition FAIL is kept. Not a CI job. | Review row caption: method plus value, unit, analyte, and region confidence. Methods: `PDF text layer`, `OCR`, `OCR, second pass`, `OCR, row retry`. Region under 80% is called out. Activity log: methods on upload; on share prepare, pages passed or withheld and why. | `labtrail_reliability.py`, `scripts/benchmark_extraction.py`, `tests/test_labtrail_reliability.py` | `python3 scripts/benchmark_extraction.py` (exit 0 if native-PDF gates and repeatability hold). Add `--strict` to fail the process on the photo miss. | `docs/benchmark_results.md` (2026-12-02, Tesseract 5.3.4). README section "Reliability and Testing". |
| Agentic workflow | Built. Plan / act / check / retry. 12 steps, 20 s. Never accepts a row. | Review expander **How this report was read**. One activity-log line per upload. | `labtrail_agent.py` (`run_extraction_agent`), called from `app.ingest` and from the benchmark. `tests/test_labtrail_agent.py` | Same benchmark command. The scored call is the agent. | `docs/agent_traces/`. `docs/benchmark_results.md` "Extraction agent" table. README section "Agentic Workflow". |
| Second OCR pass | Built. Part of extraction, not a third course feature. Raster only. Floor 70. | Method label `OCR, second pass` when that pass produced the line. | `labtrail_extraction.py` | Covered by `tests/test_labtrail_extraction.py` (`test_second_ocr_pass_recovers_text_the_whole_page_pass_misses` and the mask tests). | PR #1. Model card §1 item 2. |
| RAG | Not used. | Nowhere. | None. | None. | Model card §1: no language model and no network call on the agent. `prompt_hash` is `sha256` of empty bytes. |
| Fine-tuned / specialized model | Not used. | Nowhere. | None. | None. | Model card §1 and §3. Engines are Tesseract 5 and PDFium. |
| Edge-case measurement | Built. Not an AI feature and not a pass/fail gate. | Upload: **Load synthetic lab result edge cases**, expander **What's in the edge-case set?** | `scripts/make_edge_case_reports.py`, `scripts/benchmark_edge_cases.py`, `samples/edge_cases/`, `tests/test_edge_cases.py` | `python3 scripts/benchmark_edge_cases.py` | `docs/edge_case_results.md`: 20 read correctly, 12 partial, 1 fails. |
| Email / SMS delivery | Built, with a demo Outbox. Not an AI feature. | Share page after **Send now**. | `labtrail_delivery.py`, `tests/test_labtrail_delivery.py` | App buttons. Secrets in `.streamlit/secrets.toml` (gitignored) or environment variables. | README "Email and text". Design report CL-41. |

Current verdict table, from `docs/benchmark_results.md` (copy allowed):

| Condition | Target | Row exact | Repeatability | Perturbation agreement | Verdict |
| :--- | ---: | ---: | ---: | ---: | :--- |
| Native PDF | ≥ 98% | 100% (9/9) | 100% (9/9) | n/a | PASS |
| Native PDF, flag column | ≥ 98% | 100% (9/9) | 100% (9/9) | n/a | PASS |
| Simulated scan | ≥ 90% | 96% (26/27) | 100% (27/27) | 93% (25/27) | PASS |
| Simulated scan, flag column | ≥ 90% | 100% (27/27) | 100% (27/27) | 100% (27/27) | PASS |
| Simulated phone photo | ≥ 90% | 78% (21/27) | 100% (25/25) | 59% (16/27) | FAIL |

Do not cite `docs/benchmark_baseline.md` (2026-11-12, Tesseract 5.5.4: flagged PDF 11%, scan 74%, photo 0%, flagged scan 11%, and a `3.1` → `9.1` miss) as the current run.

`docs/implementation.md` §6, for a planned-versus-built table: **14 Built, 10 Partial, none marked Not built.** Built: FR-01, FR-05, FR-07, FR-08, FR-09, FR-10, FR-12, FR-13, FR-14, FR-15, FR-16, FR-19, FR-20, FR-22. Partial: FR-02, FR-03, FR-04, FR-06, FR-11, FR-17, FR-18, FR-21, FR-23, FR-24. Re-read that table before summarizing a gap. The §7 test total on the next line is stale (§5).

---

## 5. Documentation advice

Priority is what a grader hits first if the report and the README disagree with the app. Write the replacement in your own words. Direction only.

Rubric shorthand: DocQ = Documentation Quality (30), TechQ = Technical Quality (30), Orig = Originality (20), Prob = Problem Reality (20).

### High

| # | Pri | Rubric | File and place | Current text (short) | True now | Direction |
| ---: | :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | High | DocQ, TechQ | `docs/labtrail_solution_design_report_a2_updated.md` L8, L10 | `Course: CEN 5035 — Software Engineering` and `Date: 11/13/26 (Cryptographic & Security Revision)` | Uploaded brief title is CEN 4010 and is marked work in progress. Prototype PRs merged 2026-12-01 through 2026-12-03. Benchmark date is 2026-12-02. | Put the course code that is on the assignment you will submit. Date the prototype revision separately from the 11/13 cryptography revision. Confirm the code yourself (§6). The same course line is on `docs/labtrail_solution_design_report_111326_updated.md` L8. |
| 2 | High | Orig, TechQ | a2 report L30 (§1.3) | "Generative AI is restricted exclusively to document classification and candidate row extraction." Also "non-deterministic AI extraction (`Z4`)." | Upload runs the text layer or Tesseract, `_parse_result_line`, and `run_extraction_agent`. No language model. `specimen_type` is always `None`. | Say what actually classifies nothing and what extracts. Keep the prohibition on interpretation. Keep DR-05 (no LLM unit conversion); that row matches the code. |
| 3 | High | TechQ, DocQ | a2 report L24 (§1.2) | "built as a zero-knowledge hosted service with a trusted client (`Z1`)." The next sentence says the pipeline "classifies each document, extracts individual result rows." | One local Streamlit process. Encryption is `cryptography` in that process, not Web Crypto on the patient device. README Limitations say a hosted deploy processes data on the host. | Split "what this demo runs" from "what the hosted design still specifies." One path: upload, review, timeline, share, outbox, revoke, vault file. |
| 4 | High | TechQ, DocQ | a2 report Figure 3, L428 | `CMP-13: Candidate Row Extractor (VLM/OCR)` inside ephemeral Z4. L402 says Z4 executes classification and extraction and purges memory. | No worker process. Extraction stays in the Streamlit process. CMP-12 "classifies lab report type" (L462) is not built. | Either retitle the box for the prototype or add a second figure. `docs/implementation.md` Figure 1 already draws the local app. Name the second OCR pass, the agent, the harness, and `labtrail_delivery.py`, which are missing from the CMP table (L455–L464). |
| 5 | High | TechQ | a2 report Appendix B.2 L1101–L1102 | The 7-increment plan and latency targets "await empirical benchmarking." NFR-09 gates "require assembling and validating" a synthetic corpus. | The prototype exists. Corpus is `samples/` and `samples/edge_cases/`. Accuracy is measured. Photo is 78% (21/27) and FAIL. Latency (NFR-11) and distributed revocation (NFR-12) were not measured. | Replace "not done" with the measured table and the gaps that are still open: latency, leases, clinician timed test (L1103, no notes in the repo), no portal import (L1104, still true, `C-05`). |
| 6 | High | TechQ, DocQ | a2 report Figure 5 (L811–L836) | Per-candidate accept or reject. Caption: no transition to `ACCEPTED` without a patient event. | That caption is still true. The UI also has **Confirm all reports** (top of the confirm list) and **Review all and confirm all labs** (bottom of Review). Each needs a checkbox and uses the single-item refuse rules. Figure 5 has no bulk transition. | Add the two transitions or a note under the figure. Point at implementation.md Figures 3a and 3b, which already include bulk confirm and the Outbox. Do not draw bulk confirm as an automatic accept. |
| 7 | High | TechQ, DocQ | FR-22 was updated. These were not. | CL-10 L1033: "out-of-band second-factor." CL-22 L1048: "per-session out-of-band second-factor." IF-05 L521: request is `grant_id`, `second_factor_proof`, `session_nonce`. Figure 6 L845–L846: "2FA". Increment 3 L939: "`FR-22` 2FA verification." Figure 7 L898: "Verify 2FA" and a bounded lease. NFR-04 trace row L989. R-10 L500: "per-session 2FA (`FR-22`)." Exception rows 29–30 L723–L724: "second factor." | Open requires grant id, recipient share, email, and access code. Lock at 5 failures matches. There is no `session_nonce` in the retrieve call. Link and code may travel together (CL-41 L1073, FR-22 L157). | Mark CL-10 and CL-22 as superseded by CL-41, or rewrite them. One sentence a grader should remember: together is allowed; the inbox holds both; email is still checked; five failures, expiry, and revoke still destroy the server key half. CL-37 L1066 uses "out-of-band" for the URL fragment (HTTP isolation). That is a different meaning. Do not merge it with CL-41. |
| 8 | High | TechQ, DocQ | a2 report OQ-09 L485; Figure 7 L889–L895; §7.1 step 4 L511; §7.5.2 fragment bullet; §7.5.3; §7.5.4 L779 | Browser extracts `#<Recipient_Share>` and decrypts with Web Crypto. Figure 7 displays `https://.../share/grant_id#Recipient_Share`. §7.5.4 still describes fragment scrubbing, and also allows same-channel delivery. | App link is `{base}/?share={grant_id}&k={base64url}`. `labtrail_sharing.py` says Streamlit cannot read fragments. Recipient page is a Python form, not `window.location.hash`. With no provider, the message stays in the Outbox. Figure 7 has no Outbox alternative. | For OQ-09, say what the clinician types (email and code) and where the key is (query parameter). Keep fragment-and-Web-Crypto only if you still mean the planned host. The delivery bullet in §7.5.2 matches PR #8. The fragment bullet above it does not match the app. |
| 9 | High | DocQ, TechQ | `docs/labtrail_solution_design_report_111326_updated.md` L157, L511, L763 | FR-22: "separate out-of-band second factor." No CL-41 anywhere in the file (1099 lines). | The a2 file has the revision. `docs/README.md` points graders at the a2 file. | If the submitted PDF is built from the 111326 markdown, or from `docs/drafts/LabTrail_Solution_Design _Report_111326.pdf`, the same-channel revision disappears. Those PDFs were not text-extracted for this note. Build or export from the a2 file after you edit it, and say which file is the submission. |
| 10 | High | DocQ, TechQ | `README.md` L752 (Acknowledgments). No "AI-assisted development" section. | "Developed with AI assistance (GitHub Copilot and Claude); see Appendix B" of the design report. | Copilot authored three November commits. Appendix B.1 stops at 15 design rows and does not list PRs #1–#10. December implementation commits are `Cursor Agent`. The brief asks the README for an AI-assisted development record: purpose, setup, run, test, architecture, data boundaries, AI record, limits, demo path. | Add a short record in your own words: what you scoped, what you merged, what you rejected, CI, and the two AI features. Keep Copilot if those November commits were yours to accept. Do not leave Claude as the only assistant if you cannot say what Claude wrote. The outline in `docs/drafts/readme_additions_outline.md` is a fact list for that section, not prose to paste. Fix its "all merged 2026-12-02" line to Eastern time, and add PR #10. |
| 11 | High | TechQ | `docs/labtrail_model_extraction_card.md` §7.1 L116 and §5 L71 | `305 passed, 3 skipped in 52.29s`. Guardrail example: reading `3.1` as `9.1`. | 305 is the PR #3 body count. Later PRs added tests. §4 and §6 of the same card match the December benchmark (photo 78% FAIL, scan `3.1` → `31`, photo `3.1` → `3.4`). The `9.1` miss is `docs/benchmark_baseline.md` (scan/st/seed1, Tesseract 5.5.4, 2026-11-12). | Use §4 for the table. Point §7.1 at CI and say the 305 line is an old log, or replace it after you re-run pytest. Use the current miss list when you name a digit. `docs/drafts/prototype_section_outline.md` still says 237 tests, photos at 44%, and a second OCR pass as future work. Do not copy it. |
| 12 | High | TechQ | a2 report NFR-08 L172; trace row L993; schema text around L377 and §7.3.1 | "Generative models execute only in Classify and Extract stages; model ID, version, and prompt hash are logged on every candidate." | Fields exist. Identifiers are `pdf-text-layer`, `tesseract-ocr-line`, `tesseract-ocr-second-pass`, `tesseract-ocr-agent-retry`. `prompt_hash = sha256(b"").hexdigest()`. Text-layer version is `pdfium-{build}`. OCR version comes from Tesseract. | Say the field is an empty hash kept for the schema, or stop calling it a prompt hash. "Model id" here means the engine name. |
| 13 | High | TechQ | a2 report NFR-09 L173; §8.3.2 L994; `.github/workflows/tests.yml` L40–45 | NFR-09: ≥ 98% PDF and ≥ 90% scan/photo "before release." Trace row: "CI benchmark gate." Workflow comment: "Photo, plain-scan, and flagged-scan conditions miss the 90% design target." | Current run: PDFs pass, scans pass, photo 78% fails. The harness is not in `tests.yml`. The comment's reason to stay out of CI (scores move between Tesseract builds) is still fair. The claim that plain scans and flagged scans miss 90% is not the current results file. | Put the verdict table in the report. Say the photo FAIL is recorded and the target was not lowered. Update the workflow comment so it does not teach the old scores. |
| 14 | High | TechQ, DocQ | a2 report has no planned-versus-built section. §8.2 L947 | Permitted AI help is "boilerplate UI components, JSON Schema validators, synthetic fixtures, and unit test scaffolding." L949 requires line review of crypto and the prohibited-intent filter before merge. | Merged PRs also contain the extractor, the agent, sharing, and delivery. The git record shows the student merged to `main`. It does not contain review notes. | Add a planned-versus-built table (data is in §4 of this file and in `docs/implementation.md` §5–§6) before Figure 3, so the four-zone picture is not read as the demo. In §8.2, say what you let an agent draft and what you checked. Appendix B.1 should gain rows only you can describe (suggested topics in the evidence pack: local OCR instead of Z4, keeping a FAIL, edge cases without retuning the parser, bulk confirm, Outbox, vault form and the `104` test). Row 07 of B.1 says a zero-retention Z4 worker resolves OQ-07. That worker was not built. |

### Medium

| # | Pri | Rubric | File and place | Current text (short) | True now | Direction |
| ---: | :--- | :--- | :--- | :--- | :--- | :--- |
| 15 | Med | TechQ | a2 report §3.5 L209–L210 | Classify: "Classify uploaded document as a laboratory report." Extract actor reads as a model that could infer digits. | Unsupported types fail at the uploader (`pdf`, `png`, `jpg`, `jpeg`) or at parse. No `NON_LAB_DOCUMENT` path. The agent does not replace a parsed wrong digit (`3.1` → `31`). Normalize (L211) matches: `suggest_analyte_code` keeps scores ≥ 0.88 and rejects a margin under 0.03. Verify (L213) matches, including bulk confirm. | Rewrite the stage table so the actor on each row is the thing that runs. The harness is not a stage that accepts rows. |
| 16 | Med | TechQ | a2 report SC-01 L199; SC-04 L202; DR-01 L922 | SC-01: "`Z4` classifies and extracts." SC-04 was updated to deliver the fragment URL and the code together. DR-01 selects a server Z4 worker and rejects a client WASM VLM. Rationale includes meeting NFR-09 on mobile browsers. | Demo path is the three sample PDFs, text layer, then review. SC-04's demo URL is a query string, and with no secrets the message stays in the Outbox. The prototype uses neither the worker nor a vision model. Photo row-exact is 78%, FAIL. | Run SC-02 on the three samples (St. Brigid glucose 6.3 mmol/L, Coastal HbA1c 44 mmol/mol, and the scan miss `3.1` → `31`, which is not on the native PDF). For SC-04, say what the grader sees with no SMTP. For DR-01, say why local OCR was the prototype cut. |
| 17 | Med | TechQ | a2 report exception row 14 L708 | Region confidence under 0.85 clears the box. | Floor is `REGION_CONFIDENCE_FLOOR = 0.8`. A low-confidence box can still be stored and shown to the patient. The share withholds the page. It does not null the box at 0.85. Row 13 (L707) says an illegible value is null and never guessed. A wrong digit that still parses is not null. | State 0.80, and add the parsed-digit case. Rows 03, 05, 06, 07, 35 (page cap of 30, HTTP 504, circuit breaker, `NON_LAB_DOCUMENT`, 24-word phrase) describe the hosted design. Size cap `_MAX_UPLOAD_BYTES` is 25 MiB. Pixel cap is 40,000,000. No 30-page limit was found. Agent budget is 20 s and 12 steps, then it returns the rows it has. |
| 18 | Med | TechQ, DocQ | `docs/implementation.md` §7 L395; test-file list L380–L391 | "382 automated tests (3 skipped)." | 382 collected / 379 passed / 3 skipped is the PR #8 body. PR #9 added 7 test functions. The list does not name `tests/test_edge_cases.py`, `tests/test_vault_open_ui.py`, `tests/test_explanation_audit.py`, or `tests/test_labtrail_sharing.py`. Current tree: 18 test files, 201 `def test_` functions, 26 parametrized. Latest `main` CI run 46 succeeded. The summary line was not copied out of that log. | Re-run `python3 -m pytest -q` and replace 382 with that output. Name the files above. Until then, do not quote 382 or 305 as the current total. |
| 19 | Med | DocQ | `README.md` L762 | Badge `Streamlit-1.67`. | `requirements.txt` line 3: `streamlit>=1.68` (PR #9, because the passphrase box uses `required`). | Point the badge at 1.68 or drop the patch number. |
| 20 | Med | TechQ, DocQ | `docs/project_reference.md` "Architecture and trust boundaries" and "Security and privacy rules" | Four zones, Z4 "classifies and extracts," recipient share "in the URL fragment," per-session second factor, 24-word recovery phrase. The workflow section was updated for bulk confirm. | This file is used as context for AI-assisted work (`docs/README.md`). The running app is one process, query parameter `k`, email plus code, passphrase file, no recovery phrase. | Label the zone list as the design target. Add the prototype exceptions in the same place, or assistants will keep regenerating Z4 and the fragment. |
| 21 | Med | DocQ | `README.md` Limitations, and the share UI | The old sentence "nothing is emailed automatically" is gone from `app.py`. README L686–L688: automatic email and SMS run only when secrets are set; otherwise the Outbox does not send. | That README text matches the app. The smoke test asserts the old sentence is not on screen. | Do not put the old sentence back. If a hosted app or an old video still shows it, redeploy and re-record (§6). Archive file `docs/archive/labtrail_security_architecture_updated_section_7_5.md` still describes fragment plus 2FA. It is archived. Do not cite it as current behavior. |
| 22 | Med | TechQ | a2 report §7.5.1; FR-23; CMP-01; OQ-08 L484 | Web Crypto PMK, Argon2id login wrap, WebAuthn, 24-word BIP-39 recovery. | Vault: passphrase (minimum 10 characters) to a key with Argon2id, then AES-256-GCM of the whole record. No recovery phrase. A lost passphrase cannot be reset. | Say what the demo file does, and keep the 24-word phrase as not built. |
| 23 | Med | Prob, DocQ | a2 report §2.1 L36; §2.4 | Discovery is written as clinical and family experience. SH-03 caregiver, SH-05 steward, SH-06 privacy reviewer have no screen. | No interview notes, dates, or quotes in the repo. Patient and recipient views match SH-01 and SH-02. | Only you can say who you spoke to (§6). Mark design roles that have no screen so they are not read as built. |
| 24 | Med | DocQ | a2 report R-06 L496; R-10 L500; §7.5.6 L793–L802 | Review fatigue has no bulk-confirm mitigation in the risk row. R-10 points the disclosure at §7.5.5; the verbatim notice is in §7.5.6. | Bulk confirm is the mitigation, with a checkbox, counts, and skip rules. The app checkbox is `I understand what sharing and revoking can and cannot do`. Delivery text is `DELIVERY_NOTICE` / `FOOTER_NOTE` in `labtrail_delivery.py`. | Compare those strings to the verbatim paragraphs before you claim the disclosure is word for word. Mention bulk confirm on R-06. |
| 25 | Med | TechQ | a2 report traceability §8.3, FR-22 row L978 | FR-22 lists CMP-05, CMP-07, CMP-09. NFR-09 row says the CI gate. | Missing from that row: `labtrail_delivery.deliver`, `tests/test_labtrail_delivery.py`, Outbox status `demo`. Second pass, agent, and harness are also absent from the matrices. | Add a prototype column with file names, or the matrix points at components the demo does not run. |
| 26 | Med | DocQ | `docs/benchmark_baseline.md`; `docs/README.md` row for it | `docs/README.md` calls the baseline "the same benchmark before the OCR improvements." | The file is 2026-11-12, Tesseract 5.5.4, before the agent and before the current second-pass measurement. Current scores are `docs/benchmark_results.md`. | Keep the baseline for history. In the README index, say it is not the current score, so a grader does not average it with December. |

### Low

| # | Pri | Rubric | File and place | Current text (short) | True now | Direction |
| ---: | :--- | :--- | :--- | :--- | :--- | :--- |
| 27 | Low | TechQ | a2 report §7.5.5 L781–L791; FR-15 in the report vs implementation.md | Lease TTL 2.0 s, skew 0.5 s, 503 if the primary is unreachable. | Revoke destroys `Server_Share` in-process. Refresh loses access. No distributed timing. `test_unreachable_share_database_shows_advice_instead_of_crashing` shows advice when the database is down. It is not a 5-second lease test. implementation.md marks FR-15 "Built locally." | Call the 5-second distributed deny a design target. The demo shows immediate local revoke. |
| 28 | Low | TechQ | a2 report FR-02, FR-03, FR-04, FR-17, FR-18, FR-21, FR-24 (L138–L159) | Report date, ordering clinician, specimen type, LOINC, printable summary, full JSON/CSV export, `ConfirmedIdentity` as its own record, regenerate bundles on retraction. | implementation.md marks these Partial. Collection date is suggested (ISO, month name, unambiguous numeric). Ambiguous `05/06/2026` is a metadata gap. Confirm-all-labs mode does not ask for each printed name. A retracted value leaves the timeline and new shares. An already-sent share is not rebuilt. | Add a status column or a short subsection. The prototype column already exists in implementation.md §6. The report still has a single "must" column. |
| 29 | Low | DocQ | a2 report Figure 2 (capability boundary, around L77–L113) | Inside the box, I4 says "accept, correct, reject." I2 says "candidate extraction" without naming OCR. | Bulk actions are still a patient event. | One clause so bulk confirm does not look like an automatic accept. |
| 30 | Low | TechQ | `scripts/manual_model_check.py` | Uses `sha256(b"synthetic prompt")` as a prompt hash. | The app path uses `sha256(b"")`. This script is a manual check, not the upload path. | Do not cite this script as evidence that the app hashes a prompt. |
| 31 | Low | DocQ | `docs/drafts/demo.mov` and the README Usage video | README embeds a GitHub video (`user-attachments/assets/aaee10de-607d-4196-93d9-17bcaa1f2155`). | This session did not play either video. PR pages link Cursor agent artifacts that are not in the git tree. | Watch the video you will submit. If it is older than PRs #5–#9, it will not show bulk confirm, the Outbox, or the vault form. |

---

## 6. Only the student can do these

- Stakeholder interview or discovery session. Problem Reality (20) wants a real stakeholder and a discovery session, not only a student scenario. §2.1 is written as experience. Only you can say who you spoke to, what they do today, and what you changed because of it. Nothing in the repo is that evidence.
- The narrative. Every design-report section and the README AI record have to be your sentences. This file is facts, tables, and a checklist.
- Demo video or live path, and the presentation: problem, stakeholder value, architecture, AI help, validation, limits, next steps. The brief requires them. Confirm the video shows the December UI (item 31).
- Confirm the deadline, the course code (CEN 4010 vs CEN 5035), and the rubric. The uploaded brief says the instruction can change until official release.
- Confirm the teacher's four-feature table against the handout you were given. This file records your description of it (§3).
- If you want real email or SMS, copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml` (gitignored) or set the same environment variables, then restart. Leave them unset to demo the Outbox. Do not commit keys.
- Check whether the hosted Streamlit app was redeployed after these merges. That is not in git. An old deploy can still show "nothing is emailed automatically," the old vault box, or no bulk confirm.
- Which design claims you still stand behind as the planned system, versus what the prototype does. The report currently reads as one system.
- Anything you tried that is not in the repo (a real-format report, a classmate walking the share, a fax quote from a vendor). Do not invent that evidence from this file.
- Your own review notes. Git shows that you merged. It does not show what you rejected or what you clicked before merging. Appendix B and the README need that in your words.

---

## What was not re-verified

- Pytest totals in the PR bodies, except by reading those bodies and the Actions conclusions. Not re-executed. PR #5 ("358 collected"), PR #6 ("343 passed"), and PR #7 ("348 tests") do not line up with each other. `def test_` at those merges is 171, 172, and 174.
- The pytest summary line on Actions run 46 (latest `main`). Both jobs succeeded. The fetched log tail was container shutdown, not the `N passed` line.
- The assertion text inside the run 37 log. The flake is documented in PR #9 and in `tests/test_labtrail_sharing.py` as it stands now.
- Text inside the two PDFs under `docs/drafts/`.
- The README demo video and `docs/drafts/demo.mov`. Not played.
- Whether a hosted app has been redeployed.
- The coordinator name "Grok Bot," the CodePath / Applied AI set-aside, the exact wording of the teacher's four-feature table, the label "option C," and the fax vendor names. Those are in the request for this file. They are not in git. The technical outcomes they refer to (two features built, FR-22 revised, no fax code, mailto-only before PR #8) were checked against the repo.
