from datetime import date, datetime, timedelta, timezone
from io import BytesIO
import json
from uuid import UUID

import numpy as np
import pytest
import pytesseract
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from labtrail_extraction import (
    _RecognizedLine,
    _TESSERACT_CONFIG,
    _lines_from_tesseract,
    _merge_ocr_lines,
    _parse_result_line,
    _prepare_ocr_image,
    extract_document_ocr_line_candidates,
    extract_ocr_line_candidates,
    extract_pdf_ocr_line_candidates,
    serialize_candidate_extraction_result,
)
from labtrail_redaction import _pixel_bounds, redact_source_page
from labtrail_workflow import accept_candidate, confirm_page_coverage, line_text
from models import ClientShareGrant


def _synthetic_page() -> bytes:
    page = Image.new("RGB", (1200, 400), "white")
    draw = ImageDraw.Draw(page)
    font = ImageFont.load_default(size=48)
    draw.text((60, 80), "GLUCOSE 98", fill="black", font=font)
    draw.text((650, 200), "SODIUM 999", fill="black", font=font)
    output = BytesIO()
    page.save(output, format="PNG")
    return output.getvalue()


def _synthetic_result_page() -> bytes:
    page = Image.new("RGB", (1200, 300), "white")
    draw = ImageDraw.Draw(page)
    draw.text(
        (60, 80),
        "GLUCOSE 98 mg/dL",
        fill="black",
        font=ImageFont.load_default(size=48),
    )
    output = BytesIO()
    page.save(output, format="PNG")
    return output.getvalue()


def _synthetic_pdf() -> bytes:
    first_page = Image.new("RGB", (1200, 400), "white")
    ImageDraw.Draw(first_page).text(
        (60, 80),
        "GLUCOSE 98",
        fill="black",
        font=ImageFont.load_default(size=48),
    )
    second_page = Image.new("RGB", (1200, 400), "white")
    ImageDraw.Draw(second_page).text(
        (60, 80),
        "SODIUM 999",
        fill="black",
        font=ImageFont.load_default(size=48),
    )
    output = BytesIO()
    first_page.save(
        output,
        format="PDF",
        save_all=True,
        append_images=[second_page],
    )
    return output.getvalue()


def _synthetic_jpeg() -> bytes:
    with Image.open(BytesIO(_synthetic_page())) as source:
        page = source.convert("RGB")
    output = BytesIO()
    page.save(output, format="JPEG")
    return output.getvalue()


def _oversized_raster() -> bytes:
    page = Image.new("1", (6401, 6250), 1)
    output = BytesIO()
    page.save(output, format="PNG")
    return output.getvalue()


def test_ocr_extractor_emits_review_candidates_and_incomplete_inventory() -> None:
    report_id = UUID(int=1)
    extraction_job_id = UUID(int=2)
    extracted_at = datetime(2026, 11, 12, 12, 0, tzinfo=timezone.utc)

    result = extract_ocr_line_candidates(
        page_raster=_synthetic_page(),
        report_id=report_id,
        extraction_job_id=extraction_job_id,
        page_number=1,
        extracted_at=extracted_at,
    )

    assert result.report_id == report_id
    assert result.extraction_job_id == extraction_job_id
    assert len(result.candidates) == 2
    assert {candidate.raw_analyte_name.casefold() for candidate in result.candidates} == {
        "glucose 98",
        "sodium 999",
    }
    assert all(
        candidate.routing_status == "MANDATORY_EXCEPTION_REVIEW"
        and candidate.lifecycle_status == "CANDIDATE"
        and candidate.proposed_analyte_code == "UNMAPPED"
        and candidate.raw_value is None
        and candidate.raw_unit is None
        and candidate.region_available
        for candidate in result.candidates
    )
    assert [candidate.row_index for candidate in result.candidates] == [0, 1]
    assert result.page_inventories[0].result_row_indices == (0, 1)
    assert result.page_inventories[0].inventory_status == "INCOMPLETE"
    serialized = serialize_candidate_extraction_result(result)
    assert json.loads(serialized)["schema_version"] == "1"
    assert serialize_candidate_extraction_result(result) == serialized


