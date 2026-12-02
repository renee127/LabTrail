"""Bounded extraction agent for one uploaded lab report.

The agent plans a reading strategy from the file itself, runs that strategy,
checks the rows, and retries only the rows that fail. It is deterministic and
offline: the tools are the PDF text layer, Tesseract, and a unit lexicon.
There is no language model.

It never accepts a row. Every candidate leaves as ``CANDIDATE`` with
``MANDATORY_EXCEPTION_REVIEW``. A failed check flags the row for the patient.
"""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from io import BytesIO
from typing import Literal
from uuid import UUID

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from labtrail_extraction import (
    OCR_LINE_MODEL,
    OCR_SECOND_PASS_MODEL,
    _UNEVEN_LIGHTING_SPREAD,
    _UPSCALE_BELOW_WIDTH,
    _estimate_skew_degrees,
    _lines_from_tesseract,
    _parse_result_line,
    _pdf_text_layer_lines,
    extract_document_ocr_line_candidates,
    parse_candidate_extraction_result,
    serialize_candidate_extraction_result,
)
from labtrail_redaction import rasterize_pdf_page
from labtrail_reliability import REGION_CONFIDENCE_FLOOR, VALUE_CONFIDENCE_FLOOR
from labtrail_workflow import (
    CANONICAL_UNITS,
    CONVERSION_FACTORS,
    is_result_like,
    line_text,
    suggest_analyte_code,
)
from models import CandidateExtraction, CandidateExtractionResult

import pypdfium2 as pdfium


AGENT_NAME = "labtrail-extraction-agent"
AGENT_VERSION = "1"
AGENT_RETRY_MODEL = "tesseract-ocr-agent-retry"
TEXT_LAYER_MODEL = "pdf-text-layer"

# Tools the planner can put in order. The primary reader implements the first
# group in one call; retries are separate calls and only run after a failed check.
_PHOTO_PLAN = (
    "preprocess_photo",
    "ocr_page",
    "ocr_uncovered",
    "validate",
    "revise_unit",
    "ocr_row_alternate",
    "ocr_row",
)
_SCAN_PLAN = (
    "preprocess_scan",
    "ocr_page",
    "ocr_uncovered",
    "validate",
    "revise_unit",
    "ocr_row",
    "ocr_row_alternate",
)
_SCANNED_PDF_PLAN = (
    "ocr_page",
    "ocr_uncovered",
    "validate",
    "revise_unit",
    "ocr_row",
    "ocr_row_alternate",
)
_TEXT_LAYER_PLAN = (
    "read_text_layer",
    "ocr_uncovered",
    "validate",
    "retry_failed_regions",
)

TOOL_LABELS = {
    "read_text_layer": "read the embedded text layer",
    "ocr_uncovered": "OCR ink the text layer does not cover",
    "preprocess_photo": "prepare a narrow or uneven page (upscale, flatten illumination, deskew)",
    "preprocess_scan": "prepare a scan (deskew and contrast)",
    "ocr_page": "read the whole page with OCR",
    "ocr_uncovered_scan": "second OCR pass on ink the first pass missed",
    "validate": "check schema, values, units, catalog, confidence, duplicates, and alignment",
    "revise_unit": "revise a unit token that missed the lexicon",
    "ocr_row": "re-read one row as a single line",
    "ocr_row_alternate": "re-read one row after binarizing the crop",
    "retry_failed_regions": "retry rows that failed a check, inside the step and time budget",
}

# Display spelling is the benchmark's spelling. Matching is case-insensitive.
_UNIT_LEXICON: tuple[str, ...] = (
    "%",
    "mg/dL",
    "g/dL",
    "g/L",
    "mmol/L",
    "mmol/mol",
    "umol/L",
    "nmol/L",
    "mEq/L",
    "U/L",
    "IU/L",
    "mIU/L",
    "ng/mL",
    "ng/dL",
    "pg/mL",
    "pg",
    "fL",
    "L",
    "k/uL",
)
_PERCENT_ALIASES = frozenset({"y", "yo"})
_RETRY_CODES = frozenset({"unit_not_in_lexicon", "unit_not_canonical", "value_unparsed", "unparsed_analyte_line"})
_VALUE_PATTERN = re.compile(r"^(?:[<>≤≥]\s*)?[+-]?\d+(?:[.,]\d+)?(?:[eE][+-]?\d+)?$")
_REFERENCE_PATTERN = re.compile(
    r"^(?:\d+(?:\.\d+)?(?:\s*[-–]\s*\d+(?:\.\d+)?)?|[<>≤≥]\s*\d+(?:\.\d+)?)$"
)
_UNITISH = re.compile(r"(mg|mmol|mol|g/|dl|ml|%)", re.IGNORECASE)
_MAX_REREADS_PER_PAGE = 6

StopReason = Literal["checks_passed", "budget_steps", "budget_time", "no_further_tools"]


