"""FastAPI endpoints for CV PDF upload, manual profile entry, review/edit, save, and reopen."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile

from backend.db import get_connection
from backend.llm.provider import GroqProvider
from backend.profile.extractor import extract_structured_profile
from backend.profile.pdf_extractor import PdfExtractionError, extract_text_from_pdf_bytes
from backend.profile.repository import (
    create_user_profile,
    get_user_profile,
    list_user_profiles,
    update_user_profile,
)
from backend.profile.schemas import (
    ManualProfileInput,
    ProfileReviewUpdateRequest,
    SavedProfileResponse,
)

router = APIRouter(prefix="/api/profiles", tags=["profiles"])


def _parse_csv_form(raw: str | None) -> list[str]:
    if not raw:
        return []
    return [part.strip() for part in raw.replace(";", ",").split(",") if part.strip()]


@router.post("/extract-pdf", response_model=SavedProfileResponse)
async def extract_profile_from_pdf(
    request: Request,
    file: UploadFile = File(...),
    full_name: str | None = Form(default=None),
    user_email: str | None = Form(default=None),
    industry_interests: str | None = Form(default=None),
    geographic_preferences: str | None = Form(default=None),
    career_objectives: str | None = Form(default=None),
) -> SavedProfileResponse:
    """Upload a PDF CV, extract text via PyMuPDF, structure it, and save as PENDING_REVIEW."""
    filename = file.filename or "resume.pdf"
    pdf_bytes = await file.read()

    try:
        pdf_result = extract_text_from_pdf_bytes(pdf_bytes, filename=filename)
    except PdfExtractionError as exc:
        raise HTTPException(status_code=422, detail=exc.to_dict()) from exc

    groq_provider: GroqProvider | None = getattr(request.app.state, "groq_provider", None)
    outcome = extract_structured_profile(
        pdf_result.text,
        groq_provider=groq_provider,
        explicit_full_name=full_name,
        industry_interests=_parse_csv_form(industry_interests),
        geographic_preferences=_parse_csv_form(geographic_preferences),
        career_objectives=career_objectives,
    )

    db_path = getattr(request.app.state, "db_path", None)
    with get_connection(db_path) as conn:
        profile_id = create_user_profile(
            conn,
            profile=outcome.profile,
            raw_extracted_text=pdf_result.text,
            source_type="PDF_UPLOAD",
            source_filename=filename,
            user_email=user_email,
            extraction_provider=outcome.extraction_provider,
            is_llm_extracted=outcome.is_llm_extracted,
            fallback_reason=outcome.fallback_reason,
            review_status="PENDING_REVIEW",
        )
        saved = get_user_profile(conn, profile_id, extraction_warnings=pdf_result.warnings)
    assert saved is not None
    return saved


@router.post("/extract-manual", response_model=SavedProfileResponse)
def extract_profile_from_manual(
    request: Request,
    payload: ManualProfileInput,
) -> SavedProfileResponse:
    """Ingest a manually supplied professional profile, extract structure, and save as PENDING_REVIEW."""
    groq_provider: GroqProvider | None = getattr(request.app.state, "groq_provider", None)
    outcome = extract_structured_profile(
        payload.raw_profile_text,
        groq_provider=groq_provider,
        explicit_full_name=payload.full_name,
        industry_interests=payload.industry_interests,
        geographic_preferences=payload.geographic_preferences,
        career_objectives=payload.career_objectives,
    )

    db_path = getattr(request.app.state, "db_path", None)
    with get_connection(db_path) as conn:
        profile_id = create_user_profile(
            conn,
            profile=outcome.profile,
            raw_extracted_text=payload.raw_profile_text.strip(),
            source_type="MANUAL_PROFILE",
            source_filename=None,
            user_email=payload.user_email,
            extraction_provider=outcome.extraction_provider,
            is_llm_extracted=outcome.is_llm_extracted,
            fallback_reason=outcome.fallback_reason,
            review_status="PENDING_REVIEW",
        )
        saved = get_user_profile(conn, profile_id)
    assert saved is not None
    return saved


@router.get("", response_model=list[dict[str, Any]])
def list_profiles(request: Request) -> list[dict[str, Any]]:
    """List saved user profiles so the user can reopen previous work."""
    db_path = getattr(request.app.state, "db_path", None)
    with get_connection(db_path) as conn:
        return list_user_profiles(conn)


@router.get("/{profile_id}", response_model=SavedProfileResponse)
def reopen_profile(request: Request, profile_id: int) -> SavedProfileResponse:
    """Reopen a saved profile with original extracted text and reviewed structured fields."""
    db_path = getattr(request.app.state, "db_path", None)
    with get_connection(db_path) as conn:
        saved = get_user_profile(conn, profile_id)
    if saved is None:
        raise HTTPException(status_code=404, detail=f"Profile {profile_id} not found.")
    return saved


@router.put("/{profile_id}", response_model=SavedProfileResponse)
def review_and_save_profile(
    request: Request,
    profile_id: int,
    payload: ProfileReviewUpdateRequest,
) -> SavedProfileResponse:
    """Save user-corrected profile fields and transition review_status to REVIEWED."""
    db_path = getattr(request.app.state, "db_path", None)
    with get_connection(db_path) as conn:
        updated = update_user_profile(
            conn,
            profile_id,
            profile=payload.profile,
            user_email=payload.user_email,
            confirm_reviewed=payload.confirm_reviewed,
        )
        if not updated:
            raise HTTPException(status_code=404, detail=f"Profile {profile_id} not found.")
        saved = get_user_profile(conn, profile_id)
    assert saved is not None
    return saved
