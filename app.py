"""LabTrail demo UI: upload -> confirm -> review -> timeline -> share.

Run with:  streamlit run app.py
Synthetic data only. Everything lives in this browser session's memory; nothing
is encrypted or stored on a server in this demo.
"""

import json
import os
import sys
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from urllib.parse import quote
from uuid import UUID, uuid4

import altair as alt
import pandas as pd
import streamlit as st
from PIL import Image

from labtrail_agent import (
    agent_activity_line,
    format_trace_summary,
    row_check_note,
    run_extraction_agent,
    trace_json,
)
from labtrail_algorithms import find_duplicate_observation_groups, partition_review_queue
from labtrail_reliability import (
    REGION_CONFIDENCE_FLOOR,
    VALUE_CONFIDENCE_FLOOR,
    describe_candidate_reliability,
    extraction_activity_lines,
    share_activity_line,
    summarize_extraction,
)
from labtrail_redaction import rasterize_pdf_page, redact_source_page
from labtrail_delivery import (
    DELIVERY_NOTICE,
    DELIVERY_SETTING_KEYS,
    FOOTER_NOTE,
    OUTBOX_WARNING,
    activity_line,
    attempt_delivery,
    compose_share_message,
    latest_status_lines,
    load_delivery_config,
    mode_caption,
    normalize_e164,
    outcome_record,
)
from labtrail_sharing import AccessDenied, ShareDecryptionError, ShareServer, StorageUnavailable, b64url, open_share, send_share, unb64url
from labtrail_vault import MIN_PASSPHRASE_LENGTH, VaultError, decrypt_record, encrypt_record
from labtrail_workflow import (
    ANALYTE_LABELS,
    COMPARABILITY_LABELS,
    RULE_VERSION,
    SIDEBAR_NOTICE,
    TIMELINE_NOTICE,
    accept_candidate,
    auto_reject_identification_lines,
    line_text,
    reopen_page_coverage,
    add_custom_analyte,
    all_analyte_labels,
    analyte_timeline,
    build_share,
    confirm_page_coverage,
    is_result_like,
    plan_chart,
    suggest_analyte_code,
    suggest_report_metadata,
)
from models import CandidateExtraction, ContextNote


