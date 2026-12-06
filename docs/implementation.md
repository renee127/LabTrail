# LabTrail — What Is Built

This document describes the working prototype in this repository. It is
deliberately narrower than the [solution design report](labtrail_solution_design_report_a2_updated.md):
the report describes the full architecture, and this page shows which slice of it
runs today, how the pieces fit together, and how each part is tested.

The prototype runs locally (`streamlit run app.py`) on synthetic lab reports.
It covers one end-to-end path: **upload → confirm → review → timeline → share →
send**, a read-only clinician view opened from the share link, revocation, and
saving the record as an encrypted file.

## 1. Components

Solid boxes are implemented. Dashed boxes are designed in the report but not built.

```mermaid
flowchart TB
    patient([Patient])
    clinician([Clinician])

    subgraph built["Built: one local Streamlit app"]
        app["app.py<br/>patient UI + recipient view"]
        workflow["labtrail_workflow.py<br/>analyte table, unit rules,<br/>accept/correct, timeline, share"]
        agent["labtrail_agent.py<br/>planner, tool choice,<br/>validators, retry budget, trace"]
        extraction["labtrail_extraction.py<br/>text layer and OCR tools"]
        algorithms["labtrail_algorithms.py<br/>review queue, normalization,<br/>comparability, share selection"]
        redaction["labtrail_redaction.py<br/>flattened page masking<br/>+ OCR leak check"]
        sharing["labtrail_sharing.py<br/>AES-256-GCM bundle, XOR key split,<br/>code check, revocation"]
        delivery["labtrail_delivery.py<br/>email and SMS adapters<br/>demo outbox if unconfigured"]
        server[("ShareServer<br/>folder or Postgres:<br/>ciphertext + server key half<br/>+ hash-chained access log")]
        vault["labtrail_vault.py<br/>Argon2id + AES-256-GCM<br/>record file"]
        models["models.py<br/>domain classes"]
        schemas[("JSON schemas<br/>extraction result v1<br/>share payload v1")]
        tesseract[["Tesseract OCR"]]
    end

    subgraph planned["Designed, not built"]
        gateway["Accounts, login MFA,<br/>hosted server zones"]
        recovery["Master key with<br/>recovery phrase"]
    end

    patient --> app
    clinician -- "link + code" --> app
    app --> workflow
    app --> agent
    app --> redaction
    app --> sharing
    app --> delivery
    app --> vault
    sharing --> server
    workflow --> algorithms
    workflow --> schemas
    agent --> extraction
    agent --> workflow
    extraction --> tesseract
    extraction --> schemas
    redaction --> algorithms
    redaction --> tesseract
    algorithms --> models
    workflow --> models
    sharing --> models
    vault --> models

    gateway -.-> server
    recovery -.-> vault

    classDef plannedStyle stroke-dasharray: 5 5,fill:none
    class gateway,recovery plannedStyle
```

**Figure 1. Implemented components.** The UI only orchestrates. Upload goes
through the extraction agent, which plans a read, calls the text-layer and OCR
tools, checks the rows, and retries inside a budget. Every rule a reviewer
might question lives in plain Python modules with their own tests.
Email and SMS live in `labtrail_delivery.py`. With no provider keys, the
message stays in an on-screen outbox and is not sent.

## 2. Domain classes used by the prototype

