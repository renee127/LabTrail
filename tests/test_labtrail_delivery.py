"""Email and SMS delivery: adapters are mocked, and demo mode does not use the network."""

import json
import smtplib
from datetime import datetime, timedelta, timezone
from html import escape as html_escape
from email.message import EmailMessage
from io import BytesIO
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs

import pytest

from labtrail_delivery import (
    DELIVERY_NOTICE,
    DELIVERY_SETTING_KEYS,
    FOOTER_NOTE,
    OUTBOX_WARNING,
    RESEND_COOLDOWN,
    activity_line,
    attempt_delivery,
    compose_share_message,
    cooldown_reason,
    deliver,
    latest_status_lines,
    load_delivery_config,
    normalize_e164,
    outcome_record,
    status_line,
)
from labtrail_workflow import find_interpretive_language


NOW = datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc)
LINK = "https://labtrail.example/?share=abc&k=recipient-half"
CODE = "246810"
EXPIRES = "2026-12-16"
EMAIL = "clinician@example.org"
PHONE = "+14155552671"
LAB_TOKENS = ("Glucose", "104", "mg/dL", "mmol", "A1c", "Hemoglobin", "reference range")
SID = "AC" + "1" * 32
TOKEN = "twilio-auth-token-value"
SMTP = {
    "LABTRAIL_SMTP_HOST": "smtp.example.test",
    "LABTRAIL_SMTP_PORT": "587",
    "LABTRAIL_SMTP_USERNAME": "you@gmail.com",
    "LABTRAIL_SMTP_PASSWORD": "app-password-secret",
    "LABTRAIL_SMTP_FROM": "you@gmail.com",
}


def _message(channel="email", **overrides):
    fields = dict(
        channel=channel,
        recipient_name="Dr. Synthetic Clinician",
        recipient=EMAIL if channel == "email" else PHONE,
        link=LINK,
        access_code=CODE,
        expires_on=EXPIRES,
    )
    fields.update(overrides)
    return compose_share_message(**fields)


def _boom(*_args, **_kwargs):
    raise AssertionError("provider was called")


class FakeSMTP:
    def __init__(self, host, port, timeout=None):
        self.host, self.port, self.timeout = host, port, timeout
        self.started = False
        self.login_args = None
        self.sent: EmailMessage | None = None
        self.fail = None
        FakeSMTP.live = self

    def starttls(self, context=None):
        self.started = True

    def login(self, user, password):
        self.login_args = (user, password)
        if self.fail:
            raise self.fail

    def send_message(self, message):
        self.sent = message

    def quit(self):
        self.quit_called = True


def _response(status, body=""):
    class Response:
        def __init__(self):
            self.status = status
            self._body = body.encode() if isinstance(body, str) else body

        def read(self):
            return self._body

        def getcode(self):
            return status

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

    return Response()


# ---------------------------------------------------------------- phone and message

@pytest.mark.parametrize(
    "raw, expected",
    [
        ("+14155552671", "+14155552671"),
        ("  +1 (415) 555-2671 ", "+14155552671"),
        ("+44 7911 123456", "+447911123456"),
        ("+12345678", "+12345678"),
        ("+" + "9" * 15, "+" + "9" * 15),
    ],
)
def test_e164_accepts_international_numbers(raw, expected) -> None:
    assert normalize_e164(raw) == expected


@pytest.mark.parametrize(
    "raw",
    ["", "4155552671", "0014155552671", "+0123456789", "+1234567", "+" + "1" * 16, "+1415abc2671", "++14155552671"],
)
def test_e164_rejects_numbers_that_are_not_international(raw) -> None:
    with pytest.raises(ValueError) as error:
        normalize_e164(raw)
    assert "Example: +14155552671" in str(error.value)
    assert not find_interpretive_language(str(error.value))