@dataclass(frozen=True)
class Budget:
    """Fixed limit on retry work. The primary read and its check always run once."""

    max_steps: int = 12
    max_seconds: float = 20.0

    def __post_init__(self) -> None:
        if isinstance(self.max_steps, bool) or not isinstance(self.max_steps, int) or self.max_steps < 1:
            raise ValueError("Agent step budget must be a positive integer.")
        if isinstance(self.max_seconds, bool) or not isinstance(self.max_seconds, (int, float)) or self.max_seconds < 0:
            raise ValueError("Agent time budget must be zero or a positive number of seconds.")


@dataclass(frozen=True)
class PageInspection:
    """Signals the planner uses. Image measurements are absent on a text-layer PDF page."""

    page_number: int
    kind: Literal["native_pdf", "scanned_pdf", "scan", "photo"]
    text_layer_usable: bool
    text_layer_chars: int
    width: int | None = None
    height: int | None = None
    skew_degrees: float | None = None
    illumination_spread: float | None = None
    low_resolution: bool = False
    uneven_lighting: bool = False


@dataclass(frozen=True)
class AgentExtraction:
    """Extraction result plus the trace for this upload. The result is still all candidates."""

    result: CandidateExtractionResult
    trace: dict


def plan_page(inspection: PageInspection) -> tuple[str, ...]:
    """Ordered tools for one page. Text-layer pages do not start with photo preprocessing."""
    if inspection.text_layer_usable or inspection.kind == "native_pdf":
        return _TEXT_LAYER_PLAN
    if inspection.kind == "photo":
        return _PHOTO_PLAN
    if inspection.kind == "scanned_pdf":
        return _SCANNED_PDF_PLAN
    return _SCAN_PLAN


def retry_profiles(inspection: PageInspection) -> tuple[str, ...]:
    """Order of crop re-reads. Photos try a binarized crop before a plain single-line read."""
    if inspection.kind == "photo":
        return ("binarize", "psm7")
    return ("psm7", "binarize")


def canonical_unit(raw: str | None, analyte_code: str | None = None) -> str | None:
    """Map an OCR unit token onto one lexicon unit, or return None when it is not unique.

    An exact lexicon match wins, including case and a trailing punctuation mark,
    so a real unit is never rewritten into a different one. A near miss is kept
    only when one lexicon entry is strictly closer than the others. When the
    analyte has known units, the near-miss search is limited to those units.
    """
    if raw is None:
        return None
    key = _unit_key(raw)
    if not key or key.isdigit():
        return None
    exact = _LEXICON_BY_KEY.get(key)
    if exact is not None:
        return exact
    allowed = _allowed_units(analyte_code)
    if key in _PERCENT_ALIASES and allowed is not None and "%" in allowed:
        return "%"
    if len(key) < 2:
        return None
    pool = allowed if allowed is not None else _UNIT_LEXICON
    scored = sorted((_levenshtein(key, _unit_key(unit)), unit) for unit in pool)
    if not scored:
        return None
    best = scored[0][0]
    hits = [unit for distance, unit in scored if distance == best]
    if len(hits) != 1:
        return None
    limit = 2 if allowed is not None else 1
    if best < 1 or best > limit:
        return None
    if best > 1 and len(key) < 4:
        return None
    return hits[0]


def schema_check(payload: bytes) -> str:
    """Return ``pass`` when a candidate-result payload matches schema v1, else ``fail``."""
    try:
        parse_candidate_extraction_result(payload)
    except ValueError:
        return "fail"
    return "pass"


