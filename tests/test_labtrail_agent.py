"""Planning, checks, retries, budget, and the never-accept rule for the extraction agent."""

import json
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from uuid import uuid4

from PIL import Image, ImageDraw, ImageFont

from labtrail_agent import (
    AGENT_RETRY_MODEL,
    Budget,
    PageInspection,
    agent_activity_line,
    canonical_unit,
    format_trace_summary,
    plan_page,
    retry_profiles,
    row_check_note,
    run_extraction_agent,
    schema_check,
    trace_json,
)
from labtrail_extraction import extract_document_ocr_line_candidates, serialize_candidate_extraction_result
from labtrail_reliability import describe_candidate_reliability
from labtrail_workflow import find_interpretive_language, is_result_like
from models import CandidateExtraction, CandidateExtractionResult, ExtractionPageInventory


ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 12, 2, tzinfo=timezone.utc)
SHA = "ab" * 32

SCAN = PageInspection(
    page_number=1, kind="scan", text_layer_usable=False, text_layer_chars=0, width=1700, height=2200
)
PHOTO = PageInspection(
    page_number=1,
    kind="photo",
    text_layer_usable=False,
    text_layer_chars=0,
    width=800,
    height=1100,
    low_resolution=True,
    uneven_lighting=True,
    illumination_spread=30.0,
    skew_degrees=1.2,
)
NATIVE = PageInspection(
    page_number=1, kind="native_pdf", text_layer_usable=True, text_layer_chars=480
)


def _candidate(**overrides) -> CandidateExtraction:
    fields = dict(
        candidate_id=uuid4(),
        report_id=uuid4(),
        extraction_job_id=uuid4(),
        row_index=0,
        raw_analyte_name="LDL Cholesterol",
        proposed_analyte_code="UNMAPPED",
        raw_value="131",
        raw_unit="mg/dL",
        reference_interval="<100",
        method_note=None,
        specimen_type=None,
        abnormal_flag=None,
        page_number=1,
        bounding_box=(0.1, 0.4, 0.8, 0.48),
        region_available=True,
        field_confidences={"analyte": 0.95, "value": 0.95, "unit": 0.95, "region": 0.95},
        model_identifier="tesseract-ocr-line",
        model_version="5.3.4",
        prompt_hash="0" * 64,
        extracted_at=NOW,
        routing_status="MANDATORY_EXCEPTION_REVIEW",
        lifecycle_status="CANDIDATE",
    )
    fields.update(overrides)
    if fields["bounding_box"] is None:
        fields["region_available"] = False
    return CandidateExtraction(**fields)


def _pack(candidates: list[CandidateExtraction], report_id, job_id) -> CandidateExtractionResult:
    fixed = tuple(_retie(candidate, report_id, job_id, index) for index, candidate in enumerate(candidates))
    return CandidateExtractionResult(
        report_id=report_id,
        extraction_job_id=job_id,
        candidates=fixed,
        page_inventories=(
            ExtractionPageInventory(
                page_number=1,
                source_page_sha256=SHA,
                result_row_indices=tuple(range(len(fixed))),
                inventory_status="INCOMPLETE",
            ),
        ),
    )


def _retie(candidate: CandidateExtraction, report_id, job_id, index: int) -> CandidateExtraction:
    from dataclasses import replace

    return replace(
        candidate,
        report_id=report_id,
        extraction_job_id=job_id,
        row_index=index,
    )


def _run(candidates: list[CandidateExtraction], *, inspection=SCAN, budget=None, clock=None, row_reader=None):
    def reader(**kwargs):
        return _pack(candidates, kwargs["report_id"], kwargs["extraction_job_id"])

    return run_extraction_agent(
        source_bytes=b"synthetic",
        mime_type="image/png",
        report_id=uuid4(),
        extraction_job_id=uuid4(),
        extracted_at=NOW,
        inspection=inspection,
        reader=reader,
        row_reader=row_reader,
        budget=budget,
        clock=clock,
    )


def _assert_unaccepted(outcome) -> None:
    assert outcome.trace["never_auto_accept"] is True
    assert all(
        candidate.lifecycle_status == "CANDIDATE"
        and candidate.routing_status == "MANDATORY_EXCEPTION_REVIEW"
        for candidate in outcome.result.candidates
    )


# ---------------------------------------------------------------- planning


def test_plan_uses_the_text_layer_when_embedded_text_is_usable() -> None:
    plan = plan_page(NATIVE)
    assert plan[0] == "read_text_layer"
    assert "preprocess_photo" not in plan
    assert "ocr_page" not in plan
    assert plan.index("validate") < plan.index("retry_failed_regions")


