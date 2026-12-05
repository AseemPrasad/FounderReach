"""Tests for safe self-test email sending, backend recipient enforcement, and outreach tracker.

Verifies every acceptance criterion from Prompt 7:
  - Saving and reopening an outreach draft
  - Preview-only mode when SMTP credentials are missing
  - Safe failure when SAFE_TEST_RECIPIENT_EMAIL or SMTP credentials are missing
  - Backend enforcement blocking ALL discovered founder addresses & non-configured recipients
  - Single-recipient SMTP test-send strictly to SAFE_TEST_RECIPIENT_EMAIL with honest delivery note
  - SMTP transport error transitioning outreach cleanly to FAILED without leaking credentials
  - Full 7-state manual status lifecycle and notes persistence
  - Public config summary never exposing SMTP credentials
"""

from __future__ import annotations

import smtplib
from pathlib import Path
from typing import Any

import pytest

from backend.db import get_connection, init_db, upsert_company, upsert_contact, upsert_founder
from backend.outreach.sender import (
    SafeSendError,
    SmtpConfig,
    build_email_preview,
    send_safe_test_email,
)
from backend.outreach.tracker import (
    CreateOutreachRequest,
    UpdateOutreachRequest,
    create_outreach_record,
    get_outreach_record,
    list_outreach_records,
    record_test_send_result,
    update_outreach_record,
)


class FakeSmtpServer:
    """In-memory SMTP stub recording exact recipients and messages."""

    def __init__(self, *, should_fail: bool = False) -> None:
        self.should_fail = should_fail
        self.sent_calls: list[dict[str, Any]] = []
        self.logged_in_user: str | None = None
        self.tls_started = False

    def __enter__(self) -> "FakeSmtpServer":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None

    def ehlo(self) -> None:
        return None

    def starttls(self) -> None:
        self.tls_started = True

    def login(self, user: str, password: str) -> None:
        self.logged_in_user = user
        if self.should_fail:
            raise smtplib.SMTPAuthenticationError(535, b"Invalid credentials")

    def send_message(self, msg, from_addr: str | None = None, to_addrs: list[str] | None = None) -> None:
        if self.should_fail:
            raise smtplib.SMTPException("Simulated relay rejection")
        self.sent_calls.append(
            {
                "from_addr": from_addr,
                "to_addrs": list(to_addrs or []),
                "subject": str(msg["Subject"]),
                "to_header": str(msg["To"]),
                "body": msg.get_content(),
            }
        )


def _seed_outreach_db(db_path: Path) -> tuple[int, int]:
    init_db(db_path)
    with get_connection(db_path) as conn:
        cid, _ = upsert_company(
            conn,
            {
                "name": "StrongPay",
                "normalized_name": "strongpay",
                "website": "https://strongpay.in",
                "domain": "strongpay.in",
                "description": "UPI payments APIs",
                "industry": "Fintech -> Payments",
                "batch": "Summer 2025",
                "headquarters": "Bengaluru, India",
                "country": "India",
                "india_classification": "india_hq",
                "india_classification_reason": "HQ in Bengaluru",
                "active_status": "Active",
                "primary_source_url": "https://www.ycombinator.com/companies/strongpay",
                "source_origin": "fixture",
            },
        )
        fid, _ = upsert_founder(
            conn,
            {
                "company_id": cid,
                "full_name": "Aarav Strong",
                "normalized_name": "aarav strong",
                "current_role": "Founder/CTO",
                "profile_source_url": "https://www.ycombinator.com/companies/strongpay",
            },
        )
        contact_id, _ = upsert_contact(
            conn,
            {
                "founder_id": fid,
                "email": "aarav@strongpay.in",
                "discovery_method": "OFFICIAL_WEBSITE",
                "source_url": "https://strongpay.in",
                "verification_status": "PUBLICLY_CONFIRMED",
                "syntax_status": "VALID",
                "domain_status": "VALID",
                "mx_status": "VALID",
                "evidence": "Published on https://strongpay.in",
                "confidence": 0.92,
            },
        )
    return fid, contact_id


