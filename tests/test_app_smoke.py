"""End-to-end smoke test of the Streamlit demo using the synthetic samples."""

import pytest
from streamlit.testing.v1 import AppTest

from labtrail_workflow import SIDEBAR_NOTICE, find_interpretive_language


def _click(at: AppTest, label_prefix: str, index: int = 0) -> None:
    matches = [b for b in at.button if b.label.startswith(label_prefix)]
    matches[index].click()
    at.run(timeout=120)


def _confirm_next_report(at: AppTest) -> None:
    """Check the next report's printed name, then press its Confirm report button."""
    next(box for box in at.checkbox if box.label.startswith("This name refers to me")).check()
    _click(at, "Confirm report")


def _visible_text(at: AppTest) -> str:
    """Every string the app rendered: markdown, captions, alerts, labels, metrics."""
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


def _assert_no_interpretation(at: AppTest, page: str) -> None:
    text = _visible_text(at)
    assert SIDEBAR_NOTICE in text  # proves the walker reaches sidebar alerts
    found = find_interpretive_language(text)
    assert not found, f"Interpretive language on {page}: {found}"


@pytest.mark.parametrize("storage", ["folder", "database"])
def test_upload_confirm_review_timeline_share(tmp_path, monkeypatch, storage) -> None:
    monkeypatch.setenv("LABTRAIL_SERVER_DIR", str(tmp_path))
    from labtrail_delivery import DELIVERY_SETTING_KEYS
    for key in DELIVERY_SETTING_KEYS:
        monkeypatch.delenv(key, raising=False)
    if storage == "database":
        monkeypatch.setenv("LABTRAIL_DATABASE_URL", f"sqlite:///{tmp_path / 'grants.db'}")
    else:
        monkeypatch.delenv("LABTRAIL_DATABASE_URL", raising=False)
    at = AppTest.from_file("../app.py", default_timeout=120)
    at.run()
    _click(at, "Load 3 synthetic sample reports")
    assert len(at.session_state["reports"]) == 3

    for _ in range(3):
        _confirm_next_report(at)
    assert all(r["confirmed"] for r in at.session_state["reports"].values())

    at.sidebar.radio[0].set_value("Review")
    at.run()
    assert any(
        "Read by PDF text layer" in c.value and "Every row requires review" in c.value
        for c in at.caption
    )
    assert any("every line requires review" in message for _when, message in at.session_state["activity"])
    _assert_no_interpretation(at, "Review/open")
    while any(b.label == "Accept" for b in at.button):
        _click(at, "Accept")
    while any(b.label.startswith("Reject these") for b in at.button):
        _click(at, "Reject these")
    assert not at.exception
    observations = at.session_state["observations"]
    assert len(observations) == 9
    assert sum(o.conversion_outcome == "UNCONVERTIBLE_RETAINED" for o in observations) == 1
    assert at.sidebar.metric[0].value == "0"

    for _ in range(3):
        at.checkbox[0].check()
        at.run()
        _click(at, "Confirm page 1 is complete")
    assert all(
        inv.inventory_status == "COMPLETE"
        for r in at.session_state["reports"].values()
        for inv in r["result"].page_inventories
    )

    _assert_no_interpretation(at, "Review")

    at.sidebar.radio[0].set_value("Timeline")
    at.run()
    assert not at.exception
    assert any("different reported unit" in m.value for m in at.markdown)
    _assert_no_interpretation(at, "Timeline")
    assert "different reported unit" in _visible_text(at)
    for analyte in sorted({o.analyte_code for o in at.session_state["observations"]}):
        at.radio[0].set_value(analyte)
        at.run()
        _assert_no_interpretation(at, f"Timeline/{analyte}")

    images_before = len(at.get("image"))
    _click(at, "Source")
    assert not at.exception
    assert len(at.get("image")) > images_before
    assert any(e.label == "Whole page" for e in at.expander)
    _click(at, "Source")
    assert not any(e.label == "Whole page" for e in at.expander)

    at.sidebar.radio[0].set_value("Share")
    at.run()
    _click(at, "Prepare share")
    assert not at.exception
    assert any("3 result(s)" in s.value for s in at.success)
    assert not any("withheld" in m.value for m in at.markdown)
    assert len(at.get("image")) >= 3
    _assert_no_interpretation(at, "Share")
    assert not find_interpretive_language(at.get("code")[0].value)

    # --- Send now: needs consent, then shows link + code and an active entry
    send = next(b for b in at.button if b.label == "Send now")
    assert send.disabled
    next(c for c in at.checkbox if c.key == "send-consent").check()
    at.run()
    _click(at, "Send now")
    assert not at.exception
    sent = at.session_state["last_sent"]
    assert "?share=" in sent["link"] and len(sent["code"]) == 6
    assert any("Active" in m.value for m in at.markdown)
    expected_store = "sqlite database (persistent)" if storage == "database" else "local folder"
    assert any(expected_store in c.value for c in at.caption)
    assert any("sends the link and the access code together" in i.value for i in at.info)
    assert "not in the same email" not in _visible_text(at)
    assert "nothing is emailed automatically" not in _visible_text(at)
    _assert_no_interpretation(at, "Share/sent")

    # --- Demo outbox: no provider keys, so email is not actually sent
    _click(at, "Email the link and code")
    assert any("Confirm: send this email" in i.value for i in at.info)
    assert not any(getattr(w, "value", "") == "Outbox — not actually sent. No provider is configured, so LabTrail kept the message on this screen." for w in at.warning)
    previews = [c.value for c in at.get("code") if "synthetic demo data" in c.value]
    assert len(previews) == 1
    assert sent["link"] in previews[0] and sent["code"] in previews[0]
    assert "Glucose" not in previews[0] and "mg/dL" not in previews[0]
    _click(at, "Confirm and send")
    assert not at.exception
    assert any("not actually sent" in w.value for w in at.warning)
    assert any("demo outbox (not actually sent)" in message for _when, message in at.session_state["activity"])
    assert any("demo outbox (not actually sent)" in c.value for c in at.caption)
    assert any(sent["code"] in message and sent["link"] in message for _when, message in at.session_state["activity"])
    _assert_no_interpretation(at, "Share/outbox")

    # A second click on the same channel is refused.
    _click(at, "Email the link and code")
    _click(at, "Confirm and send")
    assert any("does not send it twice" in e.value for e in at.error)
    assert any("failed (" in message and "email" in message for _when, message in at.session_state["activity"])

    # --- Clinician opens the link in a separate session
    query = dict(part.split("=", 1) for part in sent["link"].split("?", 1)[1].split("&"))
    viewer = AppTest.from_file("../app.py", default_timeout=120)
    viewer.query_params.update(query)
    viewer.run()
    assert not viewer.sidebar.radio  # no patient navigation in the recipient view
    viewer.text_input[0].input("clinician@example.org")
    viewer.text_input[1].input("000000" if sent["code"] != "000000" else "111111")
    viewer.button[0].click()
    viewer.run()
    assert any("not correct" in e.value for e in viewer.error)
    viewer.text_input[1].input(sent["code"])
    viewer.button[0].click()
    viewer.run()
    assert not viewer.exception
    assert any(s.value == "Glucose" for s in viewer.subheader)
    assert len(viewer.get("image")) == 3
    assert len(viewer.dataframe) == 1
    _assert_no_interpretation(viewer, "Recipient view")

    # --- Patient revokes; the open viewer loses access on its next refresh
    _click(at, "Revoke")
    assert any("Revoked" in m.value for m in at.markdown)
    _click(at, "Email the link and code")
    _click(at, "Confirm and send")
    assert any("revoked" in e.value.lower() for e in at.error)
    assert any("failed (" in message and "revoked" in message.lower() for _when, message in at.session_state["activity"])
    viewer.run()
    assert any("has ended" in e.value for e in viewer.error)
    assert not viewer.dataframe


