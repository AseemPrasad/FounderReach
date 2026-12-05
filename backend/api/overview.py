"""FastAPI endpoints powering the Overview and Data & Sources pages from live SQLite data.

Every metric is queried directly from SQLite — zero hardcoded statistics.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query, Request

from backend.contacts.validator import ROLE_INBOX_LOCAL_PARTS
from backend.db import get_connection
from backend.llm.provider import get_groq_config
from backend.matching.engine import rank_founders_for_profile
from backend.outreach.sender import load_smtp_config_from_env
from backend.profile.repository import get_user_profile, list_user_profiles
from backend.pipeline.quality import run_quality_audit

router = APIRouter(tags=["overview"])


def _compute_profile_completion(saved_profile) -> dict[str, Any]:
    """Compute honest field completion score for the active user profile."""
    if saved_profile is None:
        return {
            "has_profile": False,
            "profile_id": None,
            "full_name": None,
            "review_status": None,
            "completed_sections": 0,
            "total_sections": 8,
            "completion_percent": 0,
            "missing_sections": [
                "Upload CV or enter manual profile",
            ],
        }

    p = saved_profile.profile
    checks = [
        ("Full name", p.full_name != "unknown"),
        ("Professional summary", p.professional_summary != "unknown"),
        ("Education", len(p.education) > 0),
        ("Work experience", len(p.work_experience) > 0),
        ("Technical skills", len(p.technical_skills) > 0),
        ("Projects", len(p.projects) > 0),
        ("Industry interests", len(p.industry_interests) > 0),
        ("Geographic preferences / objectives", len(p.geographic_preferences) > 0 or p.career_objectives != "unknown"),
    ]
    completed = sum(1 for _, ok in checks if ok)
    missing = [label for label, ok in checks if not ok]
    return {
        "has_profile": True,
        "profile_id": saved_profile.id,
        "full_name": p.full_name,
        "review_status": saved_profile.review_status,
        "completed_sections": completed,
        "total_sections": len(checks),
        "completion_percent": round((completed / len(checks)) * 100),
        "missing_sections": missing,
    }


@router.get("/api/overview")
def get_overview(
    request: Request,
    profile_id: int | None = Query(default=None),
) -> dict[str, Any]:
    """Live operational overview metrics queried directly from SQLite."""
    db_path = getattr(request.app.state, "db_path", None)
    api_key, model = get_groq_config()
    groq_override = getattr(request.app.state, "groq_provider", None)
    groq_configured = groq_override.configured if groq_override is not None else bool(api_key)
    groq_model = groq_override.model if groq_override is not None else model
    smtp_override = getattr(request.app.state, "smtp_config", None)
    smtp_cfg = smtp_override if smtp_override is not None else load_smtp_config_from_env()

    with get_connection(db_path) as conn:
        companies_total = conn.execute("SELECT COUNT(*) FROM companies").fetchone()[0]
        companies_india_hq = conn.execute(
            "SELECT COUNT(*) FROM companies WHERE india_classification = 'india_hq'"
        ).fetchone()[0]
        founders_total = conn.execute("SELECT COUNT(*) FROM founders").fetchone()[0]
        contacts_total = conn.execute("SELECT COUNT(*) FROM contacts").fetchone()[0]
        publicly_confirmed_contacts = conn.execute(
            "SELECT COUNT(*) FROM contacts WHERE verification_status = 'PUBLICLY_CONFIRMED'"
        ).fetchone()[0]
        distinct_public_emails = conn.execute(
            "SELECT COUNT(DISTINCT email) FROM contacts WHERE verification_status = 'PUBLICLY_CONFIRMED'"
        ).fetchone()[0]
        inferred_contacts = conn.execute(
            "SELECT COUNT(*) FROM contacts WHERE verification_status = 'INFERRED'"
        ).fetchone()[0]
        drafts_created = conn.execute("SELECT COUNT(*) FROM email_drafts").fetchone()[0]
        outreach_total = conn.execute("SELECT COUNT(*) FROM outreach").fetchone()[0]
        test_emails_sent = conn.execute(
            "SELECT COUNT(*) FROM outreach WHERE sent_at IS NOT NULL"
        ).fetchone()[0]
        outreach_failed = conn.execute(
            "SELECT COUNT(*) FROM outreach WHERE status = 'FAILED'"
        ).fetchone()[0]

        profiles_list = list_user_profiles(conn)
        active_profile = None
        if profile_id is not None:
            active_profile = get_user_profile(conn, profile_id)
        elif profiles_list:
            active_profile = get_user_profile(conn, profiles_list[0]["id"])

        matches_generated = 0
        top_matches_preview: list[dict[str, Any]] = []
        if active_profile is not None and founders_total > 0:
            ranked = rank_founders_for_profile(conn, active_profile.profile)
            matches_generated = len(ranked)
            for item in ranked[:5]:
                top_matches_preview.append(
                    {
                        "founder_id": item["founder"]["id"],
                        "founder_name": item["founder"]["full_name"],
                        "founder_role": item["founder"]["current_role"],
                        "company_name": item["company"]["name"],
                        "headquarters": item["company"]["headquarters"],
                        "industry": item["company"]["industry"],
                        "overall_score": item["overall_score"],
                        "commonalities_count": len(item["positive_commonalities"]),
                        "contact_status": item["contact_summary"]["best_verification_status"],
                        "best_email": item["contact_summary"]["best_email"],
                    }
                )

    return {
        "metrics": {
            "companies_total": companies_total,
            "companies_india_hq": companies_india_hq,
            "founders_identified": founders_total,
            "contacts_total": contacts_total,
            "publicly_confirmed_contacts": publicly_confirmed_contacts,
            "distinct_public_emails": distinct_public_emails,
            "inferred_contacts": inferred_contacts,
            "matches_generated": matches_generated,
            "drafts_created": drafts_created,
            "outreach_records_total": outreach_total,
            "test_emails_sent": test_emails_sent,
            "outreach_failed": outreach_failed,
        },
        "profile_completion": _compute_profile_completion(active_profile),
        "saved_profiles_count": len(profiles_list),
        "top_matches_preview": top_matches_preview,
        "system": {
            "llm_provider": f"groq:{groq_model}" if groq_configured else "deterministic_fallback",
            "groq_configured": groq_configured,
            "groq_model": groq_model,
            "outreach_sending": smtp_cfg.public_summary(),
        },
    }


@router.get("/api/data-sources")
def get_data_sources_audit(request: Request) -> dict[str, Any]:
    """Live data ingestion, source provenance, contact verification, and data-quality audit."""
    db_path = getattr(request.app.state, "db_path", None)
    with get_connection(db_path) as conn:
        quality = run_quality_audit(conn)

        # Contact statistics
        contact_run_row = conn.execute("SELECT * FROM contact_runs ORDER BY id DESC LIMIT 1").fetchone()
        contact_run = dict(contact_run_row) if contact_run_row else None

        total_contacts = conn.execute("SELECT COUNT(*) FROM contacts").fetchone()[0]
        status_rows = conn.execute(
            "SELECT verification_status, COUNT(*) AS cnt FROM contacts GROUP BY verification_status ORDER BY cnt DESC"
        ).fetchall()
        method_rows = conn.execute(
            "SELECT discovery_method, COUNT(*) AS cnt FROM contacts GROUP BY discovery_method ORDER BY cnt DESC"
        ).fetchall()
        domain_valid = conn.execute("SELECT COUNT(*) FROM contacts WHERE domain_status = 'VALID'").fetchone()[0]
        mx_valid_contacts = conn.execute("SELECT COUNT(*) FROM contacts WHERE mx_status = 'VALID'").fetchone()[0]
        mx_valid_domains = conn.execute(
            "SELECT COUNT(DISTINCT substr(email, instr(email, '@') + 1)) FROM contacts WHERE mx_status = 'VALID'"
        ).fetchone()[0]
        total_domains = conn.execute(
            "SELECT COUNT(DISTINCT substr(email, instr(email, '@') + 1)) FROM contacts WHERE instr(email, '@') > 0"
        ).fetchone()[0]

        public_emails = [
            r[0]
            for r in conn.execute(
                "SELECT DISTINCT email FROM contacts WHERE verification_status = 'PUBLICLY_CONFIRMED'"
            )
        ]
        personal_public = [em for em in public_emails if em.split("@", 1)[0] not in ROLE_INBOX_LOCAL_PARTS]
        shared_public = [em for em in public_emails if em.split("@", 1)[0] in ROLE_INBOX_LOCAL_PARTS]

        extraction_methods = {
            r["extraction_method"]: r["cnt"]
            for r in conn.execute(
                "SELECT extraction_method, COUNT(*) AS cnt FROM sources GROUP BY extraction_method ORDER BY cnt DESC"
            )
        }

    return {
        "ingestion": {
            "latest_run": quality["latest_run"],
            "total_companies": quality["total_companies"],
            "total_founders": quality["total_founders"],
            "total_sources": quality["total_sources"],
            "companies_enriched": quality["companies_enriched"],
            "companies_with_founders": quality["companies_with_founders"],
            "classification_counts": quality["classification_counts"],
            "origin_counts": quality["origin_counts"],
            "source_type_counts": quality["source_type_counts"],
            "extraction_method_counts": extraction_methods,
        },
        "contacts": {
            "latest_run": contact_run,
            "total_contacts": total_contacts,
            "distinct_public_emails": len(public_emails),
            "distinct_personal_public_emails": len(personal_public),
            "distinct_shared_public_inboxes": len(shared_public),
            "verification_status_counts": {r["verification_status"]: r["cnt"] for r in status_rows},
            "discovery_method_counts": {r["discovery_method"]: r["cnt"] for r in method_rows},
            "domain_valid_contacts": domain_valid,
            "mx_valid_contacts": mx_valid_contacts,
            "mx_valid_domains": mx_valid_domains,
            "total_contact_domains": total_domains,
            "external_api_spend_usd": float((contact_run or {}).get("external_api_spend_usd", 0.0)),
            "honesty_note": (
                "External API spend was $0.00 in the tested configuration (compute and manual QA time are separate). "
                "DNS/MX validation verifies domain mail readiness only — never individual mailbox existence."
            ),
        },
        "data_quality": {
            "integrity": quality["integrity"],
            "company_missing": quality["company_missing"],
            "founder_missing": quality["founder_missing"],
        },
    }