SAMPLES_DIR = Path(__file__).with_name("samples")
EDGE_MANIFEST = SAMPLES_DIR / "edge_cases" / "manifest.json"
RASTER_DPI = 150
MIME_BY_SUFFIX = {".pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}
NOTE_CATEGORIES = ["MEDICATION_CHANGE", "DIET", "ILLNESS", "ACTIVITY", "FREE_TEXT"]

st.set_page_config(page_title="LabTrail demo", page_icon="🧪", layout="wide")


# ---------------------------------------------------------------- state

def _state():
    ss = st.session_state
    ss.setdefault("reports", {})        # report_id -> dict
    ss.setdefault("candidates", {})     # candidate_id -> CandidateExtraction
    ss.setdefault("observations", [])   # AcceptedObservation
    ss.setdefault("notes", [])          # ContextNote
    ss.setdefault("activity", [])       # (timestamp, message)
    ss.setdefault("confirmed_identities", set())  # (lab, exact printed name)
    ss.setdefault("sent_shares", [])    # dicts: grant id, recipient, link, code
    ss.setdefault("custom_analytes", {})  # code -> test name the patient added
    ss.setdefault("auto_rejected", {})    # candidate id -> identification category
    return ss


def _labels() -> dict[str, str]:
    """Reference tests plus tests this patient added."""
    return all_analyte_labels(_state().custom_analytes)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _log(message: str, when: datetime | None = None) -> None:
    moment = when or _now()
    _state().activity.append((moment.strftime("%H:%M:%S"), message))


# ---------------------------------------------------------------- upload

def ingest(
    filename: str, data: bytes, mime_type: str, *, announce_duplicate: bool = True
) -> bool:
    """Load one file through the upload pipeline.

    Returns False when these exact bytes are already in the session. The sample
    button announces each skip; a batch load can announce once instead.
    """
    ss = _state()
    digest = sha256(data).hexdigest()
    if any(r["sha256"] == digest for r in ss.reports.values()):
        if announce_duplicate:
            st.warning(f"{filename} is identical to a report already uploaded, so it was skipped.")
        return False
    report_id = uuid4()
    with st.spinner(f"Reading {filename}…"):
        outcome = run_extraction_agent(
            source_bytes=data,
            mime_type=mime_type,
            report_id=report_id,
            extraction_job_id=uuid4(),
            extracted_at=_now(),
            dpi=RASTER_DPI,
        )
        result = outcome.result
        if mime_type == "application/pdf":
            pages = {
                inv.page_number: rasterize_pdf_page(data, inv.page_number, dpi=RASTER_DPI)
                for inv in result.page_inventories
            }
        else:
            pages = {1: data}
    ss.reports[report_id] = {
        "filename": filename,
        "sha256": digest,
        "result": result,
        "pages": pages,
        "suggestion": suggest_report_metadata(result),
        "confirmed": None,
        "trace": outcome.trace,
    }
    for candidate in result.candidates:
        ss.candidates[candidate.candidate_id] = candidate
    for message in extraction_activity_lines(filename, summarize_extraction(result.candidates)):
        _log(message)
    _log(agent_activity_line(filename, outcome.trace))
    rejected = auto_reject_identification_lines(result, ss.custom_analytes)
    ss.auto_rejected.update(rejected)
    if rejected:
        _log(f"Rejected {len(rejected)} identification lines on {filename} automatically")
    return True


def _edge_cases() -> list[dict]:
    if not EDGE_MANIFEST.is_file():
        return []
    payload = json.loads(EDGE_MANIFEST.read_text(encoding="utf-8"))
    return payload if isinstance(payload, list) else []


def _edge_case_paths() -> list[Path]:
    paths: list[Path] = []
    for case in _edge_cases():
        for item in case.get("files") or []:
            name = item.get("file")
            if isinstance(name, str) and name:
                paths.append(EDGE_MANIFEST.parent / name)
    return paths


def _ingest_path(path: Path, *, announce_duplicate: bool = True) -> bool:
    mime = MIME_BY_SUFFIX.get(path.suffix.lower())
    if mime is None:
        st.error(f"{path.name}: unsupported file type.")
        return False
    return ingest(path.name, path.read_bytes(), mime, announce_duplicate=announce_duplicate)


def _load_edge_cases(paths: list[Path]) -> None:
    """Read the edge-case set through the same ingest path as the sample button."""
    if not paths:
        return
    total = len(paths)
    progress = st.progress(0, text=f"Reading synthetic edge cases (0 of {total})…")
    skipped: list[str] = []
    for index, path in enumerate(paths, start=1):
        progress.progress(
            (index - 1) / total,
            text=f"Reading {path.name} ({index} of {total})…",
        )
        if not _ingest_path(path, announce_duplicate=False):
            skipped.append(path.name)
    progress.empty()
    if not skipped:
        return
    if len(skipped) == total:
        st.warning(
            "These edge-case files are identical to reports already uploaded, so they were skipped."
        )
        return
    if len(skipped) == 1:
        st.warning(f"{skipped[0]} is identical to a report already uploaded, so it was skipped.")
        return
    st.warning(
        "Some edge-case files are identical to reports already uploaded, so they were skipped: "
        + ", ".join(skipped)
        + "."
    )


def _edge_case_details(cases: list[dict]) -> None:
    st.caption(
        "Each case is synthetic. The measured read of every file is in docs/edge_case_results.md."
    )
    for case in cases:
        title = str(case.get("title") or "").strip()
        names = ", ".join(f"`{item['file']}`" for item in case.get("files") or [] if item.get("file"))
        st.markdown(f"**{title}** · {names}")
        description = str(case.get("description") or "").strip()
        if description:
            st.caption(description)


@dataclass
class ReportDraft:
    """Laboratory and collection date currently shown for one unconfirmed report."""

    report_id: UUID
    report: dict
    lab: str
    collected: date | None
    printed_name: str
    name_is_mine: bool


def _confirmation_phrase(names_required: bool) -> str:
    return "name checked" if names_required else "all labs confirmed as yours"


def _report_edited(draft: ReportDraft) -> bool:
    """True when the laboratory or collection date differs from what was filled in."""
    suggestion = draft.report["suggestion"]
    return (
        draft.lab.strip() != (suggestion.source_lab or "").strip()
        or draft.collected != suggestion.collected
    )


def _report_confirm_refusal(draft: ReportDraft, *, names_required: bool) -> str | None:
    """Why Confirm report would refuse this report, or None when that button would save it.

    Laboratory, then collection date, then the printed name when names are confirmed
    one report at a time. Both buttons call this, so a report one would refuse is
    a report the other would refuse.
    """
    if not draft.lab.strip():
        return "Enter the laboratory name."
    if draft.collected is None:
        return "Enter the collection date."
    if names_required and not draft.name_is_mine:
        return "Confirm the name refers to you, or remove this report."
    return None


def _save_confirmed_report(draft: ReportDraft, *, names_required: bool) -> None:
    """Record one report Confirm report would accept. The caller writes the activity log."""
    lab = draft.lab.strip()
    draft.report["confirmed"] = {"lab": lab, "collected": draft.collected}
    if names_required:
        _state().confirmed_identities.add((lab, draft.printed_name))


def _render_report_confirmation(
    report_id: UUID, report: dict, *, names_required: bool
) -> ReportDraft:
    """Show one report and return the laboratory, date, and name check as they stand now.

    The fields are keyed widgets, not a form. A form holds what you type until
    that form's own button is pressed, so Confirm all reports would store the
    original laboratory and date and drop the edits. The key is the report id,
    so an edit stays on that report when another button reruns the page.
    """
    suggestion = report["suggestion"]
    printed_name = suggestion.patient_name or "(no name found)"
    with st.container(border=True):
        left, right = st.columns([2, 3])
        with left:
            st.image(report["pages"][1], caption=f"{report['filename']} · page 1")
        with right:
            lab = st.text_input(
                "Laboratory",
                value=suggestion.source_lab or "",
                key=f"confirm-lab-{report_id}",
            )
            collected = st.date_input(
                "Collection date",
                value=suggestion.collected,
                format="YYYY-MM-DD",
                key=f"confirm-date-{report_id}",
            )
            known = ((lab or "").strip(), printed_name) in _state().confirmed_identities
            st.write(f"Name printed on report: **{printed_name}**")
            name_is_mine = True
            if names_required:
                name_is_mine = bool(
                    st.checkbox(
                        "This name refers to me"
                        + (" (confirmed before for this lab)" if known else ""),
                        value=known,
                        key=f"confirm-mine-{report_id}",
                    )
                )
            draft = ReportDraft(
                report_id=report_id,
                report=report,
                lab=lab or "",
                collected=collected if isinstance(collected, date) else None,
                printed_name=printed_name,
                name_is_mine=name_is_mine,
            )
            if st.button("Confirm report", type="primary", key=f"confirm-report-{report_id}"):
                reason = _report_confirm_refusal(draft, names_required=names_required)
                if reason:
                    st.error(reason)
                else:
                    _save_confirmed_report(draft, names_required=names_required)
                    _log(
                        f"Confirmed {report['filename']} ({draft.lab.strip()}, {draft.collected}; "
                        f"{_confirmation_phrase(names_required)})"
                    )
                    st.rerun()
    return draft


def _bulk_confirm_reports(slot, drafts: list[ReportDraft], *, names_required: bool) -> None:
    """Top-of-list summary and one confirmation for every report the single button would accept."""
    ss = _state()
    ack_key = "bulk-confirm-ack-names" if names_required else "bulk-confirm-ack-all"
    if ss.get("bulk_confirm_reset_ack"):
        ss[ack_key] = False
        del ss["bulk_confirm_reset_ack"]

    ready: list[ReportDraft] = []
    blocked: list[tuple[ReportDraft, str]] = []
    for draft in drafts:
        reason = _report_confirm_refusal(draft, names_required=names_required)
        if reason:
            blocked.append((draft, reason))
        else:
            ready.append(draft)
    reason_by_id = {draft.report_id: reason for draft, reason in blocked}
    already_confirmed = sum(1 for report in ss.reports.values() if report["confirmed"])
    edited_waiting = sum(1 for draft in drafts if _report_edited(draft))
    review_what = (
        "each report's laboratory, collection date, and printed name"
        if names_required
        else "each report's laboratory and collection date"
    )

    with slot:
        st.subheader("Confirm all reports")
        st.caption(
            f"Look through the reports below and check {review_what} before you confirm. "
            "Nothing enters your record until you confirm the report and then review each result. "
            "Confirm all reports saves the laboratory and collection date now in the fields. "
            "A report the Confirm report button would refuse stays unconfirmed, and the reason is listed here. "
            "Reports you already confirmed stay confirmed."
        )
        if not names_required:
            st.caption(
                "You chose to confirm that all labs belong to you, so this step does not ask you "
                "to verify the printed name on each report."
            )
        waiting_col, edited_col, blocked_col, confirmed_col = st.columns(4)
        waiting_col.metric(
            "Still to confirm",
            len(drafts),
            help="Reports on this page that are not confirmed yet.",
        )
        edited_col.metric(
            "Edited",
            edited_waiting,
            help="Reports where the laboratory or collection date differs from what was filled in.",
        )
        blocked_col.metric(
            "Will stay unconfirmed",
            len(blocked),
            help="Reports the Confirm report button would refuse until the laboratory, "
            "collection date, or printed name is filled in.",
        )
        confirmed_col.metric(
            "Already confirmed",
            already_confirmed,
            help="Reports confirmed earlier. Confirm all reports does not change them.",
        )
        with st.expander(f"Reports still to confirm ({len(drafts)})"):
            st.caption(
                "Every report still waiting, with the laboratory and collection date now in the fields. "
                "The page image for each report is shown below."
            )
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "File": draft.report["filename"],
                            "Laboratory": draft.lab.strip() or "(enter the laboratory)",
                            "Collection date": (
                                str(draft.collected) if draft.collected else "(enter a date)"
                            ),
                            "Printed name": draft.printed_name,
                            "Edited": "Yes" if _report_edited(draft) else "No",
                            "Can confirm": "No" if reason_by_id.get(draft.report_id) else "Yes",
                            "Why it stays unconfirmed": reason_by_id.get(draft.report_id) or "—",
                        }
                        for draft in drafts
                    ]
                ),
                hide_index=True,
                width="stretch",
            )
        if blocked:
            st.markdown(
                "**These reports will stay unconfirmed.** The Confirm report button would refuse them. "
                "Change the fields on that report, then confirm it on its own or with Confirm all reports."
            )
            for draft, reason in blocked:
                st.caption(f"{draft.report['filename']} · {draft.printed_name} — {reason}")
        if names_required:
            ack_label = (
                "I have reviewed every report's laboratory, collection date, and printed name, "
                "and I want the current field values saved."
            )
        else:
            ack_label = (
                "I have reviewed every report's laboratory and collection date, "
                "and I want the current field values saved."
            )
        acknowledged = st.checkbox(ack_label, key=ack_key)
        ready_count = len(ready)
        button_label = (
            f"Confirm all {_noun(ready_count, 'report')}" if ready_count else "Confirm all reports"
        )
        confirm = st.button(
            button_label,
            type="primary",
            disabled=not (acknowledged and ready),
            key="bulk-confirm-reports",
        )
        if not acknowledged:
            st.caption(
                "Check the box after you have reviewed every report. "
                "The button stays disabled until you do."
            )
        elif not ready:
            st.caption(
                "Nothing can be confirmed yet. Each report is listed above with the "
                "reason the Confirm report button would refuse it."
            )
        elif blocked:
            st.caption(
                f"{_noun(ready_count, 'report')} can be confirmed. "
                f"{_noun(len(blocked), 'report')} will stay unconfirmed until you change "
                f"{'it' if len(blocked) == 1 else 'them'}."
            )
        if confirm and acknowledged and ready:
            when = _now()
            edited = sum(1 for draft in ready if _report_edited(draft))
            for draft in ready:
                _save_confirmed_report(draft, names_required=names_required)
            message = (
                f"Bulk confirm: confirmed {_noun(len(ready), 'report')} "
                f"({edited} edited; {_confirmation_phrase(names_required)}) "
                f"at {when:%Y-%m-%d %H:%M:%S} UTC."
            )
            if blocked:
                message += (
                    f" Skipped {_noun(len(blocked), 'report')} that the Confirm report "
                    "button would refuse."
                )
            message += f" Already confirmed left unchanged: {already_confirmed}."
            _log(message, when)
            ss["bulk_confirm_reset_ack"] = True
            st.rerun()


