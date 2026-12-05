"""Normalized SQLite persistence for user profiles and child profile tables."""

from __future__ import annotations

import sqlite3
from typing import Any

from backend.db import utc_now_iso
from backend.profile.schemas import (
    AchievementEntry,
    EducationEntry,
    InferredItem,
    ProjectEntry,
    SavedProfileResponse,
    StructuredProfile,
    WorkExperienceEntry,
)

SEP = "; "


def _join_list(values: list[str]) -> str | None:
    cleaned = [v.strip() for v in values if v and v.strip()]
    return SEP.join(cleaned) if cleaned else None


def _split_list(raw: str | None) -> list[str]:
    if not raw:
        return []
    return [part.strip() for part in raw.split(";") if part.strip()]


def _write_child_tables(conn: sqlite3.Connection, profile_id: int, profile: StructuredProfile) -> None:
    """Replace child table rows atomically inside the caller's transaction."""
    conn.execute("DELETE FROM profile_education WHERE profile_id = ?", (profile_id,))
    conn.execute("DELETE FROM profile_work_experience WHERE profile_id = ?", (profile_id,))
    conn.execute("DELETE FROM profile_projects WHERE profile_id = ?", (profile_id,))
    conn.execute("DELETE FROM profile_achievements WHERE profile_id = ?", (profile_id,))
    conn.execute("DELETE FROM profile_inferred_items WHERE profile_id = ?", (profile_id,))

    for edu in profile.education:
        conn.execute(
            """
            INSERT INTO profile_education (profile_id, degree, institution, year_or_period, evidence_quote)
            VALUES (?, ?, ?, ?, ?)
            """,
            (profile_id, edu.degree, edu.institution, edu.year_or_period, edu.evidence_quote),
        )

    for exp in profile.work_experience:
        conn.execute(
            """
            INSERT INTO profile_work_experience (profile_id, role, organization, duration, highlights, evidence_quote)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                profile_id,
                exp.role,
                exp.organization,
                exp.duration,
                _join_list(exp.highlights),
                exp.evidence_quote,
            ),
        )

    for proj in profile.projects:
        conn.execute(
            """
            INSERT INTO profile_projects (profile_id, name, description, technologies, evidence_quote)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                profile_id,
                proj.name,
                proj.description,
                _join_list(proj.technologies),
                proj.evidence_quote,
            ),
        )

    for ach in profile.relevant_achievements:
        conn.execute(
            """
            INSERT INTO profile_achievements (profile_id, achievement, evidence_quote)
            VALUES (?, ?, ?)
            """,
            (profile_id, ach.achievement, ach.evidence_quote),
        )

    for inf in profile.inferred_skills_and_interests:
        conn.execute(
            """
            INSERT INTO profile_inferred_items (profile_id, category, value, basis)
            VALUES (?, ?, ?, ?)
            """,
            (profile_id, inf.category, inf.value, inf.basis),
        )