```mermaid
classDiagram
    class CandidateExtractionResult {
        report_id
        extraction_job_id
        candidates
        page_inventories
    }
    class ExtractionPageInventory {
        page_number
        source_page_sha256
        result_row_indices
        inventory_status = INCOMPLETE or COMPLETE
    }
    class CandidateExtraction {
        candidate_id
        raw_analyte_name
        raw_value
        raw_unit
        reference_interval
        abnormal_flag
        page_number
        bounding_box
        field_confidences
        routing_status
        lifecycle_status
    }
    class AcceptedObservation {
        observation_id
        analyte_code
        original_value / original_unit
        canonical_value / canonical_unit
        conversion_outcome
        reference_interval
        source_lab
        collection_datetime
        bounding_box
        provenance_flag
        lifecycle_status
        rule_version
    }
    class ContextNote {
        note_id
        category
        note_date
        body
        analyte_codes
    }
    class ClientShareGrant {
        grant_id
        recipient_name
        recipient_identity_hash
        granted_analytes
        range_start / range_end
        expires_at
    }
    class ShareContentSelection {
        observations
        context_notes
        source_pages
    }
    class SourcePageRedactionResult {
        disposition = REDACTED_PNG or WITHHELD
        withheld_reason
        redacted_png
    }

    CandidateExtractionResult "1" *-- "many" CandidateExtraction
    CandidateExtractionResult "1" *-- "1..many" ExtractionPageInventory
    CandidateExtraction "1" <.. "0..1" AcceptedObservation : accepted from
    ContextNote "many" ..> "1..many" AcceptedObservation : annotates analyte
    ClientShareGrant "1" --> "1" ShareContentSelection : scopes
    ShareContentSelection o-- AcceptedObservation
    ShareContentSelection o-- ContextNote
    SourcePageRedactionResult ..> ClientShareGrant : masks rows outside
```

**Figure 2. Classes the running prototype creates.** `models.py` also defines
`PatientAccount`, `ConfirmedIdentity`, `SourceReport`, `GrantRecord`, and
`AuditEvent` from the report's domain model. They are validated by unit tests
but not used by the demo, because accounts, server storage, and the audit chain
are not built.

## 3. End-to-end sequence

```mermaid
sequenceDiagram
    autonumber
    actor P as Patient
    participant UI as app.py
    participant G as labtrail_agent
    participant X as labtrail_extraction
    participant W as labtrail_workflow
    participant A as labtrail_algorithms
    participant R as labtrail_redaction
    participant V as labtrail_vault

    P->>UI: Upload PDF or image
    UI->>G: run_extraction_agent()
    G->>G: Plan from text layer, resolution, skew, and lighting
    G->>X: Run the planned tools
    X-->>G: Candidate lines
    G->>G: Validate, then retry failed rows inside the budget
    G-->>UI: Candidates, all still mandatory review, plus a trace
    UI->>W: suggest_report_metadata()
    UI-->>P: Choose all-labs confirmation or per-report name checks
    UI-->>P: Lab, date, printed name for confirmation
    P->>UI: Confirm report is mine

    opt Confirm every ready report at the top of Upload
        UI-->>P: Note to review each laboratory and collection date
        P->>UI: Acknowledge the review, then confirm all reports
        loop Each report the Confirm report button would allow
            UI->>UI: Save the laboratory and collection date now in the fields
        end
        Note over UI: Refused reports stay unconfirmed and are listed. Already confirmed reports stay confirmed.
        UI->>UI: Activity log records the bulk confirmation
    end

    loop Each extracted line
        UI-->>P: Proposed values beside a crop of the source page
        P->>UI: Accept, correct, or reject
        UI->>W: accept_candidate()
        W->>A: normalize_value()
        A-->>W: direct, converted, or unconvertible
        W-->>UI: AcceptedObservation (AS_EXTRACTED or CORRECTED_BY_PATIENT)
    end

    opt Confirm all ready rows at the bottom of Review
        UI-->>P: Waiting, edited, confidence under 80%, unmapped, and rejected counts
        P->>UI: Acknowledge the review, then confirm all labs
        loop Each waiting result the Accept button would allow
            UI->>W: accept_candidate() with the current field values
        end
        Note over UI: Rejected rows stay rejected. Refused rows stay waiting and are listed.
        UI->>UI: Activity log records how many were accepted, how many were edited, and when
    end

    opt Patient confirms page is complete
        UI->>W: confirm_page_coverage()
        W-->>UI: page inventory COMPLETE
    end

    P->>UI: Open timeline
    UI->>W: analyte_timeline()
    W->>A: compare_adjacent_observations()
    UI-->>P: Chart, comparability markers, unconvertible values listed

    P->>UI: Choose analytes, dates, recipient
    UI->>W: build_share()
    W->>A: prepare_share_content_selection()
    W->>A: build_share_payload_projection()
    W-->>UI: Schema-validated share JSON
    UI->>R: redact_source_page() for each referenced page
    R-->>UI: Masked PNG, or WITHHELD with a reason

    P->>UI: Save record with passphrase
    UI->>V: encrypt_record()
    V-->>P: .vault file
```

