"""Strict Pydantic schemas for structured user profiles, extraction, and review."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


def _clean_scalar(value: str | None, default: str = "unknown") -> str:
    if value is None:
        return default
    cleaned = " ".join(str(value).split()).strip()
    return cleaned if cleaned else default


def _clean_str_list(values: list[str] | None) -> list[str]:
    if not values:
        return []
    out: list[str] = []
    seen: set[str] = set()
    for item in values:
        cleaned = " ".join(str(item).split()).strip()
        if cleaned and cleaned.lower() not in ("unknown", "n/a", "none") and cleaned.lower() not in seen:
            seen.add(cleaned.lower())
            out.append(cleaned)
    return out


class EducationEntry(BaseModel):
    model_config = ConfigDict(extra="ignore")

    degree: str = Field(default="unknown")
    institution: str = Field(default="unknown")
    year_or_period: str = Field(default="unknown")
    evidence_quote: str | None = Field(default=None)

    @field_validator("degree", "institution", "year_or_period", mode="before")
    @classmethod
    def _norm_scalar(cls, v: object) -> str:
        return _clean_scalar(str(v) if v is not None else None)


class WorkExperienceEntry(BaseModel):
    model_config = ConfigDict(extra="ignore")

    role: str = Field(default="unknown")
    organization: str = Field(default="unknown")
    duration: str = Field(default="unknown")
    highlights: list[str] = Field(default_factory=list)
    evidence_quote: str | None = Field(default=None)

    @field_validator("role", "organization", "duration", mode="before")
    @classmethod
    def _norm_scalar(cls, v: object) -> str:
        return _clean_scalar(str(v) if v is not None else None)

    @field_validator("highlights", mode="before")
    @classmethod
    def _norm_highlights(cls, v: object) -> list[str]:
        if isinstance(v, str):
            return _clean_str_list([v])
        if isinstance(v, list):
            return _clean_str_list([str(x) for x in v])
        return []


class ProjectEntry(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: str = Field(default="unknown")
    description: str = Field(default="unknown")
    technologies: list[str] = Field(default_factory=list)
    evidence_quote: str | None = Field(default=None)

    @field_validator("name", "description", mode="before")
    @classmethod
    def _norm_scalar(cls, v: object) -> str:
        return _clean_scalar(str(v) if v is not None else None)

    @field_validator("technologies", mode="before")
    @classmethod
    def _norm_tech(cls, v: object) -> list[str]:
        if isinstance(v, str):
            return _clean_str_list([x for x in v.split(",")])
        if isinstance(v, list):
            return _clean_str_list([str(x) for x in v])
        return []


class AchievementEntry(BaseModel):
    model_config = ConfigDict(extra="ignore")

    achievement: str
    evidence_quote: str | None = Field(default=None)

    @field_validator("achievement", mode="before")
    @classmethod
    def _norm_ach(cls, v: object) -> str:
        return _clean_scalar(str(v) if v is not None else None)


class InferredItem(BaseModel):
    """Explicitly separated inferred skill, domain, or interest (never mixed with explicit CV facts)."""

    model_config = ConfigDict(extra="ignore")

    category: Literal["skill", "interest", "domain"] = "skill"
    value: str
    basis: str = Field(default="Inferred from supplied CV/profile text")

    @field_validator("value", "basis", mode="before")
    @classmethod
    def _norm_text(cls, v: object) -> str:
        return _clean_scalar(str(v) if v is not None else None)


class StructuredProfile(BaseModel):
    """Normalized, schema-validated professional profile."""

    model_config = ConfigDict(extra="ignore")

    full_name: str = Field(default="unknown")
    professional_summary: str = Field(default="unknown")
    education: list[EducationEntry] = Field(default_factory=list)
    work_experience: list[WorkExperienceEntry] = Field(default_factory=list)
    previous_organizations: list[str] = Field(default_factory=list)
    technical_skills: list[str] = Field(default_factory=list)
    domain_expertise: list[str] = Field(default_factory=list)
    projects: list[ProjectEntry] = Field(default_factory=list)
    industry_interests: list[str] = Field(default_factory=list)
    geographic_preferences: list[str] = Field(default_factory=list)
    career_objectives: str = Field(default="unknown")
    relevant_achievements: list[AchievementEntry] = Field(default_factory=list)
    inferred_skills_and_interests: list[InferredItem] = Field(default_factory=list)

    @field_validator("full_name", "professional_summary", "career_objectives", mode="before")
    @classmethod
    def _norm_scalar(cls, v: object) -> str:
        return _clean_scalar(str(v) if v is not None else None)

    @field_validator(
        "previous_organizations",
        "technical_skills",
        "domain_expertise",
        "industry_interests",
        "geographic_preferences",
        mode="before",
    )
    @classmethod
    def _norm_lists(cls, v: object) -> list[str]:
        if isinstance(v, str):
            return _clean_str_list([part for part in v.replace(";", ",").split(",")])
        if isinstance(v, list):
            return _clean_str_list([str(x) for x in v])
        return []


class ManualProfileInput(BaseModel):
    """Request payload for submitting a professional profile manually (without PDF upload)."""

    full_name: str | None = None
    user_email: str | None = None
    raw_profile_text: str = Field(..., min_length=20, description="Free-form CV or professional background text")
    industry_interests: list[str] = Field(default_factory=list)
    geographic_preferences: list[str] = Field(default_factory=list)
    career_objectives: str | None = None


class ProfileReviewUpdateRequest(BaseModel):
    """Request payload when a user reviews, edits, and confirms their extracted profile."""

    user_email: str | None = None
    profile: StructuredProfile
    confirm_reviewed: bool = True


class SavedProfileResponse(BaseModel):
    """Full saved user profile returned by the API (original text + structured fields + metadata)."""

    id: int
    user_email: str | None = None
    source_type: Literal["PDF_UPLOAD", "MANUAL_PROFILE"]
    source_filename: str | None = None
    raw_extracted_text: str
    profile: StructuredProfile
    extraction_provider: str
    is_llm_extracted: bool
    fallback_reason: str | None = None
    review_status: Literal["PENDING_REVIEW", "REVIEWED"]
    reviewed_at: str | None = None
    extraction_warnings: list[str] = Field(default_factory=list)
    created_at: str
    updated_at: str
