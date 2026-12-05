"""FastAPI endpoints for ranked founder matching, search/filtering, and profile inspection."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request

from backend.contacts.validator import format_contact_for_profile
from backend.db import get_connection
from backend.matching.engine import MatchWeights, rank_founders_for_profile
from backend.profile.repository import get_user_profile

router = APIRouter(tags=["matching"])


def _build_filter_facets(conn) -> dict[str, list[str]]:
    classes = [
        r[0]
        for r in conn.execute(
            "SELECT DISTINCT india_classification FROM companies ORDER BY india_classification"
        )
        if r[0]
    ]
    industries = [
        r[0]
        for r in conn.execute(
            """
            SELECT DISTINCT c.industry
            FROM companies c
            JOIN founders f ON f.company_id = c.id
            WHERE c.industry IS NOT NULL AND TRIM(c.industry) != ''
            ORDER BY c.industry
            """
        )
    ]
    cities = [
        r[0]
        for r in conn.execute(
            """
            SELECT DISTINCT c.headquarters
            FROM companies c
            JOIN founders f ON f.company_id = c.id
            WHERE c.headquarters IS NOT NULL AND TRIM(c.headquarters) != ''
            ORDER BY c.headquarters
            """
        )
    ]
    return {
        "india_classifications": classes,
        "industries": industries,
        "headquarters": cities,
        "contact_statuses": [
            "PUBLICLY_CONFIRMED",
            "DOMAIN_VALID",
            "INFERRED",
            "CATCH_ALL",
            "UNKNOWN",
            "INVALID",
        ],
    }


@router.get("/api/matches/{profile_id}")
def get_ranked_matches(
    request: Request,
    profile_id: int,
    q: str | None = Query(default=None, description="Free-text search across founder, company, skills, bio"),
    india_classification: str | None = Query(default=None),
    industry: str | None = Query(default=None),
    city: str | None = Query(default=None),
    contact_status: str | None = Query(default=None),
    only_public_email: bool = Query(default=False),
    min_score: float | None = Query(default=None, ge=0.0, le=100.0),
    w_skills: float = Query(default=0.30, ge=0.0, le=1.0),
    w_edu_exp: float = Query(default=0.20, ge=0.0, le=1.0),
    w_industry: float = Query(default=0.20, ge=0.0, le=1.0),
    w_background: float = Query(default=0.15, ge=0.0, le=1.0),
    w_geo: float = Query(default=0.15, ge=0.0, le=1.0),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    """Return explainably ranked founders for a saved user profile with search & filter support."""
    db_path = getattr(request.app.state, "db_path", None)
    weights = MatchWeights(
        skills_overlap=w_skills,
        education_and_experience=w_edu_exp,
        industry_relevance=w_industry,
        background_and_project_relevance=w_background,
        geographic_relevance=w_geo,
    )

    with get_connection(db_path) as conn:
        saved = get_user_profile(conn, profile_id)
        if saved is None:
            raise HTTPException(status_code=404, detail=f"Profile {profile_id} not found.")

        ranked = rank_founders_for_profile(
            conn,
            saved.profile,
            weights=weights,
            query=q,
            india_classification=india_classification,
            industry=industry,
            city=city,
            contact_status=contact_status,
            only_public_email=only_public_email,
            min_score=min_score,
        )
        facets = _build_filter_facets(conn)

    total = len(ranked)
    page = ranked[offset : offset + limit]
    return {
        "profile_id": profile_id,
        "profile_name": saved.profile.full_name,
        "review_status": saved.review_status,
        "weights_used": weights.normalized(),
        "total_matches": total,
        "returned_count": len(page),
        "offset": offset,
        "limit": limit,
        "facets": facets,
        "matches": page,
    }


@router.get("/api/matches/{profile_id}/founders/{founder_id}")
def get_founder_match_detail(
    request: Request,
    profile_id: int,
    founder_id: int,
    w_skills: float = Query(default=0.30, ge=0.0, le=1.0),
    w_edu_exp: float = Query(default=0.20, ge=0.0, le=1.0),
    w_industry: float = Query(default=0.20, ge=0.0, le=1.0),
    w_background: float = Query(default=0.15, ge=0.0, le=1.0),
    w_geo: float = Query(default=0.15, ge=0.0, le=1.0),
) -> dict[str, Any]:
    """Return full match explanation, contact verification details, and provenance for one founder."""
    db_path = getattr(request.app.state, "db_path", None)
    weights = MatchWeights(
        skills_overlap=w_skills,
        education_and_experience=w_edu_exp,
        industry_relevance=w_industry,
        background_and_project_relevance=w_background,
        geographic_relevance=w_geo,
    )

    with get_connection(db_path) as conn:
        saved = get_user_profile(conn, profile_id)
        if saved is None:
            raise HTTPException(status_code=404, detail=f"Profile {profile_id} not found.")
        ranked = rank_founders_for_profile(conn, saved.profile, weights=weights)

    for idx, item in enumerate(ranked, start=1):
        if item["founder"]["id"] == founder_id:
            return {
                "rank": idx,
                "total_ranked": len(ranked),
                "weights_used": weights.normalized(),
                "match": item,
            }
    raise HTTPException(status_code=404, detail=f"Founder {founder_id} not found.")


@router.get("/api/founders/{founder_id}")
def get_founder_profile(request: Request, founder_id: int) -> dict[str, Any]:
    """Return standalone founder & company profile with formatted contacts and source provenance."""
    db_path = getattr(request.app.state, "db_path", None)
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT * FROM founders WHERE id = ?", (founder_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail=f"Founder {founder_id} not found.")
        founder = dict(row)
        comp_row = conn.execute("SELECT * FROM companies WHERE id = ?", (founder["company_id"],)).fetchone()
        company = dict(comp_row) if comp_row else None

        contacts = [
            format_contact_for_profile(dict(r))
            for r in conn.execute(
                "SELECT * FROM contacts WHERE founder_id = ? ORDER BY confidence DESC, id ASC",
                (founder_id,),
            )
        ]
        sources = [
            dict(r)
            for r in conn.execute(
                """
                SELECT entity_type, source_url, source_type, retrieved_at,
                       extraction_method, confidence, supporting_text
                FROM sources
                WHERE (entity_type = 'founder' AND entity_id = ?)
                   OR (entity_type = 'company' AND entity_id = ?)
                ORDER BY confidence DESC, id ASC
                """,
                (founder_id, founder["company_id"]),
            )
        ]

    return {
        "founder": founder,
        "company": company,
        "contacts": contacts,
        "sources": sources,
    }


@router.get("/api/companies")
def list_companies(
    request: Request,
    q: str | None = Query(default=None),
    india_classification: str | None = Query(default=None),
    has_founders: bool = Query(default=False),
    limit: int = Query(default=100, ge=1, le=500),
) -> dict[str, Any]:
    """Browse normalized Indian startups stored in SQLite."""
    db_path = getattr(request.app.state, "db_path", None)
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT c.*, COUNT(f.id) AS founder_count
            FROM companies c
            LEFT JOIN founders f ON f.company_id = c.id
            GROUP BY c.id
            ORDER BY founder_count DESC, c.name ASC
            """
        ).fetchall()

    q_low = (q or "").strip().lower()
    filtered: list[dict[str, Any]] = []
    for r in rows:
        item = dict(r)
        if india_classification and item["india_classification"] != india_classification:
            continue
        if has_founders and item["founder_count"] == 0:
            continue
        if q_low:
            blob = f"{item['name']} {item.get('industry') or ''} {item.get('headquarters') or ''} {item.get('description') or ''}".lower()
            if q_low not in blob:
                continue
        filtered.append(item)

    return {
        "total": len(filtered),
        "companies": filtered[:limit],
    }
