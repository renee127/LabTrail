"""Edge-case samples exist, load, and parse without crashing.

Exact field scores live in docs/edge_case_results.md. These tests stay green when
a layout is only partly read.
"""

import json
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import pytest
from streamlit.testing.v1 import AppTest

from labtrail_extraction import extract_document_ocr_line_candidates
from labtrail_workflow import find_interpretive_language


ROOT = Path(__file__).resolve().parents[1]
EDGE = ROOT / "samples" / "edge_cases"
DEMO_PDFS = [
    "coastal_specialty_2026-09-03.pdf",
    "harbor_reference_2026-02-10.pdf",
    "st_brigid_hospital_2026-05-18.pdf",
]
MIME = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
}
NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)


def _manifest() -> list[dict]:
    return json.loads((EDGE / "manifest.json").read_text(encoding="utf-8"))


def _truth() -> list[dict]:
    return json.loads((EDGE / "ground_truth.json").read_text(encoding="utf-8"))


def _truth_by_file() -> dict[str, dict]:
    return {record["file"]: record for record in _truth()}


def test_demo_loader_still_sees_only_the_original_three_pdfs() -> None:
    assert sorted(path.name for path in (ROOT / "samples").glob("*.pdf")) == DEMO_PDFS


def test_edge_manifest_and_ground_truth_agree() -> None:
    manifest = _manifest()
    truth = _truth_by_file()
    assert len(manifest) >= 10
    listed = [item["file"] for case in manifest for item in case["files"]]
    assert listed
    assert set(listed) == set(truth)
    for case in manifest:
        assert case["title"].strip()
        assert case["description"].strip()
        assert find_interpretive_language(f"{case['title']} {case['description']}") == []
        for item in case["files"]:
            record = truth[item["file"]]
            assert record["case_id"] == case["id"]
            assert record["source_lab"]
            assert isinstance(record["results"], list)
            for row in record["results"]:
                assert row["analyte"]
                assert "value" in row and "unit" in row
                assert "reference_interval" in row and "flag" in row


@pytest.mark.parametrize("record", _truth(), ids=lambda record: record["file"])
def test_edge_case_file_loads_and_parses(record: dict) -> None:
    path = EDGE / record["file"]
    data = path.read_bytes()
    assert len(data) > 500
    if path.suffix.lower() == ".pdf":
        assert data.startswith(b"%PDF")
    elif path.suffix.lower() == ".png":
        assert data.startswith(b"\x89PNG")
    else:
        assert data.startswith(b"\xff\xd8")
    result = extract_document_ocr_line_candidates(
        source_bytes=data,
        mime_type=MIME[path.suffix.lower()],
        report_id=uuid4(),
        extraction_job_id=uuid4(),
        extracted_at=NOW,
    )
    assert result.page_inventories
    assert result.candidates is not None
    assert all(candidate.page_number >= 1 for candidate in result.candidates)


def test_edge_case_section_loads_one_report_like_the_demo_samples() -> None:
    at = AppTest.from_file("../app.py", default_timeout=120)
    at.run()
    assert any(item.value == "Load synthetic lab result edge cases" for item in at.subheader)
    assert any(button.label == "Load 3 synthetic sample reports" for button in at.button)
    assert find_interpretive_language(
        "\n".join(item.value for item in list(at.markdown) + list(at.caption) + list(at.subheader))
    ) == []

    button = next(item for item in at.button if item.label == "Load edge_no_flags.pdf")
    button.click()
    at.run(timeout=120)
    assert not at.exception
    reports = at.session_state["reports"]
    assert len(reports) == 1
    report = next(iter(reports.values()))
    assert report["filename"] == "edge_no_flags.pdf"
    assert report["suggestion"].source_lab == "Northwind Outreach Laboratory"
    assert any(button.label == "Load 3 synthetic sample reports" for button in at.button)