def test_plan_prepares_a_photo_before_ocr_and_tries_binarize_first() -> None:
    plan = plan_page(PHOTO)
    assert plan[0] == "preprocess_photo"
    assert plan.index("ocr_row_alternate") < plan.index("ocr_row")
    assert retry_profiles(PHOTO) == ("binarize", "psm7")


def test_plan_prepares_a_scan_and_tries_a_single_line_reread_first() -> None:
    plan = plan_page(SCAN)
    assert plan[0] == "preprocess_scan"
    assert "preprocess_photo" not in plan
    assert plan.index("ocr_row") < plan.index("ocr_row_alternate")
    assert retry_profiles(SCAN) == ("psm7", "binarize")


def test_run_records_the_plan_chosen_from_inspection() -> None:
    photo = _run([_candidate()], inspection=PHOTO)
    native = _run(
        [_candidate(model_identifier="pdf-text-layer", field_confidences={
            "analyte": 0.99, "value": 0.99, "unit": 0.99, "region": 0.99
        })],
        inspection=NATIVE,
    )
    assert photo.trace["plan"][0] == "preprocess_photo"
    assert native.trace["plan"][0] == "read_text_layer"
    assert native.trace["pages"][0]["inspection"]["text_layer_usable"] is True


# ---------------------------------------------------------------- validators and retries


def test_unit_tokens_from_ocr_misses_map_to_one_lexicon_unit() -> None:
    cases = {
        "mg/dL": "mg/dL",
        "mg/dl": "mg/dL",
        "mg/db": "mg/dL",
        "mg/d": "mg/dL",
        "mg/d.": "mg/dL",
        "mmol": "mmol/L",
        "mmoVvL": "mmol/L",
        "ma/dt.": "mg/dL",
        "mofdL": "mg/dL",
        "mmol/moi": "mmol/mol",
        "y": "%",
        "Yo": "%",
    }
    codes = {
        "mmol/moi": "HBA1C",
        "y": "HBA1C",
        "Yo": "HBA1C",
        "mofdL": "LDL_C",
        "ma/dt.": "GLUCOSE",
        "mg/db": "LDL_C",
        "mg/d": "LDL_C",
    }
    for raw, expected in cases.items():
        assert canonical_unit(raw, codes.get(raw, "GLUCOSE")) == expected
    assert canonical_unit("g/dL", "GLUCOSE") == "g/dL"
    assert canonical_unit("y", "GLUCOSE") is None
    assert canonical_unit("H", "HBA1C") is None
    assert canonical_unit("of", None) is None


def test_failed_unit_check_revises_the_row_and_records_the_retry() -> None:
    outcome = _run([_candidate(raw_unit="mg/db")])
    row = outcome.result.candidates[0]
    assert row.raw_unit == "mg/dL"
    assert row.raw_value == "131"
    _assert_unaccepted(outcome)
    before = outcome.trace["checks"][0]
    assert before["retry_failures"] == 1
    assert any("unit_not_canonical" in item["codes"] for item in before["items"])
    assert any(item["tool"] == "revise_unit" and item["adopted"] for item in outcome.trace["retries"])
    assert "mg/dL" in (row_check_note(outcome.trace, row.candidate_id) or "")
    assert outcome.trace["stop_reason"] == "checks_passed"


def test_unparsed_analyte_line_triggers_a_row_reread() -> None:
    calls: list[tuple] = []

    def row_reader(raster, box, profiles):
        calls.append(profiles)
        return [("psm7", "Glucose 104 mg/dL 70-99", 90.0)]

    outcome = _run(
        [_candidate(
            raw_analyte_name="Glucose to4 ma/dt. 70-99",
            raw_value=None,
            raw_unit=None,
            reference_interval=None,
            field_confidences={"analyte": 0.4, "value": 0.0, "unit": 0.0, "region": 0.4},
        )],
        row_reader=row_reader,
    )
    row = outcome.result.candidates[0]
    assert calls and calls[0][0] == "psm7"
    assert row.raw_analyte_name == "Glucose"
    assert row.raw_value == "104"
    assert row.raw_unit == "mg/dL"
    assert row.reference_interval == "70-99"
    assert row.model_identifier == AGENT_RETRY_MODEL
    _assert_unaccepted(outcome)
    assert any(item["tool"] == "ocr_row" and item["adopted"] for item in outcome.trace["retries"])
    assert outcome.trace["checks"][0]["retry_failures"] == 1


