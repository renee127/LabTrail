"""Score the OCR extraction prototype against hand-labeled synthetic reports.

Each synthetic report is rendered under several conditions (native PDF, a second
layout, simulated scans, simulated phone photos). Every extracted row is compared
with ground truth field by field. The same file is extracted twice for
repeatability, and the scan/photo seeds are compared for perturbation agreement.
A pass/fail verdict is printed for each condition. Results go to stdout and
docs/benchmark_results.md.

Run from the repository root:

    python3 scripts/benchmark_extraction.py
    python3 scripts/benchmark_extraction.py --strict
    python3 scripts/benchmark_extraction.py --edge-cases

The command exits 0 when native-PDF accuracy and same-bytes repeatability hold.
Image conditions that miss their design target are printed as FAIL either way.
``--strict`` also exits 1 when any condition misses its design target.
"""

import sys
from collections import defaultdict
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from io import BytesIO
from pathlib import Path
from uuid import uuid4

import numpy as np
import pytesseract
from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from labtrail_agent import run_extraction_agent  # noqa: E402
from labtrail_redaction import rasterize_pdf_page  # noqa: E402
from labtrail_reliability import (  # noqa: E402
    ConditionMeasurement,
    ConditionVerdict,
    RowSnapshot,
    combine_agreements,
    exit_status,
    judge,
    perturbation_pairs,
    render_case_failures,
    render_verdict_markdown,
    repeatability_pairs,
)
from labtrail_workflow import (  # noqa: E402
    ANALYTE_LABELS,
    is_result_like,
    suggest_analyte_code,
    suggest_report_metadata,
)
from make_synthetic_reports import PATIENT_NAME, REPORTS, render_report  # noqa: E402


RESULTS_PATH = ROOT / "docs" / "benchmark_results.md"
DEGRADED_SEEDS = (1, 2, 3)
EXTRACTED_AT = datetime(2026, 1, 1, tzinfo=timezone.utc)
# Two extractions of each rendered file. The second is only for repeatability.
REPEAT_RUNS = 2


# ---------------------------------------------------------------- conditions

def _to_jpeg(image: Image.Image, quality: int) -> bytes:
    out = BytesIO()
    image.convert("RGB").save(out, format="JPEG", quality=quality)
    return out.getvalue()


def _add_noise(image: Image.Image, sigma: float, rng: np.random.Generator) -> Image.Image:
    pixels = np.asarray(image.convert("L"), dtype=np.float32)
    pixels += rng.normal(0, sigma, pixels.shape)
    return Image.fromarray(np.clip(pixels, 0, 255).astype(np.uint8))


def simulate_scan(pdf: bytes, seed: int) -> tuple[bytes, str]:
    """Flatbed scan: 200 dpi, slight skew, mild blur and noise, JPEG."""
    rng = np.random.default_rng(seed)
    page = Image.open(BytesIO(rasterize_pdf_page(pdf, 1, dpi=200)))
    page = page.rotate(rng.uniform(-1.5, 1.5), expand=True, fillcolor="white")
    page = page.filter(ImageFilter.GaussianBlur(0.6))
    page = _add_noise(page, 12, rng)
    return _to_jpeg(page, 70), "image/jpeg"


def simulate_photo(pdf: bytes, seed: int) -> tuple[bytes, str]:
    """Phone photo: low resolution, more skew, uneven lighting, blur, heavy JPEG."""
    rng = np.random.default_rng(seed)
    page = Image.open(BytesIO(rasterize_pdf_page(pdf, 1, dpi=110))).convert("L")
    page = page.rotate(rng.uniform(-3.5, 3.5), expand=True, fillcolor=235)
    pixels = np.asarray(page, dtype=np.float32)
    height, width = pixels.shape
    shade = np.linspace(1.0, 0.65, width)[None, :] * np.linspace(1.0, 0.85, height)[:, None]
    page = Image.fromarray(np.clip(pixels * shade, 0, 255).astype(np.uint8))
    page = page.filter(ImageFilter.GaussianBlur(0.9))
    page = _add_noise(page, 10, rng)
    return _to_jpeg(page, 55), "image/jpeg"