def page_upload() -> None:
    ss = _state()
    st.header("1 · Upload and confirm reports")
    st.caption(
        "Upload a PDF, PNG, or JPEG lab report. LabTrail reads the text and proposes "
        "result rows, but nothing enters your record until you confirm the report and review each row. "
        "You can confirm each report on its own, or confirm every ready report together."
    )
    col_a, col_b = st.columns([3, 2])
    with col_a:
        files = st.file_uploader(
            "Lab reports", type=["pdf", "png", "jpg", "jpeg"], accept_multiple_files=True
        )
        if files and st.button("Process uploaded files"):
            for f in files:
                try:
                    ingest(f.name, f.getvalue(), MIME_BY_SUFFIX[Path(f.name).suffix.lower()])
                except ValueError as error:
                    st.error(f"{f.name}: {error}")
    with col_b:
        samples = sorted(SAMPLES_DIR.glob("*.pdf"))
        cases = _edge_cases()
        edge_paths = [path for path in _edge_case_paths() if path.is_file()]
        st.write("**Demo data**")
        if st.button(
            f"Load {len(samples)} synthetic sample reports",
            disabled=not samples,
            width="stretch",
        ):
            for path in samples:
                ingest(path.name, path.read_bytes(), "application/pdf")
        if st.button(
            "Load synthetic lab result edge cases",
            disabled=not edge_paths,
            width="stretch",
        ):
            _load_edge_cases(edge_paths)
        if not samples:
            st.caption("Run `python3 scripts/make_synthetic_reports.py` first.")
        if not edge_paths:
            st.caption("Run `python3 scripts/make_edge_case_reports.py` first.")
        else:
            st.caption(
                f"Synthetic data only. These {len(edge_paths)} files load through the same upload pipeline. "
                "A file already in this session is skipped. "
                "Some layouts are read in full, some only in part, and some not at all. "
                "Every value still has to be reviewed before it enters the record."
            )
            with st.expander("What's in the edge-case set?"):
                _edge_case_details(cases)

    pending = [(rid, r) for rid, r in ss.reports.items() if r["confirmed"] is None]
    if not pending:
        if ss.reports:
            st.success("All uploaded reports are confirmed. Continue to **Review**.")
        return

    st.subheader("Confirm report details")
    st.caption(
        "Check what LabTrail read from each report. You must confirm the report is yours "
        "before its results can be reviewed. Confirm one report at a time, or confirm every "
        "ready report together."
    )
    identity_mode = st.selectbox(
        "Do you want to confirm all the labs belong to you or do you want to confirm "
        "the name associated with each individual lab?",
        [
            "Confirm the name associated with each individual lab",
            "Confirm all labs belong to me",
        ],
        key="identity-confirmation-mode",
    )
    confirm_names_individually = (
        identity_mode == "Confirm the name associated with each individual lab"
    )
    if not confirm_names_individually:
        st.caption(
            "You will still confirm each report's laboratory and collection date, but LabTrail "
            "will not ask you to verify the printed name on each report."
        )

    # Filled after the cards so the values are the ones in the fields now.
    # The container itself sits above the cards.
    bulk_slot = st.container(border=True)
    drafts = [
        _render_report_confirmation(report_id, report, names_required=confirm_names_individually)
        for report_id, report in pending
    ]
    _bulk_confirm_reports(bulk_slot, drafts, names_required=confirm_names_individually)


# ---------------------------------------------------------------- review

def _crop(
    report: dict, page_number: int, bounding_box: tuple[float, float, float, float] | None
) -> Image.Image | None:
    if bounding_box is None:
        return None
    page = Image.open(BytesIO(report["pages"][page_number]))
    w, h = page.size
    x0, y0, x1, y1 = bounding_box
    pad = 8
    return page.crop((max(0, int(x0 * w) - pad), max(0, int(y0 * h) - pad),
                      min(w, int(x1 * w) + pad), min(h, int(y1 * h) + pad)))


def _decide(candidate: CandidateExtraction, status: str) -> None:
    candidate.lifecycle_status = status


def _noun(count: int, singular: str) -> str:
    return f"{count} {singular if count == 1 else singular + 's'}"


def _confidence_under_floor(candidate: CandidateExtraction) -> bool:
    """Value, unit, or region confidence is under the same floors as the row caption."""
    scores = candidate.field_confidences
    return (
        scores["value"] < VALUE_CONFIDENCE_FLOOR
        or scores["unit"] < VALUE_CONFIDENCE_FLOOR
        or scores["region"] < REGION_CONFIDENCE_FLOOR
    )


@dataclass
class RowDraft:
    """Field values currently shown for one waiting result row."""

    candidate: CandidateExtraction
    lab: str
    collected: date
    code: str
    value: str
    unit: str
    reference: str
    new_name: str
    default_code: str


def _row_edited(draft: RowDraft) -> bool:
    """True when a prefilled field differs from what the row was filled in with."""
    candidate = draft.candidate
    if draft.new_name.strip():
        return True
    if draft.code != draft.default_code:
        return True
    reference = (draft.reference or "").strip() or None
    return (
        draft.value.strip() != (candidate.raw_value or "")
        or draft.unit.strip() != (candidate.raw_unit or "")
        or reference != candidate.reference_interval
    )


def _unmapped_analyte(draft: RowDraft) -> bool:
    return not draft.new_name.strip() and draft.code == "(choose)"


def _accept_fields(
    draft: RowDraft, custom_analytes: dict[str, str]
) -> tuple[object, dict[str, str], str | None]:
    """Run the per-row Accept path without changing session state.

    ``accept_candidate`` does the validation. A new test name is added only on
    the returned copy of the test list, and only when acceptance succeeds.
    """
    working = dict(custom_analytes)
    created_label = None
    code = draft.code
    if draft.new_name.strip():
        code, created = add_custom_analyte(draft.new_name, working)
        if created:
            created_label = working[code]
    observation = accept_candidate(
        draft.candidate,
        analyte_code=code,
        value=draft.value,
        unit=draft.unit,
        reference_interval=draft.reference,
        source_lab=draft.lab,
        collected=draft.collected,
        accepted_at=_now(),
        custom_analytes=working,
    )
    return observation, working, created_label


def _partition_ready(
    drafts: list[RowDraft], custom_analytes: dict[str, str]
) -> tuple[list[tuple[RowDraft, object, str | None]], list[tuple[RowDraft, str]], dict[str, str]]:
    """Split rows into ones Accept would save and ones it would refuse."""
    running = dict(custom_analytes)
    ready: list[tuple[RowDraft, object, str | None]] = []
    blocked: list[tuple[RowDraft, str]] = []
    for draft in drafts:
        try:
            observation, running, created_label = _accept_fields(draft, running)
        except ValueError as error:
            blocked.append((draft, str(error)))
        else:
            ready.append((draft, observation, created_label))
    return ready, blocked, running


def _commit_one(draft: RowDraft) -> None:
    """Save one row after its Accept button, or show why that button refused it."""
    ss = _state()
    try:
        observation, custom, created_label = _accept_fields(draft, ss.custom_analytes)
    except ValueError as error:
        st.error(str(error))
        return
    ss.custom_analytes = custom
    if created_label:
        _log(f"Added “{created_label}” to your test list")
    ss.observations.append(observation)
    _decide(draft.candidate, "ACCEPTED")
    how = "corrected" if observation.provenance_flag == "CORRECTED_BY_PATIENT" else "accepted"
    _log(
        f"{how.capitalize()} {_labels()[observation.analyte_code]} "
        f"{observation.original_value} {observation.original_unit} from {draft.lab}"
    )
    st.rerun()


def _render_result_row(report: dict, candidate: CandidateExtraction, labels: dict[str, str], analyte_options: list[str]) -> RowDraft:
    """Show one result beside its source crop and return the fields as edited.

    The fields are keyed widgets, not a form. A form holds what you type until
    that form's own button is pressed, so Confirm all labs would store the
    original text and drop the edits. The key is the candidate id, so an edit
    stays on that row when another button reruns the page.
    """
    meta = report["confirmed"]
    cid = candidate.candidate_id
    with st.container(border=True):
        crop_col, form_col = st.columns([2, 3])
        with crop_col:
            crop = _crop(report, candidate.page_number, candidate.bounding_box)
            if crop is not None:
                st.image(crop, caption=f"Source: page {candidate.page_number}")
            st.caption(describe_candidate_reliability(candidate.model_identifier, candidate.field_confidences))
            note = row_check_note(report.get("trace"), candidate.candidate_id)
            if note:
                st.caption(note)
        with form_col:
            suggested = suggest_analyte_code(candidate.raw_analyte_name, _state().custom_analytes)
            default_code = suggested if suggested in analyte_options else "(choose)"
            analyte_col, value_col, unit_col, ref_col = st.columns([3, 2, 2, 2])
            code = analyte_col.selectbox(
                f"Analyte (read as “{candidate.raw_analyte_name}”)",
                analyte_options,
                index=analyte_options.index(default_code),
                format_func=lambda option: labels.get(option, option),
                key=f"analyte-{cid}",
            )
            value = value_col.text_input("Value", value=candidate.raw_value or "", key=f"value-{cid}")
            unit = unit_col.text_input("Unit", value=candidate.raw_unit or "", key=f"unit-{cid}")
            reference = ref_col.text_input(
                "Reference range", value=candidate.reference_interval or "", key=f"ref-{cid}"
            )
            new_name = st.text_input(
                "Not in the list? Enter the test name",
                key=f"newname-{cid}",
                placeholder="" if suggested else candidate.raw_analyte_name,
                help="If filled in, this name is used instead of the list above, and it "
                "stays in your list for future uploads.",
            )
            accept_col, reject_col = st.columns(2)
            accept = accept_col.button("Accept", type="primary", key=f"accept-{cid}", width="stretch")
            reject = reject_col.button("Reject", key=f"reject-{cid}", width="stretch")
    draft = RowDraft(
        candidate=candidate,
        lab=meta["lab"],
        collected=meta["collected"],
        code=code or "(choose)",
        value=value or "",
        unit=unit or "",
        reference=reference or "",
        new_name=new_name or "",
        default_code=default_code,
    )
    if accept:
        _commit_one(draft)
    if reject:
        _decide(candidate, "REJECTED")
        _log(f"Rejected “{candidate.raw_analyte_name}” on {report['filename']}")
        st.rerun()
    return draft


