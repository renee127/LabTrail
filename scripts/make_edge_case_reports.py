"""Generate synthetic lab-report edge cases and their hand-labeled ground truth.

Every laboratory, person, identifier, and value is fictional. The files are a
second demo set. The upload page loads all of them from one button under the
three-report sample button; they are not part of that button.

The script is deterministic: layout is fixed, and image noise uses a fixed
NumPy seed. Special-character pages and the pen-style margin note need
DejaVu Sans (regular and bold). The pen note shears that regular face.

Run from the repository root:

    python3 scripts/make_edge_case_reports.py
"""

from __future__ import annotations

import json
import sys
from io import BytesIO
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from reportlab.lib.pagesizes import letter
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from labtrail_redaction import rasterize_pdf_page  # noqa: E402
from labtrail_workflow import find_interpretive_language, suggest_analyte_code  # noqa: E402


OUTPUT_DIR = ROOT / "samples" / "edge_cases"
SEED = 20260302
BANNER = "SYNTHETIC TEST DOCUMENT - NOT A REAL PATIENT"
FONT_SIZE = 11
LEADING = 18

# (analyte, value, unit or None, reference interval or None, flag or None)
Row = tuple[str, str, str | None, str | None, str | None]


def _font_file(*names: str) -> Path:
    roots = [
        Path("/usr/share/fonts/truetype/dejavu"),
        Path("/usr/share/fonts/dejavu"),
        Path("/usr/share/fonts/truetype/dejavu-sans"),
        Path("/Library/Fonts"),
        Path.home() / "Library/Fonts",
    ]
    for name in names:
        for root in roots:
            path = root / name
            if path.is_file():
                return path
    joined = ", ".join(names)
    raise FileNotFoundError(
        f"Could not find {joined}. Install DejaVu Sans to regenerate these samples."
    )


def _register_fonts() -> dict[str, str]:
    regular = _font_file("DejaVuSans.ttf")
    bold = _font_file("DejaVuSans-Bold.ttf")
    pdfmetrics.registerFont(TTFont("DejaVu", str(regular)))
    pdfmetrics.registerFont(TTFont("DejaVu-Bold", str(bold)))
    return {"regular": str(regular), "bold": str(bold)}


def _row_record(row: Row) -> dict:
    analyte, value, unit, interval, flag = row
    return {
        "analyte": analyte,
        "value": value,
        "unit": unit,
        "reference_interval": interval,
        "flag": flag,
        "catalog_code": suggest_analyte_code(analyte),
    }


def _require_catalog(case_id: str, rows: list[Row]) -> None:
    missing = [row[0] for row in rows if suggest_analyte_code(row[0]) is None]
    if missing:
        raise SystemExit(f"{case_id}: expected catalog names, unmapped: {missing}")


def _resolve_patient_name(patient: str, patient_name: str | None) -> str | None:
    """Bare names are the printed patient. An explicit value, including None, wins."""
    if patient_name is not None or patient == "":
        return patient_name
    return patient


def _new_canvas() -> tuple[BytesIO, canvas.Canvas]:
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=letter, invariant=1)
    return buffer, pdf


def _draw_header(
    pdf: canvas.Canvas,
    *,
    lab: str | None,
    header_lines: list[str],
    font: str,
    continued: bool,
) -> float:
    _, height = letter
    y = height - 72
    if continued:
        pdf.setFont(font, FONT_SIZE)
        pdf.drawString(72, y, "Continued from page 1")
        y -= LEADING
        pdf.drawString(72, y, BANNER)
        return y - 28
    bold = "DejaVu-Bold" if font == "DejaVu" else "Helvetica-Bold"
    pdf.setFont(bold, 16)
    pdf.drawString(72, y, lab or "")
    y -= 22
    pdf.setFont(font, FONT_SIZE)
    pdf.drawString(72, y, BANNER)
    y -= 28
    for line in header_lines:
        pdf.drawString(72, y, line)
        y -= LEADING
    return y - 8


def _table_spec(layout: str) -> tuple[tuple[int, ...], tuple[str, ...]]:
    if layout == "flagged":
        return (72, 240, 300, 340, 430), ("Test", "Result", "Flag", "Units", "Reference")
    if layout == "trailing_flag":
        return (72, 230, 300, 390, 490), ("Test", "Result", "Units", "Reference", "Flag")
    if layout == "qualitative":
        return (72, 300, 420), ("Test", "Result", "Reference")
    return (72, 260, 340, 430), ("Test", "Result", "Units", "Reference")


def _cells(row: Row, layout: str) -> tuple[str, ...]:
    analyte, value, unit, interval, flag = row
    if layout == "flagged":
        return (analyte, value, flag or "", unit or "", interval or "")
    if layout == "trailing_flag":
        return (analyte, value, unit or "", interval or "", flag or "")
    if layout == "qualitative":
        return (analyte, value, interval or "")
    return (analyte, value, unit or "", interval or "")


def _draw_table(pdf: canvas.Canvas, y: float, rows: list[Row], layout: str, font: str) -> float:
    columns, headers = _table_spec(layout)
    bold = "DejaVu-Bold" if font == "DejaVu" else "Helvetica-Bold"
    pdf.setFont(bold, FONT_SIZE)
    for x, label in zip(columns, headers):
        pdf.drawString(x, y, label)
    y -= LEADING + 2
    pdf.setFont(font, FONT_SIZE)
    for row in rows:
        for x, cell in zip(columns, _cells(row, layout)):
            if cell:
                pdf.drawString(x, y, cell)
        y -= LEADING
    return y


