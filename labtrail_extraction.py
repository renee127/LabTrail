"""Conservative local OCR-line extraction prototype for LabTrail."""

import json
import math
import re
from collections import defaultdict
from dataclasses import asdict, dataclass, replace
from datetime import datetime
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from typing import Literal, TypedDict, cast
from uuid import UUID, uuid4

import numpy as np
import pypdfium2 as pdfium
import pytesseract
from PIL import Image, ImageFilter, ImageOps, UnidentifiedImageError
from pytesseract import Output
from jsonschema import Draft202012Validator, FormatChecker
from jsonschema.exceptions import ValidationError

from labtrail_redaction import MAX_RASTER_PIXELS, rasterize_pdf_page
from models import (
    CandidateExtraction,
    CandidateExtractionResult,
    ExtractionPageInventory,
)


_TESSERACT_CONFIG = "--psm 6"
# Whole-page PSM 6 keeps one text block and drops ink outside it: banner
# letterheads, small side columns, rotated margin notes, and low-contrast type.
# A second pass re-reads that ink from crops (single-line and block segmentation,
# local contrast, rotation for tall strips) and appends lines that are not
# already covered.
_RECOVERY_MIN_WORD_CONFIDENCE = 40.0
_RECOVERY_MIN_LINE_CONFIDENCE = 70.0
_RECOVERY_MIN_ALNUM = 3
_RECOVERY_MAX_REGIONS = 8
_RECOVERY_INK_DELTA = 18
_RECOVERY_INK_BLUR = 3.0
# Low-resolution rasters (phone photos, ~100 dpi scans) are upscaled before OCR;
# Tesseract misreads ~11 pt text below ~130 dpi. Sharper rasters are left alone
# because resampling them softens glyphs and causes new misreads (A1c -> Aic).
_UPSCALE_BELOW_WIDTH = 1100
_OCR_TARGET_WIDTH = 2200
_MAX_DESKEW_DEGREES = 5.0
# Background brightness spread (5th-95th percentile) above which lighting is
# treated as uneven and flattened before OCR.
_UNEVEN_LIGHTING_SPREAD = 20.0
_MAX_UPLOAD_BYTES = 25 * 1024 * 1024
# A PDF page with at least this many embedded characters is read from its text
# layer, which is exact, instead of relying on OCR alone.
_TEXT_LAYER_MIN_CHARS = 20
_TEXT_LAYER_MODEL = "pdf-text-layer"
OCR_LINE_MODEL = "tesseract-ocr-line"
OCR_SECOND_PASS_MODEL = "tesseract-ocr-second-pass"
_TEXT_LAYER_CONFIDENCE = 0.99
# OCR lines mostly covered by text-layer lines are duplicates and are dropped;
# the rest (text drawn as images, such as logos or letterheads) are kept so
# every visible line stays in the inventory and can be masked.
_OCR_DUPLICATE_OVERLAP = 0.3
# Side-by-side header fields ("Mr. Jordan Sample      Registered on : ...") can
# share a baseline and come out of the text layer as one line. Split at a wide gap
# only when the text after it starts like a "Label :" field, so table rows
# ("TOTAL CHOLESTEROL    180    mg/dl") are never split.
_FIELD_GAP_HEIGHTS = 2.5
_FIELD_LABEL_START = re.compile(r"^[A-Za-z][A-Za-z .'/()#-]{0,30}?\s*:")
_RESULT_LINE_PATTERN = re.compile(
    r"^(?P<analyte>.+?)\s+"
    r"(?P<value>(?:[<>≤≥]\s*)?[+-]?\d+(?:[.,]\d+)?(?:[eE][+-]?\d+)?)"
    r"(?:\s+(?P<flag>HH|LL|H|L|A|\*))?\s+"
    r"(?P<unit>[A-Za-zµμ%][A-Za-z0-9µμ%./^*+-]*)(?:\s+(?P<rest>.*))?$"
)
_TRAILING_FLAG_PATTERN = re.compile(r"^(?P<flag>HH|LL|H|L|A|\*)(?:\s+|$)")
_REFERENCE_INTERVAL_PATTERN = re.compile(
    r"^(?P<interval>\d+(?:\.\d+)?\s*[-–]\s*\d+(?:\.\d+)?|[<>≤≥]\s*\d+(?:\.\d+)?)(?:\s|$)"
)
_RESULT_SCHEMA = json.loads(
    (Path(__file__).with_name("schemas") / "candidate_extraction_result_schema_v1.json")
    .read_text(encoding="utf-8")
)
_RESULT_VALIDATOR = Draft202012Validator(
    _RESULT_SCHEMA,
    format_checker=FormatChecker(),
)


class _CandidatePayload(TypedDict):
    candidate_id: str
    report_id: str
    extraction_job_id: str
    row_index: int
    raw_analyte_name: str
    proposed_analyte_code: str
    raw_value: str | None
    raw_unit: str | None
    reference_interval: str | None
    method_note: str | None
    specimen_type: str | None
    abnormal_flag: str | None
    page_number: int
    bounding_box: list[float] | None
    region_available: bool
    field_confidences: dict[str, float]
    model_identifier: str
    model_version: str
    prompt_hash: str
    extracted_at: str
    routing_status: Literal["STANDARD_REVIEW", "MANDATORY_EXCEPTION_REVIEW"]
    lifecycle_status: Literal[
        "CANDIDATE",
        "ACCEPTED",
        "REJECTED",
        "RETRACTED_BY_PATIENT",
    ]


class _PageInventoryPayload(TypedDict):
    page_number: int
    source_page_sha256: str
    result_row_indices: list[int]
    inventory_status: Literal["COMPLETE", "INCOMPLETE"]


class _ResultPayload(TypedDict):
    schema_version: Literal["1"]
    report_id: str
    extraction_job_id: str
    candidates: list[_CandidatePayload]
    page_inventories: list[_PageInventoryPayload]


