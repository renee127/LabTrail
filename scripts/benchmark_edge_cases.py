"""Score the synthetic edge-case reports with the upload extraction agent.

This uses the same agent as ``scripts/benchmark_extraction.py`` and the same
upload path as the Streamlit app. Each file is extracted once. Identification
lines are rejected the way the upload page rejects them before review.

A row is exact when the printed analyte, value, unit, reference range, and flag
all match. The verdict is:

* read correctly — every printed result is exact, no extra result remains for
  review, and the suggested lab, name, and date match ground truth
* partial — at least one printed result was found, but a field, an extra row,
  or a metadata suggestion does not match
* fails — none of the printed result rows were found

A date or name that is printed but left blank on purpose (ambiguous day/month,
or a label the suggester does not recognize) is partial: the page shows it, and
the suggestion does not.

Writes docs/edge_case_results.md. Exits 0. These cases are expected to include
partial reads and failures; that is not a regression in the three-report harness.

    python3 scripts/benchmark_edge_cases.py
    python3 scripts/benchmark_extraction.py --edge-cases
"""

from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import pytesseract

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from labtrail_agent import run_extraction_agent  # noqa: E402
from labtrail_workflow import (  # noqa: E402
    auto_reject_identification_lines,
    is_result_like,
    line_text,
    suggest_analyte_code,
    suggest_report_metadata,
)


EDGE_DIR = ROOT / "samples" / "edge_cases"
RESULTS_PATH = ROOT / "docs" / "edge_case_results.md"
EXTRACTED_AT = datetime(2026, 1, 1, tzinfo=timezone.utc)
MIME = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
}