**Figure 3a. One pass through the prototype.** The agent can revise a reading
that failed a check. It cannot accept a row. Nothing enters the record without
the patient's explicit accept, correct, or batch confirmation. Batch confirmation
is the optional step at the bottom of Review: one acknowledgement, then the same
`accept_candidate` call for each ready row, using the edited fields. Rejected
rows stay rejected, and a row Accept would refuse stays waiting. Confirming
reports in bulk, at the top of Upload, is the same kind of explicit step for the
laboratory and collection date. It uses the values in the fields now, skips a
report Confirm report would refuse, and does not accept result rows. A source page
is shared only if the patient confirmed it complete and the masked image passes
the OCR leak check.

### Sending and opening a share

```mermaid
sequenceDiagram
    autonumber
    actor P as Patient
    participant UI as app.py (patient)
    participant S as labtrail_sharing
    participant G as ShareServer
    participant D as labtrail_delivery
    actor C as Clinician
    participant RV as app.py (recipient view)

    P->>UI: Send now (after consent)
    UI->>S: send_share()
    Note over S: fresh Grant_Key and IV<br/>AES-256-GCM, AAD = grant_id + schema_version<br/>Server_Share random, Recipient_Share = Grant_Key XOR Server_Share
    S->>G: register(ciphertext, IV, Server_Share, code verifier, email hash)
    S-->>UI: Recipient_Share, 6-digit code
    UI-->>P: link and code, plus a preview of the message
    P->>UI: Confirm email or text to this recipient
    UI->>D: deliver the link and the code together
    alt provider keys configured
        D-->>C: email or SMS containing the link and the code
        D-->>UI: sent
    else no provider keys
        D-->>UI: demo outbox (exact message, not sent)
    end
    UI->>UI: activity log records the attempt and the outcome
    C->>RV: open link, enter email and code
    RV->>G: retrieve(grant_id, email, code)
    alt active and credentials correct
        G-->>RV: Server_Share, IV, ciphertext (logs ACCESS_GRANTED)
        RV->>RV: Grant_Key = Server_Share XOR Recipient_Share, decrypt
        RV-->>C: read-only values, flags, redacted pages
    else wrong, revoked, expired, or locked
        G-->>RV: denied, logs ACCESS_DENIED (5 failures lock and destroy Server_Share)
    end
    P->>UI: Revoke
    UI->>G: revoke() destroys Server_Share (logs GRANT_REVOKED)
    RV->>G: next refresh checks status
    G-->>RV: REVOKED, view cleared
```

**Figure 3b. Sending, opening, and revoking a share.** The grant service stores
ciphertext and one key half, so it cannot read the share; the link alone cannot
open it either, because the other half is released only for the right email and code.
Email or text can carry the link and the code in one message. With no provider
keys, that message stays in an on-screen outbox and is logged as not sent.
Revoke and expiry still destroy the server's key half.

## 4. States

