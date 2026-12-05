"""Data quality verification and missing-field audit queries for FounderReach SQLite DB."""

from __future__ import annotations

import sqlite3
from typing import Any

from backend.pipeline.normalize import is_valid_domain, is_valid_http_url

COMPANY_AUDIT_FIELDS = [
    "website",
    "domain",
    "description",
    "industry",
    "batch",
    "headquarters",
    "country",
    "active_status",
    "enriched_at",
]

FOUNDER_AUDIT_FIELDS = [
    "current_role",
    "biography",
    "education",
    "previous_employers",
    "skills",
    "linkedin_url",
]


def run_quality_audit(conn: sqlite3.Connection) -> dict[str, Any]:
    """Run relational integrity, duplicate, URL/domain, and missing-field checks on the database."""
    total_companies = conn.execute("SELECT COUNT(*) FROM companies").fetchone()[0]
    total_founders = conn.execute("SELECT COUNT(*) FROM founders").fetchone()[0]
    total_sources = conn.execute("SELECT COUNT(*) FROM sources").fetchone()[0]

    # Classification breakdown
    class_rows = conn.execute(
        """
        SELECT india_classification, COUNT(*) AS cnt
        FROM companies
        GROUP BY india_classification
        ORDER BY cnt DESC
        """
    ).fetchall()
    classification_counts = {row["india_classification"]: row["cnt"] for row in class_rows}

    # Source origin breakdown
    origin_rows = conn.execute(
        """
        SELECT source_origin, COUNT(*) AS cnt
        FROM companies
        GROUP BY source_origin
        ORDER BY cnt DESC
        """
    ).fetchall()
    origin_counts = {row["source_origin"]: row["cnt"] for row in origin_rows}

    # Source types breakdown
    source_type_rows = conn.execute(
        """
        SELECT source_type, COUNT(*) AS cnt
        FROM sources
        GROUP BY source_type
        ORDER BY cnt DESC
        """
    ).fetchall()
    source_type_counts = {row["source_type"]: row["cnt"] for row in source_type_rows}

    # Enriched company counts
    companies_enriched = conn.execute(
        "SELECT COUNT(*) FROM companies WHERE enriched_at IS NOT NULL AND enriched_at != ''"
    ).fetchone()[0]
    companies_with_founders = conn.execute(
        "SELECT COUNT(DISTINCT company_id) FROM founders"
    ).fetchone()[0]

    # Missing-field counts for companies
    company_missing: dict[str, int] = {}
    for field in COMPANY_AUDIT_FIELDS:
        cnt = conn.execute(
            f"SELECT COUNT(*) FROM companies WHERE {field} IS NULL OR TRIM({field}) = ''"
        ).fetchone()[0]
        company_missing[field] = cnt

    # Missing-field counts for founders
    founder_missing: dict[str, int] = {}
    for field in FOUNDER_AUDIT_FIELDS:
        cnt = conn.execute(
            f"SELECT COUNT(*) FROM founders WHERE {field} IS NULL OR TRIM({field}) = ''"
        ).fetchone()[0]
        founder_missing[field] = cnt

    # Integrity checks
    duplicate_domains = conn.execute(
        """
        SELECT domain, COUNT(*) AS cnt
        FROM companies
        WHERE domain IS NOT NULL AND domain != ''
        GROUP BY domain
        HAVING cnt > 1
        """
    ).fetchall()

    duplicate_company_names = conn.execute(
        """
        SELECT normalized_name, COUNT(*) AS cnt
        FROM companies
        GROUP BY normalized_name
        HAVING cnt > 1
        """
    ).fetchall()

    duplicate_founders = conn.execute(
        """
        SELECT company_id, normalized_name, COUNT(*) AS cnt
        FROM founders
        GROUP BY company_id, normalized_name
        HAVING cnt > 1
        """
    ).fetchall()

    orphan_founders = conn.execute(
        """
        SELECT COUNT(*) FROM founders f
        LEFT JOIN companies c ON c.id = f.company_id
        WHERE c.id IS NULL
        """
    ).fetchone()[0]

    companies_without_sources = conn.execute(
        """
        SELECT COUNT(*) FROM companies c
        WHERE NOT EXISTS (
            SELECT 1 FROM sources s
            WHERE s.entity_type = 'company' AND s.entity_id = c.id
        )
        """
    ).fetchone()[0]

    founders_without_sources = conn.execute(
        """
        SELECT COUNT(*) FROM founders f
        WHERE NOT EXISTS (
            SELECT 1 FROM sources s
            WHERE s.entity_type = 'founder' AND s.entity_id = f.id
        )
        """
    ).fetchone()[0]

    invalid_websites = 0
    invalid_domains = 0
    for row in conn.execute("SELECT website, domain FROM companies"):
        if row["website"] and not is_valid_http_url(row["website"]):
            invalid_websites += 1
        if row["domain"] and not is_valid_domain(row["domain"]):
            invalid_domains += 1

    invalid_linkedin = 0
    for row in conn.execute("SELECT linkedin_url FROM founders WHERE linkedin_url IS NOT NULL"):
        if not is_valid_http_url(row["linkedin_url"]):
            invalid_linkedin += 1

    latest_run = conn.execute(
        "SELECT * FROM pipeline_runs ORDER BY id DESC LIMIT 1"
    ).fetchone()

    return {
        "total_companies": total_companies,
        "total_founders": total_founders,
        "total_sources": total_sources,
        "classification_counts": classification_counts,
        "origin_counts": origin_counts,
        "source_type_counts": source_type_counts,
        "companies_enriched": companies_enriched,
        "companies_with_founders": companies_with_founders,
        "company_missing": company_missing,
        "founder_missing": founder_missing,
        "integrity": {
            "duplicate_domains": len(duplicate_domains),
            "duplicate_company_names": len(duplicate_company_names),
            "duplicate_founders": len(duplicate_founders),
            "orphan_founders": orphan_founders,
            "companies_without_sources": companies_without_sources,
            "founders_without_sources": founders_without_sources,
            "invalid_websites": invalid_websites,
            "invalid_domains": invalid_domains,
            "invalid_linkedin": invalid_linkedin,
        },
        "latest_run": dict(latest_run) if latest_run else None,
    }