def test_photo_reread_asks_for_the_binarized_profile_first() -> None:
    seen: list[tuple] = []

    def row_reader(raster, box, profiles):
        seen.append(tuple(profiles))
        return [("binarize", "Glucose 104 mg/dL 70-99", 88.0)]

    _run(
        [_candidate(
            raw_analyte_name="Glucose to4 ma/dt. 70-99",
            raw_value=None,
            raw_unit=None,
            reference_interval=None,
            field_confidences={"analyte": 0.4, "value": 0.0, "unit": 0.0, "region": 0.4},
        )],
        inspection=PHOTO,
        row_reader=row_reader,
    )
    assert seen == [("binarize", "psm7")]


# ---------------------------------------------------------------- budget and schema


def test_step_budget_stops_before_a_retry_and_leaves_the_row_unaccepted() -> None:
    calls = {"n": 0}

    def row_reader(raster, box, profiles):
        calls["n"] += 1
        return [("psm7", "LDL Cholesterol 131 mg/dL <100", 95.0)]

    outcome = _run(
        [_candidate(raw_unit="zzzz")],
        budget=Budget(max_steps=2, max_seconds=30),
        row_reader=row_reader,
    )
    assert calls["n"] == 0
    assert outcome.result.candidates[0].raw_unit == "zzzz"
    assert outcome.trace["stop_reason"] == "budget_steps"
    _assert_unaccepted(outcome)
    assert outcome.trace["checks"][0]["retry_failures"] == 1


def test_time_budget_stops_before_a_retry() -> None:
    ticks = iter((0.0, 50.0))

    def clock() -> float:
        try:
            return next(ticks)
        except StopIteration:
            return 50.0

    outcome = _run(
        [_candidate(raw_unit="zzzz")],
        budget=Budget(max_steps=12, max_seconds=5),
        clock=clock,
    )
    assert outcome.trace["stop_reason"] == "budget_time"
    assert outcome.result.candidates[0].raw_unit == "zzzz"
    _assert_unaccepted(outcome)


def test_schema_check_rejects_a_broken_payload_and_a_real_run_passes() -> None:
    outcome = _run([_candidate()])
    assert outcome.trace["checks"][-1]["schema"] == "pass"
    payload = json.loads(serialize_candidate_extraction_result(outcome.result))
    del payload["candidates"][0]["raw_analyte_name"]
    broken = json.dumps(payload).encode()
    assert schema_check(broken) == "fail"
    assert schema_check(serialize_candidate_extraction_result(outcome.result)) == "pass"


# ---------------------------------------------------------------- never accept, flags, trace


def test_agent_never_accepts_even_when_a_tool_marks_a_row_accepted() -> None:
    outcome = _run([
        _candidate(
            model_identifier="pdf-text-layer",
            lifecycle_status="ACCEPTED",
            routing_status="STANDARD_REVIEW",
            field_confidences={"analyte": 0.99, "value": 0.99, "unit": 0.99, "region": 0.99},
        )
    ], inspection=NATIVE)
    _assert_unaccepted(outcome)
    assert outcome.trace["rows_revised"] == 0
    assert outcome.trace["stop_reason"] == "checks_passed"


def test_text_layer_unit_spelling_is_not_rewritten() -> None:
    outcome = _run(
        [_candidate(
            model_identifier="pdf-text-layer",
            raw_unit="mg/dl",
            field_confidences={"analyte": 0.99, "value": 0.99, "unit": 0.99, "region": 0.99},
        )],
        inspection=NATIVE,
    )
    assert outcome.result.candidates[0].raw_unit == "mg/dl"
    note = row_check_note(outcome.trace, outcome.result.candidates[0].candidate_id) or ""
    assert "text layer" in note.casefold()
    _assert_unaccepted(outcome)


def test_duplicate_and_column_shift_are_flagged_not_accepted() -> None:
    outcome = _run([
        _candidate(raw_analyte_name="Glucose", raw_value="104", raw_unit="mg/dL", reference_interval="70-99",
                   bounding_box=(0.10, 0.30, 0.80, 0.36)),
        _candidate(raw_analyte_name="Glucose", raw_value="105", raw_unit="mg/dL", reference_interval="70-99",
                   bounding_box=(0.10, 0.40, 0.80, 0.46)),
        _candidate(raw_analyte_name="LDL Cholesterol", raw_value="131", raw_unit="mg/dL", reference_interval="<100",
                   bounding_box=(0.55, 0.50, 0.95, 0.56)),
    ])
    notes = [row_check_note(outcome.trace, candidate.candidate_id) or "" for candidate in outcome.result.candidates]
    assert sum("same catalog test" in note for note in notes) == 2
    assert any("does not line up" in note for note in notes)
    _assert_unaccepted(outcome)
    assert outcome.trace["stop_reason"] == "checks_passed"