```mermaid
stateDiagram-v2
    state "Extracted line" as line {
        [*] --> CANDIDATE : OCR extraction
        CANDIDATE --> ACCEPTED : patient accepts, corrects, or confirms ready rows
        CANDIDATE --> REJECTED : patient rejects
    }
    state "Accepted observation" as obs {
        ACCEPTED_OBS : ACCEPTED, on timeline and shareable
        RETRACTED_BY_PATIENT : RETRACTED, hidden from timeline and new shares
        [*] --> ACCEPTED_OBS : created on accept
        ACCEPTED_OBS --> RETRACTED_BY_PATIENT : patient retracts
    }
    state "Page coverage" as page {
        [*] --> INCOMPLETE : OCR cannot prove all rows found
        INCOMPLETE --> COMPLETE : every line decided and patient confirms
    }
    state "Sent share (grant service)" as grant {
        [*] --> ACTIVE : Send now
        ACTIVE --> REVOKED : patient revokes
        ACTIVE --> EXPIRED : expiry date passes
        ACTIVE --> LOCKED : 5 wrong codes
    }
```

**Figure 4. State changes the prototype enforces.** Only a patient action moves
a line out of `CANDIDATE` or a page to `COMPLETE`. Every exit from `ACTIVE`
destroys the server's key half, so the share can never be opened again.

## 5. Changes from the design report

| Area | Report | Prototype | Why |
|---|---|---|---|
| Page coverage | Extraction service declares a page's rows complete | Patient confirms after deciding every line | OCR cannot prove it found every row; the patient already reviews each line against the page image |
| Redaction leak check | Any masked token visible anywhere fails the page | Tokens inside granted rows are ignored by the text search; text inside masks still fails | Shared rows legitimately repeat tokens such as "mg/dL", which made every mixed page fail |
| Extraction | Model-based extraction service | An offline agent plans a read, calls the PDF text layer or Tesseract, checks rows, and retries inside a budget. Native PDFs stay on the text layer. Nothing is accepted automatically | Runs offline with no language-model API; measured in the benchmark; the trace is stored on the upload |
| Key management | Random master key wrapped by login and recovery keys | Record file encrypted directly with a passphrase-derived key | Shows patient-held keys without accounts or recovery |
| Platform | Browser client with server zones | Single local Streamlit app | Keeps the slice end-to-end within the project timeline |
| Grant service | Hosted blind store with distributed 5-second revocation leases | Runs inside the app; stores grants in Postgres when `LABTRAIL_DATABASE_URL` is set (row-locked transactions), otherwise a local folder; revocation is immediate; expired keys swept | Same key-split and fail-closed behavior without a separate service |
| Link key half | In the URL fragment (`#`), never sent to any server | In a query parameter (`?k=`) | Streamlit cannot read fragments; the grant service code still never receives it |
| Recipient check | Grant credential plus a second factor that is not in the URL. The link and the code may be delivered together by email or SMS | Link plus recipient email and a 6-digit code, sent together after a confirm step. No provider keys: on-screen outbox. 5 failures lock the share | Matches FR-22. Together is the default. The email check, lockout, expiry, and revocation remain |

## 6. Requirement coverage

Status: **Built** works end to end in the demo; **Partial** works with the stated gap;
**Not built** is design only.

