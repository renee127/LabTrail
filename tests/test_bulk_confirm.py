"""Bulk confirmation on Upload uses the same checks as one report's Confirm button."""

import re
from datetime import date

from streamlit.testing.v1 import AppTest

from labtrail_workflow import find_interpretive_language


def _click(at: AppTest, label_prefix: str, index: int = 0) -> None:
    matches = [b for b in at.button if b.label.startswith(label_prefix)]
    matches[index].click()
    at.run(timeout=120)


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


def _pending(at: AppTest) -> list:
    return [
        (report_id, report)
        for report_id, report in at.session_state["reports"].items()
        if report["confirmed"] is None
    ]


def _bulk_logs(at: AppTest) -> list[str]:
    return [message for _when, message in at.session_state["activity"] if message.startswith("Bulk confirm:")]


def test_bulk_confirm_uses_edits_skips_refusals_and_leaves_confirmed() -> None:
    at = AppTest.from_file("../app.py", default_timeout=120)
    at.run()
    _click(at, "Load 3 synthetic sample reports")
    assert len(_pending(at)) == 3
    assert at.button(key="bulk-confirm-reports").disabled
    assert at.button(key="bulk-confirm-reports").label == "Confirm all reports"
    assert not find_interpretive_language(_visible_text(at))

    # Names are still unchecked, so the acknowledgement alone cannot enable the button.
    at.checkbox(key="bulk-confirm-ack-names").check()
    at.run()
    assert at.button(key="bulk-confirm-reports").disabled
    assert any(
        "Nothing can be confirmed yet" in caption.value and "Confirm report button would refuse" in caption.value
        for caption in at.caption
    )
    at.checkbox(key="bulk-confirm-ack-names").uncheck()
    at.run()

    kept_id, edited_id, blocked_id = [report_id for report_id, _report in _pending(at)]
    kept_name = at.session_state["reports"][kept_id]["suggestion"].patient_name
    edited_name = at.session_state["reports"][edited_id]["suggestion"].patient_name
    blocked = at.session_state["reports"][blocked_id]
    blocked_name = blocked["suggestion"].patient_name
    blocked_filename = blocked["filename"]

    # One report is confirmed on its own, with the values in its fields.
    at.text_input(key=f"confirm-lab-{kept_id}").input("Kept Laboratory")
    at.date_input(key=f"confirm-date-{kept_id}").set_value(date(2024, 4, 2))
    at.checkbox(key=f"confirm-mine-{kept_id}").check()
    at.button(key=f"confirm-report-{kept_id}").click()
    at.run(timeout=120)
    assert not at.exception
    kept = at.session_state["reports"][kept_id]["confirmed"]
    assert kept == {"lab": "Kept Laboratory", "collected": date(2024, 4, 2)}
    assert (kept["lab"], kept_name) in at.session_state["confirmed_identities"]
    assert any(
        message == f"Confirmed {at.session_state['reports'][kept_id]['filename']} "
        f"(Kept Laboratory, 2024-04-02; name checked)"
        for _when, message in at.session_state["activity"]
    )

    # The other two stay editable. A rerun keeps what was typed.
    at.text_input(key=f"confirm-lab-{edited_id}").input("  Edited Laboratory  ")
    at.date_input(key=f"confirm-date-{edited_id}").set_value(date(2020, 1, 15))
    at.checkbox(key=f"confirm-mine-{edited_id}").check()
    at.text_input(key=f"confirm-lab-{blocked_id}").input("   ")
    at.checkbox(key=f"confirm-mine-{blocked_id}").check()
    at.run()
    assert at.text_input(key=f"confirm-lab-{edited_id}").value == "  Edited Laboratory  "
    assert at.date_input(key=f"confirm-date-{edited_id}").value == date(2020, 1, 15)
    assert at.button(key="bulk-confirm-reports").disabled
    assert at.button(key="bulk-confirm-reports").label == "Confirm all 1 report"
    assert any(
        blocked_filename in caption.value and "Enter the laboratory name." in caption.value
        for caption in at.caption
    )

    # The same report, once the laboratory is filled in, is refused for a missing date.
    at.text_input(key=f"confirm-lab-{blocked_id}").input("Date Missing Lab")
    at.date_input(key=f"confirm-date-{blocked_id}").set_value(None)
    at.run()
    assert any(
        blocked_filename in caption.value and "Enter the collection date." in caption.value
        for caption in at.caption
    )
    at.button(key=f"confirm-report-{blocked_id}").click()
    at.run()
    assert at.session_state["reports"][blocked_id]["confirmed"] is None
    assert any("Enter the collection date." in error.value for error in at.error)

    # With a date again, an unchecked name is the refusal the single button would show.
    at.date_input(key=f"confirm-date-{blocked_id}").set_value(date(2026, 9, 3))
    at.checkbox(key=f"confirm-mine-{blocked_id}").uncheck()
    at.run()
    assert at.text_input(key=f"confirm-lab-{edited_id}").value == "  Edited Laboratory  "
    assert any(
        blocked_filename in caption.value
        and "Confirm the name refers to you, or remove this report." in caption.value
        for caption in at.caption
    )
    table = next(frame.value for frame in at.dataframe)
    rendered = table.to_string()
    assert "Edited Laboratory" in rendered
    assert "2020-01-15" in rendered
    assert blocked_filename in rendered
    assert "Confirm the name refers to you, or remove this report." in rendered

    at.checkbox(key="bulk-confirm-ack-names").check()
    at.run()
    assert at.text_input(key=f"confirm-lab-{edited_id}").value == "  Edited Laboratory  "
    assert not at.button(key="bulk-confirm-reports").disabled
    assert at.button(key="bulk-confirm-reports").label == "Confirm all 1 report"

    at.button(key="bulk-confirm-reports").click()
    at.run(timeout=120)
    assert not at.exception

    edited = at.session_state["reports"][edited_id]["confirmed"]
    assert edited == {"lab": "Edited Laboratory", "collected": date(2020, 1, 15)}
    assert (edited["lab"], edited_name) in at.session_state["confirmed_identities"]
    assert at.session_state["reports"][blocked_id]["confirmed"] is None
    assert ("Date Missing Lab", blocked_name) not in at.session_state["confirmed_identities"]
    assert at.session_state["reports"][kept_id]["confirmed"] == {
        "lab": "Kept Laboratory",
        "collected": date(2024, 4, 2),
    }
    logs = _bulk_logs(at)
    assert len(logs) == 1
    assert "confirmed 1 report (1 edited; name checked)" in logs[0]
    assert "Skipped 1 report that the Confirm report button would refuse." in logs[0]
    assert "Already confirmed left unchanged: 1." in logs[0]
    assert re.search(r"at \d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2} UTC", logs[0])
    logged_at = next(when for when, message in at.session_state["activity"] if message.startswith("Bulk confirm:"))
    assert logged_at in logs[0]
    assert at.button(key="bulk-confirm-reports").disabled
    assert at.checkbox(key="bulk-confirm-ack-names").value is False
    assert not find_interpretive_language(_visible_text(at))

    # The checkbox resets, so the remaining report is not confirmed until it is checked again.
    at.checkbox(key=f"confirm-mine-{blocked_id}").check()
    at.run()
    assert at.button(key="bulk-confirm-reports").disabled
    at.checkbox(key="bulk-confirm-ack-names").check()
    at.run()
    assert at.button(key="bulk-confirm-reports").label == "Confirm all 1 report"
    assert not at.button(key="bulk-confirm-reports").disabled
    at.button(key="bulk-confirm-reports").click()
    at.run(timeout=120)
    assert not at.exception
    assert at.session_state["reports"][blocked_id]["confirmed"] == {
        "lab": "Date Missing Lab",
        "collected": date(2026, 9, 3),
    }
    assert at.session_state["reports"][kept_id]["confirmed"]["lab"] == "Kept Laboratory"
    assert at.session_state["reports"][edited_id]["confirmed"]["collected"] == date(2020, 1, 15)
    logs = _bulk_logs(at)
    assert len(logs) == 2
    assert "confirmed 1 report (1 edited; name checked)" in logs[1]
    assert "Already confirmed left unchanged: 2." in logs[1]
    assert "Skipped" not in logs[1]
    assert not any(report["confirmed"] is None for report in at.session_state["reports"].values())
    assert all(button.key != "bulk-confirm-reports" for button in at.button)