def trace_json(trace: Mapping[str, object]) -> str:
    """Stable JSON for the review screen and for docs/agent_traces."""
    return json.dumps(trace, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def format_trace_summary(trace: Mapping[str, object]) -> str:
    """Short review-screen text. It names the strategy and the stop reason."""
    plan = trace.get("plan") or ()
    labels = [TOOL_LABELS.get(str(name), str(name)) for name in plan]
    strategy = " ".join(f"{index}. {label}." for index, label in enumerate(labels, start=1))
    reason = str(trace.get("stop_reason", "")).replace("_", " ")
    lines = [
        f"Strategy: {strategy}",
        (
            f"Stopped after {trace.get('steps_used', 0)} steps ({reason}). "
            f"Rows revised: {trace.get('rows_revised', 0)}. "
            f"Rows flagged for review: {trace.get('rows_flagged', 0)}."
        ),
        "Every row requires review. Nothing was accepted.",
    ]
    steps = trace.get("steps") or ()
    if isinstance(steps, Sequence):
        for step in steps:
            if isinstance(step, Mapping):
                lines.append(f"- {step.get('tool')}: {step.get('observation')}")
    return "\n\n".join(lines)


def agent_activity_line(filename: str, trace: Mapping[str, object]) -> str:
    """One activity-log line. It does not say a row was accepted."""
    reason = str(trace.get("stop_reason", "")).replace("_", " ")
    plan = ", ".join(TOOL_LABELS.get(str(name), str(name)) for name in (trace.get("plan") or ()))
    return (
        f"Extraction agent for {filename}: {plan}. "
        f"Stopped after {trace.get('steps_used', 0)} steps ({reason}). "
        f"{trace.get('rows_revised', 0)} row(s) revised. Every row requires review."
    )


def row_check_note(trace: Mapping[str, object] | None, candidate_id: UUID | str) -> str | None:
    """Caption for one row, or None when the checks had nothing to add."""
    if not trace:
        return None
    notes = trace.get("row_notes")
    if not isinstance(notes, Mapping):
        return None
    note = notes.get(str(candidate_id))
    if not isinstance(note, str) or not note:
        return None
    return note


def run_extraction_agent(
    *,
    source_bytes: bytes,
    mime_type: str,
    report_id: UUID,
    extraction_job_id: UUID,
    extracted_at: datetime,
    dpi: int = 150,
    budget: Budget | None = None,
    clock: Callable[[], float] | None = None,
    reader: Callable[..., CandidateExtractionResult] | None = None,
    row_reader: Callable[..., list[tuple[str, str, float]]] | None = None,
    inspection: PageInspection | Sequence[PageInspection] | None = None,
) -> AgentExtraction:
    """Plan, read, check, and retry one document. Returns candidates and a JSON-ready trace.

    ``reader`` and ``row_reader`` default to the local text-layer and Tesseract tools.
    Tests pass fakes. ``inspection`` skips file measurement when the caller already
    knows the page signals.
    """
    budget = budget or Budget()
    clock = clock or time.monotonic
    started = clock()
    pages = _coerce_inspections(inspection) if inspection is not None else inspect_source(source_bytes, mime_type)
    if not pages:
        raise ValueError("The extraction agent found no pages to read.")
    plans = {page.page_number: plan_page(page) for page in pages}
    primary = reader or extract_document_ocr_line_candidates
    result = primary(
        source_bytes=source_bytes,
        mime_type=mime_type,
        report_id=report_id,
        extraction_job_id=extraction_job_id,
        extracted_at=extracted_at,
        dpi=dpi,
    )
    candidates = [_quarantine(candidate) for candidate in result.candidates]
    steps: list[dict] = [_primary_step(pages, plans, candidates)]
    steps_used = 1

    before = _evaluate(candidates)
    steps.append(_validate_step(before))
    steps_used += 1
    checks = [_check_snapshot("before_retry", before)]

    revised_ids: set[str] = set()
    retry_log: list[dict] = []
    stop: StopReason = "checks_passed"
    rasters: dict[int, bytes] = {}

    retry_rows = [row for row in before if row["action"] == "retry"]
    if retry_rows:
        if steps_used >= budget.max_steps:
            stop = "budget_steps"
        elif _elapsed(clock, started) >= budget.max_seconds:
            stop = "budget_time"
        else:
            unit_changes = _revise_units(candidates)
            if unit_changes:
                steps.append(
                    {
                        "tool": "revise_unit",
                        "observation": f"Revised unit spelling on {len(unit_changes)} row(s).",
                    }
                )
                steps_used += 1
                revised_ids.update(change["candidate_id"] for change in unit_changes)
                retry_log.extend(unit_changes)
            stop = _reread_failures(
                candidates,
                pages,
                source_bytes=source_bytes,
                mime_type=mime_type,
                dpi=dpi,
                budget=budget,
                clock=clock,
                started=started,
                steps=steps,
                steps_used=steps_used,
                retry_log=retry_log,
                revised_ids=revised_ids,
                rasters=rasters,
                row_reader=row_reader,
            )

    after = _evaluate(candidates)
    if any(row["action"] == "retry" for row in after) and stop == "checks_passed":
        stop = "no_further_tools"
    schema = _schema_status(result, candidates)
    checks.append(_check_snapshot("after_retry", after, schema=schema))
    if schema != "pass":
        # Constructor-valid candidates should serialize. A miss is recorded and the
        # rows stay unaccepted; the result object itself is still well typed.
        stop = "no_further_tools"

    quarantined = tuple(_quarantine(candidate) for candidate in candidates)
    _refuse_accepted(quarantined)
    final = CandidateExtractionResult(
        report_id=result.report_id,
        extraction_job_id=result.extraction_job_id,
        candidates=quarantined,
        page_inventories=result.page_inventories,
    )
    notes = _row_notes(quarantined, after, retry_log)
    flagged = sum(1 for note in notes.values() if note)
    trace = {
        "schema_version": "1",
        "agent": AGENT_NAME,
        "agent_version": AGENT_VERSION,
        "report_id": str(report_id),
        "extraction_job_id": str(extraction_job_id),
        "never_auto_accept": True,
        "budget": {"max_steps": budget.max_steps, "max_seconds": budget.max_seconds},
        "steps_used": len(steps),
        "elapsed_seconds": round(_elapsed(clock, started), 3),
        "stop_reason": stop,
        "plan": list(_document_plan(plans)),
        "pages": [
            {
                "page_number": page.page_number,
                "inspection": _inspection_dict(page),
                "plan": list(plans[page.page_number]),
            }
            for page in pages
        ],
        "steps": steps,
        "checks": checks,
        "retries": retry_log,
        "rows_revised": len(revised_ids),
        "rows_flagged": flagged,
        "row_notes": notes,
    }
    return AgentExtraction(final, trace)


def inspect_source(source_bytes: bytes, mime_type: str) -> tuple[PageInspection, ...]:
    """Measure the file before any OCR strategy is chosen."""
    if not isinstance(source_bytes, bytes) or not source_bytes:
        raise ValueError("Uploaded document must be non-empty bytes.")
    if not isinstance(mime_type, str):
        raise ValueError("Uploaded document MIME type must be a string.")
    normalized = mime_type.split(";", maxsplit=1)[0].strip().lower()
    if normalized == "application/pdf":
        return _inspect_pdf(source_bytes)
    if normalized == "image/png":
        return (_inspect_image(source_bytes, "PNG"),)
    if normalized == "image/jpeg":
        return (_inspect_image(source_bytes, "JPEG"),)
    raise ValueError("Only PDF, PNG, and JPEG reports are supported.")


# ---------------------------------------------------------------- planning


def _coerce_inspections(
    inspection: PageInspection | Sequence[PageInspection],
) -> tuple[PageInspection, ...]:
    if isinstance(inspection, PageInspection):
        return (inspection,)
    pages = tuple(inspection)
    if not pages or any(not isinstance(page, PageInspection) for page in pages):
        raise ValueError("Injected inspection must be page measurements.")
    return pages


def _inspect_pdf(pdf_bytes: bytes) -> tuple[PageInspection, ...]:
    document = None
    try:
        document = pdfium.PdfDocument(pdf_bytes)
        if len(document) < 1:
            raise ValueError("PDF source must contain at least one page.")
        pages = []
        for index in range(len(document)):
            lines = _pdf_text_layer_lines(document, index)
            chars = sum(len(text) for text, _box in lines)
            usable = bool(lines)
            pages.append(
                PageInspection(
                    page_number=index + 1,
                    kind="native_pdf" if usable else "scanned_pdf",
                    text_layer_usable=usable,
                    text_layer_chars=chars,
                )
            )
        return tuple(pages)
    except (pdfium.PdfiumError, OSError) as error:
        raise ValueError("PDF source could not be opened.") from error
    finally:
        if document is not None:
            document.close()


def _inspect_image(source_bytes: bytes, expected_format: str) -> PageInspection:
    try:
        with Image.open(BytesIO(source_bytes)) as source:
            if source.format != expected_format:
                raise ValueError("Uploaded document format does not match its MIME type.")
            image = ImageOps.autocontrast(source.convert("L"))
    except (OSError, UnidentifiedImageError) as error:
        raise ValueError("Uploaded image could not be decoded.") from error
    spread = _illumination_spread(image)
    low_resolution = image.width < _UPSCALE_BELOW_WIDTH
    uneven = spread >= _UNEVEN_LIGHTING_SPREAD
    kind: Literal["scan", "photo"] = "photo" if low_resolution or uneven else "scan"
    return PageInspection(
        page_number=1,
        kind=kind,
        text_layer_usable=False,
        text_layer_chars=0,
        width=image.width,
        height=image.height,
        skew_degrees=round(_estimate_skew_degrees(image), 2),
        illumination_spread=round(spread, 2),
        low_resolution=low_resolution,
        uneven_lighting=uneven,
    )


def _illumination_spread(image: Image.Image) -> float:
    """5th-to-95th percentile spread of a coarse background, in grayscale levels."""
    preview = image
    if preview.width > 400:
        preview = preview.resize((400, max(1, round(preview.height * 400 / preview.width))))
    small = preview.resize((max(1, preview.width // 20), max(1, preview.height // 20)))
    background = np.asarray(small.resize(preview.size), dtype=np.float32)
    low, high = np.percentile(background, [5, 95])
    return float(high - low)


def _document_plan(plans: Mapping[int, tuple[str, ...]]) -> tuple[str, ...]:
    unique = {plan for plan in plans.values()}
    if len(unique) == 1:
        return next(iter(unique))
    return tuple(tool for _page, plan in sorted(plans.items()) for tool in plan)


def _inspection_dict(page: PageInspection) -> dict:
    return {
        "page_number": page.page_number,
        "kind": page.kind,
        "text_layer_usable": page.text_layer_usable,
        "text_layer_chars": page.text_layer_chars,
        "width": page.width,
        "height": page.height,
        "skew_degrees": page.skew_degrees,
        "illumination_spread": page.illumination_spread,
        "low_resolution": page.low_resolution,
        "uneven_lighting": page.uneven_lighting,
    }


def _primary_step(
    pages: Sequence[PageInspection],
    plans: Mapping[int, tuple[str, ...]],
    candidates: Sequence[CandidateExtraction],
) -> dict:
    counts = _method_counts(candidates)
    kinds = ", ".join(f"page {page.page_number} {page.kind}" for page in pages)
    observation = (
        f"Selected from inspection ({kinds}). "
        f"Text layer lines: {counts.get(TEXT_LAYER_MODEL, 0)}. "
        f"Whole-page OCR lines: {counts.get(OCR_LINE_MODEL, 0)}. "
        f"Second-pass lines: {counts.get(OCR_SECOND_PASS_MODEL, 0)}."
    )
    return {"tool": "run_primary", "plan": list(_document_plan(plans)), "observation": observation}


def _validate_step(rows: Sequence[dict]) -> dict:
    failures = [row for row in rows if row["action"] == "retry"]
    flags = [row for row in rows if row["action"] == "flag"]
    if failures:
        names = sorted({code for row in failures for code in row["codes"] if code in _RETRY_CODES})
        observation = f"{len(failures)} row(s) failed checks: {', '.join(names)}."
    elif flags:
        observation = f"No retry. {len(flags)} row(s) flagged for review."
    else:
        observation = "No row failed a check."
    return {
        "tool": "validate",
        "observation": observation,
        "failures": [
            {"row_index": row["row_index"], "candidate_id": row["candidate_id"], "codes": list(row["codes"])}
            for row in failures
        ],
    }


# ---------------------------------------------------------------- checks


def _evaluate(candidates: Sequence[CandidateExtraction]) -> list[dict]:
    rows = []
    duplicates = _duplicate_ids(candidates)
    shifted = _shifted_ids(candidates)
    for candidate in candidates:
        codes = _problem_codes(candidate)
        if str(candidate.candidate_id) in duplicates:
            codes.append("duplicate_row")
        if str(candidate.candidate_id) in shifted:
            codes.append("column_shift")
        action = _action_for(candidate, codes)
        rows.append(
            {
                "row_index": candidate.row_index,
                "page_number": candidate.page_number,
                "candidate_id": str(candidate.candidate_id),
                "codes": codes,
                "action": action,
            }
        )
    return rows


def _problem_codes(candidate: CandidateExtraction) -> list[str]:
    codes: list[str] = []
    text = line_text(candidate)
    code = _hint_code(candidate.raw_analyte_name if candidate.raw_value else text)
    if is_result_like(candidate):
        if candidate.raw_value and not _VALUE_PATTERN.fullmatch(candidate.raw_value):
            codes.append("value_unparsed")
        canonical = canonical_unit(candidate.raw_unit, code)
        if canonical is None:
            codes.append("unit_not_in_lexicon")
        elif candidate.raw_unit != canonical:
            codes.append("unit_not_canonical")
        if code is None:
            codes.append("catalog_unmatched")
        if candidate.reference_interval and not _REFERENCE_PATTERN.fullmatch(candidate.reference_interval):
            codes.append("reference_unparsed")
        if candidate.model_identifier != TEXT_LAYER_MODEL and (
            candidate.field_confidences["value"] < VALUE_CONFIDENCE_FLOOR
            or candidate.field_confidences["region"] < REGION_CONFIDENCE_FLOOR
        ):
            codes.append("confidence_under_floor")
    elif candidate.model_identifier != TEXT_LAYER_MODEL and _looks_like_missed_result(text):
        codes.append("unparsed_analyte_line")
    if candidate.model_identifier == TEXT_LAYER_MODEL and any(code in _RETRY_CODES for code in codes):
        codes = [code for code in codes if code not in _RETRY_CODES]
        codes.append("text_layer_kept")
    return codes


def _action_for(candidate: CandidateExtraction, codes: Sequence[str]) -> str:
    if candidate.model_identifier != TEXT_LAYER_MODEL and any(code in _RETRY_CODES for code in codes):
        return "retry"
    if codes:
        return "flag"
    return "pass"


def _looks_like_missed_result(text: str) -> bool:
    """A line that did not parse, but names a catalog test or a unit-like token and a digit."""
    if _hint_code(text):
        return True
    return bool(_UNITISH.search(text) and any(character.isdigit() for character in text))


def _hint_code(text: str) -> str | None:
    cleaned = re.sub(r"[^A-Za-z0-9µμ%/ ]+", " ", text)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if not cleaned:
        return None
    match = suggest_analyte_code(cleaned)
    if match:
        return match
    words: list[str] = []
    for word in cleaned.split():
        if any(character.isdigit() for character in word):
            break
        words.append(word)
        if len(words) == 4:
            break
    if not words:
        return None
    return suggest_analyte_code(" ".join(words))


def _duplicate_ids(candidates: Sequence[CandidateExtraction]) -> set[str]:
    grouped: dict[tuple[int, str], list[CandidateExtraction]] = {}
    for candidate in candidates:
        if not is_result_like(candidate):
            continue
        code = _hint_code(candidate.raw_analyte_name)
        if code is None:
            continue
        grouped.setdefault((candidate.page_number, code), []).append(candidate)
    found: set[str] = set()
    for group in grouped.values():
        if len(group) > 1:
            found.update(str(candidate.candidate_id) for candidate in group)
    return found


def _shifted_ids(candidates: Sequence[CandidateExtraction]) -> set[str]:
    """Result rows whose left edge sits far from the other result rows on the page."""
    by_page: dict[int, list[CandidateExtraction]] = {}
    for candidate in candidates:
        if is_result_like(candidate) and candidate.bounding_box is not None:
            by_page.setdefault(candidate.page_number, []).append(candidate)
    found: set[str] = set()
    for group in by_page.values():
        if len(group) < 3:
            continue
        edges = sorted(candidate.bounding_box[0] for candidate in group if candidate.bounding_box)
        median = edges[len(edges) // 2]
        for candidate in group:
            box = candidate.bounding_box
            if box is not None and abs(box[0] - median) > 0.2:
                found.add(str(candidate.candidate_id))
    return found


def _check_snapshot(phase: str, rows: Sequence[dict], schema: str = "pass") -> dict:
    items = [
        {"row_index": row["row_index"], "candidate_id": row["candidate_id"], "codes": list(row["codes"]), "action": row["action"]}
        for row in rows
        if row["action"] != "pass"
    ]
    return {
        "phase": phase,
        "schema": schema,
        "passed": sum(row["action"] == "pass" for row in rows),
        "retry_failures": sum(row["action"] == "retry" for row in rows),
        "flags": sum(row["action"] == "flag" for row in rows),
        "items": items,
    }


def _schema_status(original: CandidateExtractionResult, candidates: Sequence[CandidateExtraction]) -> str:
    try:
        built = CandidateExtractionResult(
            report_id=original.report_id,
            extraction_job_id=original.extraction_job_id,
            candidates=tuple(candidates),
            page_inventories=original.page_inventories,
        )
        parse_candidate_extraction_result(serialize_candidate_extraction_result(built))
    except (ValueError, TypeError):
        return "fail"
    return "pass"


# ---------------------------------------------------------------- revise and retry


def _revise_units(candidates: list[CandidateExtraction]) -> list[dict]:
    """Replace a non-canonical OCR unit in place. Text-layer rows are not edited."""
    changes = []
    for index, candidate in enumerate(candidates):
        if candidate.model_identifier == TEXT_LAYER_MODEL or not is_result_like(candidate):
            continue
        code = _hint_code(candidate.raw_analyte_name)
        canonical = canonical_unit(candidate.raw_unit, code)
        if canonical is None or canonical == candidate.raw_unit:
            continue
        candidates[index] = _quarantine(replace(candidate, raw_unit=canonical))
        changes.append(
            {
                "row_index": candidate.row_index,
                "candidate_id": str(candidate.candidate_id),
                "tool": "revise_unit",
                "before_unit": candidate.raw_unit,
                "after_unit": canonical,
                "adopted": True,
            }
        )
    return changes


def _reread_failures(
    candidates: list[CandidateExtraction],
    pages: Sequence[PageInspection],
    *,
    source_bytes: bytes,
    mime_type: str,
    dpi: int,
    budget: Budget,
    clock: Callable[[], float],
    started: float,
    steps: list[dict],
    steps_used: int,
    retry_log: list[dict],
    revised_ids: set[str],
    rasters: dict[int, bytes],
    row_reader: Callable[..., list[tuple[str, str, float]]] | None,
) -> StopReason:
    by_page = {page.page_number: page for page in pages}
    used = steps_used
    rereads = 0
    for index, candidate in enumerate(list(candidates)):
        if rereads >= _MAX_REREADS_PER_PAGE:
            break
        if not _needs_reread(candidates[index]):
            continue
        if used >= budget.max_steps:
            return "budget_steps"
        if _elapsed(clock, started) >= budget.max_seconds:
            return "budget_time"
        page = by_page.get(candidate.page_number) or PageInspection(
            page_number=candidate.page_number,
            kind="scan",
            text_layer_usable=False,
            text_layer_chars=0,
        )
        profiles = retry_profiles(page)
        if candidate.bounding_box is None:
            retry_log.append(
                {
                    "row_index": candidate.row_index,
                    "candidate_id": str(candidate.candidate_id),
                    "tool": "ocr_row",
                    "adopted": False,
                    "reason": "no_region",
                }
            )
            continue
        try:
            raster = _page_raster(source_bytes, mime_type, candidate.page_number, dpi, rasters)
        except ValueError:
            retry_log.append(
                {
                    "row_index": candidate.row_index,
                    "candidate_id": str(candidate.candidate_id),
                    "tool": "ocr_row",
                    "adopted": False,
                    "reason": "raster_unavailable",
                }
            )
            continue
        reader = row_reader or _default_row_reader
        readings = reader(raster, candidate.bounding_box, profiles)
        adopted = False
        for profile, text, confidence in readings:
            if used >= budget.max_steps:
                return "budget_steps"
            if _elapsed(clock, started) >= budget.max_seconds:
                return "budget_time"
            tool = "ocr_row_alternate" if profile == "binarize" else "ocr_row"
            updated = _try_adopt(candidates[index], text, confidence, candidates)
            used += 1
            rereads += 1
            if updated is None:
                retry_log.append(
                    {
                        "row_index": candidate.row_index,
                        "candidate_id": str(candidate.candidate_id),
                        "tool": tool,
                        "profile": profile,
                        "adopted": False,
                        "reason": "reading_did_not_pass",
                    }
                )
                steps.append(
                    {
                        "tool": tool,
                        "observation": (
                            f"Row {candidate.row_index}: re-read ({profile}) did not pass checks. "
                            "The previous reading was kept."
                        ),
                    }
                )
                continue
            candidates[index] = updated
            revised_ids.add(str(candidate.candidate_id))
            adopted = True
            retry_log.append(
                {
                    "row_index": candidate.row_index,
                    "candidate_id": str(candidate.candidate_id),
                    "tool": tool,
                    "profile": profile,
                    "adopted": True,
                    "text": text,
                }
            )
            steps.append(
                {
                    "tool": tool,
                    "observation": f"Row {candidate.row_index}: adopted a re-read ({profile}). Still not accepted.",
                }
            )
            break
        if not adopted and not readings:
            steps.append(
                {
                    "tool": "ocr_row",
                    "observation": f"Row {candidate.row_index}: re-read returned no line.",
                }
            )
    remaining = any(_needs_reread(candidate) for candidate in candidates)
    if remaining and used >= budget.max_steps:
        return "budget_steps"
    if remaining:
        return "no_further_tools"
    return "checks_passed"


def _needs_reread(candidate: CandidateExtraction) -> bool:
    if candidate.model_identifier == TEXT_LAYER_MODEL:
        return False
    codes = _problem_codes(candidate)
    return any(code in _RETRY_CODES for code in codes)


def _try_adopt(
    candidate: CandidateExtraction,
    text: str,
    confidence: float,
    others: Sequence[CandidateExtraction],
) -> CandidateExtraction | None:
    """Use a re-read only when it parses and does not contradict a parsed value."""
    cleaned = " ".join(text.split())
    if not cleaned:
        return None
    name, value, unit, interval, flag = _parse_result_line(cleaned)
    if not value or not unit or not _VALUE_PATTERN.fullmatch(value):
        return None
    code = _hint_code(name)
    canonical = canonical_unit(unit, code)
    if canonical is None:
        return None
    previous = _hint_code(candidate.raw_analyte_name if candidate.raw_value else line_text(candidate))
    if previous and code and previous != code:
        return None
    if code and _other_result_has_code(others, candidate, code):
        return None
    keep_value = candidate.raw_value if candidate.raw_value and _VALUE_PATTERN.fullmatch(candidate.raw_value) else None
    if keep_value and keep_value != value:
        # The first value parsed. A disagreeing second read is recorded by the caller
        # as not adopted for the value; the unit is taken only when this read's unit
        # is an exact lexicon unit and the row still needs a unit.
        if _unit_key(unit) not in _LEXICON_BY_KEY:
            return None
        value = keep_value
        name = candidate.raw_analyte_name
        interval = candidate.reference_interval
        flag = candidate.abnormal_flag
    conf = min(1.0, max(0.0, confidence / 100.0))
    return _quarantine(
        replace(
            candidate,
            raw_analyte_name=name or candidate.raw_analyte_name,
            raw_value=value,
            raw_unit=canonical,
            reference_interval=interval if interval is not None else candidate.reference_interval,
            abnormal_flag=flag if flag is not None else candidate.abnormal_flag,
            field_confidences={"analyte": conf, "value": conf, "unit": conf, "region": conf},
            model_identifier=AGENT_RETRY_MODEL,
        )
    )


def _other_result_has_code(
    others: Sequence[CandidateExtraction],
    candidate: CandidateExtraction,
    code: str,
) -> bool:
    for other in others:
        if other.candidate_id == candidate.candidate_id or not is_result_like(other):
            continue
        if other.page_number == candidate.page_number and _hint_code(other.raw_analyte_name) == code:
            return True
    return False


def _default_row_reader(
    page_raster: bytes,
    box: tuple[float, float, float, float],
    profiles: Sequence[str],
) -> list[tuple[str, str, float]]:
    """OCR one table row. Each profile is returned in the planned order."""
    try:
        with Image.open(BytesIO(page_raster)) as source:
            image = source.convert("L")
    except (OSError, UnidentifiedImageError):
        return []
    width, height = image.size
    _x0, y0, _x1, y1 = box
    band = max(8, int((y1 - y0) * height))
    pad = max(4, int(0.45 * band))
    top = max(0, int(y0 * height) - pad)
    bottom = min(height, int(y1 * height) + pad)
    if bottom - top < 8:
        return []
    crop = image.crop((0, top, width, bottom))
    if crop.height < 72:
        scale = 72 / crop.height
        crop = crop.resize((max(1, round(crop.width * scale)), 72), Image.Resampling.LANCZOS)
    crop = ImageOps.autocontrast(crop)
    readings: list[tuple[str, str, float]] = []
    for profile in profiles:
        prepared = crop.point(lambda pixel: 255 if pixel >= 160 else 0) if profile == "binarize" else crop
        try:
            lines = _lines_from_tesseract(prepared, "--psm 7")
        except (OSError, ValueError):
            continue
        if not lines:
            continue
        best = max(lines, key=lambda line: (len(line.text), line.confidence))
        readings.append((profile, best.text, best.confidence))
    return readings


def _page_raster(
    source_bytes: bytes,
    mime_type: str,
    page_number: int,
    dpi: int,
    cache: dict[int, bytes],
) -> bytes:
    cached = cache.get(page_number)
    if cached is not None:
        return cached
    normalized = mime_type.split(";", maxsplit=1)[0].strip().lower()
    if normalized == "application/pdf":
        raster = rasterize_pdf_page(source_bytes, page_number, dpi=dpi)
    else:
        raster = source_bytes
    cache[page_number] = raster
    return raster


# ---------------------------------------------------------------- units


def _unit_key(unit: str) -> str:
    text = unit.strip().rstrip(".,;:").replace(" ", "")
    text = text.replace("μ", "u").replace("µ", "u").casefold()
    text = text.replace("|", "l").replace("i", "l").replace("vv", "l")
    return text.replace("/", "")


def _allowed_units(analyte_code: str | None) -> tuple[str, ...] | None:
    if not analyte_code:
        return None
    found: list[str] = []
    canonical = CANONICAL_UNITS.get(analyte_code)
    if canonical:
        found.append(canonical)
    for (code, source, _destination), _factor in CONVERSION_FACTORS.items():
        if code == analyte_code and source not in found:
            found.append(source)
    if analyte_code == "HBA1C":
        for unit in ("%", "mmol/mol"):
            if unit not in found:
                found.append(unit)
    return tuple(found) or None


def _levenshtein(left: str, right: str) -> int:
    if left == right:
        return 0
    previous = list(range(len(right) + 1))
    for index, left_char in enumerate(left, start=1):
        current = [index]
        for cursor, right_char in enumerate(right, start=1):
            current.append(
                min(
                    previous[cursor] + 1,
                    current[cursor - 1] + 1,
                    previous[cursor - 1] + (left_char != right_char),
                )
            )
        previous = current
    return previous[-1]


_LEXICON_BY_KEY = {_unit_key(unit): unit for unit in _UNIT_LEXICON}


# ---------------------------------------------------------------- trace notes and quarantine


def _row_notes(
    candidates: Sequence[CandidateExtraction],
    checks: Sequence[dict],
    retries: Sequence[dict],
) -> dict[str, str]:
    by_id = {row["candidate_id"]: row for row in checks}
    revised = {
        item["candidate_id"]: item
        for item in retries
        if item.get("adopted") and item.get("tool") == "revise_unit"
    }
    notes: dict[str, str] = {}
    for candidate in candidates:
        identity = str(candidate.candidate_id)
        parts: list[str] = []
        change = revised.get(identity)
        if change is not None:
            parts.append(f"Unit spelling revised from {change['before_unit']} to {change['after_unit']}.")
        row = by_id.get(identity)
        if row is not None:
            parts.extend(
                sentence
                for code in row["codes"]
                if code != "unit_not_canonical" and (sentence := _flag_sentence(code))
            )
        if any(item.get("candidate_id") == identity and item.get("adopted") and item.get("tool") != "revise_unit" for item in retries):
            parts.append("A second read of this row replaced the first reading.")
        if not parts:
            continue
        notes[identity] = " ".join(parts) + " Compare the source crop. This row was not accepted."
    return notes


def _flag_sentence(code: str) -> str:
    sentences = {
        "catalog_unmatched": "The printed name is not in the test catalog.",
        "confidence_under_floor": "Value or region confidence is under 80%.",
        "reference_unparsed": "The reference range text did not parse.",
        "duplicate_row": "Another row on this page maps to the same catalog test.",
        "column_shift": "This row does not line up with the other result rows.",
        "methods_disagree": "A second read of this row did not match the first.",
        "text_layer_kept": "The text layer was kept as printed.",
        "unit_not_in_lexicon": "The unit is not in the unit lexicon.",
        "value_unparsed": "The value did not parse as a number.",
        "unparsed_analyte_line": "This line names a test but did not parse as a value and unit.",
        "unit_revised": "The unit spelling was revised.",
    }
    return sentences.get(code, "")


def _method_counts(candidates: Sequence[CandidateExtraction]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for candidate in candidates:
        counts[candidate.model_identifier] = counts.get(candidate.model_identifier, 0) + 1
    return counts


def _quarantine(candidate: CandidateExtraction) -> CandidateExtraction:
    """Force the human-review gate. The agent has no accept path."""
    if (
        candidate.lifecycle_status == "CANDIDATE"
        and candidate.routing_status == "MANDATORY_EXCEPTION_REVIEW"
    ):
        return candidate
    return replace(
        candidate,
        lifecycle_status="CANDIDATE",
        routing_status="MANDATORY_EXCEPTION_REVIEW",
    )


def _refuse_accepted(candidates: Sequence[CandidateExtraction]) -> None:
    for candidate in candidates:
        if candidate.lifecycle_status != "CANDIDATE" or candidate.routing_status != "MANDATORY_EXCEPTION_REVIEW":
            raise RuntimeError("The extraction agent cannot accept a row.")


def _elapsed(clock: Callable[[], float], started: float) -> float:
    return max(0.0, clock() - started)