| Req. | Summary | Status | Where | Tests |
|---|---|---|---|---|
| FR-01 | Upload PDF, PNG, JPEG | Built (25 MiB and pixel limits) | `app.ingest`, `extract_document_ocr_line_candidates` | extraction, smoke |
| FR-02 | Register report metadata | Partial: suggested lab, collection date (ISO, day/month or month/day when unambiguous, month names), and printed name ("Patient Name:", "Name:", or "Mr./Mrs./Ms."); patients confirm each printed name individually or confirm that all labs belong to them. Confirm report, or Confirm all reports after a checkbox, saves the laboratory and collection date now in the fields. An empty laboratory or collection date is refused. No report date, ordering clinician, or type | `suggest_report_metadata`, `parse_report_date`, Upload page | workflow, text layer, smoke, bulk confirm |
| FR-03 | Extract candidate rows with location | Partial: analyte, value, unit, range, flag, page, box. The agent plans the read, checks rows, and may re-read a failed row; no specimen type | `labtrail_agent`, `labtrail_extraction` | agent, extraction, text layer, benchmark |
| FR-04 | Map analytes to codes | Partial: 191 tests from the versioned table `reference/lab_tests.csv` suggested from printed names, abbreviations, and OCR look-alikes (ambiguous names are never guessed); patient chooses, or enters a new test name that is kept in their encrypted record and suggested on later uploads; internal codes, not LOINC | `suggest_analyte_code`, `load_analyte_table`, `add_custom_analyte` | workflow, smoke |
| FR-05 | Deterministic unit outcomes | Built: unit rules for glucose and lipids; other tests are charted as reported only when every result shares one unit; text results ("Negative", "<0.5") are kept as printed and listed | `normalize_value`, `CONVERSION_FACTORS`, `plan_chart` | algorithms, workflow |
| FR-06 | Duplicate detection | Partial: identical files skipped with a warning; duplicate results flagged on timeline | `app.ingest`, `find_duplicate_observation_groups` | algorithms |
| FR-07 | Comparability markers | Built | `compare_adjacent_observations`, `analyte_timeline` | algorithms, workflow, smoke |
| FR-08 | No automatic acceptance | Built: the agent forces every row to mandatory review, including a row it revised; lines that start with an identification label (name, DOB, ID, address, contact, report dates, clinician, page footer) are rejected automatically, listed with the reason, and restorable; lines naming a known test never are | `run_extraction_agent`, `partition_review_queue`, `auto_reject_identification_lines`, Review page | agent, algorithms, workflow, smoke |
| FR-09 | Accept, correct, reject with provenance | Built (activity log is local, not hash-chained). Per-row Accept, correct, and Reject. At the bottom of Review, Confirm all labs runs `accept_candidate` on each waiting result after a checkbox acknowledgement, using the edited fields. Rows Accept would refuse stay waiting and are listed. Rejected rows stay rejected. One activity-log line records how many were accepted, how many of those were edited, and the time | `accept_candidate`, Review page | workflow, smoke, batch review |
| FR-10 | Link value to source region | Built: **Source** on any timeline row shows the cropped region and whole page, or says the region is unavailable | `app._show_source` | smoke |
| FR-11 | Context notes | Partial: create and link to analytes; no editing | Timeline page | workflow (share scoping) |
| FR-12 | Chronological analyte view | Built | Timeline page, `analyte_timeline` | workflow, smoke |
| FR-13 | No interpretation | Built: no summaries are computed; a scanner fails the build if any page or the share JSON uses interpretive words | `find_interpretive_language` | workflow, smoke |
| FR-14 | Scoped, expiring grant | Built | `build_share`, `ClientShareGrant` | workflow, schema |
| FR-15 | Revocation within 5 s | Built locally: Revoke destroys the server key half at once; an open recipient view loses access on refresh | `ShareServer.revoke` | sharing, smoke |
| FR-16 | Access log | Built: every registration, open, denial, lock, expiry, and revocation per share, hash-chained and shown to the patient | `ShareServer.events`, `verify_event_chain` | sharing |
| FR-17 | Recipient read-only view | Partial: values, chart, comparability, provenance, notes, redacted pages; no printable summary | `app.page_recipient` | smoke |
| FR-18 | Full export | Partial: share JSON (schema v1) and encrypted record file; no JSON/CSV bundle with source files | `build_share`, `labtrail_vault` | schema, vault |
| FR-19 | Flattened, masked source pages | Built, after patient-confirmed coverage | `redact_source_page`, `confirm_page_coverage` | redaction, workflow, smoke |
| FR-20 | Withhold unreliable pages | Built | `redact_source_page` | redaction, workflow |
| FR-21 | Confirm identity per lab rendering | Partial: confirmed once per lab and printed name; `ConfirmedIdentity` not persisted separately. Confirm all reports uses the same name check: an unchecked name stays unconfirmed when that check is on, and confirming that all labs belong to the patient does not ask for each printed name | Upload page | smoke, bulk confirm |
| FR-22 | Recipient access code | Built: link plus email and 6-digit code, which email or text can carry together; demo outbox when no provider is configured; every attempt is logged; lock after 5 failures. Revoke and expiry still destroy the key | `open_share`, `ShareServer.retrieve`, `labtrail_delivery` | sharing, delivery, smoke |
| FR-23 | Patient-held keys and recovery | Partial: passphrase-encrypted record file; no recovery phrase | `labtrail_vault` | vault |
| FR-24 | Retraction | Partial: retracted values leave the timeline and new shares; already-sent shares are not refreshed (revoke and resend) | Timeline page | workflow |