def test_message_contains_the_link_and_code_and_no_lab_values() -> None:
    email = _message("email")
    sms = _message("sms")
    for message in (email, sms):
        assert LINK in message.body and CODE in message.body
        assert EXPIRES in message.body
        assert "synthetic demo data" in message.body
        for token in LAB_TOKENS:
            assert token not in message.body
            assert token not in message.html
            assert token not in message.subject
        combined = "\n".join((message.subject, message.body, message.html))
        assert find_interpretive_language(combined) == []
    assert f'href="{html_escape(LINK, quote=True)}"' in email.html
    assert "Open the shared results" in email.html
    assert email.subject
    assert sms.subject == "" and sms.html == ""
    assert len(sms.body) < len(email.body)
    assert find_interpretive_language(DELIVERY_NOTICE + FOOTER_NOTE + OUTBOX_WARNING) == []


def test_html_escapes_the_recipient_name() -> None:
    message = _message(recipient_name="Sam <script>")
    assert "<script>" not in message.html
    assert "Sam &lt;script&gt;" in message.html
    assert "Sam <script>" in message.body


def test_compose_refuses_a_missing_link_or_a_bad_address() -> None:
    with pytest.raises(ValueError, match="share link"):
        _message(link="not-a-url")
    with pytest.raises(ValueError, match="email"):
        _message(recipient="not-an-email")
    with pytest.raises(ValueError, match="E.164"):
        _message("sms", recipient="+1234567")


# ---------------------------------------------------------------- config

def test_no_keys_is_demo_mode() -> None:
    config = load_delivery_config(environ={}, secrets={})
    assert config.email.mode == "demo" and config.sms.mode == "demo"
    outcome = deliver(_message(), config, smtp_factory=_boom, urlopen_fn=_boom)
    assert outcome.status == "demo" and outcome.provider == "outbox"
    assert LINK in outcome.body and CODE in outcome.body
    assert "not actually sent" in outcome.detail


def test_secrets_override_environment_and_partial_smtp_is_an_error() -> None:
    config = load_delivery_config(
        environ=dict(SMTP),
        secrets={"LABTRAIL_SMTP_HOST": "smtp.secrets.test"},
    )
    assert config.email.mode == "ready"
    assert config.email.settings["host"] == "smtp.secrets.test"
    assert config.email.settings["password"] == SMTP["LABTRAIL_SMTP_PASSWORD"]

    partial = load_delivery_config(environ={"LABTRAIL_SMTP_HOST": "smtp.example.test"}, secrets={})
    assert partial.email.mode == "misconfigured"
    assert "LABTRAIL_SMTP_USERNAME" in partial.email.detail
    outcome = deliver(_message(), partial, smtp_factory=_boom, urlopen_fn=_boom)
    assert outcome.status == "failed"
    assert "LABTRAIL_SMTP_USERNAME" in outcome.detail


def test_explicit_provider_and_http_providers() -> None:
    resend = load_delivery_config(
        environ={},
        secrets={"LABTRAIL_RESEND_API_KEY": "re_test", "LABTRAIL_EMAIL_FROM": "from@example.org"},
    )
    assert resend.email.provider == "resend"
    sendgrid = load_delivery_config(
        environ={
            "LABTRAIL_EMAIL_PROVIDER": "sendgrid",
            "LABTRAIL_SENDGRID_API_KEY": "SG.test",
            "LABTRAIL_EMAIL_FROM": "from@example.org",
            "LABTRAIL_RESEND_API_KEY": "re_test",
        },
        secrets={},
    )
    assert sendgrid.email.provider == "sendgrid"
    both = load_delivery_config(
        environ={"LABTRAIL_RESEND_API_KEY": "re_test", "LABTRAIL_SENDGRID_API_KEY": "SG.test", "LABTRAIL_EMAIL_FROM": "from@example.org"},
        secrets={},
    )
    assert both.email.mode == "misconfigured" and "LABTRAIL_EMAIL_PROVIDER" in both.email.detail
    forced = load_delivery_config(environ={"LABTRAIL_EMAIL_PROVIDER": "smtp"}, secrets={})
    assert forced.email.mode == "misconfigured" and "LABTRAIL_SMTP_HOST" in forced.email.detail
    unknown = load_delivery_config(environ={"LABTRAIL_EMAIL_PROVIDER": "postmark"}, secrets={})
    assert unknown.email.mode == "misconfigured"
    smtp_wins = load_delivery_config(environ={**SMTP, "LABTRAIL_RESEND_API_KEY": "re_test"}, secrets={})
    assert smtp_wins.email.provider == "smtp"