def _apply_batch(ready, blocked, custom: dict[str, str], rejected_count: int) -> None:
    """Record a batch confirmation. Rejected rows are not in ``ready`` or ``blocked``."""
    ss = _state()
    when = _now()
    edited = sum(1 for draft, _observation, _created in ready if _row_edited(draft))
    ss.custom_analytes = custom
    for _draft, _observation, created_label in ready:
        if created_label:
            _log(f"Added “{created_label}” to your test list", when)
    for draft, observation, _created in ready:
        ss.observations.append(observation)
        _decide(draft.candidate, "ACCEPTED")
    message = (
        f"Batch review: accepted {_noun(len(ready), 'result')} "
        f"({edited} edited) at {when:%Y-%m-%d %H:%M:%S} UTC."
    )
    if blocked:
        message += f" Skipped {_noun(len(blocked), 'row')} that the Accept button would refuse."
    message += f" Rejected rows left unchanged: {rejected_count}."
    _log(message, when)


def _batch_review_section(
    drafts: list[RowDraft], labels: dict[str, str], rejected_count: int, other_count: int
) -> None:
    """Bottom-of-page summary and one confirmation for every ready row."""
    ss = _state()
    if ss.get("batch_review_reset_ack"):
        ss["batch-review-ack"] = False
        del ss["batch_review_reset_ack"]

    ready, blocked, custom = _partition_ready(drafts, ss.custom_analytes)
    blocked_reasons = {draft.candidate.candidate_id: reason for draft, reason in blocked}
    edited_waiting = sum(1 for draft in drafts if _row_edited(draft))
    under_floor = sum(1 for draft in drafts if _confidence_under_floor(draft.candidate))
    unmapped = sum(1 for draft in drafts if _unmapped_analyte(draft))

    st.divider()
    with st.container(border=True):
        st.subheader("Review all and confirm all labs")
        st.caption(
            "Look through the rows above. Each one stays next to the cropped image it was "
            "read from. Change any field you need to, then confirm every row that is ready "
            "in one step. Rows you already rejected stay rejected. A row the Accept button "
            "would refuse stays waiting, and the reason is listed here. The values saved "
            "are the values in the fields now."
        )
        waiting_col, edited_col, floor_col, unmapped_col, rejected_col = st.columns(5)
        waiting_col.metric(
            "Still waiting",
            len(drafts),
            help="Result rows on confirmed reports that still need a decision.",
        )
        edited_col.metric(
            "Edited",
            edited_waiting,
            help="Waiting rows where the analyte, test name, value, unit, or reference range "
            "differs from what was filled in.",
        )
        floor_col.metric(
            "Confidence under 80%",
            under_floor,
            help="Waiting rows whose value, unit, or region confidence is under 80%. "
            "Compare the source crop. These rows can still be confirmed.",
        )
        unmapped_col.metric(
            "Unmapped analyte",
            unmapped,
            help="No test is selected and the test-name field is empty. Choose a test, "
            "enter its name, or reject the row.",
        )
        rejected_col.metric(
            "Already rejected",
            rejected_count,
            help="Rows already rejected, including identification lines set aside on upload. "
            "They stay rejected.",
        )
        if under_floor:
            st.caption(
                f"{_noun(under_floor, 'waiting row')} "
                f"{'has' if under_floor == 1 else 'have'} value, unit, or region confidence "
                "under 80%. Confirming a row like this is allowed, the same as pressing Accept, "
                "after you compare the source crop."
            )
        if other_count:
            st.caption(
                f"{_noun(other_count, 'line')} with no value and unit "
                f"{'is' if other_count == 1 else 'are'} not part of this confirmation. "
                "Use the reject button in the list above if "
                f"{'that line is' if other_count == 1 else 'those lines are'} not results."
            )
        with st.expander(f"Review all rows still waiting ({len(drafts)})"):
            st.caption(
                "Every waiting result, with the values now in the fields and the source page. "
                "The cropped image for each row is shown above."
            )
            table_rows = []
            for draft in drafts:
                reason = blocked_reasons.get(draft.candidate.candidate_id, "")
                if draft.new_name.strip():
                    analyte = draft.new_name.strip()
                elif draft.code == "(choose)":
                    analyte = "(choose a test)"
                else:
                    analyte = labels.get(draft.code, draft.code)
                table_rows.append({
                    "Lab": draft.lab,
                    "Source page": f"page {draft.candidate.page_number}",
                    "Read as": draft.candidate.raw_analyte_name,
                    "Analyte": analyte,
                    "Value": draft.value,
                    "Unit": draft.unit,
                    "Reference range": draft.reference,
                    "Edited": "Yes" if _row_edited(draft) else "No",
                    "Confidence under 80%": (
                        "Under 80%" if _confidence_under_floor(draft.candidate) else "—"
                    ),
                    "Can confirm": "No" if reason else "Yes",
                    "Why it stays waiting": reason or "—",
                })
            st.dataframe(pd.DataFrame(table_rows), hide_index=True, width="stretch")
        if blocked:
            st.markdown(
                "**These rows will stay waiting.** The Accept button would refuse them. "
                "Change the fields on that row, or press Reject."
            )
            for draft, reason in blocked:
                st.caption(
                    f"{draft.lab} · page {draft.candidate.page_number} · "
                    f"“{draft.candidate.raw_analyte_name}” — {reason}"
                )
        acknowledged = st.checkbox(
            "I have looked at every row still waiting and its source image, and I want "
            "the current field values in my record.",
            key="batch-review-ack",
        )
        confirm = st.button(
            "Confirm all labs",
            type="primary",
            disabled=not (acknowledged and ready),
            key="batch-review-confirm",
        )
        if not acknowledged:
            st.caption(
                "Check the box after you have looked at every waiting row. "
                "The button stays disabled until you do."
            )
        elif not ready:
            st.caption(
                "Nothing can be confirmed yet. Each waiting row is listed above with the "
                "reason the Accept button would refuse it."
            )
        if confirm and acknowledged and ready:
            _apply_batch(ready, blocked, custom, rejected_count)
            ss["batch_review_reset_ack"] = True
            st.rerun()


def _coverage_confirmation(report_id: UUID, report: dict) -> None:
    """After every line is decided, let the patient attest each page's line list."""
    result = report["result"]
    unconfirmed = [
        inv.page_number for inv in result.page_inventories if inv.inventory_status != "COMPLETE"
    ]
    if not unconfirmed:
        st.success("Reviewed, and every page confirmed complete. Pages can be shared as redacted images.")
        return
    st.success("Everything on this report has been reviewed.")
    for page_number in unconfirmed:
        with st.expander(f"Optional: confirm page {page_number} is complete so it can be shared as a redacted image"):
            left, right = st.columns([3, 2])
            left.image(report["pages"][page_number], caption=f"Page {page_number}")
            with right:
                st.write("Lines LabTrail found on this page:")
                for c in result.candidates:
                    if c.page_number == page_number:
                        mark = "✅" if c.lifecycle_status == "ACCEPTED" else "✖️"
                        st.caption(f"{mark} {c.raw_analyte_name} {c.raw_value or ''} {c.raw_unit or ''}")
                st.caption(
                    "Compare with the page image. When you share, every line except the results "
                    "you choose is covered with a black box. Text missing from this list would not "
                    "be covered."
                )
                ok = st.checkbox(
                    "Every line of text on this page appears in the list",
                    key=f"cov-ok-{report_id}-{page_number}",
                )
                if st.button(
                    f"Confirm page {page_number} is complete",
                    key=f"cov-{report_id}-{page_number}",
                    disabled=not ok,
                ):
                    report["result"] = confirm_page_coverage(result, page_number)
                    _log(f"Confirmed page {page_number} of {report['filename']} is complete")
                    st.rerun()


def _auto_rejected_panel(report_id: UUID, report: dict) -> None:
    """Show identification lines rejected on upload, each restorable for review."""
    ss = _state()
    lines = [c for c in report["result"].candidates if c.candidate_id in ss.auto_rejected]
    if not lines:
        return
    with st.expander(
        f"{len(lines)} identification lines rejected automatically (names, dates, IDs, addresses)"
    ):
        st.caption(
            "These look like report details, not lab results, so they were rejected for you. "
            "Restore any line that is actually a result."
        )
        for c in lines:
            text_col, why_col, button_col = st.columns([5, 2, 1])
            text_col.text(line_text(c))
            why_col.caption(ss.auto_rejected[c.candidate_id])
            if button_col.button("Restore", key=f"restore-{c.candidate_id}"):
                c.lifecycle_status = "CANDIDATE"
                del ss.auto_rejected[c.candidate_id]
                report["result"] = reopen_page_coverage(report["result"], c.page_number)
                _log(f"Restored “{line_text(c)}” for review")
                st.rerun()


