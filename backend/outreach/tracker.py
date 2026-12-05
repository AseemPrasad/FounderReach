"""SQLite persistence and status-lifecycle management for the FounderReach outreach tracker."""

from __future__ import annotations

import sqlite3
from typing import Any, Literal

from pydantic import BaseModel, Field

from backend.db import utc_now_iso

OutreachStatus = Literal[
    "DRAFT",
    "READY_FOR_REVIEW",
    "TEST_SENT",
    "FAILED",
    "REPLIED",
    "FOLLOW_UP_NEEDED",
    "CLOSED",
]

STATUS_LABELS: dict[str, str] = {
    "DRAFT": "Draft",
    "READY_FOR_REVIEW": "Ready for review",
    "TEST_SENT": "Test sent",
    "FAILED": "Failed",
    "REPLIED": "Replied (manual)",
    "FOLLOW_UP_NEEDED": "Follow-up needed (manual)",
    "CLOSED": "Closed",
}

MANUAL_STATUSES = {"REPLIED", "FOLLOW_UP_NEEDED", "CLOSED", "READY_FOR_REVIEW", "DRAFT"}


class CreateOutreachRequest(BaseModel):
    draft_id: int | None = None
    founder_id: int | None = None
    contact_id: int | None = None
    user_profile_id: int | None = None
    subject: str | None = Field(default=None, min_length=3, max_length=160)
    body: str | None = Field(default=None, min_length=10, max_length=4000)
    status: OutreachStatus = "DRAFT"
    notes: str | None = Field(default=None, max_length=2000)


class UpdateOutreachRequest(BaseModel):
    subject: str | None = Field(default=None, min_length=3, max_length=160)
    body: str | None = Field(default=None, min_length=10, max_length=4000)
    contact_id: int | None = None
    status: OutreachStatus | None = None
    notes: str | None = Field(default=None, max_length=2000)


class TestSendRequest(BaseModel):
    # Optional explicit recipient field solely to allow backend safety enforcement verification
    requested_recipient: str | None = None


def log_outreach_event(
    conn: sqlite3.Connection,
    *,
    outreach_id: int,
    event_type: str,
    detail: str | None = None,
) -> None:
    conn.execute(
        "INSERT INTO outreach_events (outreach_id, event_type, detail, created_at) VALUES (?, ?, ?, ?)",
        (outreach_id, event_type, detail, utc_now_iso()),
    )


def create_outreach_record(
    conn: sqlite3.Connection,
    payload: CreateOutreachRequest,
) -> int:
    """Create a tracked outreach record either from an email draft or directly."""
    founder_id = payload.founder_id
    contact_id = payload.contact_id
    user_profile_id = payload.user_profile_id
    subject = payload.subject
    body = payload.body

    if payload.draft_id is not None:
        draft_row = conn.execute(
            "SELECT * FROM email_drafts WHERE id = ?",
            (payload.draft_id,),
        ).fetchone()
        if draft_row is None:
            raise ValueError(f"Email draft {payload.draft_id} not found.")
        founder_id = founder_id or draft_row["founder_id"]
        contact_id = contact_id if contact_id is not None else draft_row["contact_id"]
        user_profile_id = user_profile_id or draft_row["user_profile_id"]
        subject = subject or draft_row["subject"]
        body = body or draft_row["body"]

    if founder_id is None:
        raise ValueError("founder_id is required (directly or via draft_id).")
    if not subject or not body:
        raise ValueError("subject and body are required (directly or via draft_id).")

    founder_exists = conn.execute("SELECT 1 FROM founders WHERE id = ?", (founder_id,)).fetchone()
    if founder_exists is None:
        raise ValueError(f"Founder {founder_id} not found.")

    now = utc_now_iso()
    cur = conn.execute(
        """
        INSERT INTO outreach (
            founder_id, contact_id, draft_id, user_profile_id,
            subject, body, status, created_at, sent_at, last_updated_at, notes
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?)
        """,
        (
            founder_id,
            contact_id,
            payload.draft_id,
            user_profile_id,
            subject.strip(),
            body.strip(),
            payload.status,
            now,
            now,
            payload.notes.strip() if payload.notes else None,
        ),
    )
    outreach_id = int(cur.lastrowid)
    log_outreach_event(
        conn,
        outreach_id=outreach_id,
        event_type="CREATED",
        detail=f"Created outreach record in status '{payload.status}'.",
    )
    return outreach_id