@dataclass(frozen=True)
class Condition:
    name: str
    description: str
    layout: str
    seeds: tuple[int, ...]
    make: Callable[[bytes, int], tuple[bytes, str]]


CONDITIONS = (
    Condition("pdf", "Native PDF, 4-column table", "table", (0,),
              lambda pdf, _: (pdf, "application/pdf")),
    Condition("pdf-flagged", "Native PDF, H/L flag column before units", "flagged", (0,),
              lambda pdf, _: (pdf, "application/pdf")),
    Condition("scan", "Simulated scan: 200 dpi, ±1.5° skew, blur, noise, JPEG q70",
              "table", DEGRADED_SEEDS, simulate_scan),
    Condition("photo", "Simulated phone photo: 110 dpi, ±3.5° skew, shading, blur, JPEG q55",
              "table", DEGRADED_SEEDS, simulate_photo),
    Condition("scan-flagged", "Simulated scan of the flagged layout", "flagged",
              DEGRADED_SEEDS, simulate_scan),
)


# ---------------------------------------------------------------- scoring

FIELDS = ("value", "unit", "reference_interval")


@dataclass
class Score:
    truth_rows: int = 0
    found: int = 0
    correct: dict[str, int] = field(default_factory=lambda: dict.fromkeys(FIELDS, 0))
    row_exact: int = 0
    extra_rows: int = 0
    metadata_checks: int = 0
    metadata_correct: int = 0
    misses: list[str] = field(default_factory=list)

    def pct(self, numerator: int, denominator: int | None = None) -> str:
        denominator = self.truth_rows if denominator is None else denominator
        return f"{100 * numerator / denominator:.0f}%" if denominator else "n/a"


@dataclass
class ObservedDocument:
    """One rendered file, extracted REPEAT_RUNS times, plus its ground truth."""

    label: str
    report_file: str
    runs: list[dict[str, RowSnapshot]]
    truth: dict[str, RowSnapshot]


def _extract(data: bytes, mime: str):
    """The benchmark scores the extraction agent, which is the upload path."""
    outcome = run_extraction_agent(
        source_bytes=data, mime_type=mime, report_id=uuid4(),
        extraction_job_id=uuid4(), extracted_at=EXTRACTED_AT,
    )
    return outcome.result, outcome.trace


def _empty_agent_stats() -> dict:
    return {"documents": 0, "retries": 0, "revised": 0, "flagged": 0, "stops": {}}


def _accumulate_agent(stats: dict, trace: dict) -> None:
    stats["documents"] += 1
    stats["retries"] += len(trace.get("retries") or [])
    stats["revised"] += int(trace.get("rows_revised") or 0)
    stats["flagged"] += int(trace.get("rows_flagged") or 0)
    reason = str(trace.get("stop_reason") or "")
    stats["stops"][reason] = stats["stops"].get(reason, 0) + 1


def _analyte_label(raw_name: str) -> str:
    code = suggest_analyte_code(raw_name)
    if code is None:
        return raw_name
    return ANALYTE_LABELS.get(code, raw_name)


def rows_from_result(result) -> dict[str, RowSnapshot]:
    """Result-like rows keyed by the suggested analyte name."""
    rows: dict[str, RowSnapshot] = {}
    for candidate in result.candidates:
        if not is_result_like(candidate):
            continue
        key = _analyte_label(candidate.raw_analyte_name)
        if key in rows:
            key = f"{key} ({candidate.row_index})"
        rows[key] = RowSnapshot(
            candidate.raw_value, candidate.raw_unit, candidate.reference_interval
        )
    return rows


def rows_from_truth(report: dict) -> dict[str, RowSnapshot]:
    rows: dict[str, RowSnapshot] = {}
    for name, value, unit, interval, _flag in report["rows"]:
        rows[_analyte_label(name)] = RowSnapshot(value, unit, interval)
    return rows


