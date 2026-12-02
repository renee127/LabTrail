"""Reliability checks for LabTrail's document extractor.

This is the project's Reliability/Testing feature. It measures whether repeated
extractions of the same synthetic file agree, whether perturbed scan and photo
variants agree, and whether each condition meets its design target. It does not
interpret a lab value.

The running app uses the same region-confidence floor when it decides whether a
source page may be shared. A miss withholds the page. Nothing in this module
accepts a value into the record.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

# Share-time gate in app.py: a page is withheld when any row's region confidence
# is below this floor. Review copy uses the same number.
REGION_CONFIDENCE_FLOOR = 0.8
# Shown on the review row. Acceptance is still required either way.
VALUE_CONFIDENCE_FLOOR = 0.8
# A second extraction of the identical file must match the first on every result row.
REPEATABILITY_REQUIRED = 1.0

METHOD_LABELS = {
    "pdf-text-layer": "PDF text layer",
    "tesseract-ocr-line": "OCR",
    "tesseract-ocr-second-pass": "OCR, second pass",
    "tesseract-ocr-agent-retry": "OCR, row retry",
}

FIELDS = ("value", "unit", "reference_interval")


@dataclass(frozen=True)
class ConditionPolicy:
    """Design target for one benchmark condition.

    ``required`` is a process gate: a miss fails the harness command. Image
    conditions are still judged, and a miss is a FAIL. They are not required
    while this extractor is below the target, so the summary cannot call that
    miss a pass and a local run can still finish.
    """

    name: str
    design_row_exact: float
    required: bool


POLICIES: tuple[ConditionPolicy, ...] = (
    ConditionPolicy("pdf", 0.98, True),
    ConditionPolicy("pdf-flagged", 0.98, True),
    ConditionPolicy("scan", 0.90, False),
    ConditionPolicy("photo", 0.90, False),
    ConditionPolicy("scan-flagged", 0.90, False),
)
POLICY_BY_NAME = {policy.name: policy for policy in POLICIES}


@dataclass(frozen=True)
class RowSnapshot:
    """Value, unit, and reference interval read for one analyte."""

    value: str | None
    unit: str | None
    reference_interval: str | None

    def field(self, name: str) -> str | None:
        return getattr(self, name)


@dataclass(frozen=True)
class PairAgreement:
    """Row-level agreement between two extractions.

    ``analytes`` is the number of keys compared. ``agreed`` is how many of those
    keys were present on both sides with the same value, unit, and reference
    interval, or absent on both sides when a fixed analyte list was supplied.
    """

    left_label: str
    right_label: str
    analytes: int
    agreed: int
    disagreements: tuple[str, ...]

    @property
    def rate(self) -> float:
        if self.analytes == 0:
            return 1.0
        return self.agreed / self.analytes


@dataclass(frozen=True)
class AgreementScore:
    """Several pair comparisons added together."""

    agreed: int
    compared: int
    disagreements: tuple[str, ...] = ()

    @property
    def rate(self) -> float:
        if self.compared == 0:
            return 1.0
        return self.agreed / self.compared


@dataclass(frozen=True)
class ConditionMeasurement:
    name: str
    truth_rows: int
    row_exact: int
    repeatability: AgreementScore
    perturbation: AgreementScore | None
    accuracy_failures: tuple[str, ...] = ()


@dataclass(frozen=True)
class ConditionVerdict:
    name: str
    truth_rows: int
    row_exact: int
    design_target: float
    meets_design_target: bool
    repeatability: AgreementScore
    perturbation: AgreementScore | None
    required: bool
    status: str
    blocks_harness: bool
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class ExtractionReliabilitySummary:
    """How an upload was read, for the activity log."""

    line_count: int
    by_method: Mapping[str, int]
    below_region_floor: int


def format_count(numerator: int, denominator: int) -> str:
    """Percent plus the fraction, so rounding cannot hide a miss."""
    if denominator == 0:
        return "n/a"
    return f"{100 * numerator / denominator:.0f}% ({numerator}/{denominator})"


def _show(value: str | None) -> str:
    return "“None”" if value is None else f"“{value}”"


def compare_reads(
    left: Mapping[str, RowSnapshot],
    right: Mapping[str, RowSnapshot],
    *,
    left_label: str,
    right_label: str,
    analytes: Sequence[str] | None = None,
) -> PairAgreement:
    """Compare two reads.

    With ``analytes`` omitted, the union of extracted keys is compared, so an
    extra row or a dropped row is a disagreement. With ``analytes`` set (the
    ground-truth list), each of those keys is compared and two misses agree
    with each other. That second form is for perturbed variants. It is not an
    accuracy score: two identical wrong readings still agree.
    """
    keys = tuple(analytes) if analytes is not None else tuple(sorted(set(left) | set(right)))
    agreed = 0
    disagreements: list[str] = []
    for key in keys:
        got_left = left.get(key)
        got_right = right.get(key)
        if got_left is None and got_right is None:
            agreed += 1
            continue
        if got_left is None or got_right is None:
            missing = left_label if got_left is None else right_label
            disagreements.append(f"{key} missing from {missing}")
            continue
        wrong = [field for field in FIELDS if got_left.field(field) != got_right.field(field)]
        if not wrong:
            agreed += 1
            continue
        disagreements.append(
            f"{key} "
            + ", ".join(
                f"{field} {left_label} {_show(got_left.field(field))} vs "
                f"{right_label} {_show(got_right.field(field))}"
                for field in wrong
            )
        )
    return PairAgreement(left_label, right_label, len(keys), agreed, tuple(disagreements))


def repeatability_pairs(
    runs: Sequence[Mapping[str, RowSnapshot]],
    label: str,
) -> tuple[PairAgreement, ...]:
    """Compare every later extraction of one file with the first."""
    if len(runs) < 2:
        raise ValueError("Repeatability needs at least two extractions of the same file.")
    return tuple(
        compare_reads(
            runs[0],
            run,
            left_label=f"{label} run 1",
            right_label=f"{label} run {index}",
        )
        for index, run in enumerate(runs[1:], start=2)
    )


def perturbation_pairs(
    variants: Sequence[tuple[str, Mapping[str, RowSnapshot]]],
    analytes: Sequence[str],
) -> tuple[PairAgreement, ...]:
    """Compare every unordered pair of perturbed variants on ground-truth analytes."""
    pairs: list[PairAgreement] = []
    for index, (left_label, left) in enumerate(variants):
        for right_label, right in variants[index + 1 :]:
            pairs.append(
                compare_reads(
                    left,
                    right,
                    left_label=left_label,
                    right_label=right_label,
                    analytes=analytes,
                )
            )
    return tuple(pairs)


def combine_agreements(pairs: Sequence[PairAgreement]) -> AgreementScore:
    disagreements = tuple(
        f"{pair.left_label} vs {pair.right_label}: {item}"
        for pair in pairs
        for item in pair.disagreements
    )
    return AgreementScore(
        agreed=sum(pair.agreed for pair in pairs),
        compared=sum(pair.analytes for pair in pairs),
        disagreements=disagreements,
    )


def judge(measurement: ConditionMeasurement) -> ConditionVerdict:
    """Score one condition against its design target and the repeatability floor.

    Repeatability with nothing compared fails closed. A required condition that
    misses its target blocks the harness. A non-required miss is still ``FAIL``
    and does not block the process.
    """
    try:
        policy = POLICY_BY_NAME[measurement.name]
    except KeyError as error:
        raise ValueError(f"No reliability policy for condition {measurement.name!r}.") from error
    if (
        measurement.truth_rows < 0
        or measurement.row_exact < 0
        or measurement.row_exact > measurement.truth_rows
    ):
        raise ValueError("Row counts are inconsistent.")

    rate = 1.0 if measurement.truth_rows == 0 else measurement.row_exact / measurement.truth_rows
    meets = rate >= policy.design_row_exact
    repeatability_ok = (
        measurement.repeatability.compared > 0
        and measurement.repeatability.rate >= REPEATABILITY_REQUIRED
    )
    reasons: list[str] = []
    if not meets:
        reasons.append(
            f"row exact {format_count(measurement.row_exact, measurement.truth_rows)} "
            f"is below the {policy.design_row_exact:.0%} design target"
        )
    if not repeatability_ok:
        reasons.append(
            "same-bytes repeatability "
            f"{format_count(measurement.repeatability.agreed, measurement.repeatability.compared)} "
            f"is below {REPEATABILITY_REQUIRED:.0%}"
        )
    if not policy.required and not meets:
        reasons.append(
            "this miss is recorded as a failure and is not counted as meeting the design target"
        )
    return ConditionVerdict(
        name=measurement.name,
        truth_rows=measurement.truth_rows,
        row_exact=measurement.row_exact,
        design_target=policy.design_row_exact,
        meets_design_target=meets,
        repeatability=measurement.repeatability,
        perturbation=measurement.perturbation,
        required=policy.required,
        status="PASS" if meets and repeatability_ok else "FAIL",
        blocks_harness=(policy.required and not meets) or not repeatability_ok,
        reasons=tuple(reasons),
    )


def exit_status(verdicts: Sequence[ConditionVerdict], *, strict: bool = False) -> int:
    """0 when the required gates hold. ``strict`` also fails any design-target miss."""
    if strict and any(verdict.status == "FAIL" for verdict in verdicts):
        return 1
    if any(verdict.blocks_harness for verdict in verdicts):
        return 1
    return 0


def _agreement_cell(score: AgreementScore | None) -> str:
    if score is None:
        return "n/a"
    return format_count(score.agreed, score.compared)


def render_verdict_markdown(verdicts: Sequence[ConditionVerdict]) -> str:
    """Pass/fail table. A failed image condition is never labeled PASS."""
    passed = [verdict for verdict in verdicts if verdict.status == "PASS"]
    failed = [verdict for verdict in verdicts if verdict.status == "FAIL"]
    lines = [
        "## Reliability verdict",
        "",
        "Each condition passes only when row exact reaches its design target and a second "
        "extraction of the same file matches the first. The repeatability fraction counts "
        "extracted result rows, not ground-truth rows. A row missed by both extractions is "
        "an accuracy miss, not a repeatability match. Perturbation agreement compares "
        "ground-truth analytes across simulated scan or photo variants, and two misses of "
        "the same analyte count as agreement. That number is not accuracy: a stable wrong "
        "reading still agrees. It does not change the verdict.",
        "",
        f"Design targets: **{len(passed)} passed, {len(failed)} failed.**",
    ]
    if failed:
        lines.append(
            "Failed: "
            + ", ".join(
                f"`{verdict.name}` {format_count(verdict.row_exact, verdict.truth_rows)} "
                f"vs {verdict.design_target:.0%}"
                for verdict in failed
            )
            + "."
        )
    lines += [
        "Required gates are native-PDF row exact and same-bytes repeatability on every "
        "condition. The command exits 0 when those gates hold. An image condition that "
        "misses 90% stays **FAIL** in the table; it is not relabeled as a pass. "
        "`--strict` also exits 1 when any condition misses its design target.",
        "",
        "| Condition | Design target | Row exact | Same-bytes repeatability | Perturbation agreement | Verdict | Why |",
        "|---|---:|---:|---:|---:|---|---|",
    ]
    for verdict in verdicts:
        why = (
            "; ".join(verdict.reasons)
            if verdict.reasons
            else "Meets the design target, and the second extraction matched the first."
        )
        lines.append(
            f"| `{verdict.name}` | {verdict.design_target:.0%} | "
            f"{format_count(verdict.row_exact, verdict.truth_rows)} | "
            f"{_agreement_cell(verdict.repeatability)} | {_agreement_cell(verdict.perturbation)} | "
            f"**{verdict.status}** | {why} |"
        )
    return "\n".join(lines)


def render_case_failures(measurements: Sequence[ConditionMeasurement]) -> str:
    """List the rows and agreements that did not match, with the reason on each."""
    sections = (
        (
            "Misses",
            tuple(item for measurement in measurements for item in measurement.accuracy_failures),
        ),
        (
            "Repeatability mismatches",
            tuple(
                item
                for measurement in measurements
                for item in measurement.repeatability.disagreements
            ),
        ),
        (
            "Perturbation disagreements",
            tuple(
                item
                for measurement in measurements
                if measurement.perturbation is not None
                for item in measurement.perturbation.disagreements
            ),
        ),
    )
    lines: list[str] = []
    for title, items in sections:
        lines += ["", f"## {title}", ""]
        lines += [f"- {item}" for item in items] or ["None."]
    return "\n".join(lines).lstrip("\n")


def describe_candidate_reliability(
    model_identifier: str,
    field_confidences: Mapping[str, float],
) -> str:
    """Review-screen text: method, per-field confidence, and what the floor does.

    Wording stays factual. It does not say whether a value is good or bad.
    """
    missing = [name for name in ("analyte", "value", "unit", "region") if name not in field_confidences]
    if missing:
        raise ValueError(f"Confidence is missing {', '.join(missing)}.")
    method = METHOD_LABELS.get(model_identifier, model_identifier)
    sentence = (
        f"Read by {method}. Confidence: value {field_confidences['value']:.0%}, "
        f"unit {field_confidences['unit']:.0%}, analyte {field_confidences['analyte']:.0%}, "
        f"region {field_confidences['region']:.0%}. Every row requires review."
    )
    notes: list[str] = []
    weak = [label for label in ("value", "unit") if field_confidences[label] < VALUE_CONFIDENCE_FLOOR]
    if weak:
        subject = " and ".join(weak).capitalize()
        verb = "is" if len(weak) == 1 else "are"
        notes.append(
            f"{subject} confidence {verb} under {VALUE_CONFIDENCE_FLOOR:.0%}; "
            "compare the source crop before accepting."
        )
    if field_confidences["region"] < REGION_CONFIDENCE_FLOOR:
        notes.append(
            f"Region confidence is under the {REGION_CONFIDENCE_FLOOR:.0%} share threshold, "
            "so this page is withheld from shares."
        )
    if notes:
        return f"{sentence} {' '.join(notes)}"
    return sentence


def summarize_extraction(candidates: Iterable[object]) -> ExtractionReliabilitySummary:
    """Count extraction methods and rows under the share confidence floor."""
    by_method: dict[str, int] = {}
    below_region = 0
    count = 0
    for candidate in candidates:
        count += 1
        method = candidate.model_identifier
        by_method[method] = by_method.get(method, 0) + 1
        if candidate.field_confidences["region"] < REGION_CONFIDENCE_FLOOR:
            below_region += 1
    return ExtractionReliabilitySummary(count, by_method, below_region)


def extraction_activity_lines(filename: str, summary: ExtractionReliabilitySummary) -> tuple[str, ...]:
    """Activity-log lines for one upload. Every line still requires review."""
    if summary.by_method:
        methods = "; ".join(
            f"{count} {METHOD_LABELS.get(method, method)}"
            for method, count in sorted(summary.by_method.items())
        )
        detail = f" ({methods})"
    else:
        detail = ""
    lines = [
        f"Uploaded {filename}: {summary.line_count} text lines{detail}; every line requires review"
    ]
    if summary.below_region_floor:
        lines.append(
            f"{filename}: {summary.below_region_floor} line(s) have region confidence under "
            f"{REGION_CONFIDENCE_FLOOR:.0%}; a page with such a line is withheld from shares"
        )
    return tuple(lines)


def share_activity_line(
    recipient: str,
    *,
    results: int,
    passed_pages: int,
    withheld: Sequence[tuple[str, str]],
) -> str:
    """Activity-log line for a prepared share, including leak-check outcomes."""
    base = (
        f"Prepared share for {recipient}: {results} results; "
        f"{passed_pages} source page(s) passed the OCR leak check"
    )
    if not withheld:
        return base
    details = "; ".join(
        f"{label} — {reason.removeprefix('withheld: ')}" for label, reason in withheld
    )
    return f"{base}; withheld {len(withheld)}: {details}"
