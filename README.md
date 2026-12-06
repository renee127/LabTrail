


<a id="readme-top"></a>

<!-- PROJECT SHIELDS -->
<div align="center">

[![Tests][tests-shield]][tests-url]
[![Python][python-shield]][python-url]
[![Streamlit][streamlit-shield]][streamlit-url]
[![Tesseract][tesseract-shield]][tesseract-url]
[![License: MIT][license-shield]][license-url]
[![Status][status-shield]](#limitations)
[![Data][data-shield]](#limitations)

</div>

<!-- PROJECT HEADER -->
<br />
<div align="center">
  <h1 align="center">🧪 LabTrail</h1>
  <h2 align="center"><a href="https://labtrail.streamlit.app/">LabTrail Live Prototype</a></h2>
</div>


https://github.com/user-attachments/assets/845f44e9-a7d3-4699-952d-d8bf016f39ba


  <p align="center">
    <strong>A patient-controlled, source-linked history of lab results from every lab you visit.</strong>
    <br />
    Upload reports · review every value · see trends across labs · share exactly what you choose
    <br />
    <br />
    <a href="docs/implementation.md"><strong>Explore the docs »</strong></a>
    <br />
    <br />
    <a href="#usage">View Demo Walkthrough</a>
    &middot;
    <a href="https://github.com/renee127/LabTrail/issues/new?labels=bug">Report Bug</a>
    &middot;
    <a href="https://github.com/renee127/LabTrail/issues/new?labels=enhancement">Request Feature</a>
  </p>
</div>

<!-- TABLE OF CONTENTS -->
<details>
  <summary>Table of Contents</summary>
  <ol>
    <li>
      <a href="#about-the-project">About The Project</a>
      <ul>
        <li><a href="#key-features">Key Features</a></li>
        <li><a href="#built-with">Built With</a></li>
      </ul>
    </li>
    <li><a href="#how-it-works">How It Works</a></li>
    <li>
      <a href="#getting-started">Getting Started</a>
      <ul>
        <li><a href="#prerequisites">Prerequisites</a></li>
        <li><a href="#installation">Installation</a></li>
        <li><a href="#deploy-to-streamlit-community-cloud">Deploy to Streamlit Community Cloud</a></li>
        <li><a href="#keep-shares-across-restarts-optional">Keep Shares Across Restarts (optional)</a></li>
      </ul>
    </li>
    <li>
      <a href="#usage">Usage</a>
      <ul>
        <li><a href="#demo-path-for-graders">Demo path for graders</a></li>
        <li><a href="#synthetic-edge-cases">Synthetic edge cases</a></li>
      </ul>
    </li>
    <li><a href="#security-and-privacy">Security and Privacy</a></li>
    <li><a href="#validation">Validation</a></li>
    <li><a href="#reliability-and-testing">Reliability and Testing</a></li>
    <li><a href="#agentic-workflow">Agentic Workflow</a></li>
    <li><a href="#where-to-see-the-ai-features">Where to see the AI features</a></li>
    <li><a href="#ai-assisted-development-record">AI-assisted development record</a></li>
    <li><a href="#project-structure">Project Structure</a></li>
    <li><a href="#roadmap">Roadmap</a></li>
    <li><a href="#limitations">Limitations</a></li>
    <li><a href="#contributing">Contributing</a></li>
    <li><a href="#license">License</a></li>
    <li><a href="#contact">Contact</a></li>
    <li><a href="#acknowledgments">Acknowledgments</a></li>
  </ol>
</details>

<!-- ABOUT THE PROJECT -->
## About The Project

People managing chronic or multi-specialty conditions rarely get lab work from a single
organization. One patient may have blood drawn at a reference lab, a hospital, and a
specialist clinic in the same year. Each releases results through its own portal, with
different layouts, units, test names, and reference ranges. A value trending across four
draws at three labs looks like four unrelated numbers, and the context behind them
(a new medication, an illness) lives only in the patient's memory.

LabTrail turns that folder of PDFs into one longitudinal record that the patient controls:

* **Every value is reviewed.** Nothing enters the record until the patient accepts or
  corrects it beside the exact region of the original report it came from.
* **Every value stays linked to its source.** Any point on the timeline opens the crop of
  the report it was read from.
* **Differences are flagged, not interpreted.** LabTrail marks when the lab, unit, or
  reference range changes between results. It never says whether a value is good or bad.
* **Sharing is scoped and revocable.** A clinician sees only the tests and dates the
  patient chose, through an encrypted link that the patient can revoke.

> [!NOTE]
> LabTrail is an academic prototype that runs locally on **synthetic data**. It organizes
> results; it does not diagnose or give medical advice.

<p align="right">(<a href="#readme-top">back to top</a>)</p>

### Key Features

| Area | What the prototype does |
| :--- | :--- |
| 📄 **Import** | PDF, PNG, and JPEG uploads. Native PDFs are read from their embedded text layer; scans and photos are read with OCR (deskew, lighting correction, upscaling), then a second pass for letterheads, side columns, and other text the first pass skips. |
| 🪪 **Identity check** | Suggests the lab, collection date, and printed patient name. Confirm each report on its own, or use **Confirm all reports** after a checkbox. That step saves the laboratory and collection date now in the fields, skips a report **Confirm report** would refuse, and leaves reports already confirmed as they are. Patients can verify each printed name individually or confirm all uploaded labs belong to them. |
| ✅ **Review** | Each extracted row is shown beside its source crop for accept, correct, or reject, with the extraction method and per-field confidence. At the bottom, **Review all and confirm all labs** confirms every ready row after a checkbox, using the edited fields, and skips rows Accept would refuse. Identification lines (name, DOB, MRN, address) are rejected automatically and can be restored. |
| 🧬 **Test catalog** | 191 tests from a versioned reference table, with OCR-tolerant name matching; patients can add missing test names to their own list. |
| 📈 **Timeline** | One chart per test across labs, using versioned unit rules (e.g. glucose mmol/L → mg/dL), comparability markers, and dated context notes. Unconvertible and text results are listed, never guessed. |
| 🔗 **Sharing** | Choose tests, dates, recipient, and expiry. Source pages are flattened with every other row masked and checked by OCR before sharing. **Send now** creates an encrypted link and a 6-digit access code. **Email** or **Text** then sends both together. With no provider configured, the message is shown in an on-screen Outbox and is not actually sent. |
| ⛔ **Revocation** | One click destroys the server's half of the key; the link stops working and an open viewer loses access on refresh. A hash-chained access log records every attempt. |
| 📏 **Reliability** | A harness re-extracts the synthetic set, checks repeatability and perturbed scans, and prints pass/fail against fixed thresholds. Pages under the confidence floor, or failing the OCR leak check, are withheld. |
| 🤖 **Agentic workflow** | On each upload the extractor plans a read from the file, runs those tools, checks every row, and retries rows that fail inside a fixed step and time budget. The trace is on the review page. The agent never accepts a row. |
| 🔒 **Encrypted record** | Save and reopen the whole record as a passphrase-encrypted `.vault` file. |

<p align="right">(<a href="#readme-top">back to top</a>)</p>

### Built With

[![Python][python-shield]][python-url]
[![Streamlit][streamlit-shield]][streamlit-url]
[![Tesseract][tesseract-shield]][tesseract-url]
[![PDFium][pdfium-shield]][pdfium-url]
[![Pillow][pillow-shield]][pillow-url]
[![cryptography][cryptography-shield]][cryptography-url]
[![pandas][pandas-shield]][pandas-url]
[![Altair][altair-shield]][altair-url]
[![ReportLab][reportlab-shield]][reportlab-url]
[![pytest][pytest-shield]][pytest-url]
[![GitHub Actions][gha-shield]][tests-url]

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- HOW IT WORKS -->
## How It Works

```mermaid
flowchart TB
    A["Upload PDF or image"] --> P["Planner<br/>text layer, scan, or photo<br/>skew, lighting, width"]
    P --> T["Tools in plan order<br/>text layer, whole-page OCR,<br/>second pass, binarized crop,<br/>single-line row re-read"]
    T --> V["Validators<br/>schema, value, unit lexicon,<br/>catalog, confidence floor,<br/>duplicates, row alignment"]
    V -->|check failed and time budget remains| T
    V --> G["Human review gate<br/>source crop on every row<br/>the agent never accepts"]
    G --> C["Confirm lab, date, and name<br/>one report or every ready report"]
    C --> D["Patient review<br/>accept, correct, or reject<br/>or confirm every ready row"]
    D --> E["Timeline"]
    D --> F["Prepare a share"]
    F --> S{"Region confidence at least 80%,<br/>page confirmed complete,<br/>and OCR leak check passes?"}
    S -->|yes| H["Masked page included"]
    S -->|no| I["Page withheld<br/>reason in the activity log"]
    T -.-> J["Trace saved with the upload<br/>plan, steps, checks, retries, stop reason"]
    P -.-> K["Reliability harness<br/>accuracy, repeatability,<br/>pass or fail vs thresholds"]
    E --> L["Encrypted link and code<br/>email or text, or on-screen outbox"]
    H --> L
    L --> M["Clinician view<br/>read-only, revocable"]
```

The Streamlit UI (`app.py`) only orchestrates. Every rule a reviewer might question (what
counts as a correction, how units convert, what a share may contain, how keys are split,
when a page is withheld) lives in plain Python modules with their own tests. Two AI
features sit on extraction. Reliability/Testing measures it. The agentic workflow plans
the read, checks its own rows, and retries inside a budget. Neither one accepts a row.
Component, class, sequence, and state diagrams, plus requirement-by-requirement coverage,
are in **[docs/implementation.md](docs/implementation.md)**.

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- GETTING STARTED -->
## Getting Started



https://github.com/user-attachments/assets/408dac7a-6e2c-416d-9733-fa6204cae848


### Prerequisites

* **Python 3.13**
* **Tesseract OCR 5**

  ```sh
  brew install tesseract          # macOS
  sudo apt-get install tesseract-ocr   # Debian / Ubuntu
  ```

### Installation

1. Clone the repository
   ```sh
   git clone https://github.com/renee127/LabTrail.git
   cd LabTrail
   ```
2. Install the Python dependencies
   ```sh
   python3 -m pip install -r requirements-dev.txt
   ```
3. (Optional) Regenerate the synthetic sample reports and their ground truth
   ```sh
   python3 scripts/make_synthetic_reports.py
   python3 scripts/make_edge_case_reports.py
   ```
4. Start the app
   ```sh
   streamlit run app.py
   ```
   It opens at <http://localhost:8501>. If `streamlit` is not on your `PATH`, use
   `python3 -m streamlit run app.py`.

### Deploy to Streamlit Community Cloud

The repository is ready to deploy as is:

| File | Purpose |
| :--- | :--- |
| `requirements.txt` | Runtime Python packages (installed by Streamlit Cloud) |
| `packages.txt` | System packages: `tesseract-ocr` |
| `.streamlit/config.toml` | 25 MB upload limit, matching the app |

1. At [share.streamlit.io](https://share.streamlit.io), choose **Create app** and select
   this repository, branch `main`, main file `app.py`.
2. Under **Advanced settings**, choose **Python 3.13** (the version CI tests).
3. Deploy. The CI job `deploy-check` installs only `requirements.txt` and `packages.txt`
   and starts the app, so a green badge means the deployment set is complete.

> [!WARNING]
> On a hosted Streamlit app, uploads, OCR, decryption, and the link's key half are
> processed on the host's servers, which the design reserves for the patient's browser.
> Use **synthetic data only** and consider making the app private (Settings → Sharing).

### Keep Shares Across Restarts (optional)

By default, sent shares are stored in a folder inside the app, which Streamlit Cloud
clears whenever the app restarts, redeploys, or wakes from sleep. To keep share links
working, store them in a free Postgres database instead:

1. Create a database at [Supabase](https://supabase.com) or [Neon](https://neon.tech).
   * Supabase: **Connect** → copy the **Session pooler** connection string (it works over
     IPv4; the direct connection does not on the free plan) and insert your password.
   * Neon: copy the connection string (it includes `sslmode=require`).
2. In Streamlit Cloud, open the app's **Settings → Secrets** and add:
   ```toml
   LABTRAIL_DATABASE_URL = "postgresql://USER:PASSWORD@HOST:5432/postgres"
   ```
3. Save. The app restarts, creates its `labtrail_grants` table, and the Share page shows
   *"Shares are stored in a postgresql database (persistent)."*

The database holds only what the grant service needs: ciphertext, the server's key half,
a hash of the recipient's email, a hash of the access code, status, and the access log.
It cannot decrypt a share without the key half carried in the link. Expired shares have
their key half destroyed when the Share page next opens. To run locally against a
database, set the same `LABTRAIL_DATABASE_URL` environment variable.

### Send the Link and Code by Email or Text (optional)

**Send now** creates the encrypted link and the 6-digit access code on the Share
page. **Email the link and code** and **Text the link and code** then send both
in one message, after you confirm the recipient and the preview. The message
does not include lab values or an interpretation. It says that a patient shared
lab results through LabTrail, that the data are synthetic, and it includes the
link, the access code, and the expiry date.

If no provider is configured, LabTrail does not contact an email or text
service. It shows the exact message in an **Outbox** on the Share page, labeled
as not actually sent, and writes the same attempt to the activity log. That is
what you see in this demo until the secrets below are filled in. A button that
opens your own email app remains, and LabTrail does not send that one either.

To send for real, copy `.streamlit/secrets.toml.example` to
`.streamlit/secrets.toml` (that file is gitignored) and fill in one email
provider, Twilio, or both. The same names work as environment variables.
Restart the app after saving secrets. A second click on the same channel within
a minute is refused, so a double-click does not send the message twice. Revoke
and expiry still destroy the server's half of the key, including after the
message has already gone out.

#### Gmail (SMTP)

1. In the Google Account, open **Security** and turn on **2-Step Verification**
   if it is off.
2. Open **App passwords**. Search for “App passwords” on the Google Account
   page if it is not listed under Security. Create one named LabTrail. Google
   shows a 16-character password once. Copy it. This is not the normal Gmail
   password.
3. Put this in `.streamlit/secrets.toml`, with your address and that app
   password (paste the password without spaces):
   ```toml
   LABTRAIL_SMTP_HOST = "smtp.gmail.com"
   LABTRAIL_SMTP_PORT = "587"
   LABTRAIL_SMTP_USERNAME = "you@gmail.com"
   LABTRAIL_SMTP_FROM = "you@gmail.com"
   LABTRAIL_SMTP_PASSWORD = "the 16-character app password"
   ```
4. Restart LabTrail (`streamlit run app.py`).
5. On the Share page, prepare a share, tick the consent box, and click **Send now**.
6. Click **Email the link and code**. Check the address and the preview, then
   click **Confirm and send**.
7. The page says the message was sent via smtp. The inbox has the link and the
   access code. Send one to yourself first; Gmail may file the first message
   with spam.

#### Twilio (text message)

A trial Twilio account can text only numbers you have verified in the Twilio
console. Texting other US numbers needs **A2P 10DLC** registration. Twilio
requires that registration before a US local number can send general
application traffic.

1. Create a free account at [twilio.com](https://www.twilio.com).
2. On the console home page, copy the **Account SID** and **Auth Token**.
3. Copy the trial phone number in international form, for example `+15005550006`.
4. For a trial account, open **Phone Numbers → Manage → Verified Caller IDs**
   and verify the phone that should receive the text.
5. Put this in `.streamlit/secrets.toml`:
   ```toml
   LABTRAIL_TWILIO_ACCOUNT_SID = "ACxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"
   LABTRAIL_TWILIO_AUTH_TOKEN = "your auth token"
   LABTRAIL_TWILIO_FROM = "+15005550006"
   ```
6. Restart the app.
7. On the share form, enter the recipient phone starting with `+` and the
   country code, for example `+14155552671`. A number without the `+` is refused.
8. After **Send now**, click **Text the link and code**, check the preview, and
   click **Confirm and send**.

The text is short: LabTrail, synthetic demo data, the link, the access code,
and the expiry date.

Resend or SendGrid can be used instead of Gmail. Set `LABTRAIL_RESEND_API_KEY`
or `LABTRAIL_SENDGRID_API_KEY`, and `LABTRAIL_EMAIL_FROM`. If both HTTP
providers are filled in, set `LABTRAIL_EMAIL_PROVIDER` to `resend` or
`sendgrid`. If the SMTP settings above are complete, SMTP is used. A partly
filled provider is reported on the Share page and is not treated as the Outbox.

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- USAGE -->
## Usage



https://github.com/user-attachments/assets/aaee10de-607d-4196-93d9-17bcaa1f2155



### Demo path for graders

A full pass takes about five minutes using the three built-in synthetic reports from three
fictional labs. Sidebar **Step**: Upload, Review, Timeline, Share. Local URL after
`streamlit run app.py` is `http://localhost:8501`.

1. **Upload.** Header **1 · Upload and confirm reports**. Click **Load 3 synthetic sample reports** (Harbor Reference Laboratory, 2026-02-10; St. Brigid Hospital Laboratory, 2026-05-18; Coastal Specialty Clinic Lab, 2026-09-03). Patient name on all three: Jordan Sample.
2. **Names.** Choose **Confirm the name associated with each individual lab** or **Confirm all labs belong to me**.
3. **Confirm reports.** Check the laboratory and collection date (and the printed name if that mode is on). Click **Confirm report**, or check the acknowledgement at the top and click **Confirm all reports**. An empty laboratory or empty collection date stays unconfirmed, with the reason. This page does not accept result rows.
4. **Review.** Sidebar **Review**. Header **2 · Review extracted results**. Each row sits by a crop. Accept, correct, or reject one row, or open **Review all and confirm all labs**, read the counts, check the box, and confirm. A row Accept would refuse stays waiting. Rejected rows stay rejected. Identification lines are already rejected; **Restore** puts one back. **Confirm page is complete** is required before a masked page can be shared.
5. **Timeline.** Sidebar **Timeline**. Header **3 · Timeline**. Choose Glucose: St. Brigid's 6.3 mmol/L is the converted point; the chart is mg/dL with the other labs. Markers appear when the lab, unit, or reference range changes. Choose Hemoglobin A1c: the 44 mmol/mol value is listed, not plotted. **Source** opens the crop.
6. **Share.** Sidebar **Share**. Header **4 · Share with a clinician**. Keep Glucose. Click **Prepare share**. Check **I understand what sharing and revoking can and cannot do**. Click **Send now**. The page shows the link and the 6-digit code.
7. **Outbox.** Click **Email the link and code**. Read the recipient and the preview. Click **Confirm and send**. With no secrets, the warning is `Outbox — not actually sent. No provider is configured, so LabTrail kept the message on this screen.` **Text the link and code** is the same pattern. The mailto line **Or open this in your email app (not sent by LabTrail)** is not sent by LabTrail.
8. **Recipient.** The link shape is `{base}/?share={grant_id}&k={base64url}`. Open it in a new tab. Email `clinician@example.org` (the default on the patient share form). Access code: the 6 digits from step 6. Click **Open**.
9. **Revoke.** On the patient tab, click **Revoke**. Refresh the recipient tab. Expected error: `The patient's access for this link has ended (revoked or expired).`
10. **Record file.** Sidebar **🔒 Save or open your record**. Passphrase at least 10 characters. **Encrypt record**, then **Download encrypted record** (`labtrail-record.vault`). Later: upload the file, type the passphrase, **Open record**. The sidebar counts reports, accepted results, and notes. A wrong passphrase and a damaged file use different messages.

Commands, from the repo root:

```sh
python3 -m pytest -q
python3 scripts/benchmark_extraction.py
python3 scripts/benchmark_extraction.py --strict
python3 scripts/benchmark_edge_cases.py
```

`pytest` exit 0 is the suite. Benchmark exit 0 means native-PDF gates and repeatability held, not that every condition passed. `--strict` exits 1 because the photo condition misses 90%. Edge-case scores are not a pass/fail gate. The edge-case button is **Load synthetic lab result edge cases** on the Upload page (33 files). A second click does not duplicate files.

<!-- TODO-STUDENT -->
> ✍️ **YOUR WORDS NEEDED:** Which path you will show live, and what the grader should notice when something is wrong. Confirm the embedded video still matches this UI.
> - If the video is older than PRs #5–#9, what will you re-record (bulk confirm, the Outbox, the vault form)?
> - What should the grader notice on the photo or qualitative report so the demo is not only the happy path?
> - Evidence to cite: the steps above; `docs/benchmark_results.md` photo row 78% (21/27) FAIL; `docs/edge_case_results.md` qualitative fail; video asset `aaee10de-607d-4196-93d9-17bcaa1f2155` (not played for this edit).

### Synthetic edge cases

On the upload page, **Load synthetic lab result edge cases** sits in the **Demo data**
column, directly under **Load 3 synthetic sample reports**. One click loads the whole set
(30 cases, 33 files) through the same upload pipeline. Confirm each report, or use
**Confirm all reports** after you have checked each laboratory and collection date.
Then review the rows the same way as the three demo reports. Nothing is added to the
record until that review.

Reading every file takes longer than the three samples (about a minute locally), and
the confirm and review pages then list the whole set. Clicking the button again does
not add a second copy. An identical file is skipped, the same rule the three-report
button uses. Open **What's in the edge-case set?** under the button for the one-line
description of each case. The measured read of every file is in
[docs/edge_case_results.md](docs/edge_case_results.md).

Regenerate the files and their ground truth with:

```sh
python3 scripts/make_edge_case_reports.py
```

Score them with the same extraction agent the upload page uses. The command writes
[docs/edge_case_results.md](docs/edge_case_results.md). Some cases are only partly read, and
some are not read as result rows. That document is the measured outcome. The parser is not
changed to make a case pass.

| Case | File | What it demonstrates |
| :--- | :--- | :--- |
| Flag column | `edge_flags_columns.pdf` | H, L, *, HH, and LL between the value and the unit |
| Flag column after the range | `edge_flags_trailing.pdf` | The same glyphs after the reference range |
| No flag column | `edge_no_flags.pdf` | Values, units, and ranges with no flag column |
| Reference range formats | `edge_reference_formats.pdf` | a-b, en dash, &lt;x, &gt;x, ≤, ≥, words, and a missing range |
| Qualitative results | `edge_qualitative.pdf` | Positive, Negative, Reactive, Nonreactive, Not detected, and Trace |
| Less-than and greater-than values | `edge_inequalities.pdf` | Values such as &lt;0.01, &lt;0.5, and &gt;1000 |
| Unit spellings, Pine Station | `edge_units_pine.pdf` | mg/dL, µg/dL, K/uL, and U/L |
| Unit spellings, Cedar Bench | `edge_units_cedar.pdf` | mmol/L, mcg/dL, 10^3/uL, and IU/L for the same four tests |
| Test names, North Ferry | `edge_aliases_north.pdf` | Glucose, Hemoglobin A1c, LDL Cholesterol, TSH, and Hemoglobin |
| Test names, South Ferry | `edge_aliases_south.pdf` | Fasting Glucose, A1c, LDL-C, TSH, and HGB |
| Table continued on page 2 | `edge_multipage.pdf` | One table that continues on the next page |
| Two columns on one baseline | `edge_two_column.pdf` | Two tables side by side |
| Wrapped rows | `edge_wrapped.pdf` | Names, values, and ranges split onto their own lines |
| Repeated glucose row | `edge_duplicate_repeat.pdf` | The same test printed twice |
| Tests that are not in the catalog | `edge_unknown_tests.pdf` | Homocysteine, methylmalonic acid, and lead whole blood |
| Amended copy | `edge_amended.pdf` | A replacement row plus the superseded value in a sentence |
| Long result list | `edge_long_panel.pdf` | 28 result rows on one page |
| Page with no results | `edge_empty_page.pdf` | A header and a page footer, and no result rows |
| Superscripts and Greek letters | `edge_special_units.pdf` | µ, μ, µg, superscripts, and m² |
| ISO collection date | `edge_date_iso.pdf` | `2026-04-02` |
| Month-name collection date | `edge_date_month_name.pdf` | March 17, 2026 |
| Day-month-year collection date | `edge_date_dmy.pdf` | 17/04/2026 |
| Ambiguous numeric collection date | `edge_date_ambiguous.pdf` | 05/06/2026 |
| No collection date | `edge_date_missing.pdf` | A result row with no collection date printed |
| Formal header labels | `edge_header_formal.pdf` | Patient Name, MRN, accession, and DOB |
| Name under a different label | `edge_header_specimen_for.pdf` | The name follows “Specimen for:” |
| Native text plus a scanned page | `edge_mixed_native_scan.pdf`, `edge_mixed_scan_page.jpg` | Page 1 is text; page 2 is a scan |
| Phone-photo style page | `edge_phone_photo.jpg`, `edge_phone_photo.pdf` | Rotated, shaded, noisy photo |
| Noisy flatbed scan | `edge_flatbed_scan.jpg` | Skewed, blurry, noisy scan |
| Pen-style margin note | `edge_handwritten_margin.pdf`, `edge_handwritten_margin.png` | Typed table plus a pen-style margin note |

All names, identifiers, and values are fictional, in the same style as Jordan Sample and
the `SYN-` identifiers. Image files are included where the case is a scan, a photo, or a
pen note rather than native text.

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- SECURITY -->
## Security and Privacy

| Concern | Approach |
| :--- | :--- |
| Record at rest | Serialized, compressed, and encrypted with **AES-256-GCM** under an **Argon2id** key from the passphrase. The file header is authenticated, so its settings cannot be weakened. |
| Shared bundle | Encrypted with a fresh AES-256-GCM key bound to the grant id and schema version. The key is split by **XOR** into two halves: one in the link, one held by the grant service, which therefore cannot read the share. |
| Recipient access | Link **plus** recipient email **plus** a 6-digit access code. Email or text can carry the link and the code together. Five wrong attempts lock the share and destroy the server's key half. |
| Revocation and expiry | Both destroy the server's key half; access ends immediately. |
| Access log | Every registration, open, denial, lock, and revocation is recorded in a **SHA-256 hash chain** the patient can verify. |
| Source pages | Shared only as flattened images with every other line masked, and only after the patient confirms the page's line list is complete and an **OCR leak check** finds no hidden text. |
| No interpretation | A test scans every page of the app and the share for interpretive language (e.g. *abnormal*, *elevated*, *risk*). |

> [!IMPORTANT]
> Revoking a share stops future access, but it cannot erase anything the recipient has
> already viewed, saved, printed, or photographed. The app shows this notice before sending.

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- VALIDATION -->
## Validation

Run the full test suite (unit, workflow, cryptography, and end-to-end app tests that drive
the real UI through upload, review, timeline, share, send, revoke, and save):

```sh
python3 -m pytest -q
```

Measure extraction accuracy, repeatability, and the pass/fail verdict:

```sh
python3 scripts/benchmark_extraction.py
python3 scripts/benchmark_extraction.py --edge-cases
```

`--edge-cases` scores `samples/edge_cases/` and writes
[docs/edge_case_results.md](docs/edge_case_results.md). It is not a pass/fail gate.
Latest row-exact results on Tesseract 5.3.4 are in
[Reliability and Testing](#reliability-and-testing). Native PDFs meet the 98% target.
With the extraction agent on the upload path, simulated scans are 96% (26/27) and
flagged scans are 100% (27/27). Phone photos are 78% (21/27) and do not meet the
90% target. OCR can misread a digit and still look plausible (3.1 read as 31),
which is why every value requires patient review.

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- RELIABILITY -->
## Reliability and Testing

This is the project's **Reliability/Testing** AI feature for the local extractor (PDF text
layer and Tesseract OCR). The reliability system measures that extractor and changes
what the app will share.

Every measured row comes from a synthetic report with hand-labeled ground truth, every
value stays tied to that source, and nothing enters the record without patient review.

Run it from the repository root:

```sh
python3 scripts/benchmark_extraction.py
```

The command prints the report and writes
[docs/benchmark_results.md](docs/benchmark_results.md). Add `--strict` to exit 1 unless
every condition meets its design target. Without `--strict`, the process exits 0 when
the required gates hold, and image misses stay marked **FAIL** in the report. Those
misses are not relabeled as passes.

The harness is not a CI job. Image scores move between Tesseract builds. Phone photos
on the Ubuntu 24.04 build used here are under the 90% target, so a required CI run
would stay red. The pass/fail rules are covered in CI by `tests/test_labtrail_reliability.py`.

What one run measures, on the three synthetic labs:

| Check | What "agree" means |
| :--- | :--- |
| Row exact | Value, unit, and reference range match ground truth. Design targets: ≥ 98% for machine PDFs, ≥ 90% for scans and photos. |
| Same-bytes repeatability | A second extraction of the identical file matches the first on every extracted result row. Required at 100%. |
| Perturbation agreement | Ground-truth analytes match across the three simulated scan or photo seeds. Two identical misses count as agreement, so this is not a second accuracy score. |

Current run, Tesseract 5.3.4, 2026-12-02. `docs/benchmark_baseline.md` (2026-11-12,
Tesseract 5.5.4) is an earlier run: flagged PDF 11%, scan 74%, photo 0%, flagged scan
11%. It is not this table.

| Condition | Design target | Row exact | Repeatability | Perturbation agreement | Verdict |
| :--- | ---: | ---: | ---: | ---: | :--- |
| Native PDF | ≥ 98% | 100% (9/9) | 100% (9/9) | n/a | **PASS** |
| Native PDF, H/L flag column | ≥ 98% | 100% (9/9) | 100% (9/9) | n/a | **PASS** |
| Simulated scan | ≥ 90% | 96% (26/27) | 100% (27/27) | 93% (25/27) | **PASS** |
| Simulated scan, flag column | ≥ 90% | 100% (27/27) | 100% (27/27) | 100% (27/27) | **PASS** |
| Simulated phone photo | ≥ 90% | 78% (21/27) | 100% (25/25) | 59% (16/27) | **FAIL** |

These numbers are the extraction agent on the upload path. The same run without the
agent, on this Tesseract 5.3.4 build, was 89% (24/27) for scans, 81% (22/27) for
flagged scans, and 26% (7/27) for photos. Native PDFs were 100% both times.
Before and after are in [Agentic Workflow](#agentic-workflow).

Phone-photo OCR does not meet the 90% target (21 of 27 rows exact, and 16 of 27
perturbed analyte pairs agree). Repeatability was exact on every condition: the same
file produced the same result rows the second time, including the same mistakes.

The measurements are not only a side script. The app uses the same kind of signal:

* Review shows how each row was read (PDF text layer, OCR, OCR second pass, or an agent
  row retry) and the confidence stored for the value, unit, analyte, and region. Every
  row still requires a decision. A confidence under 80% is called out on that row.
* A source page is withheld from a share when any region confidence is under 80%, when
  the patient has not confirmed the page, or when the OCR leak check fails. The activity
  log records the upload's extraction methods and each withheld page's reason.

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- AGENT -->
## Agentic Workflow

This is the project's second AI feature. The first is [Reliability and Testing](#reliability-and-testing).
The agent is the upload path (`labtrail_agent.run_extraction_agent`), not a side script.
It is deterministic and offline: the tools are the PDF text layer, Tesseract, and a unit
lexicon. There is no language-model call and no API key.

For each page it:

1. **Plans.** It inspects the file first. A usable text layer selects the text-layer plan.
   A narrow raster or uneven lighting selects photo preparation (upscale, flatten, deskew)
   and, if a row must be re-read, a binarized crop before a plain single-line read. A
   sharper, evenly lit raster selects scan preparation and the opposite re-read order.
2. **Acts.** It runs the planned tools. The primary read is the existing text-layer and
   OCR pipeline, including the second pass for ink the first pass missed.
3. **Checks.** Validators cover schema validity, a parsed value, a unit in the lexicon
   (limited to the catalog units for that test when the name matches), catalog match,
   the 80% confidence floor, duplicate catalog hits on one page, and a result row that
   does not line up with the others. A second read that disagrees is kept only when the
   first reading failed a check.
4. **Retries, then stops.** A failed check can revise unit spelling or re-read that row.
   The budget is 12 steps and 20 seconds. Text-layer rows are not rewritten. Whatever
   is still uncertain is flagged. The stop reason is `checks_passed`, `budget_steps`,
   `budget_time`, or `no_further_tools`.

The agent never accepts a row. Every candidate stays `CANDIDATE` with
`MANDATORY_EXCEPTION_REVIEW`, including a row it revised. Review shows the source crop,
the method, the confidence, and any check note.

The trace (plan, inspection, steps, check results, retries, and stop reason) is saved
on the upload. On the review page, open **How this report was read**. The same summary
is an activity-log line. Example traces from the synthetic samples are in
[docs/agent_traces](docs/agent_traces/).

Before and after, same machine, Tesseract 5.3.4, `scripts/benchmark_extraction.py`.
Row exact is value, unit, and reference range. Native PDFs did not change. Repeatability
stayed 100% on every condition.

| Condition | Row exact before | Row exact after | Verdict after |
| :--- | ---: | ---: | :--- |
| Native PDF | 100% (9/9) | 100% (9/9) | **PASS** |
| Native PDF, flag column | 100% (9/9) | 100% (9/9) | **PASS** |
| Simulated scan | 89% (24/27) | 96% (26/27) | **PASS** |
| Simulated scan, flag column | 81% (22/27) | 100% (27/27) | **PASS** |
| Simulated phone photo | 26% (7/27) | 78% (21/27) | **FAIL** |

The scan and flagged-scan gains are unit-spelling revisions (`mg/dl`, `mg/d.`, `mg/db`)
and, on the flagged layout, a row re-read that recovered a line the first pass did not
parse. The remaining scan miss is LDL Cholesterol `3.1` read as `31`. That token parses
as a number, so the agent does not replace it. Phone photos improved and still miss 90%.
The lines that remain wrong never parsed, or a digit changed and the new token still
parsed (`3.1` read as `3.4`). The full after-run report is
[docs/benchmark_results.md](docs/benchmark_results.md). Example traces are summarized in
[docs/agent_traces](docs/agent_traces/).

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- WHERE -->
## Where to see the AI features

Two course features are in the running app. Retrieval (RAG) and fine-tuning are not. There is no language model in the extract path.

| Feature | Status | Where to look | Command or test |
| :--- | :--- | :--- | :--- |
| Reliability / Testing | Built. Photo condition stays **FAIL**. Not a CI job. | [Reliability and Testing](#reliability-and-testing). Review caption: method plus value, unit, analyte, and region confidence. Methods: `PDF text layer`, `OCR`, `OCR, second pass`, `OCR, row retry`. A region under 80% is called out. The same 0.80 floor withholds a page from a share. | `python3 scripts/benchmark_extraction.py`. Results: `docs/benchmark_results.md` (2026-12-02, Tesseract 5.3.4). |
| Agentic workflow | Built. Plan, check, retry. 12 steps, 20 s. Never accepts a row. | [Agentic Workflow](#agentic-workflow). Review expander **How this report was read**. | Same benchmark. The scored call is `labtrail_agent.run_extraction_agent`. Traces: `docs/agent_traces/`. |
| Second OCR pass | Built. Part of extraction, not a third feature. Raster only. Floor 70. | Method label `OCR, second pass` when that pass produced the line. | `tests/test_labtrail_extraction.py`. PR #1. |
| RAG | Not used. | Nowhere in the UI. | No retrieval index, no embedding store, no prompt on the extract path. `prompt_hash` is SHA-256 of empty bytes. |
| Fine-tuned model | Not used. | Nowhere in the UI. | Engines are Tesseract 5 and PDFium. Model card §1 prohibits training or fine-tuning on patient data. |
| Edge-case measurement | Built. Not an AI feature and not a pass/fail gate. | Upload: **Load synthetic lab result edge cases**. | `python3 scripts/benchmark_edge_cases.py`. 20 read correctly, 12 partial, 1 fails. |
| Email / SMS | Built, with a demo Outbox. Not an AI feature. | Share page after **Send now**. | `labtrail_delivery.py`. Secrets in `.streamlit/secrets.toml` (gitignored) or the same environment names. |

Current verdicts, from `docs/benchmark_results.md`:

| Condition | Design target | Row exact | Same-bytes repeatability | Perturbation agreement | Verdict |
| :--- | ---: | ---: | ---: | ---: | :--- |
| Native PDF | ≥ 98% | 100% (9/9) | 100% (9/9) | n/a | PASS |
| Native PDF, H/L flag column | ≥ 98% | 100% (9/9) | 100% (9/9) | n/a | PASS |
| Simulated scan | ≥ 90% | 96% (26/27) | 100% (27/27) | 93% (25/27) | PASS |
| Simulated scan, flag column | ≥ 90% | 100% (27/27) | 100% (27/27) | 100% (27/27) | PASS |
| Simulated phone photo | ≥ 90% | 78% (21/27) | 100% (25/25) | 59% (16/27) | FAIL |

<!-- TODO-STUDENT -->
> ✍️ **YOUR WORDS NEEDED:** Why RAG and fine-tuning were left out, in your own words. The table only says they are not in the build.
> - Which project rule made a language model the wrong tool for reading a lab value?
> - What would you have had to validate before a retrieved paragraph or a fine-tuned model could sit next to a result?
> - Evidence to cite: FR-13 and C-02 (no interpretation); NFR-01 and model card §1 (no training on patient data); NFR-18 (synthetic data only); `labtrail_agent.py` (local tools, no network call). The labeled sets in the repo are synthetic.

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- AI RECORD -->
## AI-assisted development record

Ten pull requests merged to `main`. Merge commits are authored Renee Raven. Implementation commits on PRs #1–#10 are authored Cursor Agent. CI is `.github/workflows/tests.yml` (`pytest` and `deploy-check`). The OCR harness is not a CI job.

| PR | Merged (ET) | Title |
| ---: | :--- | :--- |
| [#1](https://github.com/renee127/LabTrail/pull/1) | 2026-12-01 22:28 | Second OCR pass |
| [#2](https://github.com/renee127/LabTrail/pull/2) | 2026-12-01 23:18 | Reliability harness |
| [#3](https://github.com/renee127/LabTrail/pull/3) | 2026-12-01 23:50 | Extraction agent |
| [#4](https://github.com/renee127/LabTrail/pull/4) | 2026-12-02 13:53 | Synthetic edge cases |
| [#5](https://github.com/renee127/LabTrail/pull/5) | 2026-12-02 15:04 | Review all and confirm all labs |
| [#6](https://github.com/renee127/LabTrail/pull/6) | 2026-12-02 16:51 | One edge-case load button |
| [#7](https://github.com/renee127/LabTrail/pull/7) | 2026-12-02 17:26 | Confirm all reports |
| [#8](https://github.com/renee127/LabTrail/pull/8) | 2026-12-02 18:02 | Link and code in one email or text |
| [#9](https://github.com/renee127/LabTrail/pull/9) | 2026-12-02 18:51 | Vault open and the flaky share test |
| [#10](https://github.com/renee127/LabTrail/pull/10) | 2026-12-03 09:57 | Evidence drafts only |

Times are `America/New_York` from the merge-commit author dates. Appendix B.1 of the design report has 15 design-phase rows and does not list these pull requests.

<!-- TODO-STUDENT -->
> ✍️ **YOUR WORDS NEEDED:** How you used coding agents, what you checked before merging, and what you rejected or narrowed.
> - Which of these calls did you decide, and which did you only merge?
> - What did you check (a test run, a click-through, a number you did not believe)?
> - Evidence to cite: the table above; three November commits authored Copilot (2026-11-12); design-report §8.2 and Appendix B.1. Keep the name Claude in Acknowledgments only if you can say what Claude wrote. Git does not show that author.

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- PROJECT STRUCTURE -->
## Project Structure

```text
LabTrail/
├── app.py                      # Streamlit UI: patient pages and recipient view
├── labtrail_workflow.py        # Test catalog, unit rules, review, timeline, share, metadata
├── labtrail_extraction.py      # PDF text layer + OCR line extraction
├── labtrail_agent.py           # Extraction agent: plan, check, retry, trace
├── labtrail_reliability.py     # Repeatability, thresholds, and pass/fail verdict
├── labtrail_algorithms.py      # Review queue, normalization, comparability, share selection
├── labtrail_redaction.py       # Flattened page masking and OCR leak check
├── labtrail_sharing.py         # Encrypted send, key split, grant service, revocation
├── labtrail_delivery.py        # Email and SMS adapters; on-screen outbox when unconfigured
├── labtrail_vault.py           # Passphrase-encrypted record file
├── models.py                   # Domain classes
├── reference/lab_tests.csv     # Versioned test catalog (191 tests)
├── schemas/                    # Extraction result and share payload JSON schemas
├── samples/                    # Three demo reports, edge cases, and hand-labeled ground truth
├── scripts/                    # Sample generators and extraction benchmarks (call the agent)
├── tests/                      # pytest suite, including end-to-end app tests
└── docs/                       # Design report, implementation notes, benchmarks, agent traces
```

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- ROADMAP -->
## Roadmap

- [x] Upload, identity confirmation, and review with source crops
- [x] Native PDF text-layer extraction; OCR with deskew and lighting correction
- [x] Extraction reliability harness: repeatability, perturbation agreement, pass/fail verdict
- [x] Extraction agent: plan, check, retry inside a budget, trace on the review page
- [x] Review shows extraction method and confidence; share withholds unreliable pages
- [x] Versioned test catalog, patient-added tests, automatic rejection of ID lines
- [x] Cross-lab timeline with unit rules, comparability markers, and context notes
- [x] Masked source pages with patient-confirmed coverage and OCR leak check
- [x] Encrypted send, recipient view, access code, email or SMS delivery (outbox when unconfigured), lockout, revocation, access log
- [x] Passphrase-encrypted record file
- [x] Second OCR pass for text whole-page OCR misses on scans (letterheads, side columns)
- [ ] Review unit-less ratio rows (e.g. `LDL / HDL 1.65`) and text results on unparsed lines
- [ ] Recovery phrase for the record key
- [ ] Hosted deployment with the link key in the URL fragment
- [ ] Printable recipient summary; refresh sent shares after a retraction
- [ ] LOINC-aligned test codes
- [ ] Fax to a provider, behind the same `deliver()` choice as email and SMS, with a test mode that shows the message and does not dial. Not built. A fax that has already left cannot be revoked or expired; revoke destroys only the server half of a link that has not yet been used. Figure 1 of the design report mentions fax only as a channel labs use today.

<!-- TODO-STUDENT -->
> ✍️ **YOUR WORDS NEEDED:** What you would build next, and what must stay true if you add it. The list above is the unchecked roadmap plus one fax idea that is not in the code.
> - Which roadmap item would you build next, and what evidence would you want before calling it done?
> - If you mention fax, how would a test mode show the message without dialing, and what would you tell the patient about a fax that cannot be revoked?
> - Evidence to cite: the unchecked items above; `labtrail_delivery.deliver` (SMTP, Resend, SendGrid, Twilio, or status `demo`); `ShareServer.revoke`; FR-13 and the rule that the agent never accepts a row.

See the [open issues](https://github.com/renee127/LabTrail/issues) for proposed features and
known problems.

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- LIMITATIONS -->
## Limitations

* **Prototype scope.** No accounts or dedicated server; the grant service runs inside
  the app. Without a database (`LABTRAIL_DATABASE_URL`), shares live in a local folder and
  are lost when a hosted app restarts.
* **Hosted demo.** When deployed to Streamlit Community Cloud, data is processed on the
  host's servers, not in the patient's browser as the design requires.
* **Link key placement.** The design keeps the link's key half in the URL fragment (`#`);
  Streamlit cannot read fragments, so the demo uses a query parameter.
* **Email and text.** Automatic email and SMS run only when provider secrets are
  set. Otherwise the Share page keeps the message in an Outbox and does not send
  it. A Twilio trial account can text only verified numbers, and US A2P 10DLC
  registration is required before texting arbitrary US numbers. Anyone who can
  open the inbox or phone has both the link and the access code. The recipient
  email is still checked, five wrong codes lock the share, and revoke or expiry
  still destroys the server's key half.
* **OCR coverage.** A second pass re-reads ink the whole-page OCR pass skips (letterheads,
  side columns, rotated margin notes, low-contrast type) and adds those lines so they can be
  reviewed and masked. Strokes that still produce no readable line are not in
  the line list; the patient's page confirmation remains the safeguard. A recovered line
  whose box is too small for the REDACTED label withholds that page rather than sharing it.
* **Extraction targets.** On Tesseract 5.3.4, with the agent on the upload path, simulated
  scans are 96% row exact (26/27) and flagged scans are 100% (27/27). Phone photos are
  78% (21/27), up from 26% (7/27) without the agent, and still under the 90% target.
  The agent does not replace a value that already parses, so `3.1` read as `31` or `3.4`
  is left for review. `docs/benchmark_baseline.md` (2026-11-12, Tesseract 5.5.4) is an
  earlier run: scan 74%, photo 0%, flagged PDF 11%, flagged scan 11%. It is not this score.
  Same-file repeatability on 5.3.4 was 100%.
* **Barcodes and QR codes** are images, not text, and are never masked.
* **Synthetic data only.** The three-report benchmark uses one font and simulated scans.
  A separate edge-case set (flags, qualitative results, wrapped and two-column layouts,
  scans, and a phone-style photo) is scored in
  [docs/edge_case_results.md](docs/edge_case_results.md): 20 read correctly, 12 partial,
  1 fails (`edge_qualitative.pdf`). Partial reads and misses there are expected.
* **Not in this prototype.** No recovery phrase (a lost passphrase cannot be reset).
  No printable recipient summary. A retracted value leaves the timeline and new shares;
  an already-sent share is not rebuilt. Ratio rows such as `LDL / HDL 1.65` are not
  parsed as results. The agent budget is 12 steps and 20 seconds per document.
  Unit spelling changes only on a unique lexicon near-match. Text-layer characters
  are not rewritten.

<!-- TODO-STUDENT -->
> ✍️ **YOUR WORDS NEEDED:** What a grader should not trust this prototype to do, in your own words, including any limit from your own trials that is not in these files.
> - Which limit matters most for a patient, and which matters most for the accuracy claim?
> - The scan can read 3.1 as 31 and still look like a number. What should the reader conclude about automatic acceptance?
> - Evidence to cite: this section; `docs/benchmark_results.md`; `docs/edge_case_results.md`; `docs/implementation.md` FR-17, FR-23, and FR-24.

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- CONTRIBUTING -->
## Contributing

This is an academic project, but suggestions are welcome.

1. Fork the project
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Run the tests (`python3 -m pytest -q`)
4. Commit your changes (`git commit -m 'Add amazing feature'`)
5. Push to the branch (`git push origin feature/amazing-feature`)
6. Open a pull request

Please use only synthetic or fully de-identified reports in issues, tests, and samples.

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- LICENSE -->
## License

Distributed under the MIT License. See [`LICENSE`](LICENSE) for details.

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- CONTACT -->
## Contact

Renee Raven · [github.com/renee127](https://github.com/renee127)

Project link: [https://github.com/renee127/LabTrail](https://github.com/renee127/LabTrail)

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- ACKNOWLEDGMENTS -->
## Acknowledgments

* [Tesseract OCR](https://github.com/tesseract-ocr/tesseract) and [PDFium](https://pdfium.googlesource.com/pdfium/) via [pypdfium2](https://github.com/pypdfium2-team/pypdfium2)
* [Shields.io](https://shields.io) for badges
* README structure inspired by [Best-README-Template](https://github.com/othneildrew/Best-README-Template) and [awesome-readme](https://github.com/matiassingers/awesome-readme)
* Developed with AI assistance. Git authors: three November commits by Copilot; December implementation commits by Cursor Agent; merge commits by Renee Raven. The name Claude is not a git author in this repository. See the [AI-assisted development record](#ai-assisted-development-record) and Appendix B of the
  [solution design report](docs/labtrail_solution_design_report_a2_updated.md)

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- MARKDOWN LINKS & IMAGES -->
[tests-shield]: https://img.shields.io/github/actions/workflow/status/renee127/LabTrail/tests.yml?branch=main&style=for-the-badge&label=tests
[tests-url]: https://github.com/renee127/LabTrail/actions/workflows/tests.yml
[python-shield]: https://img.shields.io/badge/Python-3.13-3776AB?style=for-the-badge&logo=python&logoColor=white
[python-url]: https://www.python.org/
[streamlit-shield]: https://img.shields.io/badge/Streamlit-1.68-FF4B4B?style=for-the-badge&logo=streamlit&logoColor=white
[streamlit-url]: https://streamlit.io/
[tesseract-shield]: https://img.shields.io/badge/Tesseract-OCR_5-4285F4?style=for-the-badge
[tesseract-url]: https://github.com/tesseract-ocr/tesseract
[license-shield]: https://img.shields.io/github/license/renee127/LabTrail?style=for-the-badge
[license-url]: LICENSE
[status-shield]: https://img.shields.io/badge/status-academic_prototype-6f42c1?style=for-the-badge
[data-shield]: https://img.shields.io/badge/data-synthetic_only-2ea44f?style=for-the-badge
[pdfium-shield]: https://img.shields.io/badge/pypdfium2-PDF_text_layer-555555?style=for-the-badge
[pdfium-url]: https://github.com/pypdfium2-team/pypdfium2
[pillow-shield]: https://img.shields.io/badge/Pillow-imaging-3B7BBF?style=for-the-badge
[pillow-url]: https://python-pillow.org/
[cryptography-shield]: https://img.shields.io/badge/cryptography-AES--GCM_%7C_Argon2id-222222?style=for-the-badge
[cryptography-url]: https://cryptography.io/
[pandas-shield]: https://img.shields.io/badge/pandas-150458?style=for-the-badge&logo=pandas&logoColor=white
[pandas-url]: https://pandas.pydata.org/
[altair-shield]: https://img.shields.io/badge/Altair-charts-1F77B4?style=for-the-badge
[altair-url]: https://altair-viz.github.io/
[reportlab-shield]: https://img.shields.io/badge/ReportLab-sample_PDFs-CC0000?style=for-the-badge
[reportlab-url]: https://www.reportlab.com/
[pytest-shield]: https://img.shields.io/badge/pytest-0A9EDC?style=for-the-badge&logo=pytest&logoColor=white
[pytest-url]: https://pytest.org/
[gha-shield]: https://img.shields.io/badge/GitHub_Actions-CI-2088FF?style=for-the-badge&logo=githubactions&logoColor=white