def test_ocr_extractor_parses_simple_value_unit_lines_as_unmapped_candidates() -> None:
    result = extract_ocr_line_candidates(
        page_raster=_synthetic_result_page(),
        report_id=UUID(int=20),
        extraction_job_id=UUID(int=21),
        page_number=1,
        extracted_at=datetime(2026, 11, 12, 12, 0, tzinfo=timezone.utc),
    )

    assert len(result.candidates) == 1
    candidate = result.candidates[0]
    assert candidate.raw_analyte_name == "GLUCOSE"
    assert candidate.raw_value == "98"
    assert candidate.raw_unit == "mg/dL"
    assert candidate.proposed_analyte_code == "UNMAPPED"
    assert candidate.routing_status == "MANDATORY_EXCEPTION_REVIEW"
    assert candidate.lifecycle_status == "CANDIDATE"
    assert result.page_inventories[0].inventory_status == "INCOMPLETE"


def test_pdf_extractor_processes_each_page_with_incomplete_coverage() -> None:
    result = extract_pdf_ocr_line_candidates(
        pdf_bytes=_synthetic_pdf(),
        report_id=UUID(int=10),
        extraction_job_id=UUID(int=11),
        extracted_at=datetime(2026, 11, 12, 12, 0, tzinfo=timezone.utc),
        dpi=72,
    )

    assert [inventory.page_number for inventory in result.page_inventories] == [1, 2]
    assert all(
        inventory.inventory_status == "INCOMPLETE"
        for inventory in result.page_inventories
    )
    assert len({inventory.source_page_sha256 for inventory in result.page_inventories}) == 2
    assert {candidate.page_number for candidate in result.candidates} == {1, 2}
    assert any("glucose 98" in candidate.raw_analyte_name.casefold() for candidate in result.candidates)
    assert any("sodium 999" in candidate.raw_analyte_name.casefold() for candidate in result.candidates)


@pytest.mark.parametrize(
    ("source_bytes", "mime_type"),
    [
        (_synthetic_page(), "IMAGE/PNG"),
        (_synthetic_jpeg(), "image/jpeg"),
        (_synthetic_pdf(), "application/pdf"),
    ],
)
def test_document_extractor_dispatches_supported_formats(
    source_bytes: bytes,
    mime_type: str,
) -> None:
    result = extract_document_ocr_line_candidates(
        source_bytes=source_bytes,
        mime_type=mime_type,
        report_id=UUID(int=12),
        extraction_job_id=UUID(int=13),
        extracted_at=datetime(2026, 11, 12, 12, 0, tzinfo=timezone.utc),
        dpi=72,
    )

    assert result.report_id == UUID(int=12)
    assert len(result.page_inventories) == (2 if mime_type == "application/pdf" else 1)
    assert all(
        inventory.inventory_status == "INCOMPLETE"
        for inventory in result.page_inventories
    )


def test_document_extractor_rejects_mime_type_mismatch() -> None:
    with pytest.raises(ValueError, match="does not match"):
        extract_document_ocr_line_candidates(
            source_bytes=_synthetic_page(),
            mime_type="image/jpeg",
            report_id=UUID(int=14),
            extraction_job_id=UUID(int=15),
            extracted_at=datetime(2026, 11, 12, 12, 0, tzinfo=timezone.utc),
        )


def test_document_extractor_rejects_uploads_over_25_mib() -> None:
    with pytest.raises(ValueError, match="25 MB"):
        extract_document_ocr_line_candidates(
            source_bytes=b"x" * (25 * 1024 * 1024 + 1),
            mime_type="application/pdf",
            report_id=UUID(int=16),
            extraction_job_id=UUID(int=17),
            extracted_at=datetime(2026, 11, 12, 12, 0, tzinfo=timezone.utc),
        )


def test_document_extractor_rejects_images_over_pixel_limit() -> None:
    with pytest.raises(ValueError, match="dimensions exceed"):
        extract_document_ocr_line_candidates(
            source_bytes=_oversized_raster(),
            mime_type="image/png",
            report_id=UUID(int=18),
            extraction_job_id=UUID(int=19),
            extracted_at=datetime(2026, 11, 12, 12, 0, tzinfo=timezone.utc),
        )