def render_table_pdf(
    *,
    lab: str,
    header_lines: list[str],
    pages: list[list[Row]],
    layout: str = "table",
    font: str = "Helvetica",
    after_lines: list[str] | None = None,
    page_numbers: bool = False,
    title: str | None = None,
) -> bytes:
    buffer, pdf = _new_canvas()
    pdf.setTitle(title or f"{lab} synthetic report")
    for index, rows in enumerate(pages):
        y = _draw_header(
            pdf, lab=lab, header_lines=header_lines if index == 0 else [],
            font=font, continued=index > 0,
        )
        if rows:
            y = _draw_table(pdf, y, rows, layout, font)
        if index == len(pages) - 1:
            for line in after_lines or []:
                y -= 8
                pdf.setFont(font, FONT_SIZE)
                pdf.drawString(72, y, line)
                y -= LEADING
        if page_numbers:
            pdf.setFont(font, FONT_SIZE)
            pdf.drawString(72, 40, f"Page {index + 1} of {len(pages)}")
        pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def render_two_column_pdf(*, lab: str, header_lines: list[str], pairs: list[tuple[Row, Row]]) -> bytes:
    buffer, pdf = _new_canvas()
    pdf.setTitle(f"{lab} synthetic report")
    y = _draw_header(pdf, lab=lab, header_lines=header_lines, font="Helvetica", continued=False)
    pdf.setFont("Helvetica-Bold", FONT_SIZE)
    pdf.drawString(72, y, "Test")
    pdf.drawString(330, y, "Test")
    y -= LEADING + 2
    pdf.setFont("Helvetica", FONT_SIZE)
    for left, right in pairs:
        pdf.drawString(72, y, _line_text(left))
        pdf.drawString(330, y, _line_text(right))
        y -= LEADING
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def render_wrapped_pdf(*, lab: str, header_lines: list[str], lines: list[str]) -> bytes:
    buffer, pdf = _new_canvas()
    pdf.setTitle(f"{lab} synthetic report")
    y = _draw_header(pdf, lab=lab, header_lines=header_lines, font="Helvetica", continued=False)
    pdf.setFont("Helvetica", FONT_SIZE)
    for line in lines:
        pdf.drawString(72, y, line)
        y -= LEADING
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def _line_text(row: Row) -> str:
    analyte, value, unit, interval, flag = row
    parts = [analyte, value]
    if flag:
        parts.append(flag)
    if unit:
        parts.append(unit)
    if interval:
        parts.append(interval)
    return " ".join(parts)


def _degrade(
    pdf_bytes: bytes,
    page_number: int,
    *,
    dpi: int,
    angle: float,
    blur: float,
    noise_sigma: float,
    shade: bool,
    seed: int,
) -> Image.Image:
    rng = np.random.default_rng(seed)
    page = Image.open(BytesIO(rasterize_pdf_page(pdf_bytes, page_number, dpi=dpi))).convert("L")
    fill = 235 if shade else 255
    page = page.rotate(angle, expand=True, fillcolor=fill)
    if shade:
        pixels = np.asarray(page, dtype=np.float32)
        height, width = pixels.shape
        gradient = np.linspace(1.0, 0.62, width)[None, :] * np.linspace(1.0, 0.82, height)[:, None]
        page = Image.fromarray(np.clip(pixels * gradient, 0, 255).astype(np.uint8))
    if blur:
        page = page.filter(ImageFilter.GaussianBlur(blur))
    if noise_sigma:
        pixels = np.asarray(page.convert("L"), dtype=np.float32)
        pixels += rng.normal(0, noise_sigma, pixels.shape)
        page = Image.fromarray(np.clip(pixels, 0, 255).astype(np.uint8))
    return page.convert("RGB")


def _jpeg_bytes(image: Image.Image, quality: int) -> bytes:
    buffer = BytesIO()
    image.convert("RGB").save(buffer, format="JPEG", quality=quality, subsampling=0)
    return buffer.getvalue()


def _jpeg_reader(data: bytes) -> ImageReader:
    """Pass JPEG bytes through so ReportLab embeds them instead of raw pixels."""
    return ImageReader(BytesIO(data))


def _image_only_pdf(jpeg: bytes) -> bytes:
    buffer, pdf = _new_canvas()
    pdf.setTitle("Synthetic image-only lab report")
    width, height = letter
    pdf.drawImage(
        _jpeg_reader(jpeg), 36, 36, width=width - 72, height=height - 72,
        preserveAspectRatio=True, anchor="c",
    )
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def _pen_note(text: str, seed: int, font_path: str) -> Image.Image:
    """Jittered, sheared letters. Drawn as ink, not as PDF text."""
    rng = np.random.default_rng(seed)
    font = ImageFont.truetype(font_path, 32)
    width = 36 + sum(font.getbbox(character)[2] for character in text) + 6 * len(text)
    image = Image.new("RGBA", (width, 90), (255, 255, 255, 0))
    x = 12
    for character in text:
        patch = Image.new("RGBA", (56, 64), (255, 255, 255, 0))
        ImageDraw.Draw(patch).text((4, 8), character, fill=(25, 45, 140, 255), font=font)
        patch = patch.transform(
            (64, 64), Image.Transform.AFFINE, (1, 0.28, -6, 0, 1, 0),
            resample=Image.Resampling.BICUBIC,
        )
        angle = float(rng.uniform(-9, 9))
        patch = patch.rotate(angle, expand=True, resample=Image.Resampling.BICUBIC)
        image.alpha_composite(patch, (x, 8 + int(rng.integers(-5, 6))))
        x += font.getbbox(character)[2] + int(rng.integers(0, 3))
    draw = ImageDraw.Draw(image)
    start = 16
    for step in range(8):
        end = start + int(rng.integers(18, 36))
        draw.line(
            (start, 70 + int(rng.integers(-2, 3)), end, 70 + int(rng.integers(-2, 3))),
            fill=(25, 45, 140, 255),
            width=2,
        )
        start = end + int(rng.integers(2, 8))
        if start > width - 20:
            break
    return image.rotate(-8, expand=True, resample=Image.Resampling.BICUBIC)


def render_handwritten_pdf(
    *,
    lab: str,
    header_lines: list[str],
    rows: list[Row],
    note_font: str,
) -> bytes:
    buffer, pdf = _new_canvas()
    pdf.setTitle(f"{lab} synthetic report")
    y = _draw_header(pdf, lab=lab, header_lines=header_lines, font="Helvetica", continued=False)
    pdf.setFont("Helvetica-Bold", FONT_SIZE)
    for x, label in zip((72, 230, 290, 360), ("Test", "Result", "Units", "Reference")):
        pdf.drawString(x, y, label)
    y -= LEADING + 2
    pdf.setFont("Helvetica", FONT_SIZE)
    for row in rows:
        analyte, value, unit, interval, _flag = row
        for x, cell in zip((72, 230, 290, 360), (analyte, value, unit or "", interval or "")):
            if cell:
                pdf.drawString(x, y, cell)
        y -= LEADING
    note = _pen_note("repeat copy — synthetic", SEED + 17, note_font)
    pdf.drawImage(ImageReader(note), 400, 460, width=170, height=78, mask="auto")
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def _header(patient: str, collected: str | None, extra: list[str] | None = None) -> list[str]:
    lines = [f"Patient: {patient}"]
    if collected:
        lines.append(f"Collected: {collected}")
    if extra:
        lines.extend(extra)
    return lines