Test files: `tests/test_labtrail_algorithms.py` (algorithms), `test_labtrail_workflow.py`
(workflow), `test_labtrail_extraction.py` (extraction), `test_labtrail_redaction.py`
(redaction), `test_labtrail_vault.py` (vault), `test_vault_open_ui.py` (open form),
`test_share_payload_schema.py` and
`test_candidate_extraction_schema.py` (schema), `test_app_smoke.py` (smoke), `test_batch_review.py` (batch confirm),
`test_bulk_confirm.py` (bulk report confirm),
`test_labtrail_delivery.py` (email and SMS adapters, demo outbox, phone check),
`test_labtrail_sharing.py` (grant, lockout, revoke),
`test_edge_cases.py` (edge-case set and the one load button),
`test_explanation_audit.py` (three tests that skip; the module is not importable),
`test_text_layer_and_metadata.py` (text layer), `test_labtrail_reliability.py`
(repeatability and pass/fail verdict), `test_labtrail_agent.py` (plan, retries,
budget, never-accept, and trace). Extraction accuracy, repeatability, and the
pass/fail summary are measured by `scripts/benchmark_extraction.py`, which calls
the agent, and recorded in [benchmark_results.md](benchmark_results.md). Example
traces are in [agent_traces](agent_traces/).

## 7. Validation summary

- **Pytest total.** The figure previously printed here, 382 collected (379 passed, 3 skipped), is the PR #8 body. PR #9 added tests after that. This checkout has 201 `def test_` functions in 18 files, 26 of them parametrized. That is not a pytest total. The latest recorded green `main` run after PR #10 is Actions run 46; the `N passed` line was not copied from that log, and this edit did not re-run pytest. CI still runs `python -m pytest -q` on every push, including a test that drives the real app through upload, review, timeline, redacted share, and encrypted save. The reliability verdict logic and the agent (plan, retry, budget, never-accept, trace) have their own tests. The OCR harness is not a CI job.
- **Extraction accuracy** (row exact: value, unit, and range all correct), measured
  on Tesseract 5.3.4 with the agent on the upload path: 100% on native PDFs in both
  layouts, 96% (26/27) on simulated scans, 100% (27/27) on scans with a flag column,
  78% (21/27) on simulated phone photos. Photos miss the 90% target. Without the
  agent, the same build scored scans 89% (24/27), flagged scans 81% (22/27), and
  photos 26% (7/27). Native PDFs were 100% either way.
- **Repeatability:** a second extraction of each rendered file matched the first
  (100% of extracted result rows). Perturbation agreement across scan seeds was
  93% (25/27); flagged scans 100% (27/27); photos 59% (16/27). Agreement is not accuracy.
- **Redaction** is verified by running OCR on the output image: the granted row
  is readable and no other row, name, or lab is.
- **Encryption** is verified by tamper tests: a wrong passphrase, one flipped
  ciphertext bit, or an edited header all fail to open.
- **Sharing** is verified end to end in two app sessions: the clinician is refused
  with a wrong code, opens the share with the right one, and loses access after
  the patient revokes. Tests also show the stored grant contains no readable
  content, that changing the link, ciphertext, nonce, or grant id fails closed,
  and that five wrong codes lock the share. Delivery tests mock SMTP, Resend,
  SendGrid, and Twilio. They check that the message contains the link and the
  code and no lab values, that a missing provider leaves the message in the
  outbox, that a provider error is shown and logged, and that a second send
  inside one minute is refused. A revoked or expired share is not sent.