def update_outreach_record(
    conn: sqlite3.Connection,
    outreach_id: int,
    payload: UpdateOutreachRequest,
) -> bool:
    """Update draft content, manual status, or notes on an existing outreach record."""
    existing = conn.execute("SELECT * FROM outreach WHERE id = ?", (outreach_id,)).fetchone()
    if existing is None:
        return False

    now = utc_now_iso()
    new_subject = payload.subject.strip() if payload.subject is not None else existing["subject"]
    new_body = payload.body.strip() if payload.body is not None else existing["body"]
    new_contact = payload.contact_id if payload.contact_id is not None else existing["contact_id"]
    new_status = payload.status if payload.status is not None else existing["status"]
    new_notes = payload.notes.strip() if payload.notes is not None else existing["notes"]

    conn.execute(
        """
        UPDATE outreach
        SET subject = ?,
            body = ?,
            contact_id = ?,
            status = ?,
            notes = ?,
            last_updated_at = ?
        WHERE id = ?
        """,
        (new_subject, new_body, new_contact, new_status, new_notes, now, outreach_id),
    )

    changes: list[str] = []
    if new_status != existing["status"]:
        changes.append(f"status: {existing['status']} -> {new_status}")
    if new_subject != existing["subject"] or new_body != existing["body"]:
        changes.append("content edited")
    if new_notes != existing["notes"]:
        changes.append("notes updated")

    log_outreach_event(
        conn,
        outreach_id=outreach_id,
        event_type="STATUS_CHANGED" if new_status != existing["status"] else "UPDATED",
        detail="; ".join(changes) if changes else "Record saved.",
    )
    return True


def record_test_send_result(
    conn: sqlite3.Connection,
    outreach_id: int,
    *,
    succeeded: bool,
    test_recipient_email: str | None,
    send_mode: str,
    note: str,
) -> None:
    """Persist TEST_SENT or FAILED status and append an audit event."""
    now = utc_now_iso()
    if succeeded:
        conn.execute(
            """
            UPDATE outreach
            SET status = 'TEST_SENT',
                test_recipient_email = ?,
                last_send_mode = ?,
                last_send_note = ?,
                sent_at = ?,
                last_updated_at = ?
            WHERE id = ?
            """,
            (test_recipient_email, send_mode, note, now, now, outreach_id),
        )
        log_outreach_event(conn, outreach_id=outreach_id, event_type="TEST_SENT", detail=note)
    else:
        conn.execute(
            """
            UPDATE outreach
            SET status = 'FAILED',
                last_send_mode = ?,
                last_send_note = ?,
                last_updated_at = ?
            WHERE id = ?
            """,
            (send_mode, note, now, outreach_id),
        )
        log_outreach_event(conn, outreach_id=outreach_id, event_type="TEST_SEND_FAILED", detail=note)