def test_trace_json_records_plan_steps_checks_retries_and_stop_reason() -> None:
    outcome = _run([_candidate(raw_unit="mg/dl")])
    trace = outcome.trace
    for key in (
        "plan", "steps", "checks", "retries", "stop_reason", "report_id",
        "extraction_job_id", "never_auto_accept", "budget", "rows_revised",
    ):
        assert key in trace
    assert trace["report_id"] == str(outcome.result.report_id)
    assert trace["extraction_job_id"] == str(outcome.result.extraction_job_id)
    assert any(step["tool"] == "validate" for step in trace["steps"])
    assert trace["retries"]
    parsed = json.loads(trace_json(trace))
    assert parsed["stop_reason"] == trace["stop_reason"]
    assert find_interpretive_language(format_trace_summary(trace)) == []
    assert find_interpretive_language(agent_activity_line("harbor.pdf", trace)) == []
    assert find_interpretive_language(trace_json(trace)) == []
    note = row_check_note(trace, outcome.result.candidates[0].candidate_id) or ""
    assert find_interpretive_language(note) == []
    assert "not accepted" in note


def test_retry_model_label_has_no_interpretive_language() -> None:
    text = describe_candidate_reliability(
        AGENT_RETRY_MODEL,
        {"analyte": 0.9, "value": 0.9, "unit": 0.9, "region": 0.9},
    )
    assert "OCR, row retry" in text
    assert find_interpretive_language(text) == []


# ---------------------------------------------------------------- real files


def _png_result_page() -> bytes:
    page = Image.new("RGB", (1200, 300), "white")
    ImageDraw.Draw(page).text(
        (60, 80), "GLUCOSE 98 mg/dL", fill="black", font=ImageFont.load_default(size=48)
    )
    output = BytesIO()
    page.save(output, format="PNG")
    return output.getvalue()


def test_clean_page_is_not_rewritten_and_is_not_accepted() -> None:
    data = _png_result_page()
    base = extract_document_ocr_line_candidates(
        source_bytes=data, mime_type="image/png", report_id=uuid4(),
        extraction_job_id=uuid4(), extracted_at=NOW,
    )
    outcome = run_extraction_agent(
        source_bytes=data, mime_type="image/png", report_id=uuid4(),
        extraction_job_id=uuid4(), extracted_at=NOW,
    )
    base_rows = [
        (c.raw_analyte_name, c.raw_value, c.raw_unit)
        for c in base.candidates if is_result_like(c)
    ]
    agent_rows = [
        (c.raw_analyte_name, c.raw_value, c.raw_unit)
        for c in outcome.result.candidates if is_result_like(c)
    ]
    assert agent_rows == base_rows
    assert base_rows == [("GLUCOSE", "98", "mg/dL")]
    _assert_unaccepted(outcome)
    assert outcome.trace["plan"][0] in {"preprocess_scan", "preprocess_photo"}
    assert find_interpretive_language(format_trace_summary(outcome.trace)) == []


def test_native_sample_text_layer_rows_match_the_reader_without_the_agent() -> None:
    data = (ROOT / "samples" / "harbor_reference_2026-02-10.pdf").read_bytes()
    kwargs = dict(source_bytes=data, mime_type="application/pdf", extracted_at=NOW)
    base = extract_document_ocr_line_candidates(report_id=uuid4(), extraction_job_id=uuid4(), **kwargs)
    outcome = run_extraction_agent(report_id=uuid4(), extraction_job_id=uuid4(), **kwargs)

    def fields(result):
        return sorted(
            (c.raw_analyte_name, c.raw_value, c.raw_unit, c.reference_interval)
            for c in result.candidates
            if c.model_identifier == "pdf-text-layer" and is_result_like(c)
        )

    assert fields(outcome.result) == fields(base)
    assert {row[1] for row in fields(base)} == {"104", "6.1", "131"}
    _assert_unaccepted(outcome)
    assert outcome.trace["plan"][0] == "read_text_layer"
    assert outcome.trace["stop_reason"] == "checks_passed"