def test_draft_save_reopen_status_lifecycle_and_notes(tmp_path: Path) -> None:
    db_file = tmp_path / "outreach_lifecycle.db"
    fid, contact_id = _seed_outreach_db(db_file)

    with get_connection(db_file) as conn:
        oid = create_outreach_record(
            conn,
            CreateOutreachRequest(
                founder_id=fid,
                contact_id=contact_id,
                subject="Quick note regarding StrongPay",
                body="Hi Aarav, interested in StrongPay's UPI infrastructure work.",
                status="DRAFT",
                notes="Initial saved draft",
            ),
        )
        reopened = get_outreach_record(conn, oid)
        assert reopened is not None
        assert reopened["status"] == "DRAFT"
        assert reopened["status_label"] == "Draft"
        assert reopened["founder"]["full_name"] == "Aarav Strong"
        assert reopened["company"]["name"] == "StrongPay"
        assert reopened["contact"]["email"] == "aarav@strongpay.in"
        assert reopened["notes"] == "Initial saved draft"
        assert reopened["automatic_reply_tracking"] is False
        assert len(reopened["events"]) == 1

        # Walk through manual statuses and confirm persistence
        for next_status, note in [
            ("READY_FOR_REVIEW", "Checked tone and citations"),
            ("REPLIED", "Founder replied manually via inbox"),
            ("FOLLOW_UP_NEEDED", "Send portfolio link on Tuesday"),
            ("CLOSED", "Interview loop completed"),
        ]:
            ok = update_outreach_record(
                conn,
                oid,
                UpdateOutreachRequest(status=next_status, notes=note),
            )
            assert ok is True
            current = get_outreach_record(conn, oid)
            assert current is not None
            assert current["status"] == next_status
            assert current["notes"] == note

        tracker = list_outreach_records(conn)
        assert tracker["total"] == 1
        assert tracker["counts_by_status"]["CLOSED"] == 1
        assert tracker["automatic_reply_tracking"] is False


def test_preview_only_mode_and_missing_configuration_fail_safely(tmp_path: Path) -> None:
    db_file = tmp_path / "outreach_missing_cfg.db"
    _seed_outreach_db(db_file)

    empty_cfg = SmtpConfig(
        safe_test_recipient=None,
        host=None,
        port=587,
        username=None,
        password=None,
        use_tls=True,
        from_email=None,
    )
    summary = empty_cfg.public_summary()
    assert summary["send_mode"] == "PREVIEW_ONLY"
    assert summary["smtp_configured"] is False
    assert "password" not in summary

    # Preview always works cleanly without SMTP credentials
    preview = build_email_preview(
        subject="Hello StrongPay",
        body="Body text here.",
        intended_founder_name="Aarav Strong",
        intended_company_name="StrongPay",
        intended_founder_contact="aarav@strongpay.in",
        intended_contact_status="PUBLICLY_CONFIRMED",
        config=empty_cfg,
    )
    assert preview.dispatch_state == "PREVIEW"
    assert "NOT EMAILED" in preview.body
    assert "No email was transmitted" in preview.notice

    # Sending fails safely when SAFE_TEST_RECIPIENT_EMAIL is missing
    with get_connection(db_file) as conn:
        with pytest.raises(SafeSendError) as exc_missing_recip:
            send_safe_test_email(
                conn,
                subject="Test",
                body="Body",
                intended_founder_name="Aarav Strong",
                intended_company_name="StrongPay",
                intended_founder_contact="aarav@strongpay.in",
                intended_contact_status="PUBLICLY_CONFIRMED",
                config=empty_cfg,
            )
        assert exc_missing_recip.value.code == "SAFE_TEST_RECIPIENT_MISSING"
        assert exc_missing_recip.value.status_code == 400

        # Sending fails safely when SAFE_TEST_RECIPIENT_EMAIL is set but SMTP credentials are missing
        no_smtp_cfg = SmtpConfig(
            safe_test_recipient="my.own.inbox@example.com",
            host=None,
            port=587,
            username=None,
            password=None,
            use_tls=True,
            from_email=None,
        )
        with pytest.raises(SafeSendError) as exc_missing_smtp:
            send_safe_test_email(
                conn,
                subject="Test",
                body="Body",
                intended_founder_name="Aarav Strong",
                intended_company_name="StrongPay",
                intended_founder_contact="aarav@strongpay.in",
                intended_contact_status="PUBLICLY_CONFIRMED",
                config=no_smtp_cfg,
            )
        assert exc_missing_smtp.value.code == "SMTP_NOT_CONFIGURED"
        assert exc_missing_smtp.value.status_code == 400