def _blank(value: str | None) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _name_key(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip().casefold()


def _extract(data: bytes, mime: str):
    outcome = run_extraction_agent(
        source_bytes=data,
        mime_type=mime,
        report_id=uuid4(),
        extraction_job_id=uuid4(),
        extracted_at=EXTRACTED_AT,
    )
    return outcome.result, outcome.trace


def _score_record(record: dict, result, trace: dict) -> dict:
    meta = suggest_report_metadata(result)
    auto_reject_identification_lines(result)
    review_rows = [
        candidate for candidate in result.candidates
        if is_result_like(candidate) and candidate.lifecycle_status != "REJECTED"
    ]
    rejected_results = [
        line_text(candidate) for candidate in result.candidates
        if is_result_like(candidate) and candidate.lifecycle_status == "REJECTED"
    ]
    gaps: list[str] = []
    got_date = meta.collected.isoformat() if meta.collected else None
    if meta.source_lab != record["source_lab"]:
        gaps.append(f"lab suggested “{meta.source_lab}”, printed “{record['source_lab']}”")
    if meta.patient_name != record.get("patient_name"):
        gaps.append(
            f"name suggested “{meta.patient_name}”, expected “{record.get('patient_name')}”"
        )
    if got_date != record.get("collected"):
        gaps.append(f"date suggested “{got_date}”, expected “{record.get('collected')}”")
    if record.get("printed_date") and record.get("collected") is None and got_date is None:
        gaps.append(f"printed date “{record['printed_date']}” was not suggested")
    if record.get("printed_name") and record.get("patient_name") is None and meta.patient_name is None:
        gaps.append(f"printed name “{record['printed_name']}” was not suggested")

    used: set[int] = set()
    comparisons = []
    for row in record["results"]:
        match = next(
            (
                index for index, candidate in enumerate(review_rows)
                if index not in used and _name_key(candidate.raw_analyte_name) == _name_key(row["analyte"])
            ),
            None,
        )
        if match is None:
            comparisons.append({
            "analyte": row["analyte"],
            "status": "miss",
            "expected": {
                "value": _blank(row["value"]),
                "unit": _blank(row["unit"]),
                "reference_interval": _blank(row["reference_interval"]),
                "flag": _blank(row["flag"]),
            },
            "actual": None,
        })
            continue
        used.add(match)
        candidate = review_rows[match]
        expected = {
            "value": _blank(row["value"]),
            "unit": _blank(row["unit"]),
            "reference_interval": _blank(row["reference_interval"]),
            "flag": _blank(row["flag"]),
        }
        actual = {
            "value": _blank(candidate.raw_value),
            "unit": _blank(candidate.raw_unit),
            "reference_interval": _blank(candidate.reference_interval),
            "flag": _blank(candidate.abnormal_flag),
        }
        wrong = [field for field in expected if expected[field] != actual[field]]
        comparisons.append({
            "analyte": row["analyte"],
            "status": "exact" if not wrong else "partial",
            "wrong": wrong,
            "expected": expected,
            "actual": actual,
            "catalog_expected": row.get("catalog_code"),
            "catalog_actual": suggest_analyte_code(candidate.raw_analyte_name),
        })
    extras = [line_text(review_rows[index]) for index in range(len(review_rows)) if index not in used]
    truth_n = len(record["results"])
    found = sum(1 for item in comparisons if item["status"] != "miss")
    exact = sum(1 for item in comparisons if item["status"] == "exact")
    meta_ok = not gaps
    if truth_n == 0 and not extras and meta_ok:
        verdict = "read correctly"
    elif truth_n > 0 and found == 0:
        verdict = "fails"
    elif exact == truth_n and not extras and meta_ok:
        verdict = "read correctly"
    else:
        verdict = "partial"

    unparsed = []
    seen_unparsed: set[str] = set()
    for row in record["results"]:
        needle = _name_key(row["analyte"])
        for candidate in result.candidates:
            if is_result_like(candidate):
                continue
            text = line_text(candidate)
            if needle and needle in _name_key(text) and text not in seen_unparsed:
                seen_unparsed.add(text)
                unparsed.append(text)
                break
    all_text = "\n".join(line_text(candidate) for candidate in result.candidates)
    return {
        "file": record["file"],
        "case_id": record["case_id"],
        "title": record["title"],
        "description": record["description"],
        "note": record["note"],
        "truth_n": truth_n,
        "found": found,
        "exact": exact,
        "missed": truth_n - found,
        "extras": extras,
        "gaps": gaps,
        "verdict": verdict,
        "comparisons": comparisons,
        "rejected_results": rejected_results,
        "unparsed": unparsed,
        "pen_note_recovered": "repeat" in all_text.casefold(),
        "stop_reason": trace.get("stop_reason"),
        "rows_flagged": trace.get("rows_flagged"),
        "rows_revised": trace.get("rows_revised"),
    }


def _cell(value: object) -> str:
    return str(value).replace("|", "\\|")


def _show(fields: dict | None) -> str:
    if not fields:
        return "—"
    value = fields.get("value") or "—"
    unit = fields.get("unit") or ""
    interval = fields.get("reference_interval") or "—"
    flag = fields.get("flag") or "—"
    return f"{value} {unit} range {interval} flag {flag}".replace("  ", " ")


def render(scores: list[dict]) -> str:
    counts = {"read correctly": 0, "partial": 0, "fails": 0}
    for score in scores:
        counts[score["verdict"]] += 1
    lines = [
        "# Synthetic edge-case extraction results",
        "",
        f"Generated {datetime.now():%Y-%m-%d} by `scripts/benchmark_edge_cases.py` "
        f"with Tesseract {pytesseract.get_tesseract_version()}.",
        "",
        "Each file is one synthetic report. The scored read is "
        "`labtrail_agent.run_extraction_agent`, the same call the upload page uses. "
        "Identification lines are then rejected the way that page rejects them before review. "
        "Ground truth is the text printed on the page (`samples/edge_cases/ground_truth.json`), "
        "not a reading the parser was adjusted to produce. The parser was not changed for this set.",
        "",
        "A row is **exact** when analyte, value, unit, reference range, and flag all match. "
        "**Read correctly** means every printed result row is exact, no extra result row is left "
        "for review, and the suggested laboratory, patient name, and collection date match. "
        "**Partial** means at least one printed result was found, but a field, an extra row, or a "
        "suggestion does not match. **Fails** means none of the printed result rows were found "
        "as result rows. A date or name that is printed and left blank is partial.",
        "",
        f"**{counts['read correctly']} read correctly, {counts['partial']} partial, "
        f"{counts['fails']} fails** ({len(scores)} files).",
        "",
        "This table is one extraction per file. It does not re-run the five render conditions "
        "or the repeatability check in `docs/benchmark_results.md`. Image files have no text "
        "layer, so another Tesseract build can move those rows.",
        "",
        "| Case | File | What it demonstrates | Rows | Exact | Missed | Extra | Metadata | Verdict |",
        "|---|---|---|---:|---:|---:|---:|---|---|",
    ]
    for score in scores:
        metadata = "match" if not score["gaps"] else "gap"
        lines.append(
            f"| {_cell(score['title'])} | `{score['file']}` | {_cell(score['description'])} | "
            f"{score['truth_n']} | {score['exact']} | {score['missed']} | {len(score['extras'])} | "
            f"{metadata} | **{score['verdict']}** |"
        )
    lines += ["", "## Per-case detail", ""]
    for score in scores:
        lines.append(f"### {score['title']} — `{score['file']}` — {score['verdict']}")
        lines.append("")
        lines.append(score["note"])
        lines.append("")
        lines.append(
            f"Agent stop `{score['stop_reason']}`, rows flagged {score['rows_flagged']}, "
            f"rows revised {score['rows_revised']}."
        )
        if score["gaps"]:
            lines.append("")
            lines.append("Metadata:")
            for gap in score["gaps"]:
                lines.append(f"- {gap}")
        mismatches = [item for item in score["comparisons"] if item["status"] != "exact"]
        if mismatches:
            lines.append("")
            lines.append("| Analyte | Result | Expected | Actual |")
            lines.append("|---|---|---|---|")
            for item in mismatches:
                lines.append(
                    f"| {_cell(item['analyte'])} | "
                    f"{'missed' if item['status'] == 'miss' else ', '.join(item['wrong'])} | "
                    f"{_cell(_show(item['expected']))} | {_cell(_show(item['actual']))} |"
                )
        elif score["truth_n"]:
            lines.append("")
            noun = "row" if score["truth_n"] == 1 else "rows"
            lines.append(f"All {score['truth_n']} printed result {noun} matched.")
        else:
            lines.append("")
            lines.append("No result rows are printed on this page.")
        if score["case_id"] == "handwritten":
            lines.append("")
            if score["pen_note_recovered"]:
                lines.append("The pen note was recovered as text on this run.")
            else:
                lines.append(
                    "The pen note was not recovered as a text line on this run. "
                    "The typed result rows were still read."
                )
        if score["extras"]:
            lines.append("")
            lines.append("Extra result rows left for review:")
            for extra in score["extras"]:
                lines.append(f"- “{extra}”")
        if score["rejected_results"]:
            lines.append("")
            lines.append("Parsed as a result, then rejected as an identification line before review:")
            for extra in score["rejected_results"]:
                lines.append(f"- “{extra}”")
        if score["unparsed"]:
            lines.append("")
            lines.append("Printed line kept without a value and unit:")
            for extra in score["unparsed"]:
                lines.append(f"- “{extra}”")
        catalog_gaps = [
            item for item in score["comparisons"]
            if item["status"] != "miss" and item.get("catalog_expected") != item.get("catalog_actual")
        ]
        unmapped = [
            item for item in score["comparisons"]
            if item["status"] != "miss" and item.get("catalog_actual") is None
        ]
        if unmapped or catalog_gaps:
            lines.append("")
            shown = {item["analyte"] for item in catalog_gaps}
            for item in unmapped:
                shown.add(item["analyte"])
            lines.append(
                "Catalog: "
                + ", ".join(
                    f"{item['analyte']} → {item.get('catalog_actual') or 'unmapped'}"
                    for item in score["comparisons"]
                    if item["analyte"] in shown and item["status"] != "miss"
                )
                + "."
            )
        lines.append("")
    lines += [
        "## Known limitations",
        "",
        "These are properties of the current reader. The edge-case files were written to show them. "
        "The reader was not changed so that a case would pass.",
        "",
    ]
    for score in scores:
        if score["verdict"] == "read correctly":
            continue
        lines.append(f"- **{score['title']}** (`{score['file']}`, {score['verdict']}): {score['note']}")
    lines += [
        "",
        "Every value stays tied to the source crop, and none of these rows enters a record until a person reviews it.",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args:
        print("Usage: python3 scripts/benchmark_edge_cases.py", file=sys.stderr)
        return 2
    records = json.loads((EDGE_DIR / "ground_truth.json").read_text(encoding="utf-8"))
    scores = []
    for index, record in enumerate(records, start=1):
        path = EDGE_DIR / record["file"]
        mime = MIME[path.suffix.lower()]
        print(f"[{index}/{len(records)}] {record['file']}", file=sys.stderr)
        result, trace = _extract(path.read_bytes(), mime)
        scores.append(_score_record(record, result, trace))
    markdown = render(scores)
    RESULTS_PATH.parent.mkdir(exist_ok=True)
    RESULTS_PATH.write_text(markdown, encoding="utf-8")
    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