def test_twilio_config_requires_a_full_account() -> None:
    ready = load_delivery_config(
        environ={
            "LABTRAIL_TWILIO_ACCOUNT_SID": SID,
            "LABTRAIL_TWILIO_AUTH_TOKEN": TOKEN,
            "LABTRAIL_TWILIO_FROM": "+1 500 555 0006",
        },
        secrets={},
    )
    assert ready.sms.mode == "ready" and ready.sms.settings["from"] == "+15005550006"
    partial = load_delivery_config(environ={"LABTRAIL_TWILIO_ACCOUNT_SID": SID}, secrets={})
    assert partial.sms.mode == "misconfigured" and "LABTRAIL_TWILIO_AUTH_TOKEN" in partial.sms.detail
    bad_sid = load_delivery_config(
        environ={"LABTRAIL_TWILIO_ACCOUNT_SID": "not-a-sid", "LABTRAIL_TWILIO_AUTH_TOKEN": TOKEN, "LABTRAIL_TWILIO_FROM": PHONE},
        secrets={},
    )
    assert bad_sid.sms.mode == "misconfigured" and "32 hex" in bad_sid.sms.detail


def test_boolean_and_port_secrets_are_read() -> None:
    config = load_delivery_config(
        environ={},
        secrets={**SMTP, "LABTRAIL_SMTP_PORT": 465, "LABTRAIL_SMTP_USE_TLS": False},
    )
    assert config.email.settings["port"] == "465"
    assert config.email.settings["use_tls"] == "false"
    bad_port = load_delivery_config(environ={**SMTP, "LABTRAIL_SMTP_PORT": "mail"}, secrets={})
    assert bad_port.email.mode == "misconfigured" and "PORT" in bad_port.email.detail


# ---------------------------------------------------------------- providers

def test_smtp_sends_a_clickable_message_and_hides_a_rejected_password() -> None:
    config = load_delivery_config(environ=SMTP, secrets={})
    outcome = deliver(_message(), config, smtp_factory=FakeSMTP, urlopen_fn=_boom)
    assert outcome.status == "sent" and outcome.provider == "smtp"
    sent = FakeSMTP.live
    assert sent.started and sent.login_args == ("you@gmail.com", "app-password-secret")
    assert sent.sent["To"] == EMAIL
    assert CODE in sent.sent.get_body(preferencelist=("plain",)).get_content()
    html = sent.sent.get_body(preferencelist=("html",)).get_content()
    assert f'href="{html_escape(LINK, quote=True)}"' in html
    assert "app-password-secret" not in outcome.detail

    class Reject(FakeSMTP):
        def login(self, user, password):
            raise smtplib.SMTPAuthenticationError(535, b"no")

    failed = deliver(_message(), config, smtp_factory=Reject, urlopen_fn=_boom)
    assert failed.status == "failed"
    assert "app password" in failed.detail
    assert "app-password-secret" not in failed.detail

    class Leaky(FakeSMTP):
        def login(self, user, password):
            raise smtplib.SMTPException(f"refused {password}")

    leaked = deliver(_message(), config, smtp_factory=Leaky, urlopen_fn=_boom)
    assert leaked.status == "failed"
    assert "app-password-secret" not in leaked.detail
    assert "•••" in leaked.detail


def test_smtp_skips_starttls_when_asked() -> None:
    config = load_delivery_config(environ={**SMTP, "LABTRAIL_SMTP_PORT": "465"}, secrets={})
    deliver(_message(), config, smtp_factory=FakeSMTP, urlopen_fn=_boom)
    assert FakeSMTP.live.started is False


