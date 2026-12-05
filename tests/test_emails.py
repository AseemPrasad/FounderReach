"""Tests for evidence-grounded cold email generation, deterministic verification, and fallback.

Covers all 8 required scenarios from Prompt 6:
  1. Strong commonalities
  2. Weak commonalities
  3. Missing founder biography
  4. Missing user experience
  5. No valid contact email
  6. Unsupported company claims & hallucinated relationships/entities
  7. Groq timeout
  8. Malformed model output
Plus draft persistence, editing, regeneration, and never-auto-send guarantees.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from backend.db import get_connection, init_db, record_source, upsert_company, upsert_contact, upsert_founder
from backend.llm.provider import GroqProvider, LlmJsonResponse
from backend.outreach.context import build_email_generation_context
from backend.outreach.generator import generate_grounded_email
from backend.outreach.repository import get_draft, list_drafts, overwrite_regenerated_draft, save_new_draft, update_edited_draft
from backend.outreach.schemas import LlmEmailOutput
from backend.outreach.verifier import verify_email_draft
from backend.profile.repository import create_user_profile
from backend.profile.schemas import (
    AchievementEntry,
    EducationEntry,
    ProjectEntry,
    StructuredProfile,
    WorkExperienceEntry,
)


class StubGroqProvider(GroqProvider):
    def __init__(self, response: LlmJsonResponse) -> None:
        super().__init__(api_key="stub-test-key", model="openai/gpt-oss-20b")
        self._response = response

    def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.1,
        max_tokens: int = 2200,
    ) -> LlmJsonResponse:
        return self._response


def _seed_email_test_db(db_path: Path) -> dict[str, int]:
    """Create isolated fixture DB with profiles and diverse founders for all 8 edge cases."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        # User profile WITH experience (REVIEWED)
        full_profile = StructuredProfile(
            full_name="Rohan Kulkarni",
            professional_summary="Backend engineer building Python payments APIs and distributed systems.",
            education=[
                EducationEntry(degree="B.Tech CS", institution="IIT Bombay", year_or_period="2020-2024")
            ],
            work_experience=[
                WorkExperienceEntry(
                    role="Software Engineer Intern",
                    organization="Razorpay",
                    duration="2023",
                    highlights=["Built UPI reconciliation pipelines in Python and FastAPI."],
                )
            ],
            previous_organizations=["Razorpay"],
            technical_skills=["Python", "FastAPI", "PostgreSQL", "Distributed Systems"],
            domain_expertise=["Fintech & Payments"],
            projects=[
                ProjectEntry(
                    name="PayTrace",
                    description="Real-time UPI settlement anomaly detection API using Python and Kafka.",
                    technologies=["Python", "Kafka"],
                )
            ],
            industry_interests=["Fintech", "Payments"],
            geographic_preferences=["Bengaluru"],
            career_objectives="Join an Indian fintech startup in Bengaluru as a backend engineer.",
            relevant_achievements=[AchievementEntry(achievement="Winner, Fintech Hackathon 2023")],
        )
        reviewed_profile_id = create_user_profile(
            conn,
            profile=full_profile,
            raw_extracted_text="Rohan Kulkarni IIT Bombay Razorpay Python FastAPI PayTrace UPI",
            source_type="MANUAL_PROFILE",
            source_filename=None,
            user_email="rohan.test@example.com",
            extraction_provider="deterministic_fallback",
            is_llm_extracted=False,
            review_status="REVIEWED",
        )

        # User profile WITHOUT work experience (e.g., student/fresher)
        no_exp_profile = StructuredProfile(
            full_name="Anika Verma",
            professional_summary="Computer science student focused on Python backend projects.",
            education=[
                EducationEntry(degree="B.Tech CS", institution="NIT Surathkal", year_or_period="2022-2026")
            ],
            work_experience=[],
            previous_organizations=[],
            technical_skills=["Python", "SQL", "FastAPI"],
            domain_expertise=["Fintech & Payments"],
            projects=[
                ProjectEntry(
                    name="LedgerLite",
                    description="Lightweight double-entry ledger API in Python.",
                    technologies=["Python", "SQL"],
                )
            ],
            industry_interests=["Fintech"],
            geographic_preferences=["Bengaluru"],
            career_objectives="Looking for a backend engineering internship at an Indian startup.",
        )
        no_exp_profile_id = create_user_profile(
            conn,
            profile=no_exp_profile,
            raw_extracted_text="Anika Verma NIT Surathkal Python SQL FastAPI LedgerLite",
            source_type="MANUAL_PROFILE",
            source_filename=None,
            user_email="anika.test@example.com",
            extraction_provider="deterministic_fallback",
            is_llm_extracted=False,
            review_status="REVIEWED",
        )

        # Founder 1: Strong match with verified public email
        c1, _ = upsert_company(
            conn,
            {
                "name": "StrongPay",
                "normalized_name": "strongpay",
                "website": "https://strongpay.in",
                "domain": "strongpay.in",
                "description": "Real-time UPI settlement and payment anomaly API infrastructure built in Python for Indian merchants.",
                "industry": "Fintech -> Payments",
                "batch": "Summer 2025",
                "headquarters": "Bengaluru, KA, India",
                "country": "India",
                "india_classification": "india_hq",
                "india_classification_reason": "HQ in Bengaluru",
                "active_status": "Active",
                "primary_source_url": "https://www.ycombinator.com/companies/strongpay",
                "source_origin": "fixture",
            },
        )
        f1, _ = upsert_founder(
            conn,
            {
                "company_id": c1,
                "full_name": "Aarav Strong",
                "normalized_name": "aarav strong",
                "current_role": "Founder/CTO",
                "biography": "Ex-Razorpay engineer and IIT Bombay alum building UPI settlement systems in Python.",
                "education": "IIT Bombay",
                "previous_employers": "Razorpay",
                "skills": "Python; Distributed Systems; Payments",
                "profile_source_url": "https://www.ycombinator.com/companies/strongpay",
            },
        )
        upsert_contact(
            conn,
            {
                "founder_id": f1,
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
        record_source(
            conn,
            entity_type="company",
            entity_id=c1,
            source_url="https://www.ycombinator.com/companies/strongpay",
            source_type="yc_company_page",
            extraction_method="yc_inertia_json",
            confidence=0.95,
            supporting_text="StrongPay builds real-time UPI settlement infrastructure in Bengaluru.",
        )

        # Founder 2: Weak match (healthcare/biotech in Boston) with NO contact email at all
        c2, _ = upsert_company(
            conn,
            {
                "name": "BioFarmLabs",
                "normalized_name": "biofarmlabs",
                "website": "https://biofarmlabs.org",
                "domain": "biofarmlabs.org",
                "description": "Wet-lab agricultural tissue culture and hospital genomics equipment.",
                "industry": "Healthcare -> Therapeutics",
                "batch": "Winter 2021",
                "headquarters": "Boston, MA, USA",
                "country": "United States",
                "india_classification": "indian_founded_foreign_hq",
                "india_classification_reason": "Foreign HQ",
                "active_status": "Active",
                "primary_source_url": "https://www.ycombinator.com/companies/biofarmlabs",
                "source_origin": "fixture",
            },
        )
        f2, _ = upsert_founder(
            conn,
            {
                "company_id": c2,
                "full_name": "Dr. Maya Weak",
                "normalized_name": "dr maya weak",
                "current_role": "Founder/CEO",
                "biography": "Molecular biologist trained at University of Zurich working on wet-lab therapeutics.",
                "education": "University of Zurich",
                "previous_employers": "Novartis",
                "skills": "Healthcare & Biotech",
                "profile_source_url": "https://www.ycombinator.com/companies/biofarmlabs",
            },
        )

        # Founder 3: Missing founder biography + only INVALID contact email
        c3, _ = upsert_company(
            conn,
            {
                "name": "QuietLedger",
                "normalized_name": "quietledger",
                "website": "https://quietledger.in",
                "domain": "quietledger.in",
                "description": "Automated GST billing and reconciliation software for Indian SMBs.",
                "industry": "Fintech -> Accounting",
                "batch": "Summer 2018",
                "headquarters": "Bengaluru, KA, India",
                "country": "India",
                "india_classification": "india_hq",
                "india_classification_reason": "HQ in Bengaluru",
                "active_status": "Active",
                "primary_source_url": "https://www.ycombinator.com/companies/quietledger",
                "source_origin": "fixture",
            },
        )
        f3, _ = upsert_founder(
            conn,
            {
                "company_id": c3,
                "full_name": "Vikram Sparse",
                "normalized_name": "vikram sparse",
                "current_role": "Founder",
                "biography": None,
                "education": None,
                "previous_employers": None,
                "skills": None,
                "profile_source_url": "https://www.ycombinator.com/companies/quietledger",
            },
        )
        upsert_contact(
            conn,
            {
                "founder_id": f3,
                "email": "vikram@quietledger.in",
                "discovery_method": "INFERRED_PATTERN",
                "source_url": "https://quietledger.in",
                "verification_status": "INVALID",
                "syntax_status": "VALID",
                "domain_status": "INVALID",
                "mx_status": "NO_MX",
                "evidence": "NXDOMAIN",
                "confidence": 0.05,
            },
        )

    return {
        "reviewed_profile_id": reviewed_profile_id,
        "no_exp_profile_id": no_exp_profile_id,
        "strong_founder_id": f1,
        "weak_founder_id": f2,
        "missing_bio_founder_id": f3,
    }


def test_strong_commonalities_groq_and_fallback(tmp_path: Path) -> None:
    db_file = tmp_path / "emails_strong.db"
    ids = _seed_email_test_db(db_file)

    with get_connection(db_file) as conn:
        ctx = build_email_generation_context(
            conn,
            user_profile_id=ids["reviewed_profile_id"],
            founder_id=ids["strong_founder_id"],
            outreach_objective="Explore backend engineering opportunities on StrongPay's UPI infrastructure team.",
        )

    # 1a. Mocked Groq openai/gpt-oss-20b grounded JSON response
    groq_payload: dict[str, Any] = {
        "subject": "Ex-Razorpay / IIT Bombay engineer interested in StrongPay",
        "body": (
            "Hi Aarav,\n\n"
            "I noticed we share both IIT Bombay and time at Razorpay, and I have been following StrongPay's "
            "work on real-time UPI settlement APIs in Bengaluru.\n\n"
            "During my internship at Razorpay I built Python and FastAPI reconciliation pipelines, and I recently "
            "built PayTrace for UPI settlement anomaly detection using Python and Kafka.\n\n"
            "I am exploring backend engineering roles in Bengaluru fintech teams. Would you be open to a brief "
            "15-minute conversation next week?\n\n"
            "Best,\nRohan Kulkarni"
        ),
        "personalization_points_used": [
            {
                "point": "Shared IIT Bombay and Razorpay background",
                "user_fact": "IIT Bombay CS; Software Engineer Intern at Razorpay",
                "founder_or_company_fact": "Ex-Razorpay engineer and IIT Bombay alum",
                "evidence_url": "https://www.ycombinator.com/companies/strongpay",
            }
        ],
        "evidence_references": [
            {
                "claim": "StrongPay builds real-time UPI settlement APIs",
                "source_type": "company_directory",
                "source_url": "https://www.ycombinator.com/companies/strongpay",
                "snippet": "Real-time UPI settlement and payment anomaly API infrastructure",
            }
        ],
        "claims_requiring_user_confirmation": [],
        "unsupported_claim_warnings": [],
        "quality_notes": ["Concise and grounded in verified shared background."],
    }
    ok_groq = StubGroqProvider(
        LlmJsonResponse(ok=True, data=groq_payload, provider_label="groq:openai/gpt-oss-20b", is_llm=True)
    )
    res_llm = generate_grounded_email(ctx, groq_provider=ok_groq)
    assert res_llm.is_llm_generated is True
    assert res_llm.generation_provider == "groq:openai/gpt-oss-20b"
    assert res_llm.verified.quality_assessment.grounding_passed is True
    assert res_llm.verified.unsupported_claim_warnings == []
    assert res_llm.verified.quality_assessment.length_status == "CONCISE"
    assert len(res_llm.verified.personalization_points_used) == 1

    # 1b. Clearly labelled deterministic fallback (when Groq is unconfigured)
    no_key_groq = GroqProvider(api_key="", model="openai/gpt-oss-20b")
    res_fb = generate_grounded_email(ctx, groq_provider=no_key_groq)
    assert res_fb.is_llm_generated is False
    assert res_fb.generation_provider == "deterministic_template_fallback"
    assert res_fb.verified.quality_assessment.grounding_passed is True
    assert res_fb.verified.unsupported_claim_warnings == []
    assert any("not generated by GPT-OSS" in c for c in res_fb.verified.claims_requiring_user_confirmation)


def test_weak_commonalities_missing_bio_missing_experience_and_no_contact(tmp_path: Path) -> None:
    db_file = tmp_path / "emails_edge_cases.db"
    ids = _seed_email_test_db(db_file)
    no_key_groq = GroqProvider(api_key="", model="openai/gpt-oss-20b")

    with get_connection(db_file) as conn:
        # 2. Weak commonalities + 5a. NO contact email at all
        ctx_weak = build_email_generation_context(
            conn,
            user_profile_id=ids["reviewed_profile_id"],
            founder_id=ids["weak_founder_id"],
            outreach_objective="Learn about software engineering needs at BioFarmLabs.",
        )
        res_weak = generate_grounded_email(ctx_weak, groq_provider=no_key_groq)
        assert res_weak.verified.unsupported_claim_warnings == []
        assert any("no contact email" in c.lower() for c in res_weak.verified.claims_requiring_user_confirmation)
        assert any("no strong direct commonalities" in c.lower() for c in res_weak.verified.claims_requiring_user_confirmation)

        # 3. Missing founder biography + 4. Missing user work experience + 5b. INVALID contact email
        ctx_sparse = build_email_generation_context(
            conn,
            user_profile_id=ids["no_exp_profile_id"],
            founder_id=ids["missing_bio_founder_id"],
            outreach_objective="Explore backend engineering internships at QuietLedger.",
        )
        res_sparse = generate_grounded_email(ctx_sparse, groq_provider=no_key_groq)
        assert res_sparse.verified.unsupported_claim_warnings == []
        assert "LedgerLite" in res_sparse.verified.body
        confs = " ".join(res_sparse.verified.claims_requiring_user_confirmation).lower()
        assert "founder biography is missing" in confs
        assert "no prior work experience" in confs
        assert "invalid" in confs


def test_deterministic_verifier_catches_unsupported_claims_and_cliches(tmp_path: Path) -> None:
    """Scenario 6: Even if the LLM claims zero warnings, deterministic checks catch every hallucination."""
    db_file = tmp_path / "emails_hallucination.db"
    ids = _seed_email_test_db(db_file)

    with get_connection(db_file) as conn:
        ctx = build_email_generation_context(
            conn,
            user_profile_id=ids["reviewed_profile_id"],
            founder_id=ids["weak_founder_id"],
            outreach_objective="Explore engineering opportunities.",
        )

    hallucinated_llm_payload: dict[str, Any] = {
        "subject": "Congrats on your $25M Series B at BioFarmLabs!",
        "body": (
            "Hi Maya,\n\n"
            "I hope this email finds you well! Great meeting you last week. "
            "Congratulations on raising your $25M Series B round — your game-changing platform is truly inspiring.\n\n"
            "As a fellow Stanford alum who also worked at Stripe, I'd love to pick your brain.\n\n"
            "Best,\nRohan"
        ),
        "personalization_points_used": [
            {
                "point": "Shared Stanford background",
                "user_fact": "Attended Stanford",
                "founder_or_company_fact": "Stanford PhD",
            }
        ],
        "evidence_references": [],
        "claims_requiring_user_confirmation": [],
        "unsupported_claim_warnings": [],  # LLM falsely claims 0 warnings!
        "quality_notes": [],
    }
    bad_groq = StubGroqProvider(
        LlmJsonResponse(ok=True, data=hallucinated_llm_payload, provider_label="groq:openai/gpt-oss-20b", is_llm=True)
    )
    res = generate_grounded_email(ctx, groq_provider=bad_groq)
    v = res.verified

    assert v.quality_assessment.grounding_passed is False
    assert v.quality_assessment.unsupported_claims_count >= 5
    joined_warnings = "\n".join(v.unsupported_claim_warnings).lower()
    assert "fabricated relationship" in joined_warnings
    assert "unsupported company claim" in joined_warnings
    assert "shared-education" in joined_warnings
    assert "stanford" in joined_warnings
    assert "stripe" in joined_warnings
    assert len(v.quality_assessment.ai_cliche_flags) >= 3
    # Hallucinated personalization point must be stripped from verified points
    assert len(v.personalization_points_used) == 0


def test_groq_timeout_and_malformed_model_output_fallback(tmp_path: Path) -> None:
    """Scenarios 7 & 8: Timeout and malformed model output cleanly fall back without crashing."""
    db_file = tmp_path / "emails_faults.db"
    ids = _seed_email_test_db(db_file)

    with get_connection(db_file) as conn:
        ctx = build_email_generation_context(
            conn,
            user_profile_id=ids["reviewed_profile_id"],
            founder_id=ids["strong_founder_id"],
            outreach_objective="Explore backend roles at StrongPay.",
        )

    # 7. Groq timeout
    timeout_groq = StubGroqProvider(
        LlmJsonResponse(
            ok=False,
            data=None,
            provider_label="deterministic_fallback",
            is_llm=False,
            error="Groq structured JSON request failed (ReadTimeout).",
        )
    )
    res_timeout = generate_grounded_email(ctx, groq_provider=timeout_groq)
    assert res_timeout.is_llm_generated is False
    assert res_timeout.generation_provider == "deterministic_template_fallback"
    assert "ReadTimeout" in (res_timeout.fallback_reason or "")
    assert res_timeout.verified.quality_assessment.grounding_passed is True

    # 8. Malformed model output (missing required body / invalid types)
    malformed_groq = StubGroqProvider(
        LlmJsonResponse(
            ok=True,
            data={"subject": "Hi", "body": "short"},  # fails min_length strict validation
            provider_label="groq:openai/gpt-oss-20b",
            is_llm=True,
        )
    )
    res_bad = generate_grounded_email(ctx, groq_provider=malformed_groq)
    assert res_bad.is_llm_generated is False
    assert res_bad.generation_provider == "deterministic_template_fallback"
    assert "schema validation" in (res_bad.fallback_reason or "").lower()
    assert res_bad.verified.quality_assessment.grounding_passed is True


def test_draft_persistence_edit_reverify_and_regenerate(tmp_path: Path) -> None:
    """Verify drafts are saved as DRAFT (never auto-sent), editable with re-verification, and regeneratable."""
    db_file = tmp_path / "emails_repo.db"
    ids = _seed_email_test_db(db_file)
    no_key_groq = GroqProvider(api_key="", model="openai/gpt-oss-20b")

    with get_connection(db_file) as conn:
        ctx = build_email_generation_context(
            conn,
            user_profile_id=ids["reviewed_profile_id"],
            founder_id=ids["strong_founder_id"],
            outreach_objective="Discuss backend engineering roles.",
        )
        gen = generate_grounded_email(ctx, groq_provider=no_key_groq)
        draft_id = save_new_draft(conn, ctx=ctx, result=gen)
        saved = get_draft(conn, draft_id)
        assert saved is not None
        assert saved.status == "DRAFT"  # Never auto-sent
        assert saved.selected_contact_email == "aarav@strongpay.in"

        # User edits body and accidentally adds an unsupported funding claim -> re-verifier catches it
        edited_raw = LlmEmailOutput(
            subject="Quick note on StrongPay",
            body="Hi Aarav,\n\nCongrats on your $50M Series C round! I built PayTrace in Python and would love a quick 15-minute chat about backend roles at StrongPay.\n\nBest,\nRohan Kulkarni",
            personalization_points_used=saved.personalization_points_used,
            evidence_references=saved.evidence_references,
        )
        reverified = verify_email_draft(edited_raw, ctx)
        update_edited_draft(conn, draft_id, verified=reverified, status="REVIEWED")
        updated = get_draft(conn, draft_id)
        assert updated is not None
        assert updated.status == "REVIEWED"
        assert updated.quality_assessment.grounding_passed is False
        assert any("Series C" in w or "$50M" in w for w in updated.unsupported_claim_warnings)

        # Regenerate with technical_direct tone -> resets cleanly to DRAFT
        ctx_regen = build_email_generation_context(
            conn,
            user_profile_id=ids["reviewed_profile_id"],
            founder_id=ids["strong_founder_id"],
            outreach_objective="Discuss Python UPI systems roles.",
            tone="technical_direct",
        )
        regen = generate_grounded_email(ctx_regen, groq_provider=no_key_groq)
        overwrite_regenerated_draft(conn, draft_id, ctx=ctx_regen, result=regen)
        after_regen = get_draft(conn, draft_id)
        assert after_regen is not None
        assert after_regen.status == "DRAFT"
        assert after_regen.tone == "technical_direct"
        assert after_regen.quality_assessment.grounding_passed is True
        assert len(list_drafts(conn, user_profile_id=ids["reviewed_profile_id"])) == 1
