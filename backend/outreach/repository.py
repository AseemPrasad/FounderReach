"""SQLite persistence for generated, reviewed, and edited email drafts."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from backend.db import utc_now_iso
from backend.outreach.context import EmailGenerationContext
from backend.outreach.generator import EmailGenerationResult
from backend.outreach.schemas import (
    EmailQualityAssessment,
    EvidenceReference,
    PersonalizationPoint,
    SavedEmailDraftResponse,
)
from backend.outreach.verifier import VerifiedEmailBundle


def save_new_draft(
    conn: sqlite3.Connection,
    *,
    ctx: EmailGenerationContext,
    result: EmailGenerationResult,
) -> int:
    """Persist a newly generated email as status='DRAFT' (never automatically sent)."""
    now = utc_now_iso()
    v = result.verified
    contact_id = ctx.selected_contact.get("id") if ctx.selected_contact else None

    cur = conn.execute(
        """
        INSERT INTO email_drafts (
            user_profile_id, founder_id, contact_id, outreach_objective, tone,
            subject, body, personalization_points_json, evidence_references_json,
            claims_requiring_confirmation_json, unsupported_claim_warnings_json,
            quality_assessment_json, generation_provider, is_llm_generated,
            fallback_reason, status, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'DRAFT', ?, ?)
        """,
        (
            ctx.saved_profile.id,
            ctx.match_result["founder"]["id"],
            contact_id,
            ctx.outreach_objective,
            ctx.tone,
            v.subject,
            v.body,
            json.dumps([p.model_dump() for p in v.personalization_points_used], ensure_ascii=False),
            json.dumps([e.model_dump() for e in v.evidence_references], ensure_ascii=False),
            json.dumps(v.claims_requiring_user_confirmation, ensure_ascii=False),
            json.dumps(v.unsupported_claim_warnings, ensure_ascii=False),
            json.dumps(v.quality_assessment.model_dump(), ensure_ascii=False),
            result.generation_provider,
            1 if result.is_llm_generated else 0,
            result.fallback_reason,
            now,
            now,
        ),
    )
    return int(cur.lastrowid)


def overwrite_regenerated_draft(
    conn: sqlite3.Connection,
    draft_id: int,
    *,
    ctx: EmailGenerationContext,
    result: EmailGenerationResult,
) -> bool:
    """Replace subject, body, and verification metadata on regeneration (resets status to DRAFT)."""
    now = utc_now_iso()
    v = result.verified
    cur = conn.execute(
        """
        UPDATE email_drafts
        SET outreach_objective = ?,
            tone = ?,
            subject = ?,
            body = ?,
            personalization_points_json = ?,
            evidence_references_json = ?,
            claims_requiring_confirmation_json = ?,
            unsupported_claim_warnings_json = ?,
            quality_assessment_json = ?,
            generation_provider = ?,
            is_llm_generated = ?,
            fallback_reason = ?,
            status = 'DRAFT',
            updated_at = ?
        WHERE id = ?
        """,
        (
            ctx.outreach_objective,
            ctx.tone,
            v.subject,
            v.body,
            json.dumps([p.model_dump() for p in v.personalization_points_used], ensure_ascii=False),
            json.dumps([e.model_dump() for e in v.evidence_references], ensure_ascii=False),
            json.dumps(v.claims_requiring_user_confirmation, ensure_ascii=False),
            json.dumps(v.unsupported_claim_warnings, ensure_ascii=False),
            json.dumps(v.quality_assessment.model_dump(), ensure_ascii=False),
            result.generation_provider,
            1 if result.is_llm_generated else 0,
            result.fallback_reason,
            now,
            draft_id,
        ),
    )
    return cur.rowcount > 0


def update_edited_draft(
    conn: sqlite3.Connection,
    draft_id: int,
    *,
    verified: VerifiedEmailBundle,
    status: str,
    contact_id: int | None = None,
) -> bool:
    """Save user-edited subject/body and refreshed deterministic verification results."""
    now = utc_now_iso()
    existing = conn.execute("SELECT contact_id FROM email_drafts WHERE id = ?", (draft_id,)).fetchone()
    if existing is None:
        return False

    final_contact_id = contact_id if contact_id is not None else existing["contact_id"]
    conn.execute(
        """
        UPDATE email_drafts
        SET contact_id = ?,
            subject = ?,
            body = ?,
            personalization_points_json = ?,
            evidence_references_json = ?,
            claims_requiring_confirmation_json = ?,
            unsupported_claim_warnings_json = ?,
            quality_assessment_json = ?,
            status = ?,
            updated_at = ?
        WHERE id = ?
        """,
        (
            final_contact_id,
            verified.subject,
            verified.body,
            json.dumps([p.model_dump() for p in verified.personalization_points_used], ensure_ascii=False),
            json.dumps([e.model_dump() for e in verified.evidence_references], ensure_ascii=False),
            json.dumps(verified.claims_requiring_user_confirmation, ensure_ascii=False),
            json.dumps(verified.unsupported_claim_warnings, ensure_ascii=False),
            json.dumps(verified.quality_assessment.model_dump(), ensure_ascii=False),
            status,
            now,
            draft_id,
        ),
    )
    return True


def _hydrate_draft(row: sqlite3.Row) -> SavedEmailDraftResponse:
    return SavedEmailDraftResponse(
        id=row["id"],
        user_profile_id=row["user_profile_id"],
        founder_id=row["founder_id"],
        contact_id=row["contact_id"],
        founder_name=row["founder_name"],
        founder_role=row["founder_role"],
        company_name=row["company_name"],
        company_domain=row["company_domain"],
        selected_contact_email=row["contact_email"],
        selected_contact_status=row["contact_status"],
        outreach_objective=row["outreach_objective"],
        tone=row["tone"],
        subject=row["subject"],
        body=row["body"],
        personalization_points_used=[
            PersonalizationPoint.model_validate(x)
            for x in json.loads(row["personalization_points_json"] or "[]")
        ],
        evidence_references=[
            EvidenceReference.model_validate(x)
            for x in json.loads(row["evidence_references_json"] or "[]")
        ],
        claims_requiring_user_confirmation=json.loads(row["claims_requiring_confirmation_json"] or "[]"),
        unsupported_claim_warnings=json.loads(row["unsupported_claim_warnings_json"] or "[]"),
        quality_assessment=EmailQualityAssessment.model_validate(
            json.loads(row["quality_assessment_json"])
        ),
        generation_provider=row["generation_provider"],
        is_llm_generated=bool(row["is_llm_generated"]),
        fallback_reason=row["fallback_reason"],
        status=row["status"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def get_draft(conn: sqlite3.Connection, draft_id: int) -> SavedEmailDraftResponse | None:
    row = conn.execute(
        """
        SELECT d.*, f.full_name AS founder_name, f.current_role AS founder_role,
               c.name AS company_name, c.domain AS company_domain,
               ct.email AS contact_email, ct.verification_status AS contact_status
        FROM email_drafts d
        JOIN founders f ON f.id = d.founder_id
        JOIN companies c ON c.id = f.company_id
        LEFT JOIN contacts ct ON ct.id = d.contact_id
        WHERE d.id = ?
        """,
        (draft_id,),
    ).fetchone()
    return _hydrate_draft(row) if row else None


def list_drafts(
    conn: sqlite3.Connection,
    *,
    user_profile_id: int | None = None,
    founder_id: int | None = None,
    status: str | None = None,
) -> list[SavedEmailDraftResponse]:
    clauses: list[str] = []
    params: list[Any] = []
    if user_profile_id is not None:
        clauses.append("d.user_profile_id = ?")
        params.append(user_profile_id)
    if founder_id is not None:
        clauses.append("d.founder_id = ?")
        params.append(founder_id)
    if status is not None:
        clauses.append("d.status = ?")
        params.append(status.upper())

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = conn.execute(
        f"""
        SELECT d.*, f.full_name AS founder_name, f.current_role AS founder_role,
               c.name AS company_name, c.domain AS company_domain,
               ct.email AS contact_email, ct.verification_status AS contact_status
        FROM email_drafts d
        JOIN founders f ON f.id = d.founder_id
        JOIN companies c ON c.id = f.company_id
        LEFT JOIN contacts ct ON ct.id = d.contact_id
        {where_sql}
        ORDER BY d.updated_at DESC, d.id DESC
        """,
        tuple(params),
    ).fetchall()
    return [_hydrate_draft(r) for r in rows]
