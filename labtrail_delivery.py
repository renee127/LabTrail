"""Send a share link and its access code by email or SMS.

Providers are read from Streamlit secrets or the same environment variable
names. Nothing in this module reads a credential from the repository. When a
channel has no provider keys, delivery does not touch the network: it returns
the exact message with status "demo" so the app can show an Outbox.

The message names LabTrail, the link, the access code, the expiry date, and
that the data are synthetic. It does not include lab values or an interpretation.
"""

from __future__ import annotations

import base64
import json
import math
import os
import re
import smtplib
import ssl
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from html import escape
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

RESEND_COOLDOWN = timedelta(seconds=60)
EMAIL_SUBJECT = "Lab results shared with you through LabTrail"
DELIVERY_NOTICE = (
    "Email or text sends the link and the access code together. "
    "Anyone who can open that inbox or phone has both pieces. "
    "The recipient email is still checked when the link is opened, and you can revoke the share at any time."
)
FOOTER_NOTE = (
    "Demo limits: the grant service runs inside this app, and the link carries its key half "
    "in a query parameter instead of the URL fragment. "
    "Email and text send the link and the access code together when a provider is configured; "
    "otherwise the message stays in the on-screen Outbox and is not actually sent."
)
OUTBOX_WARNING = (
    "Outbox — not actually sent. No provider is configured, so LabTrail kept the message on this screen."
)

DELIVERY_SETTING_KEYS = (
    "LABTRAIL_EMAIL_PROVIDER",
    "LABTRAIL_SMTP_HOST",
    "LABTRAIL_SMTP_PORT",
    "LABTRAIL_SMTP_USERNAME",
    "LABTRAIL_SMTP_PASSWORD",
    "LABTRAIL_SMTP_FROM",
    "LABTRAIL_SMTP_USE_TLS",
    "LABTRAIL_RESEND_API_KEY",
    "LABTRAIL_SENDGRID_API_KEY",
    "LABTRAIL_EMAIL_FROM",
    "LABTRAIL_TWILIO_ACCOUNT_SID",
    "LABTRAIL_TWILIO_AUTH_TOKEN",
    "LABTRAIL_TWILIO_FROM",
)

_SMTP_KEYS = (
    "LABTRAIL_SMTP_HOST",
    "LABTRAIL_SMTP_USERNAME",
    "LABTRAIL_SMTP_PASSWORD",
    "LABTRAIL_SMTP_FROM",
)
_E164 = re.compile(r"[1-9]\d{7,14}")
_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
_TWILIO_SID = re.compile(r"AC[0-9a-fA-F]{32}")
_FALSE = {"0", "false", "no", "off"}
_SECRET_FIELDS = ("password", "api_key", "auth_token", "account_sid")


