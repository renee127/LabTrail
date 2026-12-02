"""Batch confirmation on the Review page uses the same accept path as one row."""

import re

from streamlit.testing.v1 import AppTest

from labtrail_algorithms import partition_review_queue
from labtrail_workflow import find_interpretive_language, is_result_like


def _click(at: AppTest, label_prefix: str, index: int = 0) -> None:
    matches = [b for b in at.button if b.label.startswith(label_prefix)]
    matches[index].click()
    at.run(timeout=120)


def _confirm_next_report(at: AppTest) -> None:
    next(box for box in at.checkbox if box.label.startswith("This name refers to me")).check()
    _click(at, "Confirm report")


def _visible_text(at: AppTest) -> str:
    parts: list[str] = []

    def walk(node) -> None:
        for attr in ("value", "label", "body", "help", "placeholder"):
            value = getattr(node, attr, None)
            if isinstance(value, str):
                parts.append(value)
        for child in getattr(node, "children", {}).values():
            walk(child)

    walk(at._tree)
    return "\n".join(parts)


def _pending_results(at: AppTest) -> list:
    rows = []
    for report in at.session_state["reports"].values():
        if not report["confirmed"]:
            continue
        mandatory, standard = partition_review_queue(
            at.session_state["candidates"][c.candidate_id] for c in report["result"].candidates
        )
        rows.extend(c for c in mandatory + standard if is_result_like(c))
    return rows


def _count(at: AppTest, status: str) -> int:
    return sum(
        1
        for report in at.session_state["reports"].values()
        if report["confirmed"]
        for candidate in report["result"].candidates
        if candidate.lifecycle_status == status
    )


def _sidebar(at: AppTest, label: str) -> str:
    return str(next(metric.value for metric in at.sidebar.metric if metric.label == label))


def _metrics(at: AppTest) -> dict[str, str]:
    return {metric.label: str(metric.value) for metric in at.metric}