def create_user_profile(
    conn: sqlite3.Connection,
    *,
    profile: StructuredProfile,
    raw_extracted_text: str,
    source_type: str,
    source_filename: str | None,
    user_email: str | None,
    extraction_provider: str,
    is_llm_extracted: bool,
    fallback_reason: str | None = None,
    review_status: str = "PENDING_REVIEW",
) -> int:
    """Persist an extracted profile draft (default PENDING_REVIEW) across normalized tables."""
    now = utc_now_iso()
    reviewed_at = now if review_status == "REVIEWED" else None
    cur = conn.execute(
        """
        INSERT INTO user_profiles (
            full_name, user_email, source_type, source_filename, raw_extracted_text,
            professional_summary, previous_organizations, technical_skills,
            domain_expertise, industry_interests, geographic_preferences,
            career_objectives, extraction_provider, is_llm_extracted,
            fallback_reason, review_status, reviewed_at, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            profile.full_name,
            user_email,
            source_type,
            source_filename,
            raw_extracted_text,
            profile.professional_summary,
            _join_list(profile.previous_organizations),
            _join_list(profile.technical_skills),
            _join_list(profile.domain_expertise),
            _join_list(profile.industry_interests),
            _join_list(profile.geographic_preferences),
            profile.career_objectives,
            extraction_provider,
            1 if is_llm_extracted else 0,
            fallback_reason,
            review_status,
            reviewed_at,
            now,
            now,
        ),
    )
    profile_id = int(cur.lastrowid)
    _write_child_tables(conn, profile_id, profile)
    return profile_id


def update_user_profile(
    conn: sqlite3.Connection,
    profile_id: int,
    *,
    profile: StructuredProfile,
    user_email: str | None = None,
    confirm_reviewed: bool = True,
) -> bool:
    """Save user-corrected profile fields and mark review_status='REVIEWED' when confirmed."""
    existing = conn.execute("SELECT id, review_status, reviewed_at, user_email FROM user_profiles WHERE id = ?", (profile_id,)).fetchone()
    if existing is None:
        return False

    now = utc_now_iso()
    new_status = "REVIEWED" if confirm_reviewed else existing["review_status"]
    reviewed_at = now if confirm_reviewed else existing["reviewed_at"]
    final_email = user_email if user_email is not None else existing["user_email"]

    conn.execute(
        """
        UPDATE user_profiles
        SET full_name = ?,
            user_email = ?,
            professional_summary = ?,
            previous_organizations = ?,
            technical_skills = ?,
            domain_expertise = ?,
            industry_interests = ?,
            geographic_preferences = ?,
            career_objectives = ?,
            review_status = ?,
            reviewed_at = ?,
            updated_at = ?
        WHERE id = ?
        """,
        (
            profile.full_name,
            final_email,
            profile.professional_summary,
            _join_list(profile.previous_organizations),
            _join_list(profile.technical_skills),
            _join_list(profile.domain_expertise),
            _join_list(profile.industry_interests),
            _join_list(profile.geographic_preferences),
            profile.career_objectives,
            new_status,
            reviewed_at,
            now,
            profile_id,
        ),
    )
    _write_child_tables(conn, profile_id, profile)
    return True


def get_user_profile(
    conn: sqlite3.Connection,
    profile_id: int,
    *,
    extraction_warnings: list[str] | None = None,
) -> SavedProfileResponse | None:
    """Reopen a saved profile including original extracted text and all normalized child records."""
    row = conn.execute("SELECT * FROM user_profiles WHERE id = ?", (profile_id,)).fetchone()
    if row is None:
        return None

    edu_rows = conn.execute(
        "SELECT degree, institution, year_or_period, evidence_quote FROM profile_education WHERE profile_id = ? ORDER BY id ASC",
        (profile_id,),
    ).fetchall()
    exp_rows = conn.execute(
        "SELECT role, organization, duration, highlights, evidence_quote FROM profile_work_experience WHERE profile_id = ? ORDER BY id ASC",
        (profile_id,),
    ).fetchall()
    proj_rows = conn.execute(
        "SELECT name, description, technologies, evidence_quote FROM profile_projects WHERE profile_id = ? ORDER BY id ASC",
        (profile_id,),
    ).fetchall()
    ach_rows = conn.execute(
        "SELECT achievement, evidence_quote FROM profile_achievements WHERE profile_id = ? ORDER BY id ASC",
        (profile_id,),
    ).fetchall()
    inf_rows = conn.execute(
        "SELECT category, value, basis FROM profile_inferred_items WHERE profile_id = ? ORDER BY id ASC",
        (profile_id,),
    ).fetchall()

    structured = StructuredProfile(
        full_name=row["full_name"],
        professional_summary=row["professional_summary"],
        education=[EducationEntry(**dict(r)) for r in edu_rows],
        work_experience=[
            WorkExperienceEntry(
                role=r["role"],
                organization=r["organization"],
                duration=r["duration"],
                highlights=_split_list(r["highlights"]),
                evidence_quote=r["evidence_quote"],
            )
            for r in exp_rows
        ],
        previous_organizations=_split_list(row["previous_organizations"]),
        technical_skills=_split_list(row["technical_skills"]),
        domain_expertise=_split_list(row["domain_expertise"]),
        projects=[
            ProjectEntry(
                name=r["name"],
                description=r["description"],
                technologies=_split_list(r["technologies"]),
                evidence_quote=r["evidence_quote"],
            )
            for r in proj_rows
        ],
        industry_interests=_split_list(row["industry_interests"]),
        geographic_preferences=_split_list(row["geographic_preferences"]),
        career_objectives=row["career_objectives"],
        relevant_achievements=[AchievementEntry(**dict(r)) for r in ach_rows],
        inferred_skills_and_interests=[InferredItem(**dict(r)) for r in inf_rows],
    )

    return SavedProfileResponse(
        id=row["id"],
        user_email=row["user_email"],
        source_type=row["source_type"],
        source_filename=row["source_filename"],
        raw_extracted_text=row["raw_extracted_text"],
        profile=structured,
        extraction_provider=row["extraction_provider"],
        is_llm_extracted=bool(row["is_llm_extracted"]),
        fallback_reason=row["fallback_reason"],
        review_status=row["review_status"],
        reviewed_at=row["reviewed_at"],
        extraction_warnings=extraction_warnings or [],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def list_user_profiles(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Return summary metadata for all saved profiles so the user can reopen any of them."""
    rows = conn.execute(
        """
        SELECT id, full_name, user_email, source_type, source_filename,
               extraction_provider, is_llm_extracted, review_status,
               reviewed_at, created_at, updated_at
        FROM user_profiles
        ORDER BY updated_at DESC, id DESC
        """
    ).fetchall()
    return [
        {
            **dict(r),
            "is_llm_extracted": bool(r["is_llm_extracted"]),
        }
        for r in rows
    ]