def score_document(score: Score, result, report: dict, label: str) -> None:
    meta = suggest_report_metadata(result)
    for ok in (
        meta.source_lab == report["lab"],
        meta.patient_name == PATIENT_NAME,
        meta.collected == date.fromisoformat(report["collected"]),
    ):
        score.metadata_checks += 1
        score.metadata_correct += ok

    rows = [c for c in result.candidates if is_result_like(c)]
    unmatched = list(rows)
    for name, value, unit, interval, _flag in report["rows"]:
        score.truth_rows += 1
        code = suggest_analyte_code(name)
        match = next(
            (c for c in unmatched if suggest_analyte_code(c.raw_analyte_name) == code),
            None,
        )
        if match is None:
            near = next(
                (c.raw_analyte_name for c in result.candidates
                 if name.split()[0].lower() in c.raw_analyte_name.lower()),
                "(no line)",
            )
            score.misses.append(f"{label}: {name} not found as a result row; OCR line: “{near}”")
            continue
        unmatched.remove(match)
        score.found += 1
        got = {"value": match.raw_value, "unit": match.raw_unit,
               "reference_interval": match.reference_interval}
        want = {"value": value, "unit": unit, "reference_interval": interval}
        wrong = [f for f in FIELDS if got[f] != want[f]]
        for f in FIELDS:
            score.correct[f] += f not in wrong
        if wrong:
            score.misses.append(
                f"{label}: {name} " + ", ".join(f"{f} expected “{want[f]}” got “{got[f]}”" for f in wrong)
            )
        else:
            score.row_exact += 1
    score.extra_rows += len(unmatched)


def _measure(condition: Condition, score: Score, documents: list[ObservedDocument]) -> ConditionMeasurement:
    repeat_pairs = [
        pair
        for document in documents
        for pair in repeatability_pairs(document.runs, document.label)
    ]
    repeatability = combine_agreements(repeat_pairs)
    by_report: dict[str, list[tuple[str, Mapping[str, RowSnapshot]]]] = defaultdict(list)
    truth_by_report: dict[str, dict[str, RowSnapshot]] = {}
    for document in documents:
        by_report[document.report_file].append((document.label, document.runs[0]))
        truth_by_report[document.report_file] = document.truth
    perturb_pairs = [
        pair
        for report_file, variants in by_report.items()
        for pair in perturbation_pairs(variants, tuple(truth_by_report[report_file]))
    ]
    perturbation = combine_agreements(perturb_pairs) if perturb_pairs else None
    return ConditionMeasurement(
        name=condition.name,
        truth_rows=score.truth_rows,
        row_exact=score.row_exact,
        repeatability=repeatability,
        perturbation=perturbation,
        accuracy_failures=tuple(score.misses),
    )


def run() -> tuple[dict[str, Score], list[ConditionMeasurement], dict[str, dict]]:
    scores: dict[str, Score] = {}
    measurements: list[ConditionMeasurement] = []
    agent_stats: dict[str, dict] = {}
    for condition in CONDITIONS:
        score = scores[condition.name] = Score()
        agent_stats[condition.name] = _empty_agent_stats()
        documents: list[ObservedDocument] = []
        for report in REPORTS:
            pdf = render_report(report, condition.layout)
            truth = rows_from_truth(report)
            for seed in condition.seeds:
                data, mime = condition.make(pdf, seed)
                label = f"{condition.name}/{report['file'].split('_')[0]}" + (f"/seed{seed}" if seed else "")
                runs = []
                first = None
                for run_index in range(1, REPEAT_RUNS + 1):
                    print(f"extracting {label} run {run_index}/{REPEAT_RUNS}", file=sys.stderr)
                    result, trace = _extract(data, mime)
                    if first is None:
                        first = result
                        _accumulate_agent(agent_stats[condition.name], trace)
                    runs.append(rows_from_result(result))
                score_document(score, first, report, label)
                documents.append(ObservedDocument(label, report["file"], runs, truth))
        measurements.append(_measure(condition, score, documents))
    return scores, measurements, agent_stats


# ---------------------------------------------------------------- report

def _agent_section(agent_stats: dict[str, dict]) -> str:
    lines = [
        "## Extraction agent",
        "",
        "Scored rows come from `labtrail_agent.run_extraction_agent`, the same call the upload "
        "page uses. The primary read is still the text layer or Tesseract. The agent then checks "
        "rows and retries only rows that fail, inside a step and time budget. Counts below are "
        "the first extraction of each rendered file (the extraction that is scored). The second "
        "extraction is only for repeatability.",
        "",
        "| Condition | Documents | Retry attempts | Rows revised | Rows flagged | Stop reasons |",
        "|---|---:|---:|---:|---:|---|",
    ]
    for condition in CONDITIONS:
        stats = agent_stats[condition.name]
        stops = ", ".join(f"{reason} {count}" for reason, count in sorted(stats["stops"].items())) or "—"
        lines.append(
            f"| `{condition.name}` | {stats['documents']} | {stats['retries']} | "
            f"{stats['revised']} | {stats['flagged']} | {stops} |"
        )
    lines.append("")
    return "\n".join(lines)