def _truth(
    *,
    case_id: str,
    title: str,
    description: str,
    note: str,
    file_name: str,
    lab: str,
    patient_name: str | None,
    collected: str | None,
    rows: list[Row],
    printed_date: str | None = None,
    printed_name: str | None = None,
) -> dict:
    payload = {
        "file": file_name,
        "case_id": case_id,
        "title": title,
        "description": description,
        "note": note,
        "source_lab": lab,
        "patient_name": patient_name,
        "collected": collected,
        "results": [_row_record(row) for row in rows],
    }
    if printed_date:
        payload["printed_date"] = printed_date
    if printed_name:
        payload["printed_name"] = printed_name
    return payload


def _check_language(*parts: str) -> None:
    text = " ".join(part for part in parts if part)
    found = find_interpretive_language(text)
    if found:
        raise SystemExit(f"Case copy contains interpretive language: {found} in {text!r}")


def _standard_case(
    *,
    case_id: str,
    title: str,
    description: str,
    note: str,
    file_name: str,
    lab: str,
    patient: str,
    collected_line: str | None,
    collected_iso: str | None,
    rows: list[Row],
    layout: str = "table",
    font: str = "Helvetica",
    header_extra: list[str] | None = None,
    after_lines: list[str] | None = None,
    page_numbers: bool = False,
    pages: list[list[Row]] | None = None,
    require_catalog: bool = True,
    printed_date: str | None = None,
    printed_name: str | None = None,
    patient_name: str | None = None,
) -> tuple[dict, dict, bytes]:
    """Return (manifest card, ground-truth record, pdf bytes) for one text report."""
    _check_language(title, description, note)
    if require_catalog:
        _require_catalog(case_id, [row for page in (pages or [rows]) for row in page])
    header = list(header_extra or [])
    # Patient line is part of the header. Some cases print a name the suggester misses.
    if patient:
        header.append(patient if patient.startswith(("Patient", "PATIENT", "Name", "Specimen")) else f"Patient: {patient}")
    if collected_line:
        header.append(collected_line)
    pdf_bytes = render_table_pdf(
        lab=lab,
        header_lines=header,
        pages=pages or [rows],
        layout=layout,
        font=font,
        after_lines=after_lines,
        page_numbers=page_numbers,
        title=title,
    )
    card = {
        "id": case_id,
        "title": title,
        "description": description,
        "files": [{"file": file_name, "label": f"Load {file_name}"}],
    }
    truth = _truth(
        case_id=case_id, title=title, description=description, note=note,
        file_name=file_name, lab=lab,
        patient_name=_resolve_patient_name(patient, patient_name),
        collected=collected_iso, rows=[row for page in (pages or [rows]) for row in page],
        printed_date=printed_date, printed_name=printed_name,
    )
    return card, truth, pdf_bytes