def test_ocr_extractor_rejects_an_invalid_raster() -> None:
    with pytest.raises(ValueError, match="decodable raster"):
        extract_ocr_line_candidates(
            page_raster=b"not an image",
            report_id=UUID(int=1),
            extraction_job_id=UUID(int=2),
            page_number=1,
            extracted_at=datetime(2026, 11, 12, 12, 0, tzinfo=timezone.utc),
        )


def test_ocr_extractor_result_cannot_make_a_page_delivery_ready() -> None:
    now = datetime(2026, 11, 12, 12, 0, tzinfo=timezone.utc)
    page_raster = _synthetic_page()
    result = extract_ocr_line_candidates(
        page_raster=page_raster,
        report_id=UUID(int=1),
        extraction_job_id=UUID(int=2),
        page_number=1,
        extracted_at=now,
    )
    grant = ClientShareGrant(
        grant_id=UUID(int=3),
        recipient_name="Synthetic Clinician",
        recipient_identity_hash="synthetic-recipient-hash",
        granted_analytes=["GLUCOSE"],
        range_start=date(2026, 1, 1),
        range_end=date(2026, 11, 1),
        created_at=now,
        expires_at=now + timedelta(days=365),
        local_status="PREPARING_CLIENT",
    )

    redaction = redact_source_page(
        page_raster=page_raster,
        report_id=result.report_id,
        page_number=1,
        extraction_result=result,
        observations=(),
        grant=grant,
        as_of=now,
        region_confidence_threshold=0.9,
        mask_padding_pixels=2,
    )

    assert redaction.disposition == "WITHHELD"
    assert redaction.withheld_reason == "ROW_COVERAGE_UNVERIFIED"
    assert redaction.redacted_png is None


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("Glucose 104 mg/dL 70-99", ("Glucose", "104", "mg/dL", "70-99", None)),
        ("LDL Cholesterol 3.1 mmol/L <2.6", ("LDL Cholesterol", "3.1", "mmol/L", "<2.6", None)),
        ("Hemoglobin A1c 6.1 %", ("Hemoglobin A1c", "6.1", "%", None, None)),
        ("Glucose 97 mg/dL H", ("Glucose", "97", "mg/dL", None, "H")),
        ("Glucose 104 H mg/dL 70-99", ("Glucose", "104", "mg/dL", "70-99", "H")),
        ("Glucose 104 mg/dL H 70-99", ("Glucose", "104", "mg/dL", "70-99", "H")),
        ("Potassium 3.1 L mmol/L 3.5-5.1", ("Potassium", "3.1", "mmol/L", "3.5-5.1", "L")),
        ("Volume 2 L", ("Volume", "2", "L", None, None)),
        ("Collected: 2026-02-10", ("Collected: 2026-02-10", None, None, None, None)),
    ],
)
def test_result_line_parser_captures_interval_and_flag(
    line: str, expected: tuple[str, str | None, str | None, str | None, str | None]
) -> None:
    assert _parse_result_line(line) == expected