def test_batch_confirm_saves_edits_skips_blocked_rows_and_leaves_rejections() -> None:
    at = AppTest.from_file("../app.py", default_timeout=120)
    at.run()
    _click(at, "Load 3 synthetic sample reports")
    for _ in range(2):
        _confirm_next_report(at)
    at.sidebar.radio[0].set_value("Review")
    at.run()
    assert not at.exception

    confirm = at.button(key="batch-review-confirm")
    assert confirm.disabled
    captions = [caption for image in at.get("image") for caption in image.captions]
    assert any(caption.startswith("Source: page") for caption in captions)
    assert any(
        "Read by PDF text layer" in caption.value and "Every row requires review" in caption.value
        for caption in at.caption
    )
    assert not find_interpretive_language(_visible_text(at))

    rows = _pending_results(at)
    assert len(rows) == 6, [row.raw_analyte_name for row in rows]
    edited, blocked, low, rejected_row = rows[0], rows[1], rows[2], rows[5]
    low.field_confidences["value"] = 0.4
    non_results = [
        candidate.candidate_id
        for report in at.session_state["reports"].values()
        if report["confirmed"]
        for candidate in report["result"].candidates
        if candidate.lifecycle_status == "CANDIDATE" and not is_result_like(candidate)
    ]
    unconfirmed_before = {
        candidate.candidate_id: candidate.lifecycle_status
        for report in at.session_state["reports"].values()
        if not report["confirmed"]
        for candidate in report["result"].candidates
    }
    assert unconfirmed_before

    at.text_input(key=f"value-{edited.candidate_id}").input("999")
    at.text_input(key=f"value-{blocked.candidate_id}").input("1O4")
    at.button(key=f"reject-{rejected_row.candidate_id}").click()
    at.run(timeout=120)
    assert not at.exception

    # A reject reruns the page. Keyed fields keep the edits from the other rows.
    assert at.text_input(key=f"value-{edited.candidate_id}").value == "999"
    assert at.text_input(key=f"value-{blocked.candidate_id}").value == "1O4"
    assert at.session_state["candidates"][rejected_row.candidate_id].lifecycle_status == "REJECTED"
    assert at.button(key="batch-review-confirm").disabled
    metrics = _metrics(at)
    assert metrics["Still waiting"] == "5"
    assert metrics["Edited"] == "2"
    assert metrics["Confidence under 80%"] == "1"
    assert metrics["Unmapped analyte"] == "0"
    assert any(
        blocked.raw_analyte_name in caption.value and "not a number" in caption.value
        for caption in at.caption
    )
    assert any(item.label.startswith("Review all rows still waiting (5)") for item in at.expander)
    table = next(frame.value for frame in at.dataframe)
    rendered = table.to_string()
    assert "999" in rendered and "1O4" in rendered
    assert "page 1" in rendered

    at.checkbox(key="batch-review-ack").check()
    at.run()
    assert at.text_input(key=f"value-{edited.candidate_id}").value == "999"
    assert at.text_input(key=f"value-{blocked.candidate_id}").value == "1O4"
    assert not at.button(key="batch-review-confirm").disabled

    rejected_before = _count(at, "REJECTED")
    assert rejected_before == 5
    at.button(key="batch-review-confirm").click()
    at.run(timeout=120)
    assert not at.exception

    observations = at.session_state["observations"]
    accepted_ids = {observation.candidate_id for observation in observations}
    assert accepted_ids == {row.candidate_id for row in rows} - {
        blocked.candidate_id,
        rejected_row.candidate_id,
    }
    saved = next(observation for observation in observations if observation.candidate_id == edited.candidate_id)
    assert saved.original_value == "999"
    assert saved.provenance_flag == "CORRECTED_BY_PATIENT"
    assert saved.report_id == edited.report_id
    assert saved.page_number == edited.page_number
    assert saved.bounding_box == edited.bounding_box
    low_saved = next(observation for observation in observations if observation.candidate_id == low.candidate_id)
    assert low_saved.original_value == low.raw_value
    assert low_saved.provenance_flag == "AS_EXTRACTED"
    assert low_saved.bounding_box == low.bounding_box
    assert at.session_state["candidates"][blocked.candidate_id].lifecycle_status == "CANDIDATE"
    assert at.session_state["candidates"][rejected_row.candidate_id].lifecycle_status == "REJECTED"
    assert blocked.candidate_id not in accepted_ids
    assert rejected_row.candidate_id not in accepted_ids

    batch_logs = [message for _when, message in at.session_state["activity"] if message.startswith("Batch review:")]
    assert len(batch_logs) == 1
    assert "accepted 4 results (1 edited)" in batch_logs[0]
    assert "Skipped 1 row that the Accept button would refuse." in batch_logs[0]
    assert f"Rejected rows left unchanged: {rejected_before}." in batch_logs[0]
    assert re.search(r"at \d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2} UTC", batch_logs[0])
    logged_at = next(when for when, message in at.session_state["activity"] if message.startswith("Batch review:"))
    assert logged_at in batch_logs[0]
    assert _count(at, "REJECTED") == rejected_before
    assert _sidebar(at, "Accepted results") == "4"
    assert _sidebar(at, "Rows awaiting review") == str(_count(at, "CANDIDATE"))
    assert at.button(key="batch-review-confirm").disabled
    assert at.checkbox(key="batch-review-ack").value is False
    assert not find_interpretive_language(_visible_text(at))

    # The checkbox resets, so the remaining row is not confirmed until it is checked again.
    at.text_input(key=f"value-{blocked.candidate_id}").input("101")
    at.checkbox(key="batch-review-ack").check()
    at.run()
    assert at.text_input(key=f"value-{blocked.candidate_id}").value == "101"
    assert not at.button(key="batch-review-confirm").disabled
    at.button(key="batch-review-confirm").click()
    at.run(timeout=120)
    assert not at.exception

    observations = at.session_state["observations"]
    fixed = next(observation for observation in observations if observation.candidate_id == blocked.candidate_id)
    assert fixed.original_value == "101"
    assert fixed.original_value != blocked.raw_value
    assert fixed.provenance_flag == "CORRECTED_BY_PATIENT"
    assert fixed.report_id == blocked.report_id
    assert fixed.page_number == blocked.page_number
    assert fixed.bounding_box == blocked.bounding_box
    assert len(observations) == 5
    assert _sidebar(at, "Accepted results") == "5"
    assert _sidebar(at, "Rows awaiting review") == str(_count(at, "CANDIDATE"))
    batch_logs = [message for _when, message in at.session_state["activity"] if message.startswith("Batch review:")]
    assert len(batch_logs) == 2
    assert "accepted 1 result (1 edited)" in batch_logs[1]
    assert f"Rejected rows left unchanged: {rejected_before}." in batch_logs[1]
    assert all(
        at.session_state["candidates"][candidate_id].lifecycle_status == "CANDIDATE"
        for candidate_id in non_results
    )
    assert {
        candidate.candidate_id: candidate.lifecycle_status
        for report in at.session_state["reports"].values()
        if not report["confirmed"]
        for candidate in report["result"].candidates
    } == unconfirmed_before
    assert all(button.key != "batch-review-confirm" for button in at.button)
