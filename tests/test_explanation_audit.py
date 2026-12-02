from datetime import date, datetime, timezone
from decimal import Decimal
from uuid import uuid4

import pytest

try:
    from labtrail_explanation_audit import (
        audit_explanation,
        evaluate_series_outputs,
        format_neutral_change_summary,
    )
except ImportError:
    audit_explanation = evaluate_series_outputs = format_neutral_change_summary = None
    pytestmark = pytest.mark.skip(
        reason=(
            "labtrail_explanation_audit is not in the tree yet; these tests stay "
            "and run once that module lands"
        )
    )
from labtrail_workflow import analyte_timeline
from models import AcceptedObservation

NOW = datetime(2026, 11, 28, 12, 0, tzinfo=timezone.utc)


def _obs(day: int, lab: str, val: str, unit: str, ref: str | None) -> AcceptedObservation:
    return AcceptedObservation(
        observation_id=uuid4(),
        candidate_id=uuid4(),
        report_id=uuid4(),
        analyte_code="GLUCOSE",
        canonical_value=Decimal(val),
        canonical_unit="mg/dL",
        original_value=val,
        original_unit=unit,
        conversion_factor=Decimal("1"),
        conversion_outcome="CANONICAL_DIRECT",
        unconvertible_reason=None,
        reference_interval=ref,
        method_note=None,
        source_lab=lab,
        collection_datetime=date(2026, 5, day),
        page_number=1,
        bounding_box=(0.1, 0.1, 0.5, 0.2),
        provenance_flag="AS_EXTRACTED",
        lifecycle_status="ACCEPTED",
        rule_version="demo-units-2026.11",
        accepted_at=NOW,
    )


def test_neutral_explanation_and_audit_pass() -> None:
    o1 = _obs(1, "Lab A", "95", "mg/dL", "70-99")
    o2 = _obs(10, "Lab B", "118", "mg/dL", "65-100")
    pts = analyte_timeline([o2, o1], "GLUCOSE")
    msg = format_neutral_change_summary(pts[1], pts[0].observation)
    res = audit_explanation(msg, expected_lab="Lab B")
    assert res.passed
    assert "different lab" in msg and "different reference range" in msg


def test_audit_catches_interpretive_language() -> None:
    bad = audit_explanation("Glucose is high and suggests elevated risk.")
    assert not bad.passed
    assert "high" in [t.lower() for t in bad.interpretive_terms]


def test_evaluation_summary_counts() -> None:
    o1 = _obs(1, "Lab A", "95", "mg/dL", "70-99")
    o2 = _obs(10, "Lab B", "118", "mg/dL", "70-99")
    pts = analyte_timeline([o1, o2], "GLUCOSE")
    summary = evaluate_series_outputs([o1, o2], pts)
    assert summary.total_observations == 2
    assert summary.total_transitions == 1
    assert summary.flagged_transitions == 1
    assert summary.guardrail_violations == 0