class DeliveryError(Exception):
    """A provider refused the message or could not be reached. Safe to show."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class OutboundMessage:
    channel: str
    recipient: str
    recipient_name: str
    subject: str
    body: str
    html: str
    link: str
    access_code: str
    expires_on: str


@dataclass(frozen=True)
class DeliveryOutcome:
    status: str  # sent, demo, or failed
    channel: str
    provider: str
    recipient: str
    detail: str
    subject: str
    body: str


@dataclass(frozen=True)
class ChannelSetup:
    mode: str  # ready, demo, or misconfigured
    provider: str
    detail: str
    settings: dict[str, str] = field(default_factory=dict, repr=False)


@dataclass(frozen=True)
class DeliveryConfig:
    email: ChannelSetup
    sms: ChannelSetup


def normalize_e164(raw: str) -> str:
    """Return the number as +E.164, or raise ValueError with a plain reason.

    Accepts spaces, dashes, dots, and parentheses after the leading +.
    Requires 8 to 15 digits and a country code that does not start with 0.
    """
    text = (raw or "").strip()
    if not text:
        raise ValueError(
            "Enter a phone number in international form, starting with + and the country code. "
            "Example: +14155552671."
        )
    if not text.startswith("+"):
        raise ValueError(
            "Start the phone number with + and the country code. Example: +14155552671."
        )
    cleaned = re.sub(r"[\s().-]", "", text[1:])
    if not re.fullmatch(r"[0-9]+", cleaned):
        raise ValueError(
            "Use digits only after +, with spaces or dashes if you want. Example: +14155552671."
        )
    if not _E164.fullmatch(cleaned):
        raise ValueError(
            "That number is not in E.164 form. Use + and 8 to 15 digits, and do not start the "
            "country code with 0. Example: +14155552671."
        )
    return "+" + cleaned


def compose_share_message(
    *,
    channel: str,
    recipient_name: str,
    recipient: str,
    link: str,
    access_code: str,
    expires_on: str,
) -> OutboundMessage:
    """Build the email or SMS. The only clinical fact allowed in is the expiry date."""
    if channel not in {"email", "sms"}:
        raise ValueError("Choose email or a text message.")
    name = " ".join((recipient_name or "").split()) or "there"
    url = (link or "").strip()
    if not url.startswith(("http://", "https://")):
        raise ValueError("The share link is missing, so the message was not sent.")
    code = (access_code or "").strip()
    if not re.fullmatch(r"\d{6}", code):
        raise ValueError("The access code is missing, so the message was not sent.")
    expires = (expires_on or "").strip()
    if not expires:
        raise ValueError("The expiry date is missing, so the message was not sent.")
    if channel == "email":
        address = _require_email(recipient)
        body = _email_text(name, url, code, expires)
        html = _email_html(name, url, code, expires)
        subject = EMAIL_SUBJECT
    else:
        address = normalize_e164(recipient)
        body = _sms_text(url, code, expires)
        html = ""
        subject = ""
    return OutboundMessage(
        channel=channel,
        recipient=address,
        recipient_name=name,
        subject=subject,
        body=body,
        html=html,
        link=url,
        access_code=code,
        expires_on=expires,
    )


def load_delivery_config(
    *,
    environ: Mapping[str, str] | None = None,
    secrets: Mapping | None = None,
) -> DeliveryConfig:
    """Resolve providers. Secrets win over the environment. Missing keys mean demo mode.

    A channel that is only partly filled in is misconfigured, not silently demo,
    so a forgotten password is shown instead of looking like a successful outbox send.
    """
    source = os.environ if environ is None else environ

    def getter(key: str) -> str:
        if secrets is not None:
            try:
                present = key in secrets
            except Exception:
                present = False
            if present:
                try:
                    value = secrets[key]
                except Exception:
                    value = None
                text = _as_text(value)
                if text:
                    return text
        return _as_text(source.get(key) if source is not None else None)

    return DeliveryConfig(email=_email_setup(getter), sms=_sms_setup(getter))


def mode_caption(setup: ChannelSetup) -> str:
    if setup.mode == "ready":
        return f"sends with {setup.provider}"
    if setup.mode == "demo":
        return "Outbox only (not actually sent)"
    return f"will not send ({setup.detail})"


def inactive_share_reason(status: str) -> str | None:
    """Why a share can no longer be delivered, or None while it is active."""
    if status == "ACTIVE":
        return None
    reasons = {
        "REVOKED": "This share is revoked. The link no longer works, so the message was not sent.",
        "EXPIRED": "This share is expired. The link no longer works, so the message was not sent.",
        "LOCKED": "This share is locked. The link no longer works, so the message was not sent.",
        "NOT_FOUND": "This share is not in the grant service, so the message was not sent.",
    }
    return reasons.get(status, f"This share is {status}. The message was not sent.")


def cooldown_reason(
    deliveries: list[Mapping],
    channel: str,
    now: datetime,
    *,
    window: timedelta = RESEND_COOLDOWN,
) -> str | None:
    """Block a second successful handoff of the same channel inside the window.

    Failed attempts do not start the wait, so a provider error can be retried.
    """
    latest: datetime | None = None
    for entry in deliveries:
        if entry.get("channel") != channel or entry.get("status") not in {"sent", "demo"}:
            continue
        stamp = _parse_time(str(entry.get("at") or ""))
        if stamp is None:
            continue
        if latest is None or stamp > latest:
            latest = stamp
    if latest is None:
        return None
    remaining = (latest + window - now).total_seconds()
    if remaining <= 0:
        return None
    seconds = max(1, math.ceil(remaining))
    kind = "email" if channel == "email" else "text message"
    article = "An" if kind == "email" else "A"
    return (
        f"{article} {kind} for this share was just recorded. "
        f"Wait {seconds} seconds before sending it again, so a second click does not send it twice."
    )


def attempt_delivery(
    *,
    message: OutboundMessage,
    config: DeliveryConfig,
    deliveries: list[Mapping],
    grant_status: str,
    now: datetime,
    smtp_factory=None,
    urlopen_fn=None,
    window: timedelta = RESEND_COOLDOWN,
) -> DeliveryOutcome:
    """Decide send, demo outbox, or a plain failure. Does not raise for provider errors."""
    inactive = inactive_share_reason(grant_status)
    if inactive:
        return _failed(message, inactive)
    blocked = cooldown_reason(deliveries, message.channel, now, window=window)
    if blocked:
        return _failed(message, blocked, provider="cooldown")
    return deliver(message, config, smtp_factory=smtp_factory, urlopen_fn=urlopen_fn)


def deliver(
    message: OutboundMessage,
    config: DeliveryConfig,
    *,
    smtp_factory=None,
    urlopen_fn=None,
) -> DeliveryOutcome:
    """Send, or return a demo outcome without calling a provider."""
    setup = config.email if message.channel == "email" else config.sms
    if setup.mode == "demo":
        detail = (
            "No email provider is configured. The message is in the Outbox and was not actually sent."
            if message.channel == "email"
            else "No text-message provider is configured. The message is in the Outbox and was not actually sent."
        )
        return _outcome(message, status="demo", provider="outbox", detail=detail)
    if setup.mode != "ready":
        return _failed(message, setup.detail or "This channel is not configured.", provider=setup.provider or "unconfigured")
    try:
        if message.channel == "email":
            _send_email(message, setup, smtp_factory=smtp_factory, urlopen_fn=urlopen_fn)
        else:
            _send_sms(message, setup, urlopen_fn=urlopen_fn)
    except DeliveryError as error:
        return _failed(message, error.reason, provider=setup.provider)
    return _outcome(message, status="sent", provider=setup.provider, detail=f"Sent via {setup.provider}.")


def activity_line(outcome: DeliveryOutcome) -> str:
    """One activity-log line. Sent and demo lines include the exact message."""
    if outcome.status == "sent":
        phrase = f"sent via {outcome.provider}"
    elif outcome.status == "demo":
        phrase = "demo outbox (not actually sent)"
    else:
        phrase = f"failed ({outcome.detail})"
    text = f"Share delivery by {outcome.channel} to {outcome.recipient}: {phrase}."
    if outcome.status in {"sent", "demo"} and outcome.body:
        text += f" Message: {outcome.body}"
    return text


def status_line(entry: Mapping) -> str:
    channel = "Email" if entry.get("channel") == "email" else "Text"
    recipient = entry.get("recipient") or ""
    status = entry.get("status")
    if status == "sent":
        state = f"sent via {entry.get('provider') or 'provider'}"
    elif status == "demo":
        state = "demo outbox (not actually sent)"
    else:
        state = f"failed: {entry.get('detail') or 'no reason was recorded'}"
    return f"{channel} to {recipient}: {state}"


def latest_status_lines(deliveries: list[Mapping]) -> list[str]:
    """Latest outcome for each channel, most recent channel first."""
    lines: list[str] = []
    seen: set[str] = set()
    for entry in reversed(list(deliveries)):
        channel = str(entry.get("channel") or "")
        if not channel or channel in seen:
            continue
        seen.add(channel)
        lines.append(status_line(entry))
    return lines


def outcome_record(outcome: DeliveryOutcome, now: datetime) -> dict[str, str]:
    return {
        "status": outcome.status,
        "channel": outcome.channel,
        "provider": outcome.provider,
        "recipient": outcome.recipient,
        "detail": outcome.detail,
        "subject": outcome.subject,
        "body": outcome.body,
        "at": now.isoformat(),
    }


# ---------------------------------------------------------------- message text

def _require_email(address: str) -> str:
    text = (address or "").strip()
    if not _EMAIL.fullmatch(text):
        raise ValueError(
            "Enter the recipient email address before sending. Example: clinician@example.org."
        )
    return text


def _email_text(name: str, link: str, code: str, expires: str) -> str:
    return (
        f"Hello {name},\n\n"
        "A patient shared lab results with you through LabTrail. These are synthetic demo data.\n\n"
        "Open this link:\n"
        f"{link}\n\n"
        f"Access code: {code}\n\n"
        f"The link expires on {expires}.\n"
        "When the page opens, enter the email address this message was sent to.\n"
    )


def _email_html(name: str, link: str, code: str, expires: str) -> str:
    safe_link = escape(link, quote=True)
    return (
        f"<p>Hello {escape(name)},</p>"
        "<p>A patient shared lab results with you through LabTrail. These are synthetic demo data.</p>"
        f'<p><a href="{safe_link}">Open the shared results</a></p>'
        f"<p>Or copy this address: {safe_link}</p>"
        f"<p>Access code: {escape(code)}</p>"
        f"<p>The link expires on {escape(expires)}. "
        "When the page opens, enter the email address this message was sent to.</p>"
    )


def _sms_text(link: str, code: str, expires: str) -> str:
    return (
        "LabTrail: a patient shared lab results with you (synthetic demo data).\n"
        f"{link}\n"
        f"Access code: {code}\n"
        f"Expires {expires}."
    )


# ---------------------------------------------------------------- config

def _as_text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value).strip()


def _bad(channel_detail: str) -> ChannelSetup:
    return ChannelSetup("misconfigured", "", channel_detail, {})


def _email_setup(getter) -> ChannelSetup:
    forced = getter("LABTRAIL_EMAIL_PROVIDER").lower()
    if forced:
        if forced not in {"smtp", "resend", "sendgrid"}:
            return _bad(
                "LABTRAIL_EMAIL_PROVIDER must be smtp, resend, or sendgrid. "
                f"It is set to {forced!r}."
            )
        return _ready_email(getter, forced)
    smtp_set = [key for key in _SMTP_KEYS if getter(key)]
    resend_key = bool(getter("LABTRAIL_RESEND_API_KEY"))
    sendgrid_key = bool(getter("LABTRAIL_SENDGRID_API_KEY"))
    email_from = getter("LABTRAIL_EMAIL_FROM")
    if smtp_set:
        if len(smtp_set) != len(_SMTP_KEYS):
            missing = ", ".join(key for key in _SMTP_KEYS if key not in smtp_set)
            return _bad(f"SMTP email is only partly configured. Missing {missing}.")
        return _ready_email(getter, "smtp")
    if resend_key and sendgrid_key:
        return _bad(
            "Both LABTRAIL_RESEND_API_KEY and LABTRAIL_SENDGRID_API_KEY are set. "
            "Set LABTRAIL_EMAIL_PROVIDER to resend or sendgrid."
        )
    if resend_key:
        if not email_from:
            return _bad("Resend needs LABTRAIL_EMAIL_FROM as well as LABTRAIL_RESEND_API_KEY.")
        return _ready_email(getter, "resend")
    if sendgrid_key:
        if not email_from:
            return _bad("SendGrid needs LABTRAIL_EMAIL_FROM as well as LABTRAIL_SENDGRID_API_KEY.")
        return _ready_email(getter, "sendgrid")
    if email_from:
        return _bad(
            "LABTRAIL_EMAIL_FROM is set, but no email provider is set. "
            "Add SMTP settings, LABTRAIL_RESEND_API_KEY, or LABTRAIL_SENDGRID_API_KEY."
        )
    return ChannelSetup("demo", "outbox", "No email provider is configured.", {})


def _ready_email(getter, provider: str) -> ChannelSetup:
    if provider == "smtp":
        missing = [key for key in _SMTP_KEYS if not getter(key)]
        if missing:
            return _bad("Email provider is smtp, but " + ", ".join(missing) + " is not set.")
        port = getter("LABTRAIL_SMTP_PORT") or "587"
        if not port.isdigit() or not 1 <= int(port) <= 65535:
            return _bad("LABTRAIL_SMTP_PORT must be a number from 1 to 65535.")
        use_tls = "false" if getter("LABTRAIL_SMTP_USE_TLS").lower() in _FALSE else "true"
        settings = {
            "host": getter("LABTRAIL_SMTP_HOST"),
            "port": port,
            "username": getter("LABTRAIL_SMTP_USERNAME"),
            "password": getter("LABTRAIL_SMTP_PASSWORD"),
            "from": getter("LABTRAIL_SMTP_FROM"),
            "use_tls": use_tls,
        }
        return ChannelSetup("ready", "smtp", "SMTP is configured.", settings)
    if provider == "resend":
        missing = [key for key in ("LABTRAIL_RESEND_API_KEY", "LABTRAIL_EMAIL_FROM") if not getter(key)]
        if missing:
            return _bad("Email provider is resend, but " + ", ".join(missing) + " is not set.")
        return ChannelSetup(
            "ready",
            "resend",
            "Resend is configured.",
            {"api_key": getter("LABTRAIL_RESEND_API_KEY"), "from": getter("LABTRAIL_EMAIL_FROM")},
        )
    missing = [key for key in ("LABTRAIL_SENDGRID_API_KEY", "LABTRAIL_EMAIL_FROM") if not getter(key)]
    if missing:
        return _bad("Email provider is sendgrid, but " + ", ".join(missing) + " is not set.")
    return ChannelSetup(
        "ready",
        "sendgrid",
        "SendGrid is configured.",
        {"api_key": getter("LABTRAIL_SENDGRID_API_KEY"), "from": getter("LABTRAIL_EMAIL_FROM")},
    )


def _sms_setup(getter) -> ChannelSetup:
    keys = ("LABTRAIL_TWILIO_ACCOUNT_SID", "LABTRAIL_TWILIO_AUTH_TOKEN", "LABTRAIL_TWILIO_FROM")
    present = [key for key in keys if getter(key)]
    if not present:
        return ChannelSetup("demo", "outbox", "No SMS provider is configured.", {})
    missing = [key for key in keys if key not in present]
    if missing:
        return _bad("Twilio is only partly configured. Missing " + ", ".join(missing) + ".")
    sid = getter("LABTRAIL_TWILIO_ACCOUNT_SID")
    if not _TWILIO_SID.fullmatch(sid):
        return _bad("LABTRAIL_TWILIO_ACCOUNT_SID should be AC followed by 32 hex characters.")
    try:
        sender = normalize_e164(getter("LABTRAIL_TWILIO_FROM"))
    except ValueError as error:
        return _bad(f"LABTRAIL_TWILIO_FROM is not a usable sender number. {error}")
    return ChannelSetup(
        "ready",
        "twilio",
        "Twilio is configured.",
        {
            "account_sid": sid,
            "auth_token": getter("LABTRAIL_TWILIO_AUTH_TOKEN"),
            "from": sender,
        },
    )


# ---------------------------------------------------------------- send

def _outcome(message: OutboundMessage, *, status: str, provider: str, detail: str) -> DeliveryOutcome:
    return DeliveryOutcome(
        status=status,
        channel=message.channel,
        provider=provider,
        recipient=message.recipient,
        detail=detail,
        subject=message.subject,
        body=message.body,
    )


def _failed(message: OutboundMessage, detail: str, *, provider: str = "none") -> DeliveryOutcome:
    return _outcome(message, status="failed", provider=provider, detail=detail)


def _secret_values(settings: Mapping[str, str]) -> list[str]:
    values = [settings[key] for key in _SECRET_FIELDS if settings.get(key)]
    sid = settings.get("account_sid")
    token = settings.get("auth_token")
    if sid and token:
        values.append(base64.b64encode(f"{sid}:{token}".encode()).decode("ascii"))
    return sorted(values, key=len, reverse=True)


def _redact(text: str, secrets: list[str]) -> str:
    cleaned = " ".join(str(text).split())
    for secret in secrets:
        if secret:
            cleaned = cleaned.replace(secret, "•••")
    if len(cleaned) > 300:
        cleaned = cleaned[:300] + "…"
    return cleaned


def _send_email(message, setup: ChannelSetup, *, smtp_factory, urlopen_fn) -> None:
    if setup.provider == "smtp":
        _send_smtp(message, setup.settings, smtp_factory=smtp_factory)
        return
    if setup.provider == "resend":
        _post_json(
            "https://api.resend.com/emails",
            headers={
                "Authorization": f"Bearer {setup.settings['api_key']}",
                "Content-Type": "application/json",
            },
            payload={
                "from": setup.settings["from"],
                "to": [message.recipient],
                "subject": message.subject,
                "text": message.body,
                "html": message.html,
            },
            urlopen_fn=urlopen_fn,
            secrets=_secret_values(setup.settings),
        )
        return
    if setup.provider == "sendgrid":
        _post_json(
            "https://api.sendgrid.com/v3/mail/send",
            headers={
                "Authorization": f"Bearer {setup.settings['api_key']}",
                "Content-Type": "application/json",
            },
            payload={
                "personalizations": [{"to": [{"email": message.recipient}]}],
                "from": {"email": setup.settings["from"]},
                "subject": message.subject,
                "content": [
                    {"type": "text/plain", "value": message.body},
                    {"type": "text/html", "value": message.html},
                ],
            },
            urlopen_fn=urlopen_fn,
            secrets=_secret_values(setup.settings),
        )
        return
    raise DeliveryError(f"Unknown email provider {setup.provider}.")


def _send_sms(message, setup: ChannelSetup, *, urlopen_fn) -> None:
    if setup.provider != "twilio":
        raise DeliveryError(f"Unknown text-message provider {setup.provider}.")
    sid = setup.settings["account_sid"]
    token = setup.settings["auth_token"]
    basic = base64.b64encode(f"{sid}:{token}".encode()).decode("ascii")
    _post_form(
        f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json",
        headers={"Authorization": f"Basic {basic}"},
        form={
            "To": message.recipient,
            "From": setup.settings["from"],
            "Body": message.body,
        },
        urlopen_fn=urlopen_fn,
        secrets=_secret_values(setup.settings),
    )


def _send_smtp(message, settings: Mapping[str, str], *, smtp_factory) -> None:
    host = settings["host"]
    port = int(settings["port"])
    use_ssl = port == 465
    factory = smtp_factory or (smtplib.SMTP_SSL if use_ssl else smtplib.SMTP)
    secrets = _secret_values(settings)
    smtp = factory(host, port, timeout=20)
    try:
        if not use_ssl and settings.get("use_tls", "true") != "false":
            smtp.starttls(context=ssl.create_default_context())
        smtp.login(settings["username"], settings["password"])
        email = EmailMessage()
        email["From"] = settings["from"]
        email["To"] = message.recipient
        email["Subject"] = message.subject
        email.set_content(message.body)
        if message.html:
            email.add_alternative(message.html, subtype="html")
        smtp.send_message(email)
    except smtplib.SMTPAuthenticationError as error:
        raise DeliveryError("The email server rejected the username or app password.") from error
    except smtplib.SMTPException as error:
        raise DeliveryError(_redact(f"The email server refused the message: {error}", secrets)) from error
    except OSError as error:
        raise DeliveryError(_redact(f"Could not reach the email server: {error}", secrets)) from error
    finally:
        try:
            smtp.quit()
        except Exception:
            pass


def _post_json(url, *, headers, payload, urlopen_fn, secrets) -> None:
    body = json.dumps(payload).encode("utf-8")
    _open(url, headers=headers, data=body, urlopen_fn=urlopen_fn, secrets=secrets)


def _post_form(url, *, headers, form, urlopen_fn, secrets) -> None:
    data = urlencode(form).encode("utf-8")
    _open(
        url,
        headers={**headers, "Content-Type": "application/x-www-form-urlencoded"},
        data=data,
        urlopen_fn=urlopen_fn,
        secrets=secrets,
    )


def _open(url, *, headers, data, urlopen_fn, secrets) -> None:
    opener = urlopen_fn or urlopen
    request = Request(url, data=data, headers=headers, method="POST")
    try:
        with opener(request, timeout=20) as response:
            status = getattr(response, "status", None) or response.getcode()
            response.read()
            if status is not None and not 200 <= int(status) < 300:
                raise DeliveryError(f"The provider returned HTTP {status}.")
    except DeliveryError:
        raise
    except HTTPError as error:
        raw = error.read().decode("utf-8", errors="replace")
        raise DeliveryError(_redact(_provider_detail(error.code, raw), secrets)) from error
    except URLError as error:
        reason = getattr(error, "reason", error)
        raise DeliveryError(_redact(f"Could not reach the provider: {reason}", secrets)) from error
    except OSError as error:
        raise DeliveryError(_redact(f"Could not reach the provider: {error}", secrets)) from error


def _provider_detail(status: int, body: str) -> str:
    message = ""
    try:
        parsed = json.loads(body)
    except json.JSONDecodeError:
        parsed = None
    if isinstance(parsed, dict):
        message = str(parsed.get("message") or parsed.get("error") or "")
        errors = parsed.get("errors")
        if not message and isinstance(errors, list) and errors and isinstance(errors[0], dict):
            message = str(errors[0].get("message") or "")
    if not message:
        message = " ".join(body.split()) or "the provider rejected the message"
    message = " ".join(message.split())
    return f"The provider returned HTTP {status}: {message}"


def _parse_time(value: str) -> datetime | None:
    if not value:
        return None
    try:
        stamp = datetime.fromisoformat(value)
    except ValueError:
        return None
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return stamp