def page_review() -> None:
    ss = _state()
    st.header("2 · Review extracted results")
    st.caption(
        "Every row needs your decision. Compare each proposed value with the cropped image "
        "from the original report, correct anything that is wrong, then accept or reject it. "
        "For a long report, review the rows and confirm the ready ones together at the bottom "
        "of this page."
    )
    confirmed = [(rid, r) for rid, r in ss.reports.items() if r["confirmed"]]
    if not confirmed:
        st.info("Confirm at least one report on the **Upload** page first.")
        return

    labels = _labels()
    analyte_options = ["(choose)"] + sorted(labels, key=lambda c: labels[c].casefold())
    if ss.custom_analytes:
        with st.expander(f"Tests you added ({len(ss.custom_analytes)})"):
            st.caption("These stay in your list for future uploads and are saved with your encrypted record.")
            for name in sorted(ss.custom_analytes.values(), key=str.casefold):
                st.write(f"- {name}")
    drafts: list[RowDraft] = []
    rejected_count = 0
    other_count = 0
    for report_id, report in confirmed:
        mandatory, standard = partition_review_queue(
            ss.candidates[c.candidate_id] for c in report["result"].candidates
        )
        pending = mandatory + standard
        results = [c for c in pending if is_result_like(c)]
        other = [c for c in pending if not is_result_like(c)]
        rejected_count += sum(
            1 for c in report["result"].candidates if c.lifecycle_status == "REJECTED"
        )
        other_count += len(other)
        meta = report["confirmed"]
        st.subheader(f"{meta['lab']} · {meta['collected']}")
        trace = report.get("trace")
        if trace:
            with st.expander("How this report was read"):
                st.markdown(format_trace_summary(trace))
                st.caption("Trace saved with this upload.")
                st.code(trace_json(trace), language="json")
        _auto_rejected_panel(report_id, report)
        if not pending:
            _coverage_confirmation(report_id, report)
            continue

        if other:
            with st.expander(f"{len(other)} lines with no value and unit (headers, names, dates)"):
                for c in other:
                    st.text(c.raw_analyte_name)
                if st.button(f"Reject these {len(other)} lines", key=f"rej-other-{report_id}"):
                    for c in other:
                        _decide(c, "REJECTED")
                    _log(f"Rejected {len(other)} non-result lines on {report['filename']}")
                    st.rerun()

        for candidate in results:
            drafts.append(_render_result_row(report, candidate, labels, analyte_options))
    if drafts:
        _batch_review_section(drafts, labels, rejected_count, other_count)


# ---------------------------------------------------------------- timeline

def _show_source(observation) -> None:
    """FR-10: show the exact source region of an accepted value, or say it is unavailable."""
    report = _state().reports.get(observation.report_id)
    if report is None:
        st.warning("The source report for this value is not in this record.")
        return
    where = f"{report['filename']}, page {observation.page_number}"
    with st.container(border=True):
        crop = _crop(report, observation.page_number, observation.bounding_box)
        if crop is not None:
            st.image(crop, caption=f"Source: {where}")
            with st.expander("Whole page"):
                st.image(report["pages"][observation.page_number])
        else:
            st.info(f"Region unavailable for this value. Showing the whole page: {where}.")
            st.image(report["pages"][observation.page_number])


def _chart_row(observation) -> dict:
    return {
        "canonical_value": observation.canonical_value,
        "canonical_unit": observation.canonical_unit,
        "original_value": observation.original_value,
        "original_unit": observation.original_unit,
        "unconvertible_reason": observation.unconvertible_reason,
    }


def _axis_title(code: str, unit: str | None, as_reported: bool, labels: dict[str, str]) -> str:
    label = labels.get(code, code)
    if not unit:
        return label
    return f"{label} ({unit}{', as reported' if as_reported else ''})"


def page_timeline() -> None:
    ss = _state()
    st.header("3 · Timeline")
    st.caption(
        "Accepted values from every lab, converted to one unit where a versioned rule exists "
        f"(rules {RULE_VERSION})."
    )
    st.caption(TIMELINE_NOTICE)
    active = [o for o in ss.observations if o.lifecycle_status == "ACCEPTED"]
    if not active:
        st.info("Accept some results on the **Review** page first.")
        return

    labels = _labels()
    available = sorted({o.analyte_code for o in active}, key=lambda c: labels.get(c, c).casefold())
    if len(available) <= 6:
        code = st.radio("Analyte", available, format_func=lambda c: labels.get(c, c), horizontal=True)
    else:
        code = st.selectbox("Analyte", available, format_func=lambda c: labels.get(c, c))
    points = analyte_timeline(ss.observations, code)
    plan = plan_chart([_chart_row(p.observation) for p in points])
    plotted = [points[i] for i in plan.plotted]
    retained = [points[i] for i in plan.listed]

    if plotted:
        unit = plan.unit
        df = pd.DataFrame([
            {
                "date": pd.Timestamp(p.observation.collection_datetime),
                "value": float(p.observation.original_value if plan.as_reported else p.observation.canonical_value),
                "lab": p.observation.source_lab,
                "as reported": f"{p.observation.original_value} {p.observation.original_unit}",
                "reference range": p.observation.reference_interval or "—",
                "comparability": ", ".join(COMPARABILITY_LABELS[c] for c in p.changes_from_previous) or "—",
            }
            for p in plotted
        ])
        tooltip = ["date:T", "value:Q", "lab:N", "as reported:N", "reference range:N", "comparability:N"]
        line = alt.Chart(df).mark_line(color="#888").encode(
            x=alt.X("date:T", title="Collection date"),
            y=alt.Y("value:Q", title=_axis_title(code, unit, plan.as_reported, labels), scale=alt.Scale(zero=False)),
        )
        dots = alt.Chart(df).mark_point(size=120, filled=True).encode(
            x="date:T", y="value:Q", shape=alt.Shape("lab:N", title="Lab"), tooltip=tooltip
        )
        layers = [line, dots]
        notes = [n for n in ss.notes if code in n.analyte_codes]
        if notes:
            nd = pd.DataFrame([{"date": pd.Timestamp(n.note_date), "note": n.body, "category": n.category} for n in notes])
            layers.append(alt.Chart(nd).mark_rule(strokeDash=[4, 4], color="#c77d00").encode(
                x="date:T", tooltip=["date:T", "category:N", "note:N"]))
        st.altair_chart(alt.layer(*layers).properties(height=320), width="stretch")
        st.caption(
            "Dashed lines are your context notes. Hover a point for its source details."
            + (" Plotted in the unit printed on every report; no conversion rule exists for this test." if plan.as_reported else "")
        )

    st.write("**All results for this analyte**")
    widths = [2, 3, 2, 2, 2, 3, 1, 1]
    for col, label in zip(st.columns(widths), (
        "Collected", "Lab", "As reported", "Converted", "Reference range", "Compared with previous", "", "",
    )):
        col.caption(label)
    for p in points:
        o = p.observation
        cols = st.columns(widths)
        cols[0].write(str(o.collection_datetime))
        cols[1].write(o.source_lab)
        cols[2].write(f"{o.original_value} {o.original_unit}")
        cols[3].write(f"{o.canonical_value.normalize():f} {o.canonical_unit}" if o.canonical_value is not None else "not converted")
        cols[4].write(o.reference_interval or "—")
        cols[5].write(
            ("⚠ " + ", ".join(COMPARABILITY_LABELS[c] for c in p.changes_from_previous))
            if p.changes_from_previous else "—"
        )
        if cols[6].button("Retract", key=f"retract-{o.observation_id}", help="Remove from timeline and future shares"):
            o.lifecycle_status = "RETRACTED_BY_PATIENT"
            _log(f"Retracted {labels.get(o.analyte_code, o.analyte_code)} {o.original_value} {o.original_unit} ({o.collection_datetime})")
            st.rerun()
        if cols[7].button("Source", key=f"source-{o.observation_id}", help="Show where this value came from"):
            ss.source_view = None if ss.get("source_view") == o.observation_id else o.observation_id
            st.rerun()
        if o.provenance_flag == "CORRECTED_BY_PATIENT":
            cols[1].caption("value corrected by you")
        if ss.get("source_view") == o.observation_id:
            _show_source(o)

    if retained:
        st.warning(
            "Not plotted: " + "; ".join(
                f"{p.observation.original_value} {p.observation.original_unit} on {p.observation.collection_datetime} "
                f"({p.observation.source_lab})" for p in retained
            ) + ". Kept exactly as reported. Text results are never plotted, and values are drawn "
            "together only when they share a unit or a versioned conversion rule exists."
        )

    duplicates = find_duplicate_observation_groups(active)
    if duplicates:
        st.warning(f"{len(duplicates)} possible duplicate result(s): same analyte, date, and lab. Review and retract one if needed.")

    with st.expander("Add a context note"):
        with st.form("note"):
            note_date = st.date_input("Date", value=date.today(), format="YYYY-MM-DD")
            category = st.selectbox("Category", NOTE_CATEGORIES, format_func=lambda c: c.replace("_", " ").title())
            analytes = st.multiselect("Related analytes", available, default=[code], format_func=lambda c: labels.get(c, c))
            body = st.text_input("Note", placeholder="e.g. Started metformin 500 mg")
            if st.form_submit_button("Add note") and body.strip() and analytes:
                now = _now()
                ss.notes.append(ContextNote(uuid4(), category, note_date, body.strip(), analytes, now, now))
                _log(f"Added note on {note_date}: {body.strip()}")
                st.rerun()


# ---------------------------------------------------------------- share

