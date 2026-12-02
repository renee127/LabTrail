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


SAMPLE_BUTTON = "Load 3 synthetic sample reports"
EDGE_BUTTON = "Load synthetic lab result edge cases"


def _edge_files() -> list[str]:
    return [item["file"] for case in _manifest() for item in case["files"]]


def _duplicate_warnings(at: AppTest) -> list:
    return [item for item in at.warning if "already uploaded" in item.value]


def _visible_copy(at: AppTest) -> str:
    parts = [item.value for item in list(at.markdown) + list(at.caption) + list(at.subheader)]
    parts += [item.label for item in list(at.button) + list(at.expander)]
    return "\n".join(parts)


def test_edge_cases_load_from_one_button_under_the_samples() -> None:
    at = AppTest.from_file("../app.py", default_timeout=30)
    at.run()
    labels = [button.label for button in at.button]
    assert SAMPLE_BUTTON in labels
    assert EDGE_BUTTON in labels
    assert labels.index(EDGE_BUTTON) == labels.index(SAMPLE_BUTTON) + 1
    assert not any(label.startswith("Load edge_") for label in labels)
    assert not any(item.value == EDGE_BUTTON for item in at.subheader)
    details = next(item for item in at.expander if item.label == "What's in the edge-case set?")
    assert details.proto.expanded is False
    copy = _visible_copy(at)
    assert "Synthetic data only" in copy
    assert "already in this session is skipped" in copy
    assert "reviewed before it enters the record" in copy
    assert "Flag column" in copy
    assert "H, L, *, HH, and LL printed between the value and the unit." in copy
    assert "docs/edge_case_results.md" in copy
    assert find_interpretive_language(copy) == []


def test_edge_case_button_loads_every_file_once() -> None:
    expected = _edge_files()
    at = AppTest.from_file("../app.py", default_timeout=120)
    at.run()
    next(button for button in at.button if button.label == EDGE_BUTTON).click()
    at.run(timeout=300)
    assert not at.exception
    assert not at.error
    reports = at.session_state["reports"]
    assert sorted(report["filename"] for report in reports.values()) == sorted(expected)
    assert all(report["confirmed"] is None for report in reports.values())
    no_flags = next(report for report in reports.values() if report["filename"] == "edge_no_flags.pdf")
    assert no_flags["suggestion"].source_lab == "Northwind Outreach Laboratory"
    assert any(item.value == "Confirm report details" for item in at.subheader)
    assert any(button.label == SAMPLE_BUTTON for button in at.button)
    assert _duplicate_warnings(at) == []

    next(button for button in at.button if button.label == EDGE_BUTTON).click()
    at.run(timeout=120)
    assert not at.exception
    assert len(at.session_state["reports"]) == len(expected)
    skipped = _duplicate_warnings(at)
    assert len(skipped) == 1
    assert "identical to reports already uploaded" in skipped[0].value

    next(button for button in at.button if button.label == SAMPLE_BUTTON).click()
    at.run(timeout=180)
    assert not at.exception
    loaded = at.session_state["reports"]
    assert len(loaded) == len(expected) + len(DEMO_PDFS)
    assert set(DEMO_PDFS).issubset({report["filename"] for report in loaded.values()})

    next(button for button in at.button if button.label == SAMPLE_BUTTON).click()
    at.run(timeout=120)
    assert not at.exception
    assert len(at.session_state["reports"]) == len(expected) + len(DEMO_PDFS)
    sample_skips = _duplicate_warnings(at)
    assert len(sample_skips) == len(DEMO_PDFS)
    assert all("identical to a report already uploaded" in item.value for item in sample_skips)