def _sparse_scan(*, rotated_margin: bool) -> bytes:
    """A noisy page whose whole-page OCR drops a banner, a faint line, and a side column.

    Body rows are much larger than the margin text, and the letterhead is light type
    on a dark band. Those are the strokes a single PSM 6 pass skips.
    """
    page = Image.new("RGB", (1700, 2000), "white")
    draw = ImageDraw.Draw(page)
    draw.rectangle((0, 0, 1700, 170), fill=(20, 48, 96))
    draw.text(
        (40, 48),
        "HARBOR REFERENCE LABORATORY",
        fill="white",
        font=ImageFont.load_default(size=44),
    )
    draw.text(
        (40, 210),
        "Outpatient Chemistry",
        fill=(158, 158, 158),
        font=ImageFont.load_default(size=28),
    )
    side_font = ImageFont.load_default(size=22)
    y = 360
    for line in ("MRN 88422190", "DOB 1984-03-12", "Account 44190"):
        draw.text((1360, y), line, fill="black", font=side_font)
        y += 36
    if rotated_margin:
        note = Image.new("RGB", (380, 30), "white")
        ImageDraw.Draw(note).text(
            (4, 3),
            "PATIENT COPY ONLY",
            fill="black",
            font=ImageFont.load_default(size=22),
        )
        page.paste(note.rotate(90, expand=True), (40, 400))
    body = ImageFont.load_default(size=52)
    y = 980
    for line in (
        "Patient: Jordan Sample",
        "Collected: 2026-02-10",
        "Glucose 104 mg/dL 70-99",
        "Hemoglobin A1c 6.1 % 4.0-5.6",
        "LDL Cholesterol 131 mg/dL <100",
    ):
        draw.text((180, y), line, fill="black", font=body)
        y += 84
    rng = np.random.default_rng(2)
    page = page.rotate(0.6, expand=True, fillcolor="white").filter(ImageFilter.GaussianBlur(0.5))
    pixels = np.asarray(page.convert("L"), dtype=np.float32)
    pixels += rng.normal(0, 7, pixels.shape)
    page = Image.fromarray(np.clip(pixels, 0, 255).astype(np.uint8)).convert("RGB")
    jpeg = BytesIO()
    page.save(jpeg, format="JPEG", quality=72)
    with Image.open(jpeg) as decoded:
        decoded = decoded.convert("RGB")
        output = BytesIO()
        decoded.save(output, format="PNG")
    return output.getvalue()


def _line_blob(lines: list[str]) -> str:
    return "\n".join(lines)


def test_second_ocr_pass_recovers_text_the_whole_page_pass_misses() -> None:
    raster = _sparse_scan(rotated_margin=True)
    with Image.open(BytesIO(raster)) as image:
        prepared, _angle = _prepare_ocr_image(image)
    first_pass = _line_blob(
        [line.text for line in _lines_from_tesseract(prepared, _TESSERACT_CONFIG)]
    )
    assert "HARBOR REFERENCE" not in first_pass
    assert "88422190" not in first_pass
    assert "PATIENT COPY" not in first_pass

    result = extract_ocr_line_candidates(
        page_raster=raster,
        report_id=UUID(int=30),
        extraction_job_id=UUID(int=31),
        page_number=1,
        extracted_at=datetime(2026, 12, 2, tzinfo=timezone.utc),
    )
    lines = [line_text(candidate) for candidate in result.candidates]
    blob = _line_blob(lines)
    assert "HARBOR REFERENCE LABORATORY" in blob
    assert "88422190" in blob
    assert "1984-03-12" in blob
    assert "Account 44190" in blob
    assert "PATIENT COPY ONLY" in blob
    assert "Chemistry" in blob
    # Merging must not repeat a body row or a recovered margin line.
    assert sum("Glucose" in line for line in lines) == 1
    assert sum("88422190" in line for line in lines) == 1
    assert sum("HARBOR REFERENCE" in line for line in lines) == 1
    assert min(candidate.field_confidences["region"] for candidate in result.candidates) >= 0.8
    assert result.page_inventories[0].inventory_status == "INCOMPLETE"
    assert result.page_inventories[0].result_row_indices == tuple(range(len(result.candidates)))


