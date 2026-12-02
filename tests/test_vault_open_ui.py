"""Sidebar open-record: save, then open, and say what went wrong."""

from datetime import date, datetime, timezone
from uuid import uuid4

from streamlit.testing.v1 import AppTest

from labtrail_vault import encrypt_record
from models import ContextNote


def _click(at: AppTest, label_prefix: str) -> None:
    matches = [button for button in at.button if button.label.startswith(label_prefix)]
    matches[0].click()
    at.run(timeout=60)

FAST_KDF = {"name": "argon2id", "memory_cost_kib": 8192, "iterations": 1, "lanes": 1}
PASSPHRASE = "correct horse battery"
NOW = datetime(2026, 1, 2, tzinfo=timezone.utc)


def _record(*, legacy: bool = False) -> dict:
    note = ContextNote(uuid4(), "FREE_TEXT", date(2026, 1, 2), "Felt tired", ["GLUCOSE"], NOW, NOW)
    record = {
        "reports": {},
        "observations": [],
        "notes": [note],
        "activity": [("12:00:00", "Saved")],
        "confirmed_identities": set(),
    }
    if not legacy:
        record["sent_shares"] = []
        record["custom_analytes"] = {"X": "Homocysteine"}
        record["auto_rejected"] = {}
    return record


def _app() -> AppTest:
    at = AppTest.from_file("../app.py", default_timeout=60)
    at.run()
    return at


def _open(at: AppTest, data: bytes, passphrase: str) -> None:
    uploader = next(item for item in at.file_uploader if "saved record" in item.label)
    uploader.upload("labtrail-record.vault", data)
    at.sidebar.text_input(key="vault-open-pass").input(passphrase)
    _click(at, "Open record")


def test_open_button_loads_the_record_and_says_what_loaded() -> None:
    data = encrypt_record(_record(), f"  {PASSPHRASE}\n", kdf=FAST_KDF)
    at = _app()
    _open(at, data, f"{PASSPHRASE}  ")
    assert not at.exception
    assert at.session_state["custom_analytes"] == {"X": "Homocysteine"}
    assert len(at.session_state["notes"]) == 1
    assert any(
        item.value == "Opened the saved record: 0 reports, 0 accepted results, 1 note."
        for item in at.success
    )


def test_a_record_saved_before_the_extra_fields_still_opens() -> None:
    data = encrypt_record(_record(legacy=True), PASSPHRASE, kdf=FAST_KDF)
    at = _app()
    _open(at, data, PASSPHRASE)
    assert not at.exception
    assert at.session_state["custom_analytes"] == {}
    assert at.session_state["sent_shares"] == []
    assert at.session_state["auto_rejected"] == {}
    assert len(at.session_state["notes"]) == 1


def test_wrong_passphrase_and_a_damaged_file_are_different_messages() -> None:
    data = encrypt_record(_record(), PASSPHRASE, kdf=FAST_KDF)
    wrong = _app()
    _open(wrong, data, "incorrect horse battery")
    assert wrong.session_state["notes"] == []
    assert any("Wrong passphrase" in item.value for item in wrong.error)
    assert not wrong.success

    damaged = _app()
    _open(damaged, b"this is not a vault", PASSPHRASE)
    assert damaged.session_state["reports"] == {}
    assert any("not a LabTrail record" in item.value for item in damaged.error)
    assert not any("Wrong passphrase" in item.value for item in damaged.error)

    missing = _app()
    _click(missing, "Open record")
    assert any("Choose a saved .vault file" in item.value for item in missing.error)