def test_resend_and_sendgrid_post_the_message_without_calling_smtp() -> None:
    captured = []

    def opener(request, timeout=None):
        captured.append(request)
        return _response(202, '{"id":"ok"}')

    resend = load_delivery_config(
        environ={"LABTRAIL_RESEND_API_KEY": "re_test_key", "LABTRAIL_EMAIL_FROM": "from@example.org"},
        secrets={},
    )
    outcome = deliver(_message(), resend, smtp_factory=_boom, urlopen_fn=opener)
    assert outcome.status == "sent" and outcome.provider == "resend"
    request = captured[0]
    assert request.full_url == "https://api.resend.com/emails"
    assert request.get_header("Authorization") == "Bearer re_test_key"
    payload = json.loads(request.data.decode())
    assert payload["to"] == [EMAIL]
    assert CODE in payload["text"] and html_escape(LINK, quote=True) in payload["html"]
    assert "re_test_key" not in outcome.detail
    for token in LAB_TOKENS:
        assert token not in payload["text"]

    sendgrid = load_delivery_config(
        environ={"LABTRAIL_SENDGRID_API_KEY": "SG.test_key", "LABTRAIL_EMAIL_FROM": "from@example.org"},
        secrets={},
    )
    deliver(_message(), sendgrid, smtp_factory=_boom, urlopen_fn=opener)
    grid = json.loads(captured[1].data.decode())
    assert captured[1].full_url == "https://api.sendgrid.com/v3/mail/send"
    assert grid["personalizations"][0]["to"][0]["email"] == EMAIL
    assert any(CODE in part["value"] for part in grid["content"])


def test_twilio_posts_the_short_message_and_surfaces_a_provider_error() -> None:
    captured = []

    def opener(request, timeout=None):
        captured.append(request)
        return _response(201, '{"sid":"SM1"}')

    config = load_delivery_config(
        environ={
            "LABTRAIL_TWILIO_ACCOUNT_SID": SID,
            "LABTRAIL_TWILIO_AUTH_TOKEN": TOKEN,
            "LABTRAIL_TWILIO_FROM": "+15005550006",
        },
        secrets={},
    )
    outcome = deliver(_message("sms"), config, smtp_factory=_boom, urlopen_fn=opener)
    assert outcome.status == "sent" and outcome.provider == "twilio"
    request = captured[0]
    assert request.full_url.endswith(f"/Accounts/{SID}/Messages.json")
    form = parse_qs(request.data.decode())
    assert form["To"] == [PHONE] and form["From"] == ["+15005550006"]
    assert CODE in form["Body"][0] and LINK in form["Body"][0]
    assert "Glucose" not in form["Body"][0]
    assert TOKEN not in outcome.detail

    def fail(request, timeout=None):
        raise HTTPError(
            request.full_url,
            400,
            "Bad Request",
            hdrs={},
            fp=BytesIO(b'{"message":"The number is unverified. Trial accounts cannot send messages to unverified numbers."}'),
        )

    failed = deliver(_message("sms"), config, smtp_factory=_boom, urlopen_fn=fail)
    assert failed.status == "failed"
    assert "unverified" in failed.detail
    assert TOKEN not in failed.detail
    assert SID not in failed.detail

    def offline(request, timeout=None):
        raise URLError("network down")

    offline_outcome = deliver(_message("sms"), config, smtp_factory=_boom, urlopen_fn=offline)
    assert offline_outcome.status == "failed"
    assert "Could not reach the provider" in offline_outcome.detail


# ---------------------------------------------------------------- policy: cooldown, dead links, logging

def test_demo_outbox_is_logged_and_a_second_send_is_blocked() -> None:
    config = load_delivery_config(environ={}, secrets={})
    message = _message()
    first = attempt_delivery(
        message=message, config=config, deliveries=[], grant_status="ACTIVE", now=NOW,
        smtp_factory=_boom, urlopen_fn=_boom,
    )
    assert first.status == "demo"
    line = activity_line(first)
    assert "demo outbox (not actually sent)" in line
    assert LINK in line and CODE in line
    record = outcome_record(first, NOW)
    assert status_line(record).startswith("Email to clinician@example.org: demo outbox")

    blocked = attempt_delivery(
        message=message, config=config, deliveries=[record], grant_status="ACTIVE",
        now=NOW + timedelta(seconds=30), smtp_factory=_boom, urlopen_fn=_boom,
    )
    assert blocked.status == "failed" and blocked.provider == "cooldown"
    assert "does not send it twice" in blocked.detail
    assert "Message:" not in activity_line(blocked)

    later = attempt_delivery(
        message=message, config=config, deliveries=[record], grant_status="ACTIVE",
        now=NOW + RESEND_COOLDOWN, smtp_factory=_boom, urlopen_fn=_boom,
    )
    assert later.status == "demo"
    sms = attempt_delivery(
        message=_message("sms"), config=config, deliveries=[record], grant_status="ACTIVE",
        now=NOW + timedelta(seconds=1), smtp_factory=_boom, urlopen_fn=_boom,
    )
    assert sms.status == "demo" and sms.channel == "sms"
    lines = latest_status_lines([record, outcome_record(sms, NOW)])
    assert lines[0].startswith("Text to")
    assert any(line.startswith("Email to") for line in lines)