def test_backend_blocks_founder_addresses_and_only_sends_to_safe_recipient(tmp_path: Path) -> None:
    db_file = tmp_path / "outreach_safety.db"
    fid, contact_id = _seed_outreach_db(db_file)
    fake_smtp = FakeSmtpServer()

    valid_cfg = SmtpConfig(
        safe_test_recipient="me.tester@example.com",
        host="smtp.example.test",
        port=587,
        username="me.tester@example.com",
        password="super-secret-app-password",
        use_tls=True,
        from_email="me.tester@example.com",
    )

    # Public summary MUST NEVER leak credentials
    pub_cfg = valid_cfg.public_summary()
    assert "super-secret-app-password" not in str(pub_cfg)
    assert pub_cfg["send_mode"] == "SMTP_SELF_TEST"

    with get_connection(db_file) as conn:
        oid = create_outreach_record(
            conn,
            CreateOutreachRequest(
                founder_id=fid,
                contact_id=contact_id,
                subject="StrongPay inquiry",
                body="Hi Aarav, reaching out about StrongPay.",
            ),
        )

        # 1. Attempting to send to a discovered founder email MUST be blocked with 403
        with pytest.raises(SafeSendError) as exc_founder:
            send_safe_test_email(
                conn,
                subject="StrongPay inquiry",
                body="Body",
                intended_founder_name="Aarav Strong",
                intended_company_name="StrongPay",
                intended_founder_contact="aarav@strongpay.in",
                intended_contact_status="PUBLICLY_CONFIRMED",
                requested_recipient="aarav@strongpay.in",
                config=valid_cfg,
                smtp_factory=lambda h, p, t: fake_smtp,
            )
        assert exc_founder.value.code == "FOUNDER_ADDRESS_BLOCKED"
        assert exc_founder.value.status_code == 403
        assert len(fake_smtp.sent_calls) == 0

        # 2. Attempting to send to any other non-configured email MUST be blocked with 403
        with pytest.raises(SafeSendError) as exc_other:
            send_safe_test_email(
                conn,
                subject="StrongPay inquiry",
                body="Body",
                intended_founder_name="Aarav Strong",
                intended_company_name="StrongPay",
                intended_founder_contact="aarav@strongpay.in",
                intended_contact_status="PUBLICLY_CONFIRMED",
                requested_recipient="someone.else@example.com",
                config=valid_cfg,
                smtp_factory=lambda h, p, t: fake_smtp,
            )
        assert exc_other.value.code == "RECIPIENT_MISMATCH_BLOCKED"
        assert exc_other.value.status_code == 403
        assert len(fake_smtp.sent_calls) == 0

        # 3. Even if SAFE_TEST_RECIPIENT_EMAIL itself were set to a founder address, backend blocks it!
        misconfigured_founder_cfg = SmtpConfig(
            safe_test_recipient="aarav@strongpay.in",
            host="smtp.example.test",
            port=587,
            username="me@example.com",
            password="pw",
            use_tls=True,
            from_email="me@example.com",
        )
        with pytest.raises(SafeSendError) as exc_mis:
            send_safe_test_email(
                conn,
                subject="StrongPay inquiry",
                body="Body",
                intended_founder_name="Aarav Strong",
                intended_company_name="StrongPay",
                intended_founder_contact="aarav@strongpay.in",
                intended_contact_status="PUBLICLY_CONFIRMED",
                config=misconfigured_founder_cfg,
                smtp_factory=lambda h, p, t: fake_smtp,
            )
        assert exc_mis.value.code == "FOUNDER_ADDRESS_BLOCKED"
        assert len(fake_smtp.sent_calls) == 0

        # 4. Valid self-test send transmits ONLY to SAFE_TEST_RECIPIENT_EMAIL
        outcome = send_safe_test_email(
            conn,
            subject="StrongPay inquiry",
            body="Hi Aarav, reaching out about StrongPay.",
            intended_founder_name="Aarav Strong",
            intended_company_name="StrongPay",
            intended_founder_contact="aarav@strongpay.in",
            intended_contact_status="PUBLICLY_CONFIRMED",
            config=valid_cfg,
            smtp_factory=lambda h, p, t: fake_smtp,
        )
        assert outcome.dispatch_state == "TEST_SENT"
        assert outcome.test_recipient_email == "me.tester@example.com"
        assert "does NOT guarantee final inbox delivery" in outcome.delivery_note
        assert len(fake_smtp.sent_calls) == 1
        assert fake_smtp.sent_calls[0]["to_addrs"] == ["me.tester@example.com"]
        assert "aarav@strongpay.in" not in fake_smtp.sent_calls[0]["to_addrs"]
        assert fake_smtp.tls_started is True

        record_test_send_result(
            conn,
            oid,
            succeeded=True,
            test_recipient_email=outcome.test_recipient_email,
            send_mode="SMTP_SELF_TEST",
            note=outcome.delivery_note,
        )
        after_send = get_outreach_record(conn, oid)
        assert after_send is not None
        assert after_send["status"] == "TEST_SENT"
        assert after_send["sent_at"] is not None
        assert after_send["test_recipient_email"] == "me.tester@example.com"

        # 5. SMTP failure transitions cleanly to FAILED without leaking password
        failing_smtp = FakeSmtpServer(should_fail=True)
        with pytest.raises(SafeSendError) as exc_fail:
            send_safe_test_email(
                conn,
                subject="StrongPay inquiry",
                body="Body",
                intended_founder_name="Aarav Strong",
                intended_company_name="StrongPay",
                intended_founder_contact="aarav@strongpay.in",
                intended_contact_status="PUBLICLY_CONFIRMED",
                config=valid_cfg,
                smtp_factory=lambda h, p, t: failing_smtp,
            )
        assert exc_fail.value.code == "SMTP_SEND_FAILED"
        assert "super-secret-app-password" not in exc_fail.value.message
        record_test_send_result(
            conn,
            oid,
            succeeded=False,
            test_recipient_email=valid_cfg.safe_test_recipient,
            send_mode="SMTP_SELF_TEST",
            note=exc_fail.value.message,
        )
        after_fail = get_outreach_record(conn, oid)
        assert after_fail is not None
        assert after_fail["status"] == "FAILED"