def render(
    scores: dict[str, Score],
    verdicts: list[ConditionVerdict],
    measurements: list[ConditionMeasurement],
    agent_stats: dict[str, dict] | None = None,
) -> str:
    lines = [
        "# Extraction benchmark results",
        "",
        f"Generated {datetime.now():%Y-%m-%d} by `scripts/benchmark_extraction.py` "
        f"with Tesseract {pytesseract.get_tesseract_version()}.",
        "",
        "The extractor is the extraction agent in `labtrail_agent.py`. It plans from the file, "
        "then reads native PDFs from their embedded text layer (plus OCR for text drawn as images) "
        "and reads scans and photos with OCR. Rows that fail a check can be revised or re-read. "
        "Every report is synthetic (3 fictional labs × 3 results). Degraded conditions are "
        f"rendered with seeds {', '.join(map(str, DEGRADED_SEEDS))}, so each covers 27 result rows; "
        "native PDF conditions cover 9. Each rendered file is extracted "
        f"{REPEAT_RUNS} times for same-bytes repeatability. Seeds of one report are the "
        "perturbed variants used for agreement.",
        "",
        "**Row exact** means value, unit, and reference range all match ground truth. "
        "The design target (NFR-09) is ≥ 98% for machine PDFs and ≥ 90% for scans and photos. "
        "A condition under its target is a failure. This report does not call that condition a pass.",
        "",
        "| Condition | Description | Rows | Found | Value | Unit | Ref. range | Row exact | Extra rows | Metadata |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for condition in CONDITIONS:
        s = scores[condition.name]
        lines.append(
            f"| `{condition.name}` | {condition.description} | {s.truth_rows} | {s.pct(s.found)} | "
            f"{s.pct(s.correct['value'])} | {s.pct(s.correct['unit'])} | "
            f"{s.pct(s.correct['reference_interval'])} | **{s.pct(s.row_exact)}** | {s.extra_rows} | "
            f"{s.pct(s.metadata_correct, s.metadata_checks)} |"
        )
    lines += ["", render_verdict_markdown(verdicts), ""]
    if agent_stats is not None:
        lines += [_agent_section(agent_stats), ""]
    lines += [render_case_failures(measurements)]
    lines += [
        "",
        "## Caveats",
        "",
        "- Nine distinct result rows and one font; real reports vary far more.",
        "- Scans and photos are simulated, not captured with real devices.",
        "- Scores depend on the Tesseract build named above. Another build can move an image "
        "condition across the 90% line.",
        "- Perturbation agreement counts two identical misses as agreement. It is reported "
        "next to accuracy and is not a second way to pass.",
        "- Every extracted row still requires patient review, so misses become review work, "
        "not silent errors.",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if "--edge-cases" in args:
        if any(arg != "--edge-cases" for arg in args):
            print(
                "Usage: python3 scripts/benchmark_extraction.py [--strict | --edge-cases]",
                file=sys.stderr,
            )
            return 2
        from benchmark_edge_cases import main as edge_main
        return edge_main([])
    strict = "--strict" in args
    unknown = [arg for arg in args if arg != "--strict"]
    if unknown:
        print(
            "Usage: python3 scripts/benchmark_extraction.py [--strict | --edge-cases]",
            file=sys.stderr,
        )
        return 2
    scores, measurements, agent_stats = run()
    verdicts = [judge(measurement) for measurement in measurements]
    markdown = render(scores, verdicts, measurements, agent_stats)
    RESULTS_PATH.parent.mkdir(exist_ok=True)
    RESULTS_PATH.write_text(markdown, encoding="utf-8")
    print(markdown)
    return exit_status(verdicts, strict=strict)


if __name__ == "__main__":
    raise SystemExit(main())