@pytest.mark.parametrize(
    ("status", "snippet"),
    [
        ("REVOKED", "revoked"),
        ("EXPIRED", "expired"),
        ("LOCKED", "locked"),
        ("NOT_FOUND", "not in the grant service"),
    ],
)
def test_dead_shares_are_not_sent(status, snippet) -> None:
    config = load_delivery_config(environ=SMTP, secrets={})
    outcome = attempt_delivery(
        message=_message(), config=config, deliveries=[], grant_status=status, now=NOW,
        smtp_factory=_boom, urlopen_fn=_boom,
    )
    assert outcome.status == "failed"
    assert snippet in outcome.detail.lower()
    assert "app-password-secret" not in outcome.detail


def test_a_provider_failure_can_be_retried_and_is_logged() -> None:
    config = load_delivery_config(environ=SMTP, secrets={})

    class Reject(FakeSMTP):
        def login(self, user, password):
            raise smtplib.SMTPException("mailbox full")

    failed = attempt_delivery(
        message=_message(), config=config, deliveries=[], grant_status="ACTIVE", now=NOW,
        smtp_factory=Reject, urlopen_fn=_boom,
    )
    assert failed.status == "failed" and "mailbox full" in failed.detail
    assert "failed (" in activity_line(failed)
    retried = attempt_delivery(
        message=_message(), config=config, deliveries=[outcome_record(failed, NOW)],
        grant_status="ACTIVE", now=NOW, smtp_factory=FakeSMTP, urlopen_fn=_boom,
    )
    assert retried.status == "sent"


def test_revocation_wins_over_the_cooldown() -> None:
    config = load_delivery_config(environ={}, secrets={})
    previous = outcome_record(
        attempt_delivery(
            message=_message(), config=config, deliveries=[], grant_status="ACTIVE", now=NOW,
            smtp_factory=_boom, urlopen_fn=_boom,
        ),
        NOW,
    )
    outcome = attempt_delivery(
        message=_message(), config=config, deliveries=[previous], grant_status="REVOKED",
        now=NOW + timedelta(seconds=5), smtp_factory=_boom, urlopen_fn=_boom,
    )
    assert outcome.status == "failed"
    assert "revoked" in outcome.detail.lower()


def test_cooldown_reason_ignores_failures_and_blank_timestamps() -> None:
    assert cooldown_reason([], "email", NOW) is None
    deliveries = [
        {"channel": "email", "status": "failed", "at": NOW.isoformat()},
        {"channel": "sms", "status": "sent", "at": NOW.isoformat()},
        {"channel": "email", "status": "demo", "at": "not-a-time"},
    ]
    assert cooldown_reason(deliveries, "email", NOW) is None


def test_secrets_example_is_commented_and_the_real_file_is_ignored() -> None:
    root = Path(__file__).resolve().parents[1]
    example = (root / ".streamlit" / "secrets.toml.example").read_text(encoding="utf-8")
    ignore = (root / ".gitignore").read_text(encoding="utf-8")
    assert ".streamlit/secrets.toml" in ignore
    assert "secrets.toml" in ignore
    for key in DELIVERY_SETTING_KEYS:
        assert key in example
    for line in example.splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            pytest.fail(f"example secrets file has a live setting: {stripped}")
    assert not (root / ".streamlit" / "secrets.toml").exists()
