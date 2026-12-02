"""Pass/fail and agreement logic for the extraction reliability harness."""

import sys
from pathlib import Path

import pytest

from labtrail_reliability import (
    POLICIES,
    REGION_CONFIDENCE_FLOOR,
    AgreementScore,
    ConditionMeasurement,
    RowSnapshot,
    combine_agreements,
    compare_reads,
    describe_candidate_reliability,
    exit_status,
    extraction_activity_lines,
    judge,
    perturbation_pairs,
    render_case_failures,
    render_verdict_markdown,
    repeatability_pairs,
    share_activity_line,
    summarize_extraction,
)
from labtrail_workflow import find_interpretive_language

ROOT = Path(__file__).resolve().parents[1]


def _row(value: str, unit: str = "mg/dL", interval: str = "70-99") -> RowSnapshot:
    return RowSnapshot(value, unit, interval)


def _measurement(
    name: str,
    row_exact: int,
    truth_rows: int = 27,
    *,
    repeatability: AgreementScore | None = None,
    perturbation: AgreementScore | None = None,
    accuracy_failures: tuple[str, ...] = (),
) -> ConditionMeasurement:
    return ConditionMeasurement(
        name=name,
        truth_rows=truth_rows,
        row_exact=row_exact,
        repeatability=repeatability or AgreementScore(3, 3),
        perturbation=perturbation,
        accuracy_failures=accuracy_failures,
    )


def test_identical_reads_agree() -> None:
    rows = {"Glucose": _row("104"), "LDL Cholesterol": _row("131", "mg/dL", "<100")}
    pair = compare_reads(rows, dict(rows), left_label="run 1", right_label="run 2")
    assert pair.rate == 1
    assert pair.disagreements == ()


def test_value_mismatch_names_the_field_and_both_readings() -> None:
    pair = compare_reads(
        {"Glucose": _row("104")},
        {"Glucose": _row("10A")},
        left_label="scan/harbor/seed1 run 1",
        right_label="scan/harbor/seed1 run 2",
    )
    assert pair.agreed == 0
    assert pair.analytes == 1
    assert pair.disagreements == (
        "Glucose value scan/harbor/seed1 run 1 “104” vs scan/harbor/seed1 run 2 “10A”",
    )


def test_union_comparison_treats_an_extra_row_as_a_disagreement() -> None:
    pair = compare_reads(
        {"Glucose": _row("104")},
        {},
        left_label="run 1",
        right_label="run 2",
    )
    assert "Glucose missing from run 2" in pair.disagreements
    assert pair.rate == 0


def test_ground_truth_list_counts_two_misses_as_agreement() -> None:
    pair = compare_reads(
        {},
        {},
        left_label="photo/seed1",
        right_label="photo/seed2",
        analytes=("Glucose", "Hemoglobin A1c"),
    )
    assert pair.agreed == 2
    assert pair.rate == 1
    assert pair.disagreements == ()


def test_repeatability_requires_two_runs_and_flags_a_changed_reread() -> None:
    first = {"Glucose": _row("6.3", "mmol/L", "3.9-5.5")}
    with pytest.raises(ValueError, match="at least two"):
        repeatability_pairs([first], "pdf/harbor")
    stable = repeatability_pairs([first, dict(first)], "pdf/harbor")
    assert combine_agreements(stable).rate == 1
    changed = repeatability_pairs(
        [first, {"Glucose": _row("63", "mmol/L", "3.9-5.5")}],
        "pdf/harbor",
    )
    score = combine_agreements(changed)
    assert score.rate == 0
    assert "63" in score.disagreements[0]


def test_perturbation_agreement_is_pairwise_and_not_an_accuracy_score() -> None:
    wrong = {"Glucose": _row("16", "mg/dL", "70-99")}
    pairs = perturbation_pairs(
        [
            ("photo/harbor/seed1", wrong),
            ("photo/harbor/seed2", dict(wrong)),
            ("photo/harbor/seed3", {"Glucose": _row("104")}),
        ],
        ("Glucose",),
    )
    score = combine_agreements(pairs)
    # Three pairs, and only seed1 vs seed2 agree. Both of those readings are wrong.
    assert score.agreed == 1
    assert score.compared == 3
    assert len(score.disagreements) == 2


def test_native_pdf_at_the_design_target_passes_and_does_not_block() -> None:
    verdict = judge(_measurement("pdf", 9, 9))
    assert verdict.status == "PASS"
    assert verdict.meets_design_target
    assert not verdict.blocks_harness


def test_native_pdf_below_98_percent_fails_the_required_gate() -> None:
    verdict = judge(_measurement("pdf", 8, 9))
    assert verdict.status == "FAIL"
    assert verdict.blocks_harness
    assert "98%" in verdict.reasons[0]
    assert exit_status([verdict]) == 1


def test_scan_just_under_90_percent_fails_and_is_not_a_pass() -> None:
    # 24/27 is 88.9%, which rounds to 89% and is still under the 90% target.
    verdict = judge(_measurement("scan", 24, 27, accuracy_failures=("scan/st: LDL value",)))
    assert verdict.row_exact == 24
    assert not verdict.meets_design_target
    assert verdict.status == "FAIL"
    assert not verdict.blocks_harness
    assert "not counted as meeting" in " ".join(verdict.reasons)