def _open_saved_record(at: AppTest, vault_file: bytes, passphrase: str) -> None:
    uploader = next(item for item in at.file_uploader if "saved record" in item.label)
    uploader.upload("labtrail-record.vault", vault_file)
    at.sidebar.text_input(key="vault-open-pass").input(passphrase)
    _click(at, "Open record")


def test_encrypted_record_round_trip_through_the_ui() -> None:
    at = AppTest.from_file("../app.py", default_timeout=120)
    at.run()
    _click(at, "Load 3 synthetic sample reports")
    _confirm_next_report(at)
    at.sidebar.radio[0].set_value("Review")
    at.run()
    _click(at, "Accept")
    assert at.session_state["observations"]
    saved_observations = len(at.session_state["observations"])
    at.sidebar.text_input(key="vault-save-pass").input("correct horse battery")
    _click(at, "Encrypt record")
    vault_file = at.session_state["vault_file"]
    assert vault_file and b"Jordan" not in vault_file

    fresh = AppTest.from_file("../app.py", default_timeout=120)
    fresh.run()
    assert not fresh.session_state["reports"]
    _open_saved_record(fresh, vault_file, "correct horse battery\n")
    assert not fresh.exception
    assert len(fresh.session_state["reports"]) == 3
    assert len(fresh.session_state["observations"]) == saved_observations
    assert sum(r["confirmed"] is not None for r in fresh.session_state["reports"].values()) == 1
    assert any(
        f"Opened the saved record: 3 reports, {saved_observations} accepted result" in item.value
        for item in fresh.success
    )
    assert fresh.sidebar.metric[1].value == str(saved_observations)