def _hydrate_outreach(row: sqlite3.Row, events: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    status = row["status"]
    item: dict[str, Any] = {
        "id": row["id"],
        "founder_id": row["founder_id"],
        "contact_id": row["contact_id"],
        "draft_id": row["draft_id"],
        "user_profile_id": row["user_profile_id"],
        "founder": {
            "id": row["founder_id"],
            "full_name": row["founder_name"],
            "current_role": row["founder_role"],
        },
        "company": {
            "id": row["company_id"],
            "name": row["company_name"],
            "domain": row["company_domain"],
            "headquarters": row["company_hq"],
        },
        "contact": (
            {
                "id": row["contact_id"],
                "email": row["contact_email"],
                "verification_status": row["contact_status"],
                "discovery_method": row["contact_method"],
            }
            if row["contact_email"]
            else None
        ),
        "subject": row["subject"],
        "body": row["body"],
        "status": status,
        "status_label": STATUS_LABELS.get(status, status),
        "is_manual_status": status in ("REPLIED", "FOLLOW_UP_NEEDED"),
        "test_recipient_email": row["test_recipient_email"],
        "last_send_mode": row["last_send_mode"],
        "last_send_note": row["last_send_note"],
        "created_at": row["created_at"],
        "sent_at": row["sent_at"],
        "last_updated_at": row["last_updated_at"],
        "notes": row["notes"],
        "automatic_reply_tracking": False,
    }
    if events is not None:
        item["events"] = events
    return item


def get_outreach_record(conn: sqlite3.Connection, outreach_id: int) -> dict[str, Any] | None:
    row = conn.execute(
        """
        SELECT o.*, f.full_name AS founder_name, f.current_role AS founder_role,
               c.id AS company_id, c.name AS company_name, c.domain AS company_domain,
               c.headquarters AS company_hq,
               ct.email AS contact_email, ct.verification_status AS contact_status,
               ct.discovery_method AS contact_method
        FROM outreach o
        JOIN founders f ON f.id = o.founder_id
        JOIN companies c ON c.id = f.company_id
        LEFT JOIN contacts ct ON ct.id = o.contact_id
        WHERE o.id = ?
        """,
        (outreach_id,),
    ).fetchone()
    if row is None:
        return None
    events = [
        dict(e)
        for e in conn.execute(
            "SELECT id, event_type, detail, created_at FROM outreach_events WHERE outreach_id = ? ORDER BY id DESC",
            (outreach_id,),
        )
    ]
    return _hydrate_outreach(row, events=events)


def list_outreach_records(
    conn: sqlite3.Connection,
    *,
    status: str | None = None,
    founder_id: int | None = None,
    q: str | None = None,
) -> dict[str, Any]:
    clauses: list[str] = []
    params: list[Any] = []
    if status:
        clauses.append("o.status = ?")
        params.append(status.upper())
    if founder_id is not None:
        clauses.append("o.founder_id = ?")
        params.append(founder_id)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = conn.execute(
        f"""
        SELECT o.*, f.full_name AS founder_name, f.current_role AS founder_role,
               c.id AS company_id, c.name AS company_name, c.domain AS company_domain,
               c.headquarters AS company_hq,
               ct.email AS contact_email, ct.verification_status AS contact_status,
               ct.discovery_method AS contact_method
        FROM outreach o
        JOIN founders f ON f.id = o.founder_id
        JOIN companies c ON c.id = f.company_id
        LEFT JOIN contacts ct ON ct.id = o.contact_id
        {where_sql}
        ORDER BY o.last_updated_at DESC, o.id DESC
        """,
        tuple(params),
    ).fetchall()

    q_low = (q or "").strip().lower()
    items: list[dict[str, Any]] = []
    for r in rows:
        hydrated = _hydrate_outreach(r)
        if q_low:
            blob = " ".join(
                str(x or "")
                for x in (
                    hydrated["founder"]["full_name"],
                    hydrated["company"]["name"],
                    hydrated["subject"],
                    hydrated["notes"],
                    hydrated["contact"]["email"] if hydrated["contact"] else "",
                )
            ).lower()
            if q_low not in blob:
                continue
        items.append(hydrated)

    # Full status summary across all outreach rows
    counts_by_status = {s: 0 for s in STATUS_LABELS}
    for sr in conn.execute("SELECT status, COUNT(*) AS cnt FROM outreach GROUP BY status"):
        counts_by_status[sr["status"]] = sr["cnt"]

    return {
        "total": len(items),
        "counts_by_status": counts_by_status,
        "automatic_reply_tracking": False,
        "status_note": "Statuses such as 'Replied' and 'Follow-up needed' are updated manually; automatic inbox reply tracking is not implemented.",
        "items": items,
    }
