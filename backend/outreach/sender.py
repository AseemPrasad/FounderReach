"""Hard-enforced safe test-send gateway and preview-only renderer.

Non-negotiable backend safety rules:
1. Real discovered founder addresses can NEVER be passed to SMTP delivery.
2. Sending is restricted exclusively to `SAFE_TEST_RECIPIENT_EMAIL` from environment configuration.
3. No bulk sending, automated campaigns, or automatic follow-ups exist.
4. SMTP credentials are read strictly on the backend and never exposed to clients or logs.
5. SMTP server acceptance is reported honestly and NEVER equated with guaranteed inbox delivery.
"""

from __future__ import annotations

import os
import smtplib
import sqlite3
from dataclasses import dataclass
from email.message import EmailMessage
from typing import Callable

from dotenv import load_dotenv

from backend.contacts.validator import validate_syntax

load_dotenv()


class SafeSendError(Exception):
    """Structured backend error for safety policy blocks, missing config, or SMTP failures."""

    def __init__(self, code: str, message: str, *, status_code: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code

    def to_dict(self) -> dict[str, str]:
        return {"error_code": self.code, "message": self.message}


@dataclass(frozen=True)
class SmtpConfig:
    safe_test_recipient: str | None
    host: str | None
    port: int
    username: str | None
    password: str | None
    use_tls: bool
    from_email: str | None

    @property
    def has_valid_safe_recipient(self) -> bool:
        if not self.safe_test_recipient:
            return False
        status, _, _, _ = validate_syntax(self.safe_test_recipient)
        return status == "VALID"

    @property
    def has_smtp_credentials(self) -> bool:
        return bool(self.host and self.username and self.password)

    def public_summary(self) -> dict[str, object]:
        """Safe status summary for the frontend — NEVER exposes SMTP credentials."""
        return {
            "safe_test_recipient_configured": self.has_valid_safe_recipient,
            "safe_test_recipient_email": self.safe_test_recipient if self.has_valid_safe_recipient else None,
            "smtp_configured": self.has_smtp_credentials,
            "send_mode": (
                "SMTP_SELF_TEST"
                if (self.has_valid_safe_recipient and self.has_smtp_credentials)
                else "PREVIEW_ONLY"
            ),
            "automatic_reply_tracking": False,
            "safety_notice": (
                "Assignment safety lock active: emails can ONLY be test-sent to the explicitly "
                "configured SAFE_TEST_RECIPIENT_EMAIL. Discovered founder addresses are blocked "
                "from transmission at the backend."
            ),
        }


@dataclass(frozen=True)
class EmailPreview:
    dispatch_state: str  # "PREVIEW"
    to_email: str
    from_email: str
    subject: str
    body: str
    raw_rfc2822: str
    intended_founder_name: str
    intended_company_name: str
    intended_founder_contact: str | None
    notice: str


@dataclass(frozen=True)
class TestSendOutcome:
    dispatch_state: str  # "TEST_SENT"
    test_recipient_email: str
    subject: str
    delivery_note: str


def load_smtp_config_from_env() -> SmtpConfig:
    """Read safe recipient and optional SMTP settings from environment variables."""
    safe_recipient = (os.environ.get("SAFE_TEST_RECIPIENT_EMAIL") or "").strip().lower() or None
    host = (os.environ.get("SMTP_HOST") or "").strip() or None
    raw_port = (os.environ.get("SMTP_PORT") or "587").strip()
    try:
        port = int(raw_port)
    except ValueError:
        port = 587
    username = (os.environ.get("SMTP_USERNAME") or "").strip() or None
    password = (os.environ.get("SMTP_PASSWORD") or "").strip() or None
    use_tls = (os.environ.get("SMTP_USE_TLS") or "true").strip().lower() not in ("false", "0", "no")
    from_email = (os.environ.get("SMTP_FROM_EMAIL") or username or "").strip() or None

    return SmtpConfig(
        safe_test_recipient=safe_recipient,
        host=host,
        port=port,
        username=username,
        password=password,
        use_tls=use_tls,
        from_email=from_email,
    )


def _is_founder_contact_email(conn: sqlite3.Connection, email: str) -> bool:
    """Return True if email exists anywhere in the discovered founder contacts table."""
    row = conn.execute(
        "SELECT 1 FROM contacts WHERE LOWER(email) = ? LIMIT 1",
        (email.strip().lower(),),
    ).fetchone()
    return row is not None


def _compose_test_message(
    *,
    to_email: str,
    from_email: str,
    subject: str,
    body: str,
    intended_founder_name: str,
    intended_company_name: str,
    intended_founder_contact: str | None,
    intended_contact_status: str | None,
) -> EmailMessage:
    """Compose a single-recipient test RFC-2822 message with an explicit test banner."""
    msg = EmailMessage()
    msg["From"] = from_email
    msg["To"] = to_email
    msg["Subject"] = f"[FounderReach TEST] {subject}"
    msg["X-FounderReach-Mode"] = "SAFE_TEST_SEND_ONLY"
    msg["X-FounderReach-Intended-Founder"] = f"{intended_founder_name} ({intended_company_name})"

    banner = (
        "--- FounderReach SAFE TEST EMAIL ---\n"
        f"Test Recipient (You): {to_email}\n"
        f"Intended Founder (NOT EMAILED): {intended_founder_name} @ {intended_company_name}\n"
        f"Recorded Contact (BLOCKED FROM SEND): {intended_founder_contact or 'None'} "
        f"[{intended_contact_status or 'N/A'}]\n"
        "------------------------------------\n\n"
    )
    msg.set_content(banner + body)
    return msg


def build_email_preview(
    *,
    subject: str,
    body: str,
    intended_founder_name: str,
    intended_company_name: str,
    intended_founder_contact: str | None,
    intended_contact_status: str | None,
    config: SmtpConfig | None = None,
) -> EmailPreview:
    """Render a preview-only RFC-2822 email without opening any network connection."""
    cfg = config or load_smtp_config_from_env()
    to_display = cfg.safe_test_recipient if cfg.has_valid_safe_recipient else "(SAFE_TEST_RECIPIENT_EMAIL not configured)"
    from_display = cfg.from_email or "founderreach-preview@localhost"

    msg = _compose_test_message(
        to_email=to_display,
        from_email=from_display,
        subject=subject,
        body=body,
        intended_founder_name=intended_founder_name,
        intended_company_name=intended_company_name,
        intended_founder_contact=intended_founder_contact,
        intended_contact_status=intended_contact_status,
    )

    notice = (
        "Preview-only rendering. No email was transmitted. "
        + (
            f"When test-sent, SMTP delivery is locked exclusively to {cfg.safe_test_recipient}."
            if cfg.has_valid_safe_recipient and cfg.has_smtp_credentials
            else "Configure SAFE_TEST_RECIPIENT_EMAIL and SMTP_* environment variables on the backend to enable self-test sending."
        )
    )
    return EmailPreview(
        dispatch_state="PREVIEW",
        to_email=to_display,
        from_email=from_display,
        subject=str(msg["Subject"]),
        body=msg.get_content(),
        raw_rfc2822=msg.as_string(),
        intended_founder_name=intended_founder_name,
        intended_company_name=intended_company_name,
        intended_founder_contact=intended_founder_contact,
        notice=notice,
    )


def enforce_safe_recipient(
    conn: sqlite3.Connection,
    *,
    config: SmtpConfig,
    requested_recipient: str | None = None,
) -> str:
    """Backend safety barrier ensuring ONLY SAFE_TEST_RECIPIENT_EMAIL (never a founder) is allowed."""
    # First: if caller attempted to supply any address matching a founder contact, block with 403 immediately
    if requested_recipient is not None:
        req_clean = requested_recipient.strip().lower()
        if _is_founder_contact_email(conn, req_clean):
            raise SafeSendError(
                "FOUNDER_ADDRESS_BLOCKED",
                "Blocked by backend safety policy: discovered founder email addresses cannot be used for test sending.",
                status_code=403,
            )

    if not config.has_valid_safe_recipient or not config.safe_test_recipient:
        raise SafeSendError(
            "SAFE_TEST_RECIPIENT_MISSING",
            "Test sending disabled: SAFE_TEST_RECIPIENT_EMAIL is not configured (or invalid) in backend environment variables.",
            status_code=400,
        )

    safe_target = config.safe_test_recipient.strip().lower()

    if requested_recipient is not None and requested_recipient.strip().lower() != safe_target:
        raise SafeSendError(
            "RECIPIENT_MISMATCH_BLOCKED",
            "Blocked by backend safety policy: test emails may ONLY be sent to the configured SAFE_TEST_RECIPIENT_EMAIL.",
            status_code=403,
        )

    if _is_founder_contact_email(conn, safe_target):
        raise SafeSendError(
            "FOUNDER_ADDRESS_BLOCKED",
            "Blocked by backend safety policy: configured SAFE_TEST_RECIPIENT_EMAIL matches a founder contact in the database.",
            status_code=403,
        )

    return safe_target


def send_safe_test_email(
    conn: sqlite3.Connection,
    *,
    subject: str,
    body: str,
    intended_founder_name: str,
    intended_company_name: str,
    intended_founder_contact: str | None,
    intended_contact_status: str | None,
    requested_recipient: str | None = None,
    config: SmtpConfig | None = None,
    smtp_factory: Callable[[str, int, float], smtplib.SMTP] | None = None,
) -> TestSendOutcome:
    """Transmit a single-recipient test email strictly to SAFE_TEST_RECIPIENT_EMAIL via SMTP."""
    cfg = config or load_smtp_config_from_env()
    safe_target = enforce_safe_recipient(conn, config=cfg, requested_recipient=requested_recipient)

    if not cfg.has_smtp_credentials or not cfg.host or not cfg.username or not cfg.password:
        raise SafeSendError(
            "SMTP_NOT_CONFIGURED",
            "SMTP credentials (SMTP_HOST, SMTP_USERNAME, SMTP_PASSWORD) are not configured on the backend. "
            "Use preview mode or configure SMTP environment variables for self-test sending.",
            status_code=400,
        )

    from_email = cfg.from_email or cfg.username
    msg = _compose_test_message(
        to_email=safe_target,
        from_email=from_email,
        subject=subject,
        body=body,
        intended_founder_name=intended_founder_name,
        intended_company_name=intended_company_name,
        intended_founder_contact=intended_founder_contact,
        intended_contact_status=intended_contact_status,
    )

    factory = smtp_factory or (lambda h, p, t: smtplib.SMTP(h, p, timeout=t))
    try:
        with factory(cfg.host, cfg.port, 15.0) as server:
            server.ehlo()
            if cfg.use_tls:
                server.starttls()
                server.ehlo()
            server.login(cfg.username, cfg.password)
            # Explicitly pass to_addrs=[safe_target] so SMTP RCPT TO can never target anyone else
            server.send_message(msg, from_addr=from_email, to_addrs=[safe_target])
    except Exception as exc:
        # Never leak SMTP passwords or credentials in error strings
        raise SafeSendError(
            "SMTP_SEND_FAILED",
            f"SMTP relay failed to accept the test message ({type(exc).__name__}). Verify SMTP host, port, TLS, and credentials.",
            status_code=502,
        ) from exc

    return TestSendOutcome(
        dispatch_state="TEST_SENT",
        test_recipient_email=safe_target,
        subject=str(msg["Subject"]),
        delivery_note=(
            f"Test message accepted by SMTP server '{cfg.host}' for test recipient '{safe_target}'. "
            "Note: SMTP acceptance confirms relay handoff only and does NOT guarantee final inbox delivery or read receipt."
        ),
    )