def test_photo_miss_stays_a_failure_and_strict_mode_exits_nonzero() -> None:
    photo = judge(_measurement("photo", 7, 27, perturbation=AgreementScore(4, 9)))
    pdf = judge(_measurement("pdf", 9, 9, perturbation=None))
    assert photo.status == "FAIL"
    assert "90%" in photo.reasons[0]
    assert exit_status([pdf, photo]) == 0
    assert exit_status([pdf, photo], strict=True) == 1
    markdown = render_verdict_markdown([pdf, photo])
    photo_row = next(line for line in markdown.splitlines() if line.startswith("| `photo`"))
    assert "**FAIL**" in photo_row
    assert "**PASS**" not in photo_row
    assert "1 passed, 1 failed" in markdown
    assert "not counted as meeting the design target" in photo_row


def test_repeatability_miss_blocks_even_on_a_known_image_gap() -> None:
    verdict = judge(
        _measurement("photo", 7, 27, repeatability=AgreementScore(2, 3))
    )
    assert verdict.blocks_harness
    assert "repeatability" in verdict.reasons[1]


def test_empty_repeatability_fails_closed() -> None:
    verdict = judge(_measurement("pdf", 9, 9, repeatability=AgreementScore(0, 0)))
    assert verdict.status == "FAIL"
    assert verdict.blocks_harness


def test_case_failure_sections_keep_the_reason_with_each_case() -> None:
    measurement = _measurement(
        "photo",
        7,
        accuracy_failures=("photo/harbor/seed1: Glucose unit expected “mg/dL” got “mg/dl”",),
        repeatability=AgreementScore(1, 2, ("photo/harbor/seed1 run 1 vs run 2: Glucose value",)),
        perturbation=AgreementScore(1, 3, ("seed1 vs seed2: LDL Cholesterol missing from seed2",)),
    )
    text = render_case_failures([measurement])
    assert "photo/harbor/seed1: Glucose unit expected" in text
    assert "Glucose value" in text
    assert "LDL Cholesterol missing from seed2" in text


def test_review_copy_names_method_and_each_confidence_without_interpretation() -> None:
    text_layer = describe_candidate_reliability(
        "pdf-text-layer",
        {"analyte": 0.99, "value": 0.99, "unit": 0.99, "region": 0.99},
    )
    assert "PDF text layer" in text_layer
    assert "value 99%" in text_layer
    assert "unit 99%" in text_layer
    assert "analyte 99%" in text_layer
    assert "region 99%" in text_layer
    assert "Every row requires review" in text_layer
    assert "withheld" not in text_layer
    assert find_interpretive_language(text_layer) == []

    ocr = describe_candidate_reliability(
        "tesseract-ocr-second-pass",
        {"analyte": 0.7, "value": 0.7, "unit": 0.7, "region": 0.7},
    )
    assert "OCR, second pass" in ocr
    assert "Value and unit confidence are under 80%" in ocr
    assert f"under the {REGION_CONFIDENCE_FLOOR:.0%} share threshold" in ocr
    assert "withheld from shares" in ocr
    assert find_interpretive_language(ocr) == []

    at_floor = describe_candidate_reliability(
        "tesseract-ocr-line",
        {"analyte": 0.8, "value": 0.8, "unit": 0.8, "region": 0.8},
    )
    assert "under" not in at_floor


def test_activity_log_records_method_counts_review_and_share_outcomes() -> None:
    class _Candidate:
        def __init__(self, model: str, region: float) -> None:
            self.model_identifier = model
            self.field_confidences = {
                "analyte": region, "value": region, "unit": region, "region": region,
            }

    summary = summarize_extraction([
        _Candidate("pdf-text-layer", 0.99),
        _Candidate("tesseract-ocr-line", 0.62),
        _Candidate("tesseract-ocr-second-pass", 0.91),
    ])
    lines = extraction_activity_lines("harbor.pdf", summary)
    assert "3 text lines" in lines[0]
    assert "(1 PDF text layer; 1 OCR; 1 OCR, second pass)" in lines[0]
    assert "every line requires review" in lines[0]
    assert "withheld from shares" in lines[1]
    assert find_interpretive_language(" ".join(lines)) == []

    clear = share_activity_line("Dr. Synthetic", results=3, passed_pages=3, withheld=())
    held = share_activity_line(
        "Dr. Synthetic",
        results=3,
        passed_pages=2,
        withheld=[("scan.jpg p.1", "withheld: hidden text was still readable after masking")],
    )
    assert "passed the OCR leak check" in clear
    assert "withheld" not in clear
    assert "withheld 1: scan.jpg p.1 — hidden text was still readable after masking" in held
    assert find_interpretive_language(clear + held) == []


def test_benchmark_conditions_use_the_reliability_policies() -> None:
    sys.path.insert(0, str(ROOT / "scripts"))
    import benchmark_extraction

    assert [condition.name for condition in benchmark_extraction.CONDITIONS] == [
        policy.name for policy in POLICIES
    ]
    assert benchmark_extraction.REPEAT_RUNS >= 2