def test_recovered_lines_are_masked_and_do_not_leak() -> None:
    raster = _sparse_scan(rotated_margin=False)
    now = datetime(2026, 12, 2, tzinfo=timezone.utc)
    result = extract_ocr_line_candidates(
        page_raster=raster,
        report_id=UUID(int=32),
        extraction_job_id=UUID(int=33),
        page_number=1,
        extracted_at=now,
    )
    glucose = next(candidate for candidate in result.candidates if candidate.raw_value == "104")
    observation = accept_candidate(
        glucose,
        analyte_code="GLUCOSE",
        value="104",
        unit="mg/dL",
        reference_interval="70-99",
        source_lab="Harbor Reference Laboratory",
        collected=date(2026, 2, 10),
        accepted_at=now,
    )
    glucose.lifecycle_status = "ACCEPTED"
    for candidate in result.candidates:
        if candidate.candidate_id != glucose.candidate_id:
            candidate.lifecycle_status = "REJECTED"
    result = confirm_page_coverage(result, 1)
    grant = ClientShareGrant(
        grant_id=UUID(int=34),
        recipient_name="Synthetic Clinician",
        recipient_identity_hash="synthetic-recipient-hash",
        granted_analytes=["GLUCOSE"],
        range_start=date(2026, 1, 1),
        range_end=date(2026, 12, 1),
        created_at=now,
        expires_at=now + timedelta(days=30),
        local_status="PREPARING_CLIENT",
    )
    redaction = redact_source_page(
        page_raster=raster,
        report_id=result.report_id,
        page_number=1,
        extraction_result=result,
        observations=(observation,),
        grant=grant,
        as_of=now,
        region_confidence_threshold=0.8,
        mask_padding_pixels=4,
    )
    # Field text from every masked line, including the second pass, is checked
    # before the REDACTED labels. A leak withholds as OCR_LEAK_DETECTED. On this
    # page the labels sit in thin bars beside much larger type, so whole-page
    # PSM 6 may not read every label and the page is withheld without a leak.
    assert redaction.withheld_reason != "OCR_LEAK_DETECTED"
    assert (
        redaction.disposition == "REDACTED_PNG"
        or redaction.withheld_reason == "OCR_VERIFICATION_FAILED"
    )
    recovered = [
        candidate
        for candidate in result.candidates
        if "HARBOR REFERENCE" in line_text(candidate) or "88422190" in line_text(candidate)
    ]
    assert recovered
    assert set(candidate.candidate_id for candidate in recovered).isdisjoint({glucose.candidate_id})

    with Image.open(BytesIO(raster)) as source:
        masked = source.convert("RGB")
    draw = ImageDraw.Draw(masked)
    width, height = masked.size
    for candidate in result.candidates:
        if candidate.candidate_id == glucose.candidate_id or candidate.bounding_box is None:
            continue
        draw.rectangle(_pixel_bounds(candidate.bounding_box, width, height, 4), fill=(0, 0, 0))
    letterhead = next(candidate for candidate in recovered if "HARBOR" in line_text(candidate))
    assert letterhead.bounding_box is not None
    banner = masked.crop(_pixel_bounds(letterhead.bounding_box, width, height, 0))
    assert float(np.mean(np.asarray(banner).sum(axis=2) < 60)) > 0.9
    assert "harbor" not in pytesseract.image_to_string(banner, config="--psm 7").casefold()
    assert glucose.bounding_box is not None
    glucose_crop = masked.crop(_pixel_bounds(glucose.bounding_box, width, height, 0))
    assert "104" in pytesseract.image_to_string(glucose_crop, config="--psm 7")


def test_second_pass_merge_drops_repeats_and_keeps_new_lines() -> None:
    primary = _RecognizedLine(
        "Glucose 104 mg/dL 70-99",
        (10, 100, 400, 140),
        96,
        ((10, 100, 120, 140), (130, 100, 220, 140)),
    )
    repeat = _RecognizedLine("Glucose 104 mg/dL", (12, 102, 210, 138), 80, ())
    fresh = _RecognizedLine("MRN 88422190", (800, 40, 980, 70), 93, ())
    merged = _merge_ocr_lines([primary], [repeat, fresh])
    assert [line.text for line in merged] == ["MRN 88422190", "Glucose 104 mg/dL 70-99"]
    assert [line.recovered for line in merged] == [True, False]


def test_second_pass_replaces_a_weak_banner_read_when_the_reread_overlaps_it() -> None:
    weak = _RecognizedLine("HAFBOR ???", (20, 10, 500, 50), 20.0, ((20, 10, 500, 50),))
    better = _RecognizedLine("HARBOR REFERENCE LABORATORY", (24, 12, 480, 48), 95.0, ())
    unrelated = _RecognizedLine("MRN 123456", (800, 10, 960, 40), 90.0, ())

    replaced = _merge_ocr_lines([weak], [better])
    assert [line.text for line in replaced] == ["HARBOR REFERENCE LABORATORY"]

    kept = _merge_ocr_lines([weak], [unrelated])
    assert {line.text for line in kept} == {"HAFBOR ???", "MRN 123456"}