def serialize_candidate_extraction_result(
    result: CandidateExtractionResult,
) -> bytes:
    """Serialize a validated extraction result as deterministic UTF-8 JSON."""
    if not isinstance(result, CandidateExtractionResult):
        raise ValueError("A validated candidate extraction result is required.")

    def encode_value(value: object) -> str:
        if isinstance(value, UUID):
            return str(value)
        if isinstance(value, datetime):
            return value.isoformat()
        raise TypeError(
            f"Unsupported extraction result value: {type(value).__name__}"
        )

    return json.dumps(
        asdict(result),
        default=encode_value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def parse_candidate_extraction_result(payload: bytes) -> CandidateExtractionResult:
    """Validate and parse a Z4 extraction-result JSON response."""
    if not isinstance(payload, bytes) or not payload:
        raise ValueError("Candidate extraction response must be non-empty bytes.")
    try:
        raw_result = json.loads(payload)
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise ValueError("Candidate extraction response is not valid UTF-8 JSON.") from error

    try:
        _RESULT_VALIDATOR.validate(raw_result)
    except ValidationError as error:
        raise ValueError("Candidate extraction response failed schema validation.") from error

    result = cast(_ResultPayload, raw_result)
    candidates = tuple(
        CandidateExtraction(
            candidate_id=UUID(candidate["candidate_id"]),
            report_id=UUID(candidate["report_id"]),
            extraction_job_id=UUID(candidate["extraction_job_id"]),
            row_index=candidate["row_index"],
            raw_analyte_name=candidate["raw_analyte_name"],
            proposed_analyte_code=candidate["proposed_analyte_code"],
            raw_value=candidate["raw_value"],
            raw_unit=candidate["raw_unit"],
            reference_interval=candidate["reference_interval"],
            method_note=candidate["method_note"],
            specimen_type=candidate["specimen_type"],
            abnormal_flag=candidate["abnormal_flag"],
            page_number=candidate["page_number"],
            bounding_box=_parse_bounding_box(candidate["bounding_box"]),
            region_available=candidate["region_available"],
            field_confidences=candidate["field_confidences"],
            model_identifier=candidate["model_identifier"],
            model_version=candidate["model_version"],
            prompt_hash=candidate["prompt_hash"],
            extracted_at=datetime.fromisoformat(candidate["extracted_at"]),
            routing_status=candidate["routing_status"],
            lifecycle_status=candidate["lifecycle_status"],
        )
        for candidate in result["candidates"]
    )
    page_inventories = tuple(
        ExtractionPageInventory(
            page_number=inventory["page_number"],
            source_page_sha256=inventory["source_page_sha256"],
            result_row_indices=tuple(inventory["result_row_indices"]),
            inventory_status=inventory["inventory_status"],
        )
        for inventory in result["page_inventories"]
    )
    return CandidateExtractionResult(
        report_id=UUID(result["report_id"]),
        extraction_job_id=UUID(result["extraction_job_id"]),
        candidates=candidates,
        page_inventories=page_inventories,
        schema_version=result["schema_version"],
    )


def _parse_bounding_box(
    value: list[float] | None,
) -> tuple[float, float, float, float] | None:
    if value is None:
        return None
    if len(value) != 4:
        raise ValueError("Candidate bounding box must contain four coordinates.")
    return (value[0], value[1], value[2], value[3])


def _validate_upload_bytes(source_bytes: bytes, description: str) -> None:
    if not isinstance(source_bytes, bytes) or not source_bytes:
        raise ValueError(f"{description} must be non-empty bytes.")
    if len(source_bytes) > _MAX_UPLOAD_BYTES:
        raise ValueError("Uploaded document exceeds the 25 MB size limit.")


def _parse_result_line(
    text: str,
) -> tuple[str, str | None, str | None, str | None, str | None]:
    """Split one OCR line into analyte, value, unit, reference interval, and lab flag.

    A high/low flag printed by the lab (H, L, HH, LL, A, *) may sit between the value
    and the unit or right after the unit; it is captured verbatim, never inferred.
    """
    match = _RESULT_LINE_PATTERN.fullmatch(text)
    if match is None:
        return text, None, None, None, None
    analyte = match.group("analyte").strip()
    if not analyte or not any(character.isalpha() for character in analyte):
        return text, None, None, None, None
    flag = match.group("flag")
    rest = match.group("rest") or ""
    trailing_flag = _TRAILING_FLAG_PATTERN.match(rest)
    if trailing_flag:
        flag = flag or trailing_flag.group("flag")
        rest = rest[trailing_flag.end():]
    interval_match = _REFERENCE_INTERVAL_PATTERN.match(rest)
    reference_interval = (
        interval_match.group("interval").replace(" ", "") if interval_match else None
    )
    return (
        analyte,
        match.group("value").replace(" ", ""),
        match.group("unit"),
        reference_interval,
        flag,
    )


def _estimate_skew_degrees(image: Image.Image) -> float:
    """Estimate text-line skew by maximizing the sharpness of the row profile."""
    small = image.convert("L")
    if small.width > 1000:
        small = small.resize((1000, max(1, round(small.height * 1000 / small.width))))
    ink = small.point(lambda value: 255 if value < 140 else 0)
    best_angle, best_score = 0.0, -1.0
    for angle in np.arange(-_MAX_DESKEW_DEGREES, _MAX_DESKEW_DEGREES + 0.01, 0.2):
        rows = np.asarray(ink.rotate(float(angle), fillcolor=0), dtype=np.float64).sum(axis=1)
        score = float(np.sum(np.diff(rows) ** 2))
        if score > best_score:
            best_angle, best_score = float(angle), score
    return best_angle if abs(best_angle) >= 0.3 else 0.0


def _flatten_illumination(image: Image.Image) -> Image.Image:
    """Remove uneven lighting by dividing by a heavily blurred background estimate.

    Phone photos are darker toward one side; Tesseract's global threshold then
    turns the dark side into speckle. Evenly lit pages are returned unchanged,
    because the median filter that follows would soften crisp digital text.
    """
    radius = max(15, image.width // 60)
    background = np.asarray(
        image.filter(ImageFilter.GaussianBlur(radius)), dtype=np.float32
    )
    low, high = np.percentile(background, [5, 95])
    if high - low < _UNEVEN_LIGHTING_SPREAD:
        return image
    pixels = np.asarray(image, dtype=np.float32)
    flattened = np.clip(pixels / np.maximum(background, 1.0) * 255.0, 0, 255)
    return Image.fromarray(flattened.astype(np.uint8)).filter(ImageFilter.MedianFilter(3))


def _prepare_ocr_image(image: Image.Image) -> tuple[Image.Image, float]:
    """Return a grayscale, contrast-stretched, upscaled, deskewed copy for OCR only.

    The source raster is never modified. The returned angle is the counter-clockwise
    rotation applied about the image center, so boxes can be mapped back.
    """
    prepared = ImageOps.autocontrast(image.convert("L"))
    if prepared.width < _UPSCALE_BELOW_WIDTH:
        scale = min(
            _OCR_TARGET_WIDTH / prepared.width,
            math.sqrt(MAX_RASTER_PIXELS / (prepared.width * prepared.height)),
        )
        if scale > 1.05:
            prepared = prepared.resize(
                (round(prepared.width * scale), round(prepared.height * scale)),
                Image.Resampling.LANCZOS,
            )
    prepared = _flatten_illumination(prepared)
    angle = _estimate_skew_degrees(prepared)
    if angle:
        prepared = prepared.rotate(angle, resample=Image.Resampling.BICUBIC, fillcolor=255)
    return prepared, angle


def _unrotate_box(
    box: tuple[int, int, int, int], angle: float, width: int, height: int
) -> tuple[float, float, float, float]:
    """Map a box from the deskewed OCR image back to the unrotated page, normalized."""
    left, top, right, bottom = box
    if angle:
        theta = math.radians(angle)
        cos_t, sin_t = math.cos(theta), math.sin(theta)
        cx, cy = width / 2, height / 2
        points = [
            (cx + (x - cx) * cos_t - (y - cy) * sin_t, cy + (x - cx) * sin_t + (y - cy) * cos_t)
            for x, y in ((left, top), (right, top), (left, bottom), (right, bottom))
        ]
        left = min(x for x, _ in points)
        right = max(x for x, _ in points)
        top = min(y for _, y in points)
        bottom = max(y for _, y in points)
    return (
        max(0.0, left / width),
        max(0.0, top / height),
        min(1.0, right / width),
        min(1.0, bottom / height),
    )


def _pdf_text_layer_lines(
    document: pdfium.PdfDocument, page_index: int
) -> list[tuple[str, tuple[float, float, float, float]]]:
    """Return (text, normalized box) per embedded text line, or [] if unusable.

    Rotated pages are skipped (OCR is used instead) so that boxes always line up
    with the rendered raster that redaction masks.
    """
    page = document[page_index]
    textpage = page.get_textpage()
    try:
        if page.get_rotation() % 360:
            return []
        left, bottom, right, top = page.get_cropbox()
        width, height = right - left, top - bottom
        if width <= 0 or height <= 0 or textpage.count_chars() < _TEXT_LAYER_MIN_CHARS:
            return []
        lines: list[tuple[str, tuple[float, float, float, float]]] = []
        # (character, box or None for whitespace) for the line being read
        line: list[tuple[str, tuple[float, float, float, float] | None]] = []

        def emit(segment: list[tuple[str, tuple[float, float, float, float] | None]]) -> None:
            text = re.sub(r"\s+", " ", "".join(ch for ch, _ in segment)).strip()
            boxes = [b for _, b in segment if b is not None]
            if not text or not boxes:
                return
            x0 = (min(b[0] for b in boxes) - left) / width
            x1 = (max(b[2] for b in boxes) - left) / width
            y0 = (top - max(b[3] for b in boxes)) / height
            y1 = (top - min(b[1] for b in boxes)) / height
            box = (max(0.0, x0), max(0.0, y0), min(1.0, x1), min(1.0, y1))
            if box[0] < box[2] and box[1] < box[3]:
                lines.append((text, box))

        def flush() -> None:
            inked = [(i, b) for i, (_, b) in enumerate(line) if b is not None]
            heights = sorted(b[3] - b[1] for _, b in inked)
            median = heights[len(heights) // 2] if heights else 0.0
            start = 0
            for (prev_i, prev_b), (next_i, next_b) in zip(inked, inked[1:]):
                gap = next_b[0] - prev_b[2]
                rest = "".join(ch for ch, _ in line[next_i:])
                if median and gap > _FIELD_GAP_HEIGHTS * median and _FIELD_LABEL_START.match(rest):
                    emit(line[start:next_i])
                    start = next_i
            emit(line[start:])
            line.clear()

        for index in range(textpage.count_chars()):
            character = textpage.get_text_range(index, 1)
            if character in "\r\n":
                flush()
                continue
            line.append((character, None if character.isspace() else textpage.get_charbox(index)))
        flush()
        return lines
    finally:
        textpage.close()
        page.close()


def _overlap_fraction(
    box: tuple[float, float, float, float],
    others: list[tuple[float, float, float, float]],
) -> float:
    """Share of an OCR line's width covered by text-layer lines on the same row.

    Measured along the row rather than by area, because OCR often merges two
    columns into one wide line whose box is mostly the empty gap between them.
    """
    width, height = box[2] - box[0], box[3] - box[1]
    if width <= 0 or height <= 0:
        return 1.0
    spans = sorted(
        (max(box[0], o[0]), min(box[2], o[2]))
        for o in others
        if min(box[3], o[3]) - max(box[1], o[1]) >= 0.5 * min(height, o[3] - o[1])
        and min(box[2], o[2]) > max(box[0], o[0])
    )
    covered, end = 0.0, box[0]
    for start, stop in spans:
        start = max(start, end)
        if stop > start:
            covered += stop - start
            end = stop
    return min(1.0, covered / width)


def _text_layer_candidate(
    text: str,
    box: tuple[float, float, float, float],
    *,
    report_id: UUID,
    extraction_job_id: UUID,
    page_number: int,
    extracted_at: datetime,
) -> CandidateExtraction:
    analyte_name, raw_value, raw_unit, reference_interval, abnormal_flag = _parse_result_line(text)
    confidence = _TEXT_LAYER_CONFIDENCE
    return CandidateExtraction(
        candidate_id=uuid4(),
        report_id=report_id,
        extraction_job_id=extraction_job_id,
        row_index=0,
        raw_analyte_name=analyte_name,
        proposed_analyte_code="UNMAPPED",
        raw_value=raw_value,
        raw_unit=raw_unit,
        reference_interval=reference_interval,
        method_note=None,
        specimen_type=None,
        abnormal_flag=abnormal_flag,
        page_number=page_number,
        bounding_box=box,
        region_available=True,
        field_confidences={
            "analyte": confidence,
            "value": confidence if raw_value is not None else 0.0,
            "unit": confidence if raw_unit is not None else 0.0,
            "region": confidence,
        },
        model_identifier=_TEXT_LAYER_MODEL,
        model_version=f"pdfium-{pdfium.PDFIUM_INFO.build}",
        prompt_hash=sha256(b"").hexdigest(),
        extracted_at=extracted_at,
        routing_status="MANDATORY_EXCEPTION_REVIEW",
        lifecycle_status="CANDIDATE",
    )


def extract_pdf_ocr_line_candidates(
    *,
    pdf_bytes: bytes,
    report_id: UUID,
    extraction_job_id: UUID,
    extracted_at: datetime,
    dpi: int = 150,
) -> CandidateExtractionResult:
    """Run the conservative OCR-line pass over every page in a PDF."""
    _validate_upload_bytes(pdf_bytes, "PDF source")
    if not isinstance(extracted_at, datetime) or extracted_at.utcoffset() is None:
        raise ValueError("Extraction timestamp must be timezone-aware.")
    if isinstance(dpi, bool) or not isinstance(dpi, int) or not 72 <= dpi <= 600:
        raise ValueError("Rasterization DPI must be an integer from 72 to 600.")

    document = None
    try:
        document = pdfium.PdfDocument(pdf_bytes)
        page_count = len(document)
        if page_count < 1:
            raise ValueError("PDF source must contain at least one page.")
        text_layers = [_pdf_text_layer_lines(document, i) for i in range(page_count)]
    except (pdfium.PdfiumError, OSError) as error:
        raise ValueError("PDF source could not be opened.") from error
    finally:
        if document is not None:
            document.close()

    page_results = []
    for page_number in range(1, page_count + 1):
        raster = rasterize_pdf_page(pdf_bytes, page_number, dpi=dpi)
        ocr_result = extract_ocr_line_candidates(
            page_raster=raster,
            report_id=report_id,
            extraction_job_id=extraction_job_id,
            page_number=page_number,
            extracted_at=extracted_at,
        )
        text_lines = text_layers[page_number - 1]
        if not text_lines:
            page_results.append(ocr_result)
            continue
        text_boxes = [box for _, box in text_lines]
        merged = [
            _text_layer_candidate(
                text, box, report_id=report_id, extraction_job_id=extraction_job_id,
                page_number=page_number, extracted_at=extracted_at,
            )
            for text, box in text_lines
        ] + [
            candidate
            for candidate in ocr_result.candidates
            if candidate.bounding_box is None
            or _overlap_fraction(candidate.bounding_box, text_boxes) < _OCR_DUPLICATE_OVERLAP
        ]
        merged.sort(key=lambda c: (c.bounding_box[1], c.bounding_box[0]) if c.bounding_box else (2.0, 0.0))
        candidates = tuple(replace(c, row_index=i) for i, c in enumerate(merged))
        page_results.append(
            CandidateExtractionResult(
                report_id=report_id,
                extraction_job_id=extraction_job_id,
                candidates=candidates,
                page_inventories=(
                    ExtractionPageInventory(
                        page_number=page_number,
                        source_page_sha256=sha256(raster).hexdigest(),
                        result_row_indices=tuple(range(len(candidates))),
                        inventory_status="INCOMPLETE",
                    ),
                ),
            )
        )
    return CandidateExtractionResult(
        report_id=report_id,
        extraction_job_id=extraction_job_id,
        candidates=tuple(
            candidate
            for page_result in page_results
            for candidate in page_result.candidates
        ),
        page_inventories=tuple(
            inventory
            for page_result in page_results
            for inventory in page_result.page_inventories
        ),
    )


def extract_document_ocr_line_candidates(
    *,
    source_bytes: bytes,
    mime_type: str,
    report_id: UUID,
    extraction_job_id: UUID,
    extracted_at: datetime,
    dpi: int = 150,
) -> CandidateExtractionResult:
    """Dispatch an in-memory PDF, PNG, or JPEG to the conservative OCR prototype."""
    _validate_upload_bytes(source_bytes, "Uploaded document")
    if not isinstance(mime_type, str):
        raise ValueError("Uploaded document MIME type must be a string.")
    normalized_mime_type = mime_type.split(";", maxsplit=1)[0].strip().lower()
    if normalized_mime_type == "application/pdf":
        return extract_pdf_ocr_line_candidates(
            pdf_bytes=source_bytes,
            report_id=report_id,
            extraction_job_id=extraction_job_id,
            extracted_at=extracted_at,
            dpi=dpi,
        )

    expected_image_format = {
        "image/png": "PNG",
        "image/jpeg": "JPEG",
    }.get(normalized_mime_type)
    if expected_image_format is None:
        raise ValueError("Only PDF, PNG, and JPEG reports are supported.")

    try:
        with Image.open(BytesIO(source_bytes)) as image:
            if image.format != expected_image_format:
                raise ValueError("Uploaded document format does not match its MIME type.")
            if image.width * image.height > MAX_RASTER_PIXELS:
                raise ValueError("Uploaded image dimensions exceed the rasterization limit.")
    except (OSError, UnidentifiedImageError) as error:
        raise ValueError("Uploaded image could not be decoded.") from error

    return extract_ocr_line_candidates(
        page_raster=source_bytes,
        report_id=report_id,
        extraction_job_id=extraction_job_id,
        page_number=1,
        extracted_at=extracted_at,
    )


@dataclass(frozen=True)
class _RecognizedLine:
    """One OCR line in prepared-image pixels, before it is mapped back to the page."""

    text: str
    box: tuple[int, int, int, int]
    confidence: float
    word_boxes: tuple[tuple[int, int, int, int], ...]
    recovered: bool = False


def _alnum_key(text: str) -> str:
    return "".join(character for character in text.casefold() if character.isalnum())


def _box_area(box: tuple[int, int, int, int]) -> int:
    return max(0, box[2] - box[0]) * max(0, box[3] - box[1])


def _intersection_area(
    box: tuple[int, int, int, int], other: tuple[int, int, int, int]
) -> int:
    left = max(box[0], other[0])
    top = max(box[1], other[1])
    right = min(box[2], other[2])
    bottom = min(box[3], other[3])
    if right <= left or bottom <= top:
        return 0
    return (right - left) * (bottom - top)


def _vertical_overlap_fraction(
    box: tuple[int, int, int, int], other: tuple[int, int, int, int]
) -> float:
    overlap = min(box[3], other[3]) - max(box[1], other[1])
    if overlap <= 0:
        return 0.0
    height = min(box[3] - box[1], other[3] - other[1])
    if height <= 0:
        return 0.0
    return overlap / height


def _lines_from_tesseract(
    image: Image.Image,
    config: str,
    *,
    min_word_confidence: float = 0.0,
) -> list[_RecognizedLine]:
    """Group Tesseract words into lines. ``min_word_confidence`` is 0–100."""
    data = pytesseract.image_to_data(image, config=config, output_type=Output.DICT)
    grouped: dict[tuple[int, int, int], list[tuple[int, int, int, int, str, float]]] = (
        defaultdict(list)
    )
    width, height = image.size
    for index, raw_text in enumerate(data["text"]):
        text = str(raw_text).strip()
        confidence = float(data["conf"][index])
        if not text or confidence < 0 or confidence < min_word_confidence:
            continue
        key = (
            int(data["block_num"][index]),
            int(data["par_num"][index]),
            int(data["line_num"][index]),
        )
        left = int(data["left"][index])
        top = int(data["top"][index])
        right = min(width, left + int(data["width"][index]))
        bottom = min(height, top + int(data["height"][index]))
        if right <= left or bottom <= top:
            continue
        grouped[key].append((left, top, right, bottom, text, confidence))

    lines: list[_RecognizedLine] = []
    for words in grouped.values():
        words.sort(key=lambda word: word[0])
        left = min(word[0] for word in words)
        top = min(word[1] for word in words)
        right = max(word[2] for word in words)
        bottom = max(word[3] for word in words)
        if right <= left or bottom <= top:
            continue
        lines.append(
            _RecognizedLine(
                text=" ".join(word[4] for word in words),
                box=(left, top, right, bottom),
                confidence=sum(word[5] for word in words) / len(words),
                word_boxes=tuple(word[:4] for word in words),
            )
        )
    lines.sort(key=lambda line: (line.box[1], line.box[0]))
    return lines


def _label_components(mask: np.ndarray) -> list[tuple[int, int, int, int, int]]:
    """Return (left, top, right, bottom, area) for each connected component of True pixels."""
    height, width = mask.shape
    parent: dict[int, int] = {}

    def find(label: int) -> int:
        while parent[label] != label:
            parent[label] = parent[parent[label]]
            label = parent[label]
        return label

    def union(left_label: int, right_label: int) -> None:
        left_root, right_root = find(left_label), find(right_label)
        if left_root != right_root:
            parent[right_root] = left_root

    previous: list[tuple[int, int, int]] = []
    next_label = 0
    rows: list[list[tuple[int, int, int]]] = []
    for y in range(height):
        xs = np.flatnonzero(mask[y])
        runs: list[tuple[int, int, int]] = []
        if len(xs):
            breaks = np.where(np.diff(xs) > 1)[0]
            starts = np.r_[xs[0], xs[breaks + 1]]
            ends = np.r_[xs[breaks] + 1, xs[-1] + 1]
            for start, end in zip(starts.tolist(), ends.tolist(), strict=True):
                next_label += 1
                parent[next_label] = next_label
                runs.append((start, end, next_label))
            probe = 0
            for start, end, label in runs:
                while probe < len(previous) and previous[probe][1] <= start:
                    probe += 1
                cursor = probe
                while cursor < len(previous) and previous[cursor][0] < end:
                    union(label, previous[cursor][2])
                    cursor += 1
        rows.append(runs)
        previous = runs

    boxes: dict[int, list[int]] = {}
    for y, runs in enumerate(rows):
        for start, end, label in runs:
            root = find(label)
            box = boxes.get(root)
            if box is None:
                boxes[root] = [start, y, end, y + 1, end - start]
            else:
                box[0] = min(box[0], start)
                box[1] = min(box[1], y)
                box[2] = max(box[2], end)
                box[3] = max(box[3], y + 1)
                box[4] += end - start
    return [
        (box[0], box[1], box[2], box[3], box[4])
        for box in boxes.values()
    ]


def _group_uncovered_ink(
    components: list[tuple[int, int, int, int, int]],
    *,
    page_width: int,
) -> list[tuple[int, int, int, int, int]]:
    """Join character strokes into text lines, then stack narrow lines into columns."""
    if not components:
        return []
    heights = sorted(component[3] - component[1] for component in components)
    median_height = max(1, heights[len(heights) // 2])
    horizontal_gap = max(8, int(3.0 * median_height))
    count = len(components)
    parent = list(range(count))

    def find(index: int) -> int:
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    def union(left: int, right: int) -> None:
        left_root, right_root = find(left), find(right)
        if left_root != right_root:
            parent[right_root] = left_root

    for i, first in enumerate(components):
        for j in range(i + 1, count):
            second = components[j]
            overlap = min(first[3], second[3]) - max(first[1], second[1])
            min_height = min(first[3] - first[1], second[3] - second[1])
            if min_height <= 0 or overlap < 0.4 * min_height:
                continue
            gap = max(first[0], second[0]) - min(first[2], second[2])
            if gap <= horizontal_gap:
                union(i, j)

    grouped: dict[int, list[tuple[int, int, int, int, int]]] = defaultdict(list)
    for index, component in enumerate(components):
        grouped[find(index)].append(component)

    lines: list[tuple[int, int, int, int, int]] = []
    for members in grouped.values():
        left = min(member[0] for member in members)
        top = min(member[1] for member in members)
        right = max(member[2] for member in members)
        bottom = max(member[3] for member in members)
        lines.append((left, top, right, bottom, sum(member[4] for member in members)))

    vertical_gap = max(6, int(2.2 * median_height))
    narrow_limit = max(12, int(0.22 * page_width))
    parent = list(range(len(lines)))

    def find_line(index: int) -> int:
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    def union_line(left: int, right: int) -> None:
        left_root, right_root = find_line(left), find_line(right)
        if left_root != right_root:
            parent[right_root] = left_root

    for i, first in enumerate(lines):
        first_width = first[2] - first[0]
        if first_width > narrow_limit:
            continue
        for j in range(i + 1, len(lines)):
            second = lines[j]
            second_width = second[2] - second[0]
            if second_width > narrow_limit:
                continue
            overlap = min(first[2], second[2]) - max(first[0], second[0])
            min_width = min(first_width, second_width)
            if min_width <= 0 or overlap < 0.45 * min_width:
                continue
            gap = max(first[1], second[1]) - min(first[3], second[3])
            if gap <= vertical_gap:
                union_line(i, j)

    stacked: dict[int, list[tuple[int, int, int, int, int]]] = defaultdict(list)
    for index, line in enumerate(lines):
        stacked[find_line(index)].append(line)
    regions: list[tuple[int, int, int, int, int]] = []
    for members in stacked.values():
        left = min(member[0] for member in members)
        top = min(member[1] for member in members)
        right = max(member[2] for member in members)
        bottom = max(member[3] for member in members)
        area = sum(member[4] for member in members)
        if area < 12 or right - left < 3 or bottom - top < 2:
            continue
        regions.append((left, top, right, bottom, area))
    regions.sort(key=lambda region: region[4], reverse=True)
    return regions


def _uncovered_regions(
    image: Image.Image,
    covered_boxes: list[tuple[int, int, int, int]],
) -> list[tuple[int, int, int, int]]:
    """Crops, in image pixels, of ink the first pass did not already box."""
    grayscale = np.asarray(image.convert("L"))
    height, width = grayscale.shape
    if width < 16 or height < 16:
        return []
    scale = 4 if max(width, height) >= 900 else 2
    small = np.asarray(
        Image.fromarray(grayscale).resize((max(1, width // scale), max(1, height // scale)), Image.Resampling.BOX)
    )
    local = np.asarray(Image.fromarray(small).filter(ImageFilter.GaussianBlur(_RECOVERY_INK_BLUR)))
    ink = np.abs(small.astype(np.int16) - local.astype(np.int16)) > _RECOVERY_INK_DELTA
    small_height, small_width = ink.shape
    for left, top, right, bottom in covered_boxes:
        # Pad past glyph edges and JPEG halos so the second pass does not
        # re-read the bottom of a line the first pass already returned.
        box_height = max(8, bottom - top)
        pad_y = max(4, box_height // 3)
        pad_x = max(3, box_height // 5)
        ink[
            max(0, (top - pad_y) // scale) : min(small_height, (bottom + pad_y) // scale + 1),
            max(0, (left - pad_x) // scale) : min(small_width, (right + pad_x) // scale + 1),
        ] = False

    components: list[tuple[int, int, int, int, int]] = []
    page_area = small_height * small_width
    for left, top, right, bottom, area in _label_components(ink):
        box_width, box_height = right - left, bottom - top
        if area < 4 or box_width < 2 or box_height < 2:
            continue
        if box_height <= 2 and box_width > 30:
            continue
        if box_width <= 2 and box_height > 30:
            continue
        if area > 0.02 * page_area:
            continue
        components.append((left, top, right, bottom, area))
    if len(components) > 400:
        components.sort(key=lambda component: component[4], reverse=True)
        components = components[:400]

    regions: list[tuple[int, int, int, int]] = []
    for left, top, right, bottom, _area in _group_uncovered_ink(components, page_width=small_width):
        full_left = max(0, left * scale)
        full_top = max(0, top * scale)
        full_right = min(width, right * scale)
        full_bottom = min(height, bottom * scale)
        # Thin slivers are leftover strokes from a line already read, not a
        # missed letterhead or column. Real lines and rotated strips are taller.
        if full_bottom - full_top < 14 and full_right - full_left < 90:
            continue
        regions.append((full_left, full_top, full_right, full_bottom))
        if len(regions) >= _RECOVERY_MAX_REGIONS:
            break
    return regions


def _acceptable_recovery_text(text: str, confidence: float) -> bool:
    characters = [character for character in text if not character.isspace()]
    if not characters or confidence < _RECOVERY_MIN_LINE_CONFIDENCE:
        return False
    alnum = sum(character.isalnum() for character in characters)
    return alnum >= _RECOVERY_MIN_ALNUM and alnum / len(characters) >= 0.5


def _prepare_recovery_crop(crop: Image.Image) -> Image.Image:
    """Stretch contrast, and flip light-on-dark crops (banner letterheads) to black on white."""
    prepared = ImageOps.autocontrast(crop.convert("L"))
    if float(np.median(np.asarray(prepared))) < 125:
        prepared = ImageOps.autocontrast(ImageOps.invert(prepared))
    return prepared


def _read_region(
    image: Image.Image, region: tuple[int, int, int, int]
) -> list[_RecognizedLine]:
    """OCR one uncovered crop. Tall narrow strips are tried upright after a quarter turn."""
    width, height = image.size
    left, top, right, bottom = region
    pad = max(4, (bottom - top) // 12)
    left = max(0, left - pad)
    top = max(0, top - pad)
    right = min(width, right + pad)
    bottom = min(height, bottom + pad)
    if right - left < 8 or bottom - top < 8:
        return []
    crop = image.crop((left, top, right, bottom))
    crop_width, crop_height = crop.size
    scale = 1.0
    short_side = min(crop_width, crop_height)
    if short_side < 48:
        scale = min(4.0, 72.0 / short_side)
        crop = crop.resize(
            (max(1, round(crop_width * scale)), max(1, round(crop_height * scale))),
            Image.Resampling.LANCZOS,
        )
    base = _prepare_recovery_crop(crop)
    narrow_strip = (bottom - top) > (right - left) * 2.2 and (right - left) < width * 0.12
    orientations: list[tuple[Image.Image, int]] = (
        [(base.rotate(90, expand=True), 90), (base.rotate(-90, expand=True), -90)]
        if narrow_strip
        else [(base, 0)]
    )
    best: list[_RecognizedLine] = []
    best_score = -1.0
    for oriented, _rotation in orientations:
        wide_line = oriented.width > oriented.height * 3.2
        configs = ("--psm 7", "--psm 6") if wide_line else ("--psm 6", "--psm 7")
        for config in configs:
            try:
                recognized = _lines_from_tesseract(
                    oriented, config, min_word_confidence=_RECOVERY_MIN_WORD_CONFIDENCE
                )
            except (pytesseract.TesseractError, OSError):
                continue
            kept: list[_RecognizedLine] = []
            for line in recognized:
                if not _acceptable_recovery_text(line.text, line.confidence):
                    continue
                if narrow_strip:
                    # The strip is one physical line; keep its ink box, not the rotated word boxes.
                    kept.append(
                        _RecognizedLine(
                            line.text,
                            (max(0, region[0]), max(0, region[1]), min(width, region[2]), min(height, region[3])),
                            line.confidence,
                            (),
                        )
                    )
                    continue
                word_boxes = tuple(
                    (
                        max(0, min(width, round(left + box[0] / scale))),
                        max(0, min(height, round(top + box[1] / scale))),
                        max(0, min(width, round(left + box[2] / scale))),
                        max(0, min(height, round(top + box[3] / scale))),
                    )
                    for box in line.word_boxes
                )
                mapped = (
                    max(0, min(width, round(left + line.box[0] / scale))),
                    max(0, min(height, round(top + line.box[1] / scale))),
                    max(0, min(width, round(left + line.box[2] / scale))),
                    max(0, min(height, round(top + line.box[3] / scale))),
                )
                if mapped[2] <= mapped[0] or mapped[3] <= mapped[1]:
                    mapped = (
                        max(0, region[0]),
                        max(0, region[1]),
                        min(width, region[2]),
                        min(height, region[3]),
                    )
                kept.append(
                    _RecognizedLine(line.text, mapped, line.confidence, word_boxes)
                )
            if narrow_strip and len(kept) > 1:
                # A quarter-turn can split one sentence. Keep the strongest reading.
                kept = [max(kept, key=lambda line: (line.confidence, len(_alnum_key(line.text))))]
            score = sum(len(_alnum_key(line.text)) * line.confidence for line in kept)
            if kept and score > best_score:
                best_score = score
                best = kept
    return best


def _is_duplicate_recovery(line: _RecognizedLine, existing: list[_RecognizedLine]) -> bool:
    """True when a second-pass line repeats text or ink the first pass already has."""
    key = _alnum_key(line.text)
    if len(key) < _RECOVERY_MIN_ALNUM:
        return True
    area = _box_area(line.box)
    if area <= 0:
        return True
    for other in existing:
        targets = other.word_boxes or (other.box,)
        if any(_intersection_area(line.box, box) / area >= 0.5 for box in targets):
            return True
        other_key = _alnum_key(other.text)
        same_row = _vertical_overlap_fraction(line.box, other.box) >= 0.4
        if not same_row:
            continue
        if key == other_key:
            return True
        if len(key) >= 6 and (key in other_key or other_key in key):
            return True
    return False


def _is_weak_non_result(line: _RecognizedLine) -> bool:
    """A low-confidence line with no value and unit does not block a second read.

    Whole-page segmentation sometimes emits one low-confidence span across a banner
    or margin. Treating that span as covered would hide the text it failed to read.
    Lines that already parsed as results are left untouched.
    """
    if line.confidence >= _RECOVERY_MIN_WORD_CONFIDENCE:
        return False
    _analyte, value, unit, _interval, _flag = _parse_result_line(line.text)
    return not (value and unit)


def _overlaps_line(line: _RecognizedLine, other: _RecognizedLine) -> bool:
    """True when two boxes cover the same ink, in either direction.

    A weak whole-page read sometimes puts one wide box around a banner that the
    second pass then reads tightly. Either box containing the other is the same line.
    """
    targets = other.word_boxes or (other.box,)
    line_area = _box_area(line.box)
    if line_area <= 0:
        return False
    for box in targets:
        inter = _intersection_area(line.box, box)
        if inter <= 0:
            continue
        other_area = _box_area(box)
        if inter / line_area >= 0.35 or (other_area and inter / other_area >= 0.35):
            return True
    return False


def _recover_uncovered_lines(
    image: Image.Image, primary: list[_RecognizedLine]
) -> list[_RecognizedLine]:
    covered = [
        box
        for line in primary
        if not _is_weak_non_result(line)
        for box in (line.word_boxes or (line.box,))
    ]
    recovered: list[_RecognizedLine] = []
    accepted = [line for line in primary if not _is_weak_non_result(line)]
    for region in _uncovered_regions(image, covered):
        for line in _read_region(image, region):
            if _is_duplicate_recovery(line, accepted):
                continue
            recovered.append(line)
            accepted.append(line)
    return recovered


def _merge_ocr_lines(
    primary: list[_RecognizedLine], recovered: list[_RecognizedLine]
) -> list[_RecognizedLine]:
    """Append second-pass lines and drop weak lines the second pass re-read."""
    kept: list[_RecognizedLine] = []
    strong = [line for line in primary if not _is_weak_non_result(line)]
    accepted = list(strong)
    for line in sorted(recovered, key=lambda item: (-item.confidence, item.box[1], item.box[0])):
        if _is_duplicate_recovery(line, accepted):
            continue
        marked = replace(line, recovered=True)
        kept.append(marked)
        accepted.append(marked)
    retained_weak = [
        line
        for line in primary
        if _is_weak_non_result(line) and not any(_overlaps_line(line, recovered_line) for recovered_line in kept)
    ]
    return sorted([*strong, *retained_weak, *kept], key=lambda item: (item.box[1], item.box[0]))


def extract_ocr_line_candidates(
    *,
    page_raster: bytes,
    report_id: UUID,
    extraction_job_id: UUID,
    page_number: int,
    extracted_at: datetime,
) -> CandidateExtractionResult:
    """Return OCR text lines as unparsed candidates and mark page coverage incomplete.

    The first pass reads the page as one text block. A second pass re-reads ink
    that pass skipped (letterheads, side columns, rotated or low-contrast regions)
    and adds those lines without duplicating text already found. OCR lines are not
    classified as laboratory result rows. Every candidate is routed to mandatory
    review, and this prototype never asserts complete coverage.
    """
    if not isinstance(page_raster, bytes) or not page_raster:
        raise ValueError("Source page raster must be non-empty bytes.")
    if (
        isinstance(page_number, bool)
        or not isinstance(page_number, int)
        or page_number < 1
    ):
        raise ValueError("Page number must be a positive integer.")
    if not isinstance(extracted_at, datetime) or extracted_at.utcoffset() is None:
        raise ValueError("Extraction timestamp must be timezone-aware.")

    try:
        with Image.open(BytesIO(page_raster)) as source:
            if source.width * source.height > MAX_RASTER_PIXELS:
                raise ValueError("Source page dimensions exceed the rasterization limit.")
            source.load()
            if getattr(source, "n_frames", 1) != 1:
                raise ValueError("Animated images cannot be used as source pages.")
            image = source.convert("RGB")
    except (OSError, UnidentifiedImageError) as error:
        raise ValueError("Source page must be a decodable raster image.") from error

    ocr_image, skew_angle = _prepare_ocr_image(image)
    primary_lines = _lines_from_tesseract(ocr_image, _TESSERACT_CONFIG)
    ordered_lines = _merge_ocr_lines(primary_lines, _recover_uncovered_lines(ocr_image, primary_lines))
    candidates: list[CandidateExtraction] = []
    image_width, image_height = ocr_image.size
    model_version = str(pytesseract.get_tesseract_version())
    prompt_hash = sha256(b"").hexdigest()

    for line in ordered_lines:
        analyte_name, raw_value, raw_unit, reference_interval, abnormal_flag = (
            _parse_result_line(line.text)
        )
        left, top, right, bottom = line.box
        if right <= left or bottom <= top:
            continue
        confidence = min(1.0, max(0.0, line.confidence / 100))
        candidates.append(
            CandidateExtraction(
                candidate_id=uuid4(),
                report_id=report_id,
                extraction_job_id=extraction_job_id,
                row_index=len(candidates),
                raw_analyte_name=analyte_name,
                proposed_analyte_code="UNMAPPED",
                raw_value=raw_value,
                raw_unit=raw_unit,
                reference_interval=reference_interval,
                method_note=None,
                specimen_type=None,
                abnormal_flag=abnormal_flag,
                page_number=page_number,
                bounding_box=_unrotate_box(
                    (left, top, right, bottom), skew_angle, image_width, image_height
                ),
                region_available=True,
                field_confidences={
                    "analyte": confidence,
                    "value": confidence if raw_value is not None else 0.0,
                    "unit": confidence if raw_unit is not None else 0.0,
                    "region": confidence,
                },
                model_identifier=(
                    OCR_SECOND_PASS_MODEL if line.recovered else OCR_LINE_MODEL
                ),
                model_version=model_version,
                prompt_hash=prompt_hash,
                extracted_at=extracted_at,
                routing_status="MANDATORY_EXCEPTION_REVIEW",
                lifecycle_status="CANDIDATE",
            )
        )

    return CandidateExtractionResult(
        report_id=report_id,
        extraction_job_id=extraction_job_id,
        candidates=tuple(candidates),
        page_inventories=(
            ExtractionPageInventory(
                page_number=page_number,
                source_page_sha256=sha256(page_raster).hexdigest(),
                result_row_indices=tuple(range(len(candidates))),
                inventory_status="INCOMPLETE",
            ),
        ),
    )