## 8. Known limitations

- OCR can misread a digit and still look plausible (3.1 read as 31 on the current
  Tesseract 5.3.4 run). The agent does not replace a value that already parses.
  Mandatory patient review is the safeguard, not the extractor. On Tesseract 5.3.4,
  scans are 96% (26/27) and flagged scans are 100% (27/27). Phone photos are 78%
  (21/27) and miss the 90% target. Same-file repeatability was 100%.
- The agent revises unit spelling only when one lexicon unit is the unique near
  match, and it does not rewrite text-layer rows. A line that never parses as a
  value and unit can stay missing after the row re-read. The trace records that
  stop. The budget is 12 steps and 20 seconds per document.
- A second OCR pass re-reads ink the whole-page pass skips on scans and photos
  (letterheads, side columns, rotated margin notes, low-contrast type) and adds
  those lines for review and masking. Native PDFs are still read from their text
  layer. Strokes that still produce no readable line are not masked; the patient's
  page confirmation remains the safeguard. A recovered box too small for the
  REDACTED label withholds the page.
- Barcodes and QR codes are images, not text, so they are never masked.
- The benchmark uses one font and simulated scans; real reports vary more.
- No accounts, hosted server, or recovery phrase. Share links work only where
  this app is reachable (on one machine, or a network you expose it to).
- A share already sent is not updated when the patient retracts a value; the
  patient must revoke and send a new one.
- On Streamlit Community Cloud, uploads, OCR, decryption, and the link's key half
  are processed on the host's servers (the design keeps them in the patient's
  browser). Without a configured database, sent shares are lost when the app restarts.
- Email and SMS leave the machine only when provider secrets are set. Otherwise
  the Share page keeps the message in an Outbox. A second send on the same
  channel inside one minute is refused. Revoke and expiry still destroy the key.

## 9. Where the extractor is checked

The extractor is the prototype's AI component. The agent checks its own rows, the
patient reviews every row, and a page is checked again before it is shared. None
of these steps interprets a value.

```mermaid
flowchart TB
    upload["Upload"] --> planner
    subgraph agent["Extraction agent"]
        planner["Planner<br/>text layer, scan, or photo<br/>skew, lighting, width"]
        tools["Tools<br/>text layer, whole-page OCR,<br/>second pass, binarized crop,<br/>single-line row re-read"]
        validators["Validators<br/>schema, value, unit lexicon,<br/>catalog, confidence floor,<br/>duplicates, alignment, agreement"]
        planner --> tools --> validators
        validators -->|failed check and budget remains| tools
    end
    validators --> review["Human review gate<br/>source crop, method, and confidence<br/>agent never accepts a row"]
    review --> record["Accepted record<br/>only after the patient decides"]
    record --> share{"Share a source page?"}
    share --> gate{"Region confidence at least 80%,<br/>page confirmed complete,<br/>OCR leak check passes?"}
    gate -->|yes| masked["Masked page included"]
    gate -->|no| withheld["Page withheld<br/>reason written to the activity log"]
    agent -.-> harness["Reliability harness<br/>row exact, same-bytes repeatability,<br/>perturbation agreement, pass or fail"]
    harness -.-> samples["Hand-labeled synthetic reports"]
    agent -.-> trace["Trace on the upload<br/>plan, steps, checks, retries, stop reason"]
```

**Figure 5. Checks on extraction.** The upload path is the agent in
`labtrail_agent.py`. It plans, runs the tools in `labtrail_extraction.py`, checks
its own rows, and retries only rows that fail, until the step budget, the time
budget, or the checks stop it. The harness (`scripts/benchmark_extraction.py`,
with the verdict rules in `labtrail_reliability.py`) measures that same path and
does not accept rows. Patient review is mandatory for every row, including a
text-layer row at 99% confidence and a row the agent revised. The share gate uses
the same 80% region-confidence floor the review screen names. A failed leak check
withholds the page. Example traces are in [agent_traces](agent_traces/).