_WITHHELD_REASONS = {
    "ROW_COVERAGE_UNVERIFIED": "withheld: page not yet confirmed complete on the Review page",
    "NO_GRANTED_OBSERVATION": "withheld: nothing on this page is in scope",
    "OCR_LEAK_DETECTED": "withheld: hidden text was still readable after masking",
    "OCR_VERIFICATION_FAILED": "withheld: the masked page could not be verified",
    "REGION_UNRELIABLE": "withheld: a row's location on the page is uncertain",
    "REGION_UNAVAILABLE": "withheld: a row's location on the page is unknown",
    "REDACTION_LABEL_DOES_NOT_FIT": "withheld: a masked row is too small to label",
}
SEND_DISCLOSURE = (
    "**Before you send:** only the analytes and dates you selected are included, and source "
    "pages are flattened images with every other result masked. You can revoke this share at "
    "any time; LabTrail then destroys its half of the decryption key and the link stops "
    "working. Revoking cannot undo what the recipient already opened: they may have viewed, "
    "printed, photographed, or saved a copy."
)
_STATUS_LABELS = {
    "ACTIVE": "🟢 Active",
    "REVOKED": "⛔ Revoked",
    "EXPIRED": "⌛ Expired",
    "LOCKED": "🔒 Locked after 5 wrong codes",
}


@st.cache_resource(show_spinner=False)
def _cached_server(database_url: str | None, server_dir: str | None) -> ShareServer:
    """One grant service (and database connection pool) for the app's lifetime."""
    return ShareServer(root=Path(server_dir) if server_dir else None, database_url=database_url)


def _server() -> ShareServer:
    """The grant service, or a clear message and a stop if its database is unreachable.

    Only the Share page and the recipient view need it, so the rest of the app keeps
    working. A failed connection is not cached; the next interaction retries.
    """
    # On Streamlit Community Cloud, top-level secrets are also environment variables.
    try:
        return _cached_server(
            os.environ.get("LABTRAIL_DATABASE_URL"), os.environ.get("LABTRAIL_SERVER_DIR")
        )
    except StorageUnavailable as problem:
        print(f"LabTrail share database unavailable: {problem.__cause__!r}", file=sys.stderr)
        st.error(f"**Sharing is unavailable: the share database could not be reached.** {problem.hint}")
        st.stop()


def _base_url() -> str:
    url = getattr(st.context, "url", None) or "http://localhost:8501"
    return url.split("?", 1)[0].rstrip("/")


def _delivery_secrets() -> dict:
    """Delivery keys from Streamlit secrets. A missing secrets file means none are set."""
    try:
        secrets = st.secrets
    except Exception:
        return {}
    found = {}
    for key in DELIVERY_SETTING_KEYS:
        try:
            if key not in secrets:
                continue
            value = secrets[key]
        except Exception:
            continue
        if value is not None and str(value).strip():
            found[key] = value
    return found


def _delivery_config():
    return load_delivery_config(environ=os.environ, secrets=_delivery_secrets())


def _grant_status(server: ShareServer, grant_id: str, now: datetime) -> str:
    try:
        return server.status(UUID(grant_id), now)
    except AccessDenied as denied:
        return denied.reason


def _commit_delivery(record: dict, message) -> None:
    now = _now()
    outcome = attempt_delivery(
        message=message,
        config=_delivery_config(),
        deliveries=list(record.get("deliveries") or []),
        grant_status=_grant_status(_server(), record["grant_id"], now),
        now=now,
    )
    record.setdefault("deliveries", []).append(outcome_record(outcome, now))
    _log(activity_line(outcome), now)


def _show_delivery_feedback(record: dict) -> None:
    deliveries = record.get("deliveries") or []
    if not deliveries:
        return
    latest = deliveries[-1]
    if latest["status"] == "failed":
        st.error(f"The message was not sent. {latest['detail']}")
    elif latest["status"] == "sent":
        st.success(f"Sent to {latest['recipient']} by {latest['channel']} ({latest['provider']}).")
    demos = [item for item in deliveries if item["status"] == "demo"]
    if not demos:
        return
    st.warning(OUTBOX_WARNING)
    for item in demos:
        when = item["at"][:19].replace("T", " ")
        kind = "Email" if item["channel"] == "email" else "Text"
        st.write(f"**{kind}** to {item['recipient']} · {when}")
        if item.get("subject"):
            st.write(f"Subject: {item['subject']}")
        st.code(item["body"], language=None)


def _delivery_panel(record: dict) -> None:
    """Confirm, then send the link and the code together, or keep them in the Outbox."""
    grant_id = record["grant_id"]
    config = _delivery_config()
    st.caption(f"Email: {mode_caption(config.email)}. Text message: {mode_caption(config.sms)}.")
    if config.email.mode == "misconfigured":
        st.error(config.email.detail)
    if config.sms.mode == "misconfigured":
        st.error(config.sms.detail)

    phone_key = f"delivery-phone-{grant_id}"
    if phone_key not in st.session_state:
        st.session_state[phone_key] = record.get("phone") or ""
    phone = st.text_input(
        "Recipient phone",
        key=phone_key,
        placeholder="+14155552671",
        help="International form, starting with + and the country code. Example: +14155552671.",
    )
    pending = st.session_state.setdefault("pending_delivery", {})
    email_col, sms_col = st.columns(2)
    if email_col.button("Email the link and code", key=f"deliver-email-{grant_id}"):
        pending[grant_id] = {"channel": "email", "recipient": record["email"]}
    if sms_col.button("Text the link and code", key=f"deliver-sms-{grant_id}"):
        try:
            number = normalize_e164(phone)
        except ValueError as error:
            st.error(str(error))
            pending.pop(grant_id, None)
        else:
            record["phone"] = number
            pending[grant_id] = {"channel": "sms", "recipient": number}

    current = pending.get(grant_id)
    if current:
        try:
            message = compose_share_message(
                channel=current["channel"],
                recipient_name=record["recipient"],
                recipient=current["recipient"],
                link=record["link"],
                access_code=record["code"],
                expires_on=record["expires"],
            )
        except ValueError as error:
            st.error(str(error))
        else:
            kind = "email" if message.channel == "email" else "text message"
            st.info(f"Confirm: send this {kind} to {message.recipient}.")
            st.write("**Message preview**")
            if message.subject:
                st.write(f"Subject: {message.subject}")
            st.code(message.body, language=None)
            st.caption(
                "This is the message. The link in it is clickable in email, "
                "and in a text message the phone links the address."
            )
            confirm, cancel = st.columns(2)
            if confirm.button("Confirm and send", type="primary", key=f"deliver-confirm-{grant_id}"):
                _commit_delivery(record, message)
                pending.pop(grant_id, None)
                st.rerun()
            if cancel.button("Cancel", key=f"deliver-cancel-{grant_id}"):
                pending.pop(grant_id, None)
                st.rerun()
    _show_delivery_feedback(record)

    try:
        fallback = compose_share_message(
            channel="email",
            recipient_name=record["recipient"],
            recipient=record["email"],
            link=record["link"],
            access_code=record["code"],
            expires_on=record["expires"],
        )
    except ValueError:
        fallback = None
    if fallback is not None:
        st.link_button(
            "Or open this in your email app (not sent by LabTrail)",
            f"mailto:{record['email']}?subject={quote(fallback.subject)}&body={quote(fallback.body)}",
        )


def _prepare(analytes, range_start, range_end, recipient, recipient_email, valid_days, recipient_phone) -> None:
    ss = _state()
    now = _now()
    grant, selection, payload = build_share(
        observations=ss.observations, notes=ss.notes, analytes=analytes,
        range_start=range_start, range_end=range_end, recipient_name=recipient,
        recipient_email=recipient_email, now=now, valid_for=timedelta(days=int(valid_days)),
    )
    pages, withheld = [], []
    for plan in selection.source_pages:
        report = ss.reports[plan.report_id]
        outcome = redact_source_page(
            page_raster=report["pages"][plan.page_number], report_id=plan.report_id,
            page_number=plan.page_number, extraction_result=report["result"],
            observations=ss.observations, grant=grant, as_of=now,
            region_confidence_threshold=REGION_CONFIDENCE_FLOOR, mask_padding_pixels=4,
        )
        label = f"{report['filename']} p.{plan.page_number}"
        if outcome.redacted_png:
            pages.append({"label": label, "png": outcome.redacted_png})
        else:
            reason = _WITHHELD_REASONS.get(outcome.withheld_reason, f"withheld: {outcome.withheld_reason}")
            withheld.append({"label": label, "reason": reason})
    ss.prepared_share = {
        "grant": grant, "email": recipient_email, "phone": recipient_phone, "payload": payload,
        "pages": pages, "withheld": withheld,
        "results": len(selection.observations), "notes": len(selection.context_notes),
    }
    ss.last_sent = None
    _log(share_activity_line(
        recipient,
        results=len(selection.observations),
        passed_pages=len(pages),
        withheld=[(item["label"], item["reason"]) for item in withheld],
    ))


