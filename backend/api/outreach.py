"""FastAPI endpoints for the safe test-send workflow and manual outreach tracker."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request

from backend.db import get_connection
from backend.outreach.sender import (
    SafeSendError,
    SmtpConfig,
    build_email_preview,
    load_smtp_config_from_env,
    send_safe_test_email,
)
from backend.outreach.tracker import (
    CreateOutreachRequest,
    TestSendRequest,
    UpdateOutreachRequest,
    create_outreach_record,
    get_outreach_record,
    list_outreach_records,
    log_outreach_event,
    record_test_send_result,
    update_outreach_record,
)

router = APIRouter(prefix="/api/outreach", tags=["outreach"])


def _get_smtp_config(request: Request) -> SmtpConfig:
    override: SmtpConfig | None = getattr(request.app.state, "smtp_config", None)
    return override if override is not None else load_smtp_config_from_env()


@router.get("/config")
def get_outreach_send_config(request: Request) -> dict[str, Any]:
    """Return safe sending mode & configuration flags (NEVER exposes SMTP credentials)."""
    return _get_smtp_config(request).public_summary()


@router.post("")
def create_outreach(
    request: Request,
    payload: CreateOutreachRequest,
) -> dict[str, Any]:
    """Save a new outreach record (from a generated draft or directly)."""
    db_path = getattr(request.app.state, "db_path", None)
    with get_connection(db_path) as conn:
        try:
            outreach_id = create_outreach_record(conn, payload)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        saved = get_outreach_record(conn, outreach_id)
    assert saved is not None
    return saved


@router.get("")
def list_outreach(
    request: Request,
    status: str | None = Query(default=None),
    founder_id: int | None = Query(default=None),
    q: str | None = Query(default=None),
) -> dict[str, Any]:
    """List tracked outreach records with founder, company, contact, status, and activity dates."""
    db_path = getattr(request.app.state, "db_path", None)
    with get_connection(db_path) as conn:
        return list_outreach_records(conn, status=status, founder_id=founder_id, q=q)


@router.get("/{outreach_id}")
def get_outreach(request: Request, outreach_id: int) -> dict[str, Any]:
    """Reopen a single outreach record with full event history."""
    db_path = getattr(request.app.state, "db_path", None)
    with get_connection(db_path) as conn:
        rec = get_outreach_record(conn, outreach_id)
    if rec is None:
        raise HTTPException(status_code=404, detail=f"Outreach record {outreach_id} not found.")
    return rec


@router.patch("/{outreach_id}")
def patch_outreach(
    request: Request,
    outreach_id: int,
    payload: UpdateOutreachRequest,
) -> dict[str, Any]:
    """Update outreach draft text, manual status, or notes."""
    db_path = getattr(request.app.state, "db_path", None)
    with get_connection(db_path) as conn:
        ok = update_outreach_record(conn, outreach_id, payload)
        if not ok:
            raise HTTPException(status_code=404, detail=f"Outreach record {outreach_id} not found.")
        rec = get_outreach_record(conn, outreach_id)
    assert rec is not None
    return rec


@router.post("/{outreach_id}/preview")
def preview_outreach_email(request: Request, outreach_id: int) -> dict[str, Any]:
    """Render a safe preview-only test message (always works without SMTP credentials)."""
    db_path = getattr(request.app.state, "db_path", None)
    cfg = _get_smtp_config(request)

    with get_connection(db_path) as conn:
        rec = get_outreach_record(conn, outreach_id)
        if rec is None:
            raise HTTPException(status_code=404, detail=f"Outreach record {outreach_id} not found.")

        preview = build_email_preview(
            subject=rec["subject"],
            body=rec["body"],
            intended_founder_name=rec["founder"]["full_name"],
            intended_company_name=rec["company"]["name"],
            intended_founder_contact=rec["contact"]["email"] if rec["contact"] else None,
            intended_contact_status=rec["contact"]["verification_status"] if rec["contact"] else None,
            config=cfg,
        )
        log_outreach_event(
            conn,
            outreach_id=outreach_id,
            event_type="PREVIEWED",
            detail="Generated preview-only email rendering (no transmission).",
        )

    return {
        "outreach_id": outreach_id,
        "outreach_status": rec["status"],
        "preview": asdict(preview),
    }


@router.post("/{outreach_id}/test-send")
def test_send_outreach_email(
    request: Request,
    outreach_id: int,
    payload: TestSendRequest | None = None,
) -> dict[str, Any]:
    """Single-recipient safe test send locked strictly to SAFE_TEST_RECIPIENT_EMAIL.

    Discovered founder email addresses are unconditionally rejected on the backend.
    """
    db_path = getattr(request.app.state, "db_path", None)
    cfg = _get_smtp_config(request)
    smtp_factory = getattr(request.app.state, "smtp_factory", None)
    req = payload or TestSendRequest()

    with get_connection(db_path) as conn:
        rec = get_outreach_record(conn, outreach_id)
        if rec is None:
            raise HTTPException(status_code=404, detail=f"Outreach record {outreach_id} not found.")

        try:
            outcome = send_safe_test_email(
                conn,
                subject=rec["subject"],
                body=rec["body"],
                intended_founder_name=rec["founder"]["full_name"],
                intended_company_name=rec["company"]["name"],
                intended_founder_contact=rec["contact"]["email"] if rec["contact"] else None,
                intended_contact_status=rec["contact"]["verification_status"] if rec["contact"] else None,
                requested_recipient=req.requested_recipient,
                config=cfg,
                smtp_factory=smtp_factory,
            )
        except SafeSendError as exc:
            if exc.code == "SMTP_SEND_FAILED":
                record_test_send_result(
                    conn,
                    outreach_id,
                    succeeded=False,
                    test_recipient_email=cfg.safe_test_recipient,
                    send_mode="SMTP_SELF_TEST",
                    note=exc.message,
                )
            else:
                log_outreach_event(
                    conn,
                    outreach_id=outreach_id,
                    event_type="SEND_BLOCKED_OR_UNCONFIGURED",
                    detail=f"[{exc.code}] {exc.message}",
                )
            raise HTTPException(status_code=exc.status_code, detail=exc.to_dict()) from exc

        record_test_send_result(
            conn,
            outreach_id,
            succeeded=True,
            test_recipient_email=outcome.test_recipient_email,
            send_mode="SMTP_SELF_TEST",
            note=outcome.delivery_note,
        )
        updated = get_outreach_record(conn, outreach_id)

    assert updated is not None
    return {
        "dispatch_state": outcome.dispatch_state,
        "test_recipient_email": outcome.test_recipient_email,
        "delivery_note": outcome.delivery_note,
        "outreach": updated,
    }
