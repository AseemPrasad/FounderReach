"""FastAPI endpoints for evidence-grounded cold email generation, editing, and regeneration.

Emails are ALWAYS saved as DRAFT and NEVER automatically sent.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request

from backend.db import get_connection
from backend.llm.provider import GroqProvider
from backend.outreach.context import build_email_generation_context
from backend.outreach.generator import generate_grounded_email
from backend.outreach.repository import (
    get_draft,
    list_drafts,
    overwrite_regenerated_draft,
    save_new_draft,
    update_edited_draft,
)
from backend.outreach.schemas import (
    GenerateEmailRequest,
    LlmEmailOutput,
    RegenerateEmailRequest,
    SavedEmailDraftResponse,
    UpdateEmailDraftRequest,
)
from backend.outreach.verifier import verify_email_draft

router = APIRouter(prefix="/api/emails", tags=["emails"])


@router.post("/generate", response_model=SavedEmailDraftResponse)
def generate_email_draft(
    request: Request,
    payload: GenerateEmailRequest,
) -> SavedEmailDraftResponse:
    """Generate and save an evidence-grounded cold email draft (NEVER auto-sent)."""
    db_path = getattr(request.app.state, "db_path", None)
    groq_provider: GroqProvider | None = getattr(request.app.state, "groq_provider", None)

    with get_connection(db_path) as conn:
        try:
            ctx = build_email_generation_context(
                conn,
                user_profile_id=payload.user_profile_id,
                founder_id=payload.founder_id,
                outreach_objective=payload.outreach_objective,
                tone=payload.tone,
                contact_id=payload.contact_id,
            )
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

        result = generate_grounded_email(ctx, groq_provider=groq_provider)
        draft_id = save_new_draft(conn, ctx=ctx, result=result)
        saved = get_draft(conn, draft_id)

    assert saved is not None
    return saved


@router.get("", response_model=list[SavedEmailDraftResponse])
def get_email_drafts(
    request: Request,
    user_profile_id: int | None = Query(default=None),
    founder_id: int | None = Query(default=None),
    status: str | None = Query(default=None),
) -> list[SavedEmailDraftResponse]:
    """List saved email drafts."""
    db_path = getattr(request.app.state, "db_path", None)
    with get_connection(db_path) as conn:
        return list_drafts(
            conn,
            user_profile_id=user_profile_id,
            founder_id=founder_id,
            status=status,
        )


@router.get("/{draft_id}", response_model=SavedEmailDraftResponse)
def get_email_draft(request: Request, draft_id: int) -> SavedEmailDraftResponse:
    """Retrieve a single email draft with personalization rationale and verification results."""
    db_path = getattr(request.app.state, "db_path", None)
    with get_connection(db_path) as conn:
        saved = get_draft(conn, draft_id)
    if saved is None:
        raise HTTPException(status_code=404, detail=f"Email draft {draft_id} not found.")
    return saved


@router.put("/{draft_id}", response_model=SavedEmailDraftResponse)
def edit_email_draft(
    request: Request,
    draft_id: int,
    payload: UpdateEmailDraftRequest,
) -> SavedEmailDraftResponse:
    """Save user edits to subject and body and re-run deterministic verification."""
    db_path = getattr(request.app.state, "db_path", None)
    with get_connection(db_path) as conn:
        existing = get_draft(conn, draft_id)
        if existing is None:
            raise HTTPException(status_code=404, detail=f"Email draft {draft_id} not found.")

        ctx = build_email_generation_context(
            conn,
            user_profile_id=existing.user_profile_id,
            founder_id=existing.founder_id,
            outreach_objective=existing.outreach_objective,
            tone=existing.tone,
            contact_id=payload.contact_id if payload.contact_id is not None else existing.contact_id,
        )
        edited_output = LlmEmailOutput(
            subject=payload.subject,
            body=payload.body,
            personalization_points_used=existing.personalization_points_used,
            evidence_references=existing.evidence_references,
            claims_requiring_user_confirmation=[],
            unsupported_claim_warnings=[],
            quality_notes=["User-edited draft re-verified deterministically."],
        )
        verified = verify_email_draft(edited_output, ctx)
        update_edited_draft(
            conn,
            draft_id,
            verified=verified,
            status=payload.status,
            contact_id=payload.contact_id,
        )
        saved = get_draft(conn, draft_id)

    assert saved is not None
    return saved


@router.post("/{draft_id}/regenerate", response_model=SavedEmailDraftResponse)
def regenerate_email_draft(
    request: Request,
    draft_id: int,
    payload: RegenerateEmailRequest | None = None,
) -> SavedEmailDraftResponse:
    """Regenerate a draft using updated objective/tone and save as DRAFT (never auto-sent)."""
    db_path = getattr(request.app.state, "db_path", None)
    groq_provider: GroqProvider | None = getattr(request.app.state, "groq_provider", None)
    req = payload or RegenerateEmailRequest()

    with get_connection(db_path) as conn:
        existing = get_draft(conn, draft_id)
        if existing is None:
            raise HTTPException(status_code=404, detail=f"Email draft {draft_id} not found.")

        ctx = build_email_generation_context(
            conn,
            user_profile_id=existing.user_profile_id,
            founder_id=existing.founder_id,
            outreach_objective=req.outreach_objective or existing.outreach_objective,
            tone=req.tone or existing.tone,
            contact_id=existing.contact_id,
        )
        result = generate_grounded_email(ctx, groq_provider=groq_provider)
        overwrite_regenerated_draft(conn, draft_id, ctx=ctx, result=result)
        saved = get_draft(conn, draft_id)

    assert saved is not None
    return saved