def _send_prepared() -> None:
    ss = _state()
    prepared = ss.prepared_share
    grant = prepared["grant"]
    sent = send_share(
        grant=grant, recipient_email=prepared["email"], share_payload=prepared["payload"],
        redacted_pages=prepared["pages"], withheld_pages=prepared["withheld"],
        server=_server(), now=_now(),
        analyte_names={a: _labels().get(a, a) for a in grant.granted_analytes},
    )
    link = f"{_base_url()}/?share={sent.grant_id}&k={b64url(sent.recipient_share)}"
    record = {
        "grant_id": str(sent.grant_id),
        "recipient": grant.recipient_name,
        "email": prepared["email"],
        "phone": prepared.get("phone") or "",
        "deliveries": [],
        "analytes": [_labels().get(a, a) for a in grant.granted_analytes],
        "range": f"{grant.range_start} to {grant.range_end}",
        "expires": f"{grant.expires_at:%Y-%m-%d}",
        "sent_at": f"{_now():%Y-%m-%d %H:%M}",
        "link": link,
        "code": sent.access_code,
    }
    ss.sent_shares.append(record)
    ss.last_sent = record
    ss.prepared_share = None
    _log(f"Sent encrypted share to {grant.recipient_name}")


def _show_sent(record: dict) -> None:
    st.success(f"Share ready for {record['recipient']}. The link and the access code can be sent together.")
    st.write("**The link**")
    st.code(record["link"], language=None)
    st.write("**The access code**")
    st.code(record["code"], language=None)
    st.info(DELIVERY_NOTICE)
    st.subheader("Send the link and code")
    _delivery_panel(record)


def _sent_shares_panel() -> None:
    ss = _state()
    if not ss.sent_shares:
        return
    st.subheader("Sent shares")
    server, now = _server(), _now()
    expired = server.sweep_expired(now)
    if expired:
        _log(f"{expired} expired share(s) closed; their keys were destroyed")
    st.caption(f"Shares are stored in a {server.store.description}.")
    for record in reversed(ss.sent_shares):
        grant_id = UUID(record["grant_id"])
        try:
            status = server.status(grant_id, now)
            events = server.events(grant_id)
        except AccessDenied:
            status, events = "NOT_FOUND", []
        with st.container(border=True):
            top, button = st.columns([5, 1])
            top.write(
                f"**{record['recipient']}** · {', '.join(record['analytes'])} · {record['range']} · "
                f"sent {record['sent_at']} · expires {record['expires']} · "
                f"{_STATUS_LABELS.get(status, status)}"
            )
            if status == "ACTIVE" and button.button("Revoke", key=f"revoke-{grant_id}"):
                server.revoke(grant_id, _now())
                _log(f"Revoked share for {record['recipient']}")
                st.rerun()
            delivery_lines = latest_status_lines(record.get("deliveries") or [])
            if delivery_lines:
                for line in delivery_lines:
                    top.caption(f"Delivery · {line}")
            else:
                top.caption("Delivery · no send attempt yet.")
            shown = bool(ss.get("last_sent") and ss.last_sent.get("grant_id") == record["grant_id"])
            if not shown:
                with st.expander("Send the link and code"):
                    _delivery_panel(record)
            opened = sum(e["event_type"] == "ACCESS_GRANTED" for e in events)
            denied = sum(e["event_type"] == "ACCESS_DENIED" for e in events)
            with st.expander(f"Access log · opened {opened}× · denied {denied}×"):
                for e in events:
                    st.caption(f"{e['occurred_at'][:19].replace('T', ' ')} · {e['event_type'].replace('_', ' ').lower()}")
                if events:
                    intact = ShareServer.verify_event_chain(events)
                    st.caption("Log integrity: " + ("hash chain verified ✓" if intact else "⚠ chain broken"))
                if status == "ACTIVE":
                    st.caption("Link and code:")
                    st.code(f"{record['link']}\ncode: {record['code']}", language=None)


def page_share() -> None:
    ss = _state()
    st.header("4 · Share with a clinician")
    st.caption(
        "Choose exactly which analytes and dates a clinician may see. Only accepted results "
        "and in-scope notes are included."
    )
    active = [o for o in ss.observations if o.lifecycle_status == "ACCEPTED"]
    if not active:
        st.info("Accept some results first.")
        _sent_shares_panel()
        return
    dates = [o.collection_datetime for o in active]
    labels = _labels()
    available = sorted({o.analyte_code for o in active}, key=lambda c: labels.get(c, c).casefold())

    with st.form("share"):
        analytes = st.multiselect("Analytes", available, default=available[:1], format_func=lambda c: labels.get(c, c))
        start, end = st.columns(2)
        range_start = start.date_input("From", value=min(dates), format="YYYY-MM-DD")
        range_end = end.date_input("To", value=max(dates), format="YYYY-MM-DD")
        name, email = st.columns(2)
        recipient = name.text_input("Recipient name", value="Dr. Synthetic Clinician")
        recipient_email = email.text_input("Recipient email", value="clinician@example.org")
        phone_col, days_col = st.columns([3, 1])
        recipient_phone = phone_col.text_input(
            "Recipient phone (for a text message)",
            value="",
            placeholder="+14155552671",
            help="Optional. International form, starting with + and the country code. Example: +14155552671.",
        )
        valid_days = days_col.number_input("Valid for (days)", min_value=1, max_value=365, value=14)
        submitted = st.form_submit_button("Prepare share", type="primary")
    if submitted:
        try:
            phone_text = "" if recipient_phone is None else str(recipient_phone).strip()
            phone = normalize_e164(phone_text) if phone_text else ""
            _prepare(analytes, range_start, range_end, recipient, recipient_email, valid_days, phone)
        except ValueError as error:
            st.error(str(error))

    prepared = ss.get("prepared_share")
    if prepared:
        grant = prepared["grant"]
        st.success(
            f"{prepared['results']} result(s) and {prepared['notes']} note(s) ready for "
            f"{grant.recipient_name}, expiring {grant.expires_at:%Y-%m-%d}."
        )
        st.write("**Source pages**")
        st.caption(
            "Source pages are shared only as flattened images with every ungranted row masked. "
            "A page is withheld unless you confirmed it complete and the masked image passes an "
            "OCR check that no hidden text is still readable."
        )
        for page in prepared["pages"]:
            st.write(f"- {page['label']}: redacted image")
            st.image(page["png"], width=600)
        for page in prepared["withheld"]:
            st.write(f"- {page['label']}: {page['reason']}")
        with st.expander("Preview share JSON"):
            st.code(prepared["payload"].decode("utf-8")[:4000], language="json")
        st.download_button(
            "Download structured share (JSON, schema v1)", prepared["payload"],
            file_name=f"labtrail-share-{grant.grant_id}.json", mime="application/json",
        )

        st.subheader("Send to the clinician")
        st.info(SEND_DISCLOSURE)
        agreed = st.checkbox("I understand what sharing and revoking can and cannot do", key="send-consent")
        if st.button("Send now", type="primary", disabled=not agreed):
            _send_prepared()
            st.rerun()

    if ss.get("last_sent"):
        _show_sent(ss.last_sent)
    _sent_shares_panel()
    st.caption(FOOTER_NOTE)


# ---------------------------------------------------------------- recipient view