def test_patient_can_confirm_all_labs_without_individual_name_checks() -> None:
    at = AppTest.from_file("../app.py", default_timeout=120)
    at.run()
    _click(at, "Load 3 synthetic sample reports")

    mode = next(s for s in at.selectbox if s.key == "identity-confirmation-mode")
    mode.set_value("Confirm all labs belong to me")
    at.run()
    assert not any(box.label.startswith("This name refers to me") for box in at.checkbox)
    assert at.button(key="bulk-confirm-reports").disabled
    assert any("will not ask you to verify the printed name" in c.value for c in at.caption)

    for _ in range(3):
        _click(at, "Confirm report")

    assert all(r["confirmed"] for r in at.session_state["reports"].values())
    assert not at.session_state["confirmed_identities"]
    assert not at.exception


def test_patient_can_add_a_test_name_that_persists(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("LABTRAIL_SERVER_DIR", str(tmp_path))
    at = AppTest.from_file("../app.py", default_timeout=120)
    at.run()
    _click(at, "Load 3 synthetic sample reports")
    _confirm_next_report(at)
    at.sidebar.radio[0].set_value("Review")
    at.run()

    # A failed accept (misread value) must not add the name.
    first = next(t for t in at.text_input if t.key and t.key.startswith("newname-"))
    first.input("Homocysteine")
    next(t for t in at.text_input if t.label == "Value").input("1O4")
    _click(at, "Accept")
    assert any("not a number" in e.value for e in at.error)
    assert at.session_state["custom_analytes"] == {}

    # Fix the value: the row is accepted under the new name, which is kept.
    next(t for t in at.text_input if t.label == "Value").input("11.2")
    first = next(t for t in at.text_input if t.key and t.key.startswith("newname-"))
    first.input("Homocysteine")
    _click(at, "Accept")
    assert not at.exception
    assert list(at.session_state["custom_analytes"].values()) == ["Homocysteine"]
    code = next(iter(at.session_state["custom_analytes"]))
    assert at.session_state["observations"][-1].analyte_code == code
    assert any(e.label.startswith("Tests you added (1)") for e in at.expander)
    assert "Homocysteine" in at.selectbox[0].options  # offered for every later row

    # The name is saved inside the encrypted record.
    at.sidebar.text_input(key="vault-save-pass").input("correct horse battery")
    _click(at, "Encrypt record")
    from labtrail_vault import decrypt_record
    record = decrypt_record(at.session_state["vault_file"], "correct horse battery")
    assert record["custom_analytes"] == {code: "Homocysteine"}
    assert b"Homocysteine" not in at.session_state["vault_file"]


def test_identification_lines_are_rejected_on_upload_and_restorable(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("LABTRAIL_SERVER_DIR", str(tmp_path))
    at = AppTest.from_file("../app.py", default_timeout=120)
    at.run()
    _click(at, "Load 3 synthetic sample reports")
    for _ in range(3):
        _confirm_next_report(at)
    candidates = at.session_state["candidates"]
    rejected = at.session_state["auto_rejected"]
    texts = {candidates[cid].raw_analyte_name: why for cid, why in rejected.items()}
    assert texts == {
        "Patient: Jordan Sample": "name",
        "Collected: 2026-02-10": "report date",
        "Collected: 2026-05-18": "report date",
        "Collected: 2026-09-03": "report date",
    }
    assert len(rejected) == 6  # two lines on each of three reports

    at.sidebar.radio[0].set_value("Review")
    at.run()
    assert sum(e.label.startswith("2 identification lines rejected") for e in at.expander) == 3

    # Finish the first report and confirm its page, then restore a line.
    while any(b.label == "Accept" for b in at.button):
        _click(at, "Accept")
    while any(b.label.startswith("Reject these") for b in at.button):
        _click(at, "Reject these")
    at.checkbox[0].check()
    at.run()
    _click(at, "Confirm page 1 is complete")
    _click(at, "Restore")
    assert len(at.session_state["auto_rejected"]) == 5
    restored = [c for c in candidates.values() if c.lifecycle_status == "CANDIDATE"]
    assert len(restored) == 1
    report = at.session_state["reports"][restored[0].report_id]
    assert report["result"].page_inventories[0].inventory_status == "INCOMPLETE"


def test_unreachable_share_database_shows_advice_instead_of_crashing(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("LABTRAIL_DATABASE_URL", "postgresql://user:secret-pw@127.0.0.1:1/db")
    at = AppTest.from_file("../app.py", default_timeout=120)
    at.run()
    _click(at, "Load 3 synthetic sample reports")
    assert len(at.session_state["reports"]) == 3  # the rest of the app still works
    at.sidebar.radio[0].set_value("Share")
    at.run()
    at.sidebar.radio[0].set_value("Upload")
    at.run()
    # Open a share link: the recipient view needs the database.
    viewer = AppTest.from_file("../app.py", default_timeout=120)
    viewer.query_params.update({"share": "00000000-0000-0000-0000-000000000001", "k": "A" * 43})
    viewer.run()
    assert not viewer.exception
    assert any("Sharing is unavailable" in e.value for e in viewer.error)
    assert not any("secret-pw" in e.value for e in viewer.error)
