"""Strict Pydantic schemas for evidence-grounded cold email generation and review."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


def _clean_str(v: object) -> str:
    return " ".join(str(v or "").split()).strip()


class PersonalizationPoint(BaseModel):
    model_config = ConfigDict(extra="ignore")

    point: str
    user_fact: str = Field(default="unknown")
    founder_or_company_fact: str = Field(default="unknown")
    evidence_url: str | None = Field(default=None)

    @field_validator("point", "user_fact", "founder_or_company_fact", mode="before")
    @classmethod
    def _norm(cls, v: object) -> str:
        return _clean_str(v) or "unknown"


class EvidenceReference(BaseModel):
    model_config = ConfigDict(extra="ignore")

    claim: str
    source_type: str = Field(default="profile_or_database")
    source_url: str | None = Field(default=None)
    snippet: str | None = Field(default=None)

    @field_validator("claim", "source_type", mode="before")
    @classmethod
    def _norm(cls, v: object) -> str:
        return _clean_str(v) or "unknown"


class EmailQualityAssessment(BaseModel):
    model_config = ConfigDict(extra="ignore")

    word_count: int = Field(ge=0)
    length_status: Literal["CONCISE", "TOO_SHORT", "TOO_LONG"]
    ai_cliche_flags: list[str] = Field(default_factory=list)
    unsupported_claims_count: int = Field(ge=0)
    grounding_passed: bool
    notes: list[str] = Field(default_factory=list)


class LlmEmailOutput(BaseModel):
    """Strict schema validated directly against Groq openai/gpt-oss-20b JSON responses."""

    model_config = ConfigDict(extra="ignore")

    subject: str = Field(..., min_length=3, max_length=160)
    body: str = Field(..., min_length=25, max_length=3000)
    personalization_points_used: list[PersonalizationPoint] = Field(default_factory=list)
    evidence_references: list[EvidenceReference] = Field(default_factory=list)
    claims_requiring_user_confirmation: list[str] = Field(default_factory=list)
    unsupported_claim_warnings: list[str] = Field(default_factory=list)
    quality_notes: list[str] = Field(default_factory=list)

    @field_validator("subject", mode="before")
    @classmethod
    def _norm_subject(cls, v: object) -> str:
        return _clean_str(v)

    @field_validator("body", mode="before")
    @classmethod
    def _norm_body(cls, v: object) -> str:
        if v is None:
            return ""
        # Preserve paragraph line breaks while normalizing excess blank lines
        lines = [" ".join(line.split()) for line in str(v).replace("\r\n", "\n").splitlines()]
        cleaned = "\n".join(lines).strip()
        while "\n\n\n" in cleaned:
            cleaned = cleaned.replace("\n\n\n", "\n\n")
        return cleaned


class GenerateEmailRequest(BaseModel):
    user_profile_id: int
    founder_id: int
    contact_id: int | None = None
    outreach_objective: str = Field(
        default="Introduce my background and request a brief 15-minute conversation about potential engineering or product roles.",
        min_length=5,
        max_length=400,
    )
    tone: Literal["concise_professional", "technical_direct", "warm_respectful"] = "concise_professional"


class RegenerateEmailRequest(BaseModel):
    outreach_objective: str | None = Field(default=None, min_length=5, max_length=400)
    tone: Literal["concise_professional", "technical_direct", "warm_respectful"] | None = None


class UpdateEmailDraftRequest(BaseModel):
    subject: str = Field(..., min_length=3, max_length=160)
    body: str = Field(..., min_length=15, max_length=3000)
    contact_id: int | None = None
    status: Literal["DRAFT", "REVIEWED"] = "DRAFT"


class SavedEmailDraftResponse(BaseModel):
    id: int
    user_profile_id: int
    founder_id: int
    contact_id: int | None = None
    founder_name: str
    founder_role: str | None = None
    company_name: str
    company_domain: str | None = None
    selected_contact_email: str | None = None
    selected_contact_status: str | None = None
    outreach_objective: str
    tone: str
    subject: str
    body: str
    personalization_points_used: list[PersonalizationPoint]
    evidence_references: list[EvidenceReference]
    claims_requiring_user_confirmation: list[str]
    unsupported_claim_warnings: list[str]
    quality_assessment: EmailQualityAssessment
    generation_provider: str
    is_llm_generated: bool
    fallback_reason: str | None = None
    status: str
    created_at: str
    updated_at: str