def page_recipient(grant_param: str, key_param: str) -> None:
    """Read-only view a clinician sees after opening a share link."""
    ss = _state()
    st.title("🧪 LabTrail · Shared lab results")
    st.caption("Read-only. Shared by the patient; only the results they chose are included.")
    st.warning(SIDEBAR_NOTICE)
    try:
        grant_id = UUID(grant_param)
        recipient_share = unb64url(key_param)
        if len(recipient_share) != 32:
            raise ValueError
    except (ValueError, TypeError):
        st.error("This link is incomplete or damaged. Ask the patient to send it again.")
        return

    server = _server()
    bundle = ss.get("recipient_bundles", {}).get(grant_id)
    if bundle is not None:
        try:
            status = server.status(grant_id, _now())
        except AccessDenied:
            status = "NOT_FOUND"
        if status != "ACTIVE":
            ss.recipient_bundles.pop(grant_id, None)
            bundle = None
            st.error("The patient's access for this link has ended (revoked or expired).")
            return

    if bundle is None:
        with st.form("open-share"):
            email = st.text_input("Your email address (the one the patient shared with)")
            code = st.text_input("Access code from the patient", max_chars=6)
            submitted = st.form_submit_button("Open", type="primary")
        if not submitted:
            return
        messages = {
            "WRONG_CREDENTIALS": "That email address or code is not correct.",
            "LOCKED": "This link is locked after too many wrong attempts. Ask the patient for a new share.",
            "REVOKED": "The patient has revoked this share.",
            "EXPIRED": "This share has expired.",
            "NOT_FOUND": "This share does not exist.",
        }
        try:
            bundle = open_share(
                grant_id=grant_id, recipient_share=recipient_share, recipient_email=email,
                access_code=code, server=server, now=_now(),
            )
        except AccessDenied as denied:
            st.error(messages.get(denied.reason, "Access denied."))
            return
        except ShareDecryptionError:
            st.error("This share could not be verified, so nothing was shown. The link may be damaged.")
            return
        ss.setdefault("recipient_bundles", {})[grant_id] = bundle
        st.rerun()

    payload = bundle["payload"]
    names = {**ANALYTE_LABELS, **bundle.get("analyte_names", {})}
    st.write(
        f"For **{bundle['recipient_name']}** · results from {payload['range_start']} to "
        f"{payload['range_end']} · access until {bundle['expires_at'][:10]}"
    )
    by_analyte: dict[str, list[dict]] = {}
    for o in payload["observations"]:
        by_analyte.setdefault(o["analyte_code"], []).append(o)
    for code, rows in by_analyte.items():
        st.subheader(names.get(code, code))
        plan = plan_chart(rows)
        plotted = [rows[i] for i in plan.plotted]
        if plotted:
            value_key = "original_value" if plan.as_reported else "canonical_value"
            df = pd.DataFrame([
                {"date": pd.Timestamp(r["collection_datetime"]), "value": float(r[value_key]),
                 "lab": r["source_lab"]} for r in plotted
            ])
            chart = alt.Chart(df).mark_line(point=alt.OverlayMarkDef(size=90, filled=True), color="#888").encode(
                x=alt.X("date:T", title="Collection date"),
                y=alt.Y("value:Q", title=_axis_title(code, plan.unit, plan.as_reported, names),
                        scale=alt.Scale(zero=False)),
                tooltip=["date:T", "value:Q", "lab:N"],
            )
            st.altair_chart(chart.properties(height=260), width="stretch")
        st.dataframe(pd.DataFrame([
            {
                "Collected": r["collection_datetime"][:10],
                "Lab": r["source_lab"],
                "As reported": f"{r['original_value']} {r['original_unit']}",
                "Converted": f"{r['canonical_value']} {r['canonical_unit']}" if r["canonical_value"] else "not converted",
                "Reference range": r["reference_interval"] or "—",
                "Compared with previous": ", ".join(COMPARABILITY_LABELS[c] for c in (r["comparability_changes"] or [])) or "—",
                "Entered by": "patient-corrected" if r["provenance_flag"] == "CORRECTED_BY_PATIENT" else "as printed",
            }
            for r in rows
        ]), hide_index=True, width="stretch")
    if payload["context_notes"]:
        st.subheader("Patient notes")
        for n in payload["context_notes"]:
            st.write(f"- {n['note_date']} · {n['category'].replace('_', ' ').title()}: {n['body']}")
    st.subheader("Source pages")
    for page in bundle["pages"]:
        st.image(page["png"], caption=page["label"], width=650)
    for page in bundle["withheld_pages"]:
        st.caption(f"{page['label']}: {page['reason']}")


# ---------------------------------------------------------------- vault

_VAULT_KEYS = (
    "reports", "observations", "notes", "activity", "confirmed_identities", "sent_shares",
    "custom_analytes", "auto_rejected",
)
_VAULT_DEFAULTS = {"sent_shares": list, "custom_analytes": dict, "auto_rejected": dict}


def _show_vault_notice() -> None:
    notice = _state().get("vault_notice")
    if not notice:
        return
    level, text = notice
    if level == "error":
        st.error(text)
    else:
        st.success(text)


def _remember_vault_upload(upload) -> bytes | None:
    """Keep the file bytes if a later click does not see the uploader value."""
    ss = _state()
    if upload is not None:
        ss["_vault_pending_bytes"] = upload.getvalue()
        ss["_vault_pending_name"] = getattr(upload, "name", "saved record")
        return ss["_vault_pending_bytes"]
    return ss.get("_vault_pending_bytes")


def _opened_record(record: dict) -> tuple[dict, str]:
    """Check a decrypted record and describe what it contains. Do not touch session state."""
    if not isinstance(record, dict):
        raise VaultError(
            "This record is damaged or from an incompatible version, so it was not opened."
        )
    state: dict = {}
    for key in _VAULT_KEYS:
        if key in record:
            state[key] = record[key]
        elif key in _VAULT_DEFAULTS:
            state[key] = _VAULT_DEFAULTS[key]()
        else:
            raise VaultError("This record is missing part of its contents, so it was not opened.")
    if (
        not isinstance(state["reports"], dict)
        or not isinstance(state["observations"], list)
        or not isinstance(state["notes"], list)
    ):
        raise VaultError(
            "This record is damaged or from an incompatible version, so it was not opened."
        )
    candidates = {}
    for report in state["reports"].values():
        result = report.get("result") if isinstance(report, dict) else None
        rows = getattr(result, "candidates", None)
        if rows is None:
            raise VaultError(
                "This record's reports are damaged or from an incompatible version, so it was not opened."
            )
        for candidate in rows:
            candidates[candidate.candidate_id] = candidate
    accepted = sum(getattr(item, "lifecycle_status", None) == "ACCEPTED" for item in state["observations"])
    message = (
        f"Opened the saved record: {_noun(len(state['reports']), 'report')}, "
        f"{_noun(accepted, 'accepted result')}, {_noun(len(state['notes']), 'note')}."
    )
    state["candidates"] = candidates
    return state, message


def _fail_vault(message: str) -> None:
    ss = _state()
    ss.vault_notice = ("error", message)
    _log(f"Could not open the saved record: {message}")
    st.rerun()


def vault_panel() -> None:
    """Save the record to, or restore it from, a passphrase-encrypted file."""
    ss = _state()
    with st.sidebar.expander("🔒 Save or open your record"):
        _show_vault_notice()
        st.caption(
            "Your record lives only in this browser tab. Save it as a file encrypted with "
            "your passphrase (Argon2id + AES-256-GCM). Without the passphrase the file "
            "cannot be opened, by anyone, including LabTrail."
        )
        # The passphrase and its button share a form, so pressing the button sends the
        # text that is on screen. A plain button can run before that text is saved,
        # which used an empty passphrase and reported it as the wrong one.
        with st.form("vault-save-form", border=False):
            save_pass = st.text_input(
                "Passphrase", type="password", key="vault-save-pass", required=True,
            )
            save_clicked = st.form_submit_button("Encrypt record", disabled=not ss.reports)
        if save_clicked:
            try:
                ss.vault_file = encrypt_record({k: ss[k] for k in _VAULT_KEYS}, save_pass or "")
            except ValueError as error:
                ss.vault_notice = ("error", str(error))
                st.rerun()
            else:
                ss.vault_notice = ("success", "Encrypted the record. Download it before you close this tab.")
                _log("Encrypted the record for download")
                st.rerun()
        if ss.get("vault_file"):
            st.download_button(
                "Download encrypted record", ss.vault_file,
                file_name="labtrail-record.vault", mime="application/octet-stream",
            )
        st.divider()
        upload = st.file_uploader("Open a saved record", type=["vault"], key="vault-upload")
        with st.form("vault-open-form", border=False):
            open_pass = st.text_input(
                "Passphrase", type="password", key="vault-open-pass", required=True,
            )
            open_clicked = st.form_submit_button("Open record")
        pending = _remember_vault_upload(upload)
        if upload is None and not open_clicked:
            ss.pop("_vault_pending_bytes", None)
            ss.pop("_vault_pending_name", None)
            pending = None
        if open_clicked:
            if not pending:
                _fail_vault("Choose a saved .vault file first.")
            elif not (open_pass or "").strip():
                _fail_vault(
                    "The passphrase box was empty. Type the passphrase, then press Open record."
                )
            else:
                try:
                    record = decrypt_record(pending, open_pass)
                    state, message = _opened_record(record)
                except VaultError as error:
                    _fail_vault(str(error))
                except Exception as error:
                    _fail_vault(
                        "This record could not be opened. "
                        "The file may be damaged or from an incompatible version. "
                        f"({error})"
                    )
                else:
                    for key, value in state.items():
                        ss[key] = value
                    ss.vault_file = None
                    ss.pop("_vault_pending_bytes", None)
                    ss.pop("_vault_pending_name", None)
                    ss.vault_notice = ("success", message)
                    _log(message)
                    st.rerun()
        st.caption(
            f"Passphrase: at least {MIN_PASSPHRASE_LENGTH} characters. "
            "Spaces around it are ignored. It cannot be recovered."
        )


# ---------------------------------------------------------------- layout

def main() -> None:
    ss = _state()
    params = st.query_params
    if "share" in params:
        page_recipient(params.get("share", ""), params.get("k", ""))
        return
    st.sidebar.title("🧪 LabTrail")
    st.sidebar.caption("Patient-controlled lab history · demo")
    st.sidebar.warning(SIDEBAR_NOTICE)
    pages = {"Upload": page_upload, "Review": page_review, "Timeline": page_timeline, "Share": page_share}
    choice = st.sidebar.radio("Step", list(pages))
    pending = sum(
        1 for r in ss.reports.values() if r["confirmed"]
        for c in r["result"].candidates if ss.candidates[c.candidate_id].lifecycle_status == "CANDIDATE"
    )
    st.sidebar.metric("Rows awaiting review", pending)
    st.sidebar.metric("Accepted results", sum(o.lifecycle_status == "ACCEPTED" for o in ss.observations))
    vault_panel()
    with st.sidebar.expander("Activity log"):
        for when, message in reversed(ss.activity[-30:]):
            st.caption(f"{when} · {message}")
    pages[choice]()


main()