def test_bulk_confirm_all_labs_mode_skips_a_missing_laboratory() -> None:
    at = AppTest.from_file("../app.py", default_timeout=120)
    at.run()
    _click(at, "Load 3 synthetic sample reports")
    mode = next(box for box in at.selectbox if box.key == "identity-confirmation-mode")
    mode.set_value("Confirm all labs belong to me")
    at.run()
    assert not any(box.label.startswith("This name refers to me") for box in at.checkbox)
    assert any("will not ask you to verify the printed name" in caption.value for caption in at.caption)
    assert any(
        "does not ask you to verify the printed name" in caption.value for caption in at.caption
    )
    assert at.button(key="bulk-confirm-reports").disabled
    assert at.button(key="bulk-confirm-reports").label == "Confirm all 3 reports"

    first_id, second_id, blocked_id = [report_id for report_id, _report in _pending(at)]
    original_dates = {
        report_id: at.session_state["reports"][report_id]["suggestion"].collected
        for report_id in (first_id, second_id)
    }
    at.text_input(key=f"confirm-lab-{first_id}").input("Bulk Lab One")
    at.text_input(key=f"confirm-lab-{blocked_id}").input("")
    at.run()
    assert at.text_input(key=f"confirm-lab-{first_id}").value == "Bulk Lab One"
    assert at.button(key="bulk-confirm-reports").disabled
    blocked_filename = at.session_state["reports"][blocked_id]["filename"]
    assert any(
        blocked_filename in caption.value and "Enter the laboratory name." in caption.value
        for caption in at.caption
    )

    at.checkbox(key="bulk-confirm-ack-all").check()
    at.run()
    assert not at.button(key="bulk-confirm-reports").disabled
    assert at.button(key="bulk-confirm-reports").label == "Confirm all 2 reports"
    at.button(key="bulk-confirm-reports").click()
    at.run(timeout=120)
    assert not at.exception

    assert at.session_state["reports"][first_id]["confirmed"]["lab"] == "Bulk Lab One"
    assert at.session_state["reports"][first_id]["confirmed"]["collected"] == original_dates[first_id]
    assert at.session_state["reports"][second_id]["confirmed"]["collected"] == original_dates[second_id]
    assert at.session_state["reports"][second_id]["confirmed"]["lab"]
    assert at.session_state["reports"][blocked_id]["confirmed"] is None
    assert at.session_state["confirmed_identities"] == set()
    logs = _bulk_logs(at)
    assert len(logs) == 1
    assert "confirmed 2 reports (1 edited; all labs confirmed as yours)" in logs[0]
    assert "Skipped 1 report that the Confirm report button would refuse." in logs[0]
    assert "Already confirmed left unchanged: 0." in logs[0]
    assert at.checkbox(key="bulk-confirm-ack-all").value is False
    assert at.button(key="bulk-confirm-reports").disabled
    assert not find_interpretive_language(_visible_text(at))