def build() -> tuple[list[dict], list[dict], dict[str, bytes]]:
    fonts = _register_fonts()
    cards: list[dict] = []
    truth: list[dict] = []
    files: dict[str, bytes] = {}

    def add_pdf(card: dict, record: dict, payload: bytes) -> None:
        cards.append(card)
        truth.append(record)
        files[record["file"]] = payload

    flags = [
        ("Glucose", "104", "mg/dL", "70-99", "H"),
        ("Potassium", "3.2", "mmol/L", "3.5-5.1", "L"),
        ("LDL Cholesterol", "131", "mg/dL", "<100", "*"),
        ("Sodium", "128", "mmol/L", "135-145", "LL"),
        ("Hemoglobin", "17.8", "g/dL", "12.0-16.0", "HH"),
    ]
    add_pdf(*_standard_case(
        case_id="flags",
        title="Flag column",
        description="H, L, *, HH, and LL printed between the value and the unit.",
        note="Flags sit in the column the line parser already accepts: after the value and before the unit.",
        file_name="edge_flags_columns.pdf",
        lab="Northwind Outreach Laboratory",
        patient="Jordan Sample",
        collected_line="Collected: 2026-02-02",
        collected_iso="2026-02-02",
        rows=flags,
        layout="flagged",
    ))
    add_pdf(*_standard_case(
        case_id="flags-trailing",
        title="Flag column after the range",
        description="H, L, *, HH, and LL printed after the reference range.",
        note=(
            "The flag is the last column. The line parser keeps a flag only when it sits "
            "between the value and the unit, or directly after the unit and before the range."
        ),
        file_name="edge_flags_trailing.pdf",
        lab="Northwind Outreach Laboratory",
        patient="Jordan Sample",
        collected_line="Collected: 2026-02-03",
        collected_iso="2026-02-03",
        rows=flags,
        layout="trailing_flag",
    ))
    plain = [
        ("Glucose", "97", "mg/dL", "74-106", None),
        ("Potassium", "4.1", "mmol/L", "3.5-5.1", None),
        ("LDL Cholesterol", "98", "mg/dL", "<100", None),
    ]
    add_pdf(*_standard_case(
        case_id="no-flags",
        title="No flag column",
        description="A short panel with values, units, and ranges, and no flag column.",
        note="Nothing on the row is a flag glyph. Empty flags are the printed state.",
        file_name="edge_no_flags.pdf",
        lab="Northwind Outreach Laboratory",
        patient="Jordan Sample",
        collected_line="Collected: 2026-02-04",
        collected_iso="2026-02-04",
        rows=plain,
    ))

    ranges = [
        ("Glucose", "97", "mg/dL", "70-99", None),
        ("Potassium", "4.1", "mmol/L", "3.5–5.1", None),
        ("LDL Cholesterol", "131", "mg/dL", "<100", None),
        ("HDL Cholesterol", "62", "mg/dL", ">40", None),
        ("Vitamin D", "32", "ng/mL", "≥30", None),
        ("Creatinine", "0.9", "mg/dL", "≤1.3", None),
        ("Sodium", "140", "mmol/L", "135 to 145", None),
        ("Calcium", "9.4", "mg/dL", "See comment", None),
        ("Hemoglobin A1c", "5.4", "%", None, None),
    ]
    add_pdf(*_standard_case(
        case_id="reference-formats",
        title="Reference range formats",
        description="Ranges as a-b, an en dash, <x, >x, ≤, ≥, words, and one missing range.",
        note=(
            "A hyphen, an en dash, and a one-sided <, >, ≤, or ≥ bound are in the range pattern. "
            "A range written with the word 'to', or as words only, is not. A missing range stays empty."
        ),
        file_name="edge_reference_formats.pdf",
        lab="Cedar Bench Diagnostics",
        patient="Casey Placeholder",
        collected_line="Collected: 2026-03-01",
        collected_iso="2026-03-01",
        rows=ranges,
    ))

    qualitative = [
        ("HIV Antigen/Antibody Screen", "Negative", None, "Negative", None),
        ("Hepatitis B Surface Antigen", "Reactive", None, "Nonreactive", None),
        ("hCG (Pregnancy Qualitative)", "Positive", None, "Negative", None),
        ("COVID-19 PCR", "Not detected", None, "Not detected", None),
        ("Urine Protein", "Trace", None, "Negative", None),
        ("RPR (Syphilis)", "Nonreactive", None, "Nonreactive", None),
    ]
    add_pdf(*_standard_case(
        case_id="qualitative",
        title="Qualitative results",
        description="Results printed as Positive, Negative, Reactive, Nonreactive, Not detected, and Trace.",
        note="The line parser accepts a numeric value only. A word in the result column does not become a value.",
        file_name="edge_qualitative.pdf",
        lab="Cedar Bench Diagnostics",
        patient="Casey Placeholder",
        collected_line="Collected: 2026-03-02",
        collected_iso="2026-03-02",
        rows=qualitative,
        layout="qualitative",
        require_catalog=True,
    ))

    inequalities = [
        ("Troponin I", "<0.01", "ng/mL", "<0.04", None),
        ("Ferritin", ">1000", "ng/mL", "20-300", None),
        ("Glucose", "<0.5", "mg/dL", "70-99", None),
        ("D-Dimer", ">1000", "ng/mL", "<500", None),
    ]
    add_pdf(*_standard_case(
        case_id="inequalities",
        title="Less-than and greater-than values",
        description="Values printed with a leading sign, such as <0.01, <0.5, and >1000.",
        note="A leading <, >, ≤, or ≥ on the value is part of the value pattern and is kept verbatim.",
        file_name="edge_inequalities.pdf",
        lab="Pine Station Reference Lab",
        patient="Morgan Demo",
        collected_line="Collected: 2026-03-11",
        collected_iso="2026-03-11",
        rows=inequalities,
    ))

    pine_rows = [
        ("Glucose", "104", "mg/dL", "70-99", None),
        ("Iron", "80", "µg/dL", "50-170", None),
        ("Platelet Count", "210", "K/uL", "150-400", None),
        ("ALT", "22", "U/L", "7-56", None),
    ]
    add_pdf(*_standard_case(
        case_id="units-pine",
        title="Unit spellings, Pine Station",
        description="Glucose in mg/dL, iron in µg/dL, platelets in K/uL, and ALT in U/L.",
        note="These unit tokens all match the unit pattern (a letter or µ followed by unit characters).",
        file_name="edge_units_pine.pdf",
        lab="Pine Station Reference Lab",
        patient="Morgan Demo",
        collected_line="Collected: 2026-06-01",
        collected_iso="2026-06-01",
        rows=pine_rows,
    ))
    cedar_rows = [
        ("Glucose, Serum", "5.8", "mmol/L", "3.9-5.5", None),
        ("Serum Iron", "80", "mcg/dL", "50-170", None),
        ("Platelet Count", "210", "10^3/uL", "150-400", None),
        ("Alanine Aminotransferase", "22", "IU/L", "7-56", None),
    ]
    add_pdf(*_standard_case(
        case_id="units-cedar",
        title="Unit spellings, Cedar Bench",
        description="The same four tests in mmol/L, mcg/dL, 10^3/uL, and IU/L.",
        note=(
            "mmol/L, mcg/dL, and IU/L match the unit pattern. 10^3/uL starts with a digit, "
            "so the unit pattern does not accept that token and the row does not parse."
        ),
        file_name="edge_units_cedar.pdf",
        lab="Cedar Bench Diagnostics",
        patient="Morgan Demo",
        collected_line="Collected: 2026-06-15",
        collected_iso="2026-06-15",
        rows=cedar_rows,
    ))

    north_rows = [
        ("Glucose", "104", "mg/dL", "70-99", None),
        ("Hemoglobin A1c", "6.1", "%", "4.0-5.6", None),
        ("LDL Cholesterol", "131", "mg/dL", "<100", None),
        ("Thyroid Stimulating Hormone", "2.4", "uIU/mL", "0.40-4.50", None),
        ("Hemoglobin", "13.5", "g/dL", "12.0-16.0", None),
    ]
    add_pdf(*_standard_case(
        case_id="aliases-north",
        title="Test names, North Ferry",
        description="Glucose, Hemoglobin A1c, LDL Cholesterol, Thyroid Stimulating Hormone, and Hemoglobin.",
        note="These are catalog names or existing aliases. The south report prints other names for the same codes.",
        file_name="edge_aliases_north.pdf",
        lab="North Ferry Clinic Lab",
        patient="Riley Synthetic",
        collected_line="Collected: 2026-04-01",
        collected_iso="2026-04-01",
        rows=north_rows,
    ))
    south_rows = [
        ("Fasting Glucose", "104", "mg/dL", "70-99", None),
        ("A1c", "6.1", "%", "4.0-5.6", None),
        ("LDL-C", "131", "mg/dL", "<100", None),
        ("TSH", "2.4", "uIU/mL", "0.40-4.50", None),
        ("HGB", "13.5", "g/dL", "12.0-16.0", None),
    ]
    add_pdf(*_standard_case(
        case_id="aliases-south",
        title="Test names, South Ferry",
        description="The same five tests as Fasting Glucose, A1c, LDL-C, TSH, and HGB.",
        note="Each printed name is an existing alias for the same catalog code as the north report.",
        file_name="edge_aliases_south.pdf",
        lab="South Ferry Clinic Lab",
        patient="Riley Synthetic",
        collected_line="Collected: 2026-08-01",
        collected_iso="2026-08-01",
        rows=south_rows,
    ))

    page_one = [
        ("Glucose", "99", "mg/dL", "70-99", None),
        ("Sodium", "141", "mmol/L", "135-145", None),
        ("Potassium", "4.0", "mmol/L", "3.5-5.1", None),
        ("Chloride", "103", "mmol/L", "98-107", None),
    ]
    page_two = [
        ("Creatinine", "0.8", "mg/dL", "0.6-1.3", None),
        ("Calcium", "9.2", "mg/dL", "8.6-10.2", None),
        ("ALT", "19", "U/L", "7-56", None),
        ("AST", "21", "U/L", "10-40", None),
    ]
    add_pdf(*_standard_case(
        case_id="multipage",
        title="Table continued on page 2",
        description="A result table that starts on page 1 and continues on page 2.",
        note="Each result is a complete line. Page 2 is still native text, with a continuation line at the top.",
        file_name="edge_multipage.pdf",
        lab="Lantern Field Laboratory",
        patient="Quinn Notreal",
        collected_line="Collected: 2026-04-18",
        collected_iso="2026-04-18",
        rows=[],
        pages=[page_one, page_two],
        page_numbers=True,
    ))

    left_rows = [
        ("Glucose", "104", "mg/dL", "70-99", None),
        ("Potassium", "4.2", "mmol/L", "3.5-5.1", None),
        ("Hemoglobin", "13.5", "g/dL", "12.0-16.0", None),
    ]
    right_rows = [
        ("Sodium", "140", "mmol/L", "135-145", None),
        ("Creatinine", "0.9", "mg/dL", "0.6-1.3", None),
        ("LDL Cholesterol", "98", "mg/dL", "<100", None),
    ]
    two_col_title = "Two columns on one baseline"
    two_col_description = "Two result tables side by side, each pair sharing a baseline."
    two_col_note = (
        "PDF text on one baseline becomes one line. A wide gap is split only when the text "
        "after it looks like a 'Label:' field, so the right-hand result is appended to the left-hand line."
    )
    _check_language(two_col_title, two_col_description, two_col_note)
    _require_catalog("two-column", left_rows + right_rows)
    two_col_pdf = render_two_column_pdf(
        lab="Glassworks Community Lab",
        header_lines=_header("Avery Example", "2026-05-02"),
        pairs=list(zip(left_rows, right_rows)),
    )
    cards.append({
        "id": "two-column",
        "title": two_col_title,
        "description": two_col_description,
        "files": [{"file": "edge_two_column.pdf", "label": "Load edge_two_column.pdf"}],
    })
    truth.append(_truth(
        case_id="two-column", title=two_col_title, description=two_col_description, note=two_col_note,
        file_name="edge_two_column.pdf", lab="Glassworks Community Lab",
        patient_name="Avery Example", collected="2026-05-02", rows=left_rows + right_rows,
    ))
    files["edge_two_column.pdf"] = two_col_pdf

    wrapped_lines = [
        "Hemoglobin A1c",
        "6.1 % 4.0-5.6",
        "Sodium 140 mmol/L 135-145",
        "LDL Cholesterol 131 mg/dL",
        "<100",
    ]
    wrapped_rows = [
        ("Hemoglobin A1c", "6.1", "%", "4.0-5.6", None),
        ("Sodium", "140", "mmol/L", "135-145", None),
        ("LDL Cholesterol", "131", "mg/dL", "<100", None),
    ]
    wrapped_title = "Wrapped rows"
    wrapped_description = "Some test names, values, and ranges are split onto their own lines."
    wrapped_note = (
        "A result line has to contain the name, a numeric value, and a unit. "
        "A name alone, a value line with no letters, or a range on the next line does not reassemble."
    )
    _check_language(wrapped_title, wrapped_description, wrapped_note)
    _require_catalog("wrapped", wrapped_rows)
    wrapped_pdf = render_wrapped_pdf(
        lab="Glassworks Community Lab",
        header_lines=_header("Avery Example", "2026-05-03"),
        lines=wrapped_lines,
    )
    cards.append({
        "id": "wrapped",
        "title": wrapped_title,
        "description": wrapped_description,
        "files": [{"file": "edge_wrapped.pdf", "label": "Load edge_wrapped.pdf"}],
    })
    truth.append(_truth(
        case_id="wrapped", title=wrapped_title, description=wrapped_description, note=wrapped_note,
        file_name="edge_wrapped.pdf", lab="Glassworks Community Lab",
        patient_name="Avery Example", collected="2026-05-03", rows=wrapped_rows,
    ))
    files["edge_wrapped.pdf"] = wrapped_pdf

    duplicate_rows = [
        ("Glucose", "104", "mg/dL", "70-99", "H"),
        ("Glucose", "99", "mg/dL", "70-99", None),
    ]
    add_pdf(*_standard_case(
        case_id="duplicate",
        title="Repeated glucose row",
        description="Glucose is printed twice on one report, as a same-day repeat.",
        note="Both printed rows are results. A note under the table has no value and unit.",
        file_name="edge_duplicate_repeat.pdf",
        lab="Paper Mill Clinic Laboratory",
        patient="Skyler Pretend",
        collected_line="Collected: 2026-05-09",
        collected_iso="2026-05-09",
        rows=duplicate_rows,
        layout="flagged",
        after_lines=["Note: the second Glucose row is a same-day repeat."],
    ))

    unknown_rows = [
        ("Homocysteine", "11.2", "umol/L", "5.0-15.0", None),
        ("Methylmalonic Acid", "180", "nmol/L", "0-400", None),
        ("Lead Whole Blood", "2.1", "ug/dL", "<3.5", None),
    ]
    add_pdf(*_standard_case(
        case_id="unknown",
        title="Tests that are not in the catalog",
        description="Homocysteine, methylmalonic acid, and lead whole blood are not catalog names.",
        note="The rows are ordinary numeric lines. None of the printed names is in the test catalog, so no code is suggested.",
        file_name="edge_unknown_tests.pdf",
        lab="Paper Mill Clinic Laboratory",
        patient="Skyler Pretend",
        collected_line="Collected: 2026-05-10",
        collected_iso="2026-05-10",
        rows=unknown_rows,
        require_catalog=False,
    ))

    amended_rows = [("Glucose", "99", "mg/dL", "70-99", None)]
    add_pdf(*_standard_case(
        case_id="amended",
        title="Amended copy",
        description="An amended report that also prints the superseded glucose value in a sentence.",
        note=(
            "The table row is the replacement value. The sentence under it also contains a number and a unit, "
            "so the line parser treats that sentence as another result row."
        ),
        file_name="edge_amended.pdf",
        lab="Amended Copy Laboratory",
        patient="Rowan Faux",
        collected_line="Collected: 2026-05-20",
        collected_iso="2026-05-20",
        rows=amended_rows,
        header_extra=["AMENDED REPORT"],
        after_lines=[
            "Previously reported Glucose 104 mg/dL on the prior printout.",
            "Comment: this copy replaces an earlier printout.",
        ],
    ))

    long_rows = [
        ("Glucose", "96", "mg/dL", "70-99", None),
        ("Sodium", "140", "mmol/L", "135-145", None),
        ("Potassium", "4.2", "mmol/L", "3.5-5.1", None),
        ("Chloride", "102", "mmol/L", "98-107", None),
        ("Carbon Dioxide (Bicarbonate)", "25", "mmol/L", "22-29", None),
        ("Blood Urea Nitrogen", "14", "mg/dL", "7-20", None),
        ("Creatinine", "0.9", "mg/dL", "0.6-1.3", None),
        ("Calcium", "9.4", "mg/dL", "8.6-10.2", None),
        ("Total Protein", "7.1", "g/dL", "6.0-8.3", None),
        ("Albumin", "4.4", "g/dL", "3.5-5.2", None),
        ("Total Bilirubin", "0.6", "mg/dL", "0.2-1.2", None),
        ("Alkaline Phosphatase", "72", "U/L", "40-129", None),
        ("Aspartate Aminotransferase", "18", "U/L", "10-40", None),
        ("Alanine Aminotransferase", "22", "U/L", "7-56", None),
        ("Total Cholesterol", "188", "mg/dL", "<200", None),
        ("Triglycerides", "140", "mg/dL", "<150", None),
        ("HDL Cholesterol", "62", "mg/dL", ">40", None),
        ("LDL Cholesterol", "98", "mg/dL", "<100", None),
        ("Hemoglobin", "13.5", "g/dL", "12.0-16.0", None),
        ("Hematocrit", "41.2", "%", "36.0-46.0", None),
        ("White Blood Cell Count", "7.2", "K/uL", "4.0-11.0", None),
        ("Red Blood Cell Count", "4.70", "M/uL", "4.20-5.80", None),
        ("Platelet Count", "210", "K/uL", "150-400", None),
        ("Mean Corpuscular Volume", "88", "fL", "80-100", None),
        ("Thyroid Stimulating Hormone", "2.1", "uIU/mL", "0.40-4.50", None),
        ("Ferritin", "80", "ng/mL", "20-300", None),
        ("Vitamin B12 (Cyanocobalamin)", "450", "pg/mL", "200-900", None),
        ("Folate (Vitamin B9)", "12.4", "ng/mL", "3.0-20.0", None),
    ]
    add_pdf(*_standard_case(
        case_id="long-panel",
        title="Long result list",
        description="One native-text page with 28 result rows.",
        note="Every row is a single complete line in catalog naming, so length alone is the variation.",
        file_name="edge_long_panel.pdf",
        lab="Longlist Panel Laboratory",
        patient="Parker Mock",
        collected_line="Collected: 2026-05-01",
        collected_iso="2026-05-01",
        rows=long_rows,
    ))

    add_pdf(*_standard_case(
        case_id="empty-page",
        title="Page with no results",
        description="A header, a line that says this page lists no results, and a page footer.",
        note=(
            "There is no result row. The footer 'Page 1 of 1' can parse as a value and a unit, "
            "and the identification rule then rejects it as a page footer before review."
        ),
        file_name="edge_empty_page.pdf",
        lab="Blank Page Laboratory",
        patient="Taylor Specimen",
        collected_line="Collected: 2026-01-15",
        collected_iso="2026-01-15",
        rows=[],
        after_lines=[
            "This page lists no results.",
            "An attached continuation is not included in this file.",
        ],
        page_numbers=True,
        require_catalog=False,
    ))

    special_rows = [
        ("TSH", "2.4", "µIU/mL", "0.40-4.50", None),
        ("Iron", "80", "µg/dL", "50-170", None),
        ("Free T4", "1.1", "μg/dL", "0.8-1.8", None),
        ("White Blood Cell Count", "7.2", "×10³/µL", "4.0-11.0", None),
        ("Red Blood Cell Count", "4.70", "×10⁶/µL", "4.2-5.8", None),
        ("Vitamin D", "32", "ng/mL", "30-100", None),
        ("Estimated GFR", "90", "mL/min/1.73 m²", "≥60", None),
    ]
    add_pdf(*_standard_case(
        case_id="special-units",
        title="Superscripts and Greek letters",
        description="Units with µ, μ, µg, superscripts, a multiplication sign, and m².",
        note=(
            "µ, μ, and µg are allowed at the start of a unit. A unit that starts with ×, "
            "or a unit split by a space before m², does not stay one token."
        ),
        file_name="edge_special_units.pdf",
        lab="Glyph Unit Laboratory",
        patient="Jamie Nowhere",
        collected_line="Collected: 2026-06-20",
        collected_iso="2026-06-20",
        rows=special_rows,
        font="DejaVu",
        require_catalog=False,
    ))

    date_cases = [
        ("date-iso", "ISO collection date", "Collection date printed as 2026-04-02.",
         "edge_date_iso.pdf", "Collected: 2026-04-02", "2026-04-02", None, "97"),
        ("date-month-name", "Month-name collection date", "Collection date printed as March 17, 2026.",
         "edge_date_month_name.pdf", "Collection date: March 17, 2026", "2026-03-17", None, "101"),
        ("date-dmy", "Day-month-year collection date", "Collection date printed as 17/04/2026.",
         "edge_date_dmy.pdf", "Date of collection: 17/04/2026", "2026-04-17", None, "88"),
        ("date-ambiguous", "Ambiguous numeric collection date",
         "Collection date printed as 05/06/2026, which could be read in either order.",
         "edge_date_ambiguous.pdf", "Collected: 05/06/2026", None, "05/06/2026", "95"),
    ]
    for case_id, title, description, file_name, collected_line, collected_iso, printed, value in date_cases:
        add_pdf(*_standard_case(
            case_id=case_id,
            title=title,
            description=description,
            note=(
                "Day and month are both 12 or under, so 05/06/2026 is left for the patient to enter."
                if printed else
                "The collection line is a form the date suggester accepts, and it is not split into a value and a unit."
            ),
            file_name=file_name,
            lab="Calendar Format Laboratory",
            patient="Jordan Sample",
            collected_line=collected_line,
            collected_iso=collected_iso,
            printed_date=printed,
            rows=[("Glucose", value, "mg/dL", "70-99", None)],
        ))
    add_pdf(*_standard_case(
        case_id="date-missing",
        title="No collection date",
        description="A result row and a patient line, with no collection date printed.",
        note="There is no collection line, so the suggestion stays empty.",
        file_name="edge_date_missing.pdf",
        lab="Calendar Format Laboratory",
        patient="Jordan Sample",
        collected_line=None,
        collected_iso=None,
        rows=[("Glucose", "102", "mg/dL", "70-99", None)],
    ))

    formal_card, formal_truth, formal_pdf = _standard_case(
        case_id="header-formal",
        title="Formal header labels",
        description="Patient Name, MRN, accession, and DOB labels on one synthetic header.",
        note=(
            "Patient Name is a label the suggester accepts. MRN, accession, and DOB are identification lines. "
            "Collected: 02 Apr 2026 is split into a value and the month name, so the year drops off and no date is suggested."
        ),
        file_name="edge_header_formal.pdf",
        lab="Header Style Laboratory",
        patient="",
        patient_name="Alex Q. Fiction",
        collected_line="Collected: 02 Apr 2026",
        collected_iso=None,
        printed_date="02 Apr 2026",
        header_extra=[
            "Patient Name: Alex Q. Fiction",
            "MRN: SYN-88421",
            "Accession #: SYN-EDGE-19",
            "DOB: 15 Mar 1984",
        ],
        rows=[("Glucose", "97", "mg/dL", "70-99", None)],
    )
    add_pdf(formal_card, formal_truth, formal_pdf)

    other_card, other_truth, other_pdf = _standard_case(
        case_id="header-specimen",
        title="Name under a different label",
        description="The name sits after 'Specimen for:', beside an ID that is not labeled MRN.",
        note="The name suggester looks for Patient, Name, or a salutation. 'Specimen for:' is none of those.",
        file_name="edge_header_specimen_for.pdf",
        lab="Header Style Laboratory",
        patient="",
        patient_name=None,
        printed_name="Demo Patient Zero",
        collected_line="Collected: 2026-08-19",
        collected_iso="2026-08-19",
        header_extra=[
            "Specimen for: Demo Patient Zero",
            "ID SYNTH-9",
        ],
        rows=[("Glucose", "97", "mg/dL", "70-99", None)],
    )
    add_pdf(other_card, other_truth, other_pdf)

    # Mixed native page plus a scanned continuation, and the scan page on its own.
    scan_rows = [
        ("Creatinine", "0.8", "mg/dL", "0.6-1.3", None),
        ("Calcium", "9.1", "mg/dL", "8.6-10.2", None),
        ("ALT", "27", "U/L", "7-56", None),
        ("AST", "23", "U/L", "10-40", None),
    ]
    native_rows = [
        ("Glucose", "108", "mg/dL", "70-99", None),
        ("Sodium", "139", "mmol/L", "135-145", None),
        ("Potassium", "3.9", "mmol/L", "3.5-5.1", None),
        ("Chloride", "101", "mmol/L", "98-107", None),
    ]
    _require_catalog("mixed", native_rows + scan_rows)
    scan_source = render_table_pdf(
        lab="Lantern Field Laboratory",
        header_lines=_header("Quinn Notreal", "2026-04-18"),
        pages=[scan_rows],
        title="Synthetic scanned continuation",
    )
    scan_image = _degrade(
        scan_source, 1, dpi=170, angle=1.6, blur=0.7, noise_sigma=14,
        shade=False, seed=SEED + 11,
    )
    mixed_buffer, mixed_pdf = _new_canvas()
    mixed_pdf.setTitle("Lantern Field Laboratory synthetic report")
    y = _draw_header(
        mixed_pdf, lab="Lantern Field Laboratory",
        header_lines=_header("Quinn Notreal", "2026-04-18"),
        font="Helvetica", continued=False,
    )
    _draw_table(mixed_pdf, y, native_rows, "table", "Helvetica")
    mixed_pdf.showPage()
    width, height = letter
    scan_jpeg = _jpeg_bytes(scan_image, 70)
    mixed_pdf.drawImage(
        _jpeg_reader(scan_jpeg), 36, 36, width=width - 72, height=height - 72,
        preserveAspectRatio=True, anchor="c",
    )
    mixed_pdf.showPage()
    mixed_pdf.save()
    mixed_title = "Native text plus a scanned page"
    mixed_description = "Page 1 is native text. Page 2 is a skewed, noisy scan of the rest of the table."
    mixed_note = (
        "Page 1 is a text layer. Page 2 is an embedded JPEG with no text layer, so that page is OCR. "
        "The JPEG is that scanned page by itself."
    )
    _check_language(mixed_title, mixed_description, mixed_note)
    cards.append({
        "id": "mixed",
        "title": mixed_title,
        "description": mixed_description,
        "files": [
            {"file": "edge_mixed_native_scan.pdf", "label": "Load edge_mixed_native_scan.pdf"},
            {"file": "edge_mixed_scan_page.jpg", "label": "Load edge_mixed_scan_page.jpg"},
        ],
    })
    files["edge_mixed_native_scan.pdf"] = mixed_buffer.getvalue()
    files["edge_mixed_scan_page.jpg"] = scan_jpeg
    truth.append(_truth(
        case_id="mixed", title=mixed_title, description=mixed_description, note=mixed_note,
        file_name="edge_mixed_native_scan.pdf", lab="Lantern Field Laboratory",
        patient_name="Quinn Notreal", collected="2026-04-18", rows=native_rows + scan_rows,
    ))
    truth.append(_truth(
        case_id="mixed", title=mixed_title, description="The scanned continuation page on its own.",
        note=mixed_note, file_name="edge_mixed_scan_page.jpg", lab="Lantern Field Laboratory",
        patient_name="Quinn Notreal", collected="2026-04-18", rows=scan_rows,
    ))

    photo_rows = [
        ("Glucose", "110", "mg/dL", "70-99", None),
        ("Hemoglobin A1c", "5.8", "%", "4.0-5.6", None),
        ("LDL Cholesterol", "118", "mg/dL", "<100", None),
        ("TSH", "1.8", "uIU/mL", "0.40-4.50", None),
    ]
    _require_catalog("phone", photo_rows)
    photo_source = render_table_pdf(
        lab="Glassworks Community Lab",
        header_lines=_header("Riley Synthetic", "2026-07-14"),
        pages=[photo_rows],
        title="Synthetic phone-photo source",
    )
    photo = _degrade(
        photo_source, 1, dpi=110, angle=-3.4, blur=0.9, noise_sigma=12,
        shade=True, seed=SEED + 3,
    )
    photo_jpeg = _jpeg_bytes(photo, 52)
    photo_title = "Phone-photo style page"
    photo_description = "A rotated, shaded, noisy photo of a four-row panel, as a JPEG and as an image-only PDF."
    photo_note = (
        "The JPEG and the PDF contain the same degraded picture and no text layer. "
        "Deskew, lighting correction, and OCR are the only read. Seed "
        f"{SEED + 3}."
    )
    _check_language(photo_title, photo_description, photo_note)
    cards.append({
        "id": "phone-photo",
        "title": photo_title,
        "description": photo_description,
        "files": [
            {"file": "edge_phone_photo.jpg", "label": "Load edge_phone_photo.jpg"},
            {"file": "edge_phone_photo.pdf", "label": "Load edge_phone_photo.pdf"},
        ],
    })
    files["edge_phone_photo.jpg"] = photo_jpeg
    files["edge_phone_photo.pdf"] = _image_only_pdf(photo_jpeg)
    for name in ("edge_phone_photo.jpg", "edge_phone_photo.pdf"):
        truth.append(_truth(
            case_id="phone-photo", title=photo_title, description=photo_description, note=photo_note,
            file_name=name, lab="Glassworks Community Lab",
            patient_name="Riley Synthetic", collected="2026-07-14", rows=photo_rows,
        ))

    scan_panel = [
        ("Sodium", "138", "mmol/L", "135-145", None),
        ("Potassium", "4.0", "mmol/L", "3.5-5.1", None),
        ("Creatinine", "1.0", "mg/dL", "0.6-1.3", None),
        ("Hemoglobin", "14.1", "g/dL", "12.0-16.0", None),
    ]
    _require_catalog("flatbed", scan_panel)
    flat_source = render_table_pdf(
        lab="Red Kettle Outreach Lab",
        header_lines=_header("Quinn Notreal", "2026-07-21"),
        pages=[scan_panel],
        title="Synthetic flatbed source",
    )
    flat = _degrade(
        flat_source, 1, dpi=180, angle=1.3, blur=0.6, noise_sigma=16,
        shade=False, seed=SEED + 5,
    )
    flat_title = "Noisy flatbed scan"
    flat_description = "A skewed, blurry, noisy grayscale scan of a four-row panel."
    flat_note = f"Simulated flatbed scan. No text layer. Seed {SEED + 5}."
    _check_language(flat_title, flat_description, flat_note)
    cards.append({
        "id": "flatbed-scan",
        "title": flat_title,
        "description": flat_description,
        "files": [{"file": "edge_flatbed_scan.jpg", "label": "Load edge_flatbed_scan.jpg"}],
    })
    files["edge_flatbed_scan.jpg"] = _jpeg_bytes(flat, 60)
    truth.append(_truth(
        case_id="flatbed-scan", title=flat_title, description=flat_description, note=flat_note,
        file_name="edge_flatbed_scan.jpg", lab="Red Kettle Outreach Lab",
        patient_name="Quinn Notreal", collected="2026-07-21", rows=scan_panel,
    ))

    ink_rows = [
        ("Glucose", "101", "mg/dL", "70-99", None),
        ("Hemoglobin A1c", "5.7", "%", "4.0-5.6", None),
        ("ALT", "24", "U/L", "7-56", None),
    ]
    _require_catalog("handwritten", ink_rows)
    ink_title = "Pen-style margin note"
    ink_description = "A typed table plus a jittered pen-style note in the margin, as a PDF and as a PNG."
    ink_note = (
        "The table is PDF text. The note is an image of jittered letters, not text, reading "
        "'repeat copy — synthetic'. The PNG is a raster of the whole page, so both the table and the note go through OCR."
    )
    _check_language(ink_title, ink_description, ink_note)
    ink_pdf = render_handwritten_pdf(
        lab="Margin Note Diagnostics",
        header_lines=_header("Avery Example", "2026-03-02"),
        rows=ink_rows,
        note_font=fonts["regular"],
    )
    ink_png = rasterize_pdf_page(ink_pdf, 1, dpi=150)
    cards.append({
        "id": "handwritten",
        "title": ink_title,
        "description": ink_description,
        "files": [
            {"file": "edge_handwritten_margin.pdf", "label": "Load edge_handwritten_margin.pdf"},
            {"file": "edge_handwritten_margin.png", "label": "Load edge_handwritten_margin.png"},
        ],
    })
    files["edge_handwritten_margin.pdf"] = ink_pdf
    files["edge_handwritten_margin.png"] = ink_png
    for name in ("edge_handwritten_margin.pdf", "edge_handwritten_margin.png"):
        truth.append(_truth(
            case_id="handwritten", title=ink_title, description=ink_description, note=ink_note,
            file_name=name, lab="Margin Note Diagnostics",
            patient_name="Avery Example", collected="2026-03-02", rows=ink_rows,
        ))

    return cards, truth, files


def main() -> None:
    cards, truth, files = build()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    for name, payload in files.items():
        (OUTPUT_DIR / name).write_bytes(payload)
    # Drop files left from an earlier generation that this script no longer writes.
    keep = set(files) | {"manifest.json", "ground_truth.json"}
    for path in OUTPUT_DIR.iterdir():
        if path.name not in keep and path.is_file():
            path.unlink()
    (OUTPUT_DIR / "manifest.json").write_text(
        json.dumps(cards, indent=2) + "\n", encoding="utf-8"
    )
    (OUTPUT_DIR / "ground_truth.json").write_text(
        json.dumps(truth, indent=2) + "\n", encoding="utf-8"
    )
    print(f"Wrote {len(files)} files, manifest.json, and ground_truth.json to {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
