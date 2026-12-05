"""Compact, single-founder context builder for grounded cold email generation.

Never sends the whole database to the LLM; packages ONLY the reviewed user profile,
target founder/company records, match commonalities, contact reliability, and provenance.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from typing import Any

from backend.matching.engine import MatchWeights, rank_founders_for_profile
from backend.profile.repository import get_user_profile
from backend.profile.schemas import SavedProfileResponse


@dataclass
class EmailGenerationContext:
    saved_profile: SavedProfileResponse
    match_result: dict[str, Any]
    selected_contact: dict[str, Any] | None
    outreach_objective: str
    tone: str
    source_evidence_rows: list[dict[str, Any]]

    def to_compact_llm_dict(self) -> dict[str, Any]:
        """Serialize ONLY relevant facts into a concise JSON-ready dict for the LLM prompt."""
        prof = self.saved_profile.profile
        founder = self.match_result["founder"]
        company = self.match_result["company"]

        return {
            "user_profile": {
                "full_name": prof.full_name,
                "review_status": self.saved_profile.review_status,
                "professional_summary": prof.professional_summary,
                "education": [
                    {
                        "degree": e.degree,
                        "institution": e.institution,
                        "year_or_period": e.year_or_period,
                    }
                    for e in prof.education[:3]
                ],
                "work_experience": [
                    {
                        "role": w.role,
                        "organization": w.organization,
                        "duration": w.duration,
                        "highlights": w.highlights[:2],
                    }
                    for w in prof.work_experience[:3]
                ],
                "previous_organizations": prof.previous_organizations[:5],
                "technical_skills": prof.technical_skills[:12],
                "domain_expertise": prof.domain_expertise[:6],
                "projects": [
                    {
                        "name": p.name,
                        "description": p.description[:180],
                        "technologies": p.technologies[:5],
                    }
                    for p in prof.projects[:2]
                ],
                "industry_interests": prof.industry_interests[:5],
                "geographic_preferences": prof.geographic_preferences[:4],
                "career_objectives": prof.career_objectives,
                "relevant_achievements": [a.achievement[:140] for a in prof.relevant_achievements[:2]],
            },
            "founder": {
                "full_name": founder["full_name"],
                "current_role": founder.get("current_role") or "Founder",
                "biography": (founder.get("biography") or "")[:450] or None,
                "education": founder.get("education"),
                "previous_employers": founder.get("previous_employers"),
                "skills": founder.get("skills"),
                "profile_source_url": founder.get("profile_source_url"),
            },
            "company": {
                "name": company["name"],
                "industry": company.get("industry"),
                "headquarters": company.get("headquarters"),
                "batch": company.get("batch"),
                "india_classification": company.get("india_classification"),
                "description": (company.get("description") or "")[:450] or None,
                "website": company.get("website"),
                "primary_source_url": company.get("primary_source_url"),
            },
            "verified_match": {
                "overall_relevance_index": self.match_result["overall_score"],
                "positive_commonalities": self.match_result["positive_commonalities"][:5],
                "missing_information": self.match_result["missing_information"][:5],
                "potential_relevance": self.match_result["potential_relevance"][:3],
            },
            "contact_status": {
                "has_selected_contact": self.selected_contact is not None,
                "email": self.selected_contact["email"] if self.selected_contact else None,
                "verification_status": (
                    self.selected_contact["verification_status"] if self.selected_contact else "NO_CONTACT"
                ),
            },
            "source_references": self.match_result["source_references"][:5],
            "outreach_objective": self.outreach_objective,
            "requested_tone": self.tone,
        }


def build_email_generation_context(
    conn: sqlite3.Connection,
    *,
    user_profile_id: int,
    founder_id: int,
    outreach_objective: str,
    tone: str = "concise_professional",
    contact_id: int | None = None,
    weights: MatchWeights | None = None,
) -> EmailGenerationContext:
    """Assemble compact, verified context for a single (profile, founder) pair."""
    saved_profile = get_user_profile(conn, user_profile_id)
    if saved_profile is None:
        raise ValueError(f"User profile {user_profile_id} not found.")

    ranked = rank_founders_for_profile(conn, saved_profile.profile, weights=weights)
    match_result = next((m for m in ranked if m["founder"]["id"] == founder_id), None)
    if match_result is None:
        raise ValueError(f"Founder {founder_id} not found.")

    contacts = match_result["contacts"]
    selected_contact: dict[str, Any] | None = None
    if contact_id is not None:
        selected_contact = next((c for c in contacts if c.get("id") == contact_id), None)
    if selected_contact is None and contacts:
        # Prefer a non-INVALID contact if one exists
        valid_contacts = [c for c in contacts if c["verification_status"] != "INVALID"]
        selected_contact = valid_contacts[0] if valid_contacts else contacts[0]

    source_rows = [
        dict(r)
        for r in conn.execute(
            """
            SELECT entity_type, source_url, source_type, retrieved_at,
                   extraction_method, confidence, supporting_text
            FROM sources
            WHERE (entity_type = 'founder' AND entity_id = ?)
               OR (entity_type = 'company' AND entity_id = ?)
            ORDER BY confidence DESC, id ASC
            LIMIT 8
            """,
            (founder_id, match_result["company"]["id"]),
        )
    ]

    return EmailGenerationContext(
        saved_profile=saved_profile,
        match_result=match_result,
        selected_contact=selected_contact,
        outreach_objective=outreach_objective.strip(),
        tone=tone,
        source_evidence_rows=source_rows,
    )
