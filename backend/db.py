"""SQLite database schema, connection management, and idempotent upsert helpers."""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

DEFAULT_DB_PATH = Path("data/founderreach.db")

SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS companies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    normalized_name TEXT NOT NULL,
    website TEXT,
    domain TEXT,
    description TEXT,
    industry TEXT,
    batch TEXT,
    headquarters TEXT,
    country TEXT,
    india_classification TEXT NOT NULL CHECK (
        india_classification IN (
            'india_hq',
            'india_operating_presence',
            'indian_founded_foreign_hq',
            'ambiguous'
        )
    ),
    india_classification_reason TEXT NOT NULL,
    active_status TEXT,
    primary_source_url TEXT NOT NULL,
    source_origin TEXT NOT NULL,
    enriched_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_companies_domain_unique
    ON companies(domain)
    WHERE domain IS NOT NULL AND domain != '';

CREATE INDEX IF NOT EXISTS idx_companies_normalized_name
    ON companies(normalized_name);

CREATE INDEX IF NOT EXISTS idx_companies_india_classification
    ON companies(india_classification);

CREATE TABLE IF NOT EXISTS founders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    full_name TEXT NOT NULL,
    normalized_name TEXT NOT NULL,
    current_role TEXT,
    biography TEXT,
    education TEXT,
    previous_employers TEXT,
    skills TEXT,
    linkedin_url TEXT,
    profile_source_url TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(company_id, normalized_name)
);

CREATE INDEX IF NOT EXISTS idx_founders_company_id
    ON founders(company_id);

CREATE TABLE IF NOT EXISTS sources (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    entity_type TEXT NOT NULL CHECK (entity_type IN ('company', 'founder')),
    entity_id INTEGER NOT NULL,
    source_url TEXT NOT NULL,
    source_type TEXT NOT NULL,
    retrieved_at TEXT NOT NULL,
    extraction_method TEXT NOT NULL,
    confidence REAL NOT NULL CHECK (confidence >= 0.0 AND confidence <= 1.0),
    supporting_text TEXT,
    UNIQUE(entity_type, entity_id, source_url, source_type, extraction_method)
);

CREATE INDEX IF NOT EXISTS idx_sources_entity
    ON sources(entity_type, entity_id);

CREATE TABLE IF NOT EXISTS pipeline_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    sources_used TEXT NOT NULL,
    yc_total_retrieved INTEGER NOT NULL DEFAULT 0,
    non_yc_total_retrieved INTEGER NOT NULL DEFAULT 0,
    non_india_south_asia_excluded INTEGER NOT NULL DEFAULT 0,
    non_india_excluded INTEGER NOT NULL DEFAULT 0,
    duplicates_removed INTEGER NOT NULL DEFAULT 0,
    companies_enriched INTEGER NOT NULL DEFAULT 0,
    companies_enrichment_failed INTEGER NOT NULL DEFAULT 0,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS contacts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    founder_id INTEGER NOT NULL REFERENCES founders(id) ON DELETE CASCADE,
    email TEXT NOT NULL,
    discovery_method TEXT NOT NULL CHECK (
        discovery_method IN (
            'OFFICIAL_WEBSITE',
            'PUBLIC_FOUNDER_PROFILE',
            'PUBLIC_DOCUMENT',
            'INFERRED_PATTERN',
            'MANUAL_ENTRY'
        )
    ),
    source_url TEXT,
    verification_status TEXT NOT NULL CHECK (
        verification_status IN (
            'PUBLICLY_CONFIRMED',
            'DOMAIN_VALID',
            'INFERRED',
            'CATCH_ALL',
            'UNKNOWN',
            'INVALID'
        )
    ),
    syntax_status TEXT NOT NULL CHECK (syntax_status IN ('VALID', 'INVALID')),
    domain_status TEXT NOT NULL CHECK (domain_status IN ('VALID', 'INVALID', 'UNKNOWN')),
    mx_status TEXT NOT NULL CHECK (mx_status IN ('VALID', 'NO_MX', 'UNKNOWN')),
    evidence TEXT NOT NULL,
    confidence REAL NOT NULL CHECK (confidence >= 0.0 AND confidence <= 1.0),
    last_checked TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(founder_id, email)
);

CREATE INDEX IF NOT EXISTS idx_contacts_founder_id
    ON contacts(founder_id);

CREATE INDEX IF NOT EXISTS idx_contacts_verification_status
    ON contacts(verification_status);

CREATE TABLE IF NOT EXISTS contact_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    elapsed_seconds REAL NOT NULL DEFAULT 0.0,
    companies_processed INTEGER NOT NULL DEFAULT 0,
    founders_processed INTEGER NOT NULL DEFAULT 0,
    pages_fetched INTEGER NOT NULL DEFAULT 0,
    dns_domains_checked INTEGER NOT NULL DEFAULT 0,
    external_api_spend_usd REAL NOT NULL DEFAULT 0.0,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS user_profiles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name TEXT NOT NULL,
    user_email TEXT,
    source_type TEXT NOT NULL CHECK (source_type IN ('PDF_UPLOAD', 'MANUAL_PROFILE')),
    source_filename TEXT,
    raw_extracted_text TEXT NOT NULL,
    professional_summary TEXT NOT NULL,
    previous_organizations TEXT,
    technical_skills TEXT,
    domain_expertise TEXT,
    industry_interests TEXT,
    geographic_preferences TEXT,
    career_objectives TEXT NOT NULL,
    extraction_provider TEXT NOT NULL,
    is_llm_extracted INTEGER NOT NULL DEFAULT 0,
    fallback_reason TEXT,
    review_status TEXT NOT NULL CHECK (review_status IN ('PENDING_REVIEW', 'REVIEWED')),
    reviewed_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS profile_education (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_id INTEGER NOT NULL REFERENCES user_profiles(id) ON DELETE CASCADE,
    degree TEXT NOT NULL,
    institution TEXT NOT NULL,
    year_or_period TEXT NOT NULL,
    evidence_quote TEXT
);

CREATE INDEX IF NOT EXISTS idx_profile_education_pid ON profile_education(profile_id);

CREATE TABLE IF NOT EXISTS profile_work_experience (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_id INTEGER NOT NULL REFERENCES user_profiles(id) ON DELETE CASCADE,
    role TEXT NOT NULL,
    organization TEXT NOT NULL,
    duration TEXT NOT NULL,
    highlights TEXT,
    evidence_quote TEXT
);

CREATE INDEX IF NOT EXISTS idx_profile_work_pid ON profile_work_experience(profile_id);

CREATE TABLE IF NOT EXISTS profile_projects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_id INTEGER NOT NULL REFERENCES user_profiles(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    description TEXT NOT NULL,
    technologies TEXT,
    evidence_quote TEXT
);

CREATE INDEX IF NOT EXISTS idx_profile_projects_pid ON profile_projects(profile_id);

CREATE TABLE IF NOT EXISTS profile_achievements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_id INTEGER NOT NULL REFERENCES user_profiles(id) ON DELETE CASCADE,
    achievement TEXT NOT NULL,
    evidence_quote TEXT
);

CREATE INDEX IF NOT EXISTS idx_profile_achievements_pid ON profile_achievements(profile_id);

CREATE TABLE IF NOT EXISTS profile_inferred_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_id INTEGER NOT NULL REFERENCES user_profiles(id) ON DELETE CASCADE,
    category TEXT NOT NULL CHECK (category IN ('skill', 'interest', 'domain')),
    value TEXT NOT NULL,
    basis TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_profile_inferred_pid ON profile_inferred_items(profile_id);

CREATE TABLE IF NOT EXISTS email_drafts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_profile_id INTEGER NOT NULL REFERENCES user_profiles(id) ON DELETE CASCADE,
    founder_id INTEGER NOT NULL REFERENCES founders(id) ON DELETE CASCADE,
    contact_id INTEGER REFERENCES contacts(id) ON DELETE SET NULL,
    outreach_objective TEXT NOT NULL,
    tone TEXT NOT NULL DEFAULT 'concise_professional',
    subject TEXT NOT NULL,
    body TEXT NOT NULL,
    personalization_points_json TEXT NOT NULL,
    evidence_references_json TEXT NOT NULL,
    claims_requiring_confirmation_json TEXT NOT NULL,
    unsupported_claim_warnings_json TEXT NOT NULL,
    quality_assessment_json TEXT NOT NULL,
    generation_provider TEXT NOT NULL,
    is_llm_generated INTEGER NOT NULL DEFAULT 0,
    fallback_reason TEXT,
    status TEXT NOT NULL DEFAULT 'DRAFT' CHECK (
        status IN ('DRAFT', 'REVIEWED', 'TEST_SENT', 'REPLIED', 'INTERVIEW', 'CLOSED')
    ),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_email_drafts_profile ON email_drafts(user_profile_id);
CREATE INDEX IF NOT EXISTS idx_email_drafts_founder ON email_drafts(founder_id);

CREATE TABLE IF NOT EXISTS outreach (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    founder_id INTEGER NOT NULL REFERENCES founders(id) ON DELETE CASCADE,
    contact_id INTEGER REFERENCES contacts(id) ON DELETE SET NULL,
    draft_id INTEGER REFERENCES email_drafts(id) ON DELETE SET NULL,
    user_profile_id INTEGER REFERENCES user_profiles(id) ON DELETE SET NULL,
    subject TEXT NOT NULL,
    body TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'DRAFT' CHECK (
        status IN (
            'DRAFT',
            'READY_FOR_REVIEW',
            'TEST_SENT',
            'FAILED',
            'REPLIED',
            'FOLLOW_UP_NEEDED',
            'CLOSED'
        )
    ),
    test_recipient_email TEXT,
    last_send_mode TEXT,
    last_send_note TEXT,
    created_at TEXT NOT NULL,
    sent_at TEXT,
    last_updated_at TEXT NOT NULL,
    notes TEXT
);

CREATE INDEX IF NOT EXISTS idx_outreach_founder ON outreach(founder_id);
CREATE INDEX IF NOT EXISTS idx_outreach_status ON outreach(status);

CREATE TABLE IF NOT EXISTS outreach_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    outreach_id INTEGER NOT NULL REFERENCES outreach(id) ON DELETE CASCADE,
    event_type TEXT NOT NULL,
    detail TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_outreach_events_oid ON outreach_events(outreach_id);
"""


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def get_db_path(db_path: str | Path | None = None) -> Path:
    """Resolve database path from argument, environment variable, or default."""
    if db_path is not None:
        return Path(db_path)
    env_path = os.environ.get("FOUNDERREACH_DB_PATH")
    return Path(env_path) if env_path else DEFAULT_DB_PATH


def connect(db_path: str | Path | None = None) -> sqlite3.Connection:
    """Open a SQLite connection with Row factory and foreign keys enabled."""
    path = get_db_path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


@contextmanager
def get_connection(db_path: str | Path | None = None) -> Iterator[sqlite3.Connection]:
    """Context manager yielding an initialized SQLite connection."""
    conn = connect(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: str | Path | None = None) -> Path:
    """Create database tables and indexes idempotently."""
    path = get_db_path(db_path)
    with get_connection(path) as conn:
        conn.executescript(SCHEMA_SQL)
    return path


def find_existing_company(
    conn: sqlite3.Connection,
    normalized_name: str,
    domain: str | None,
    primary_source_url: str | None = None,
) -> sqlite3.Row | None:
    """Find an existing company by domain, primary source URL, or normalized name."""
    if domain:
        row = conn.execute(
            "SELECT * FROM companies WHERE domain = ? LIMIT 1",
            (domain,),
        ).fetchone()
        if row:
            return row

    if primary_source_url:
        row = conn.execute(
            "SELECT * FROM companies WHERE primary_source_url = ? LIMIT 1",
            (primary_source_url,),
        ).fetchone()
        if row:
            return row

    return conn.execute(
        "SELECT * FROM companies WHERE normalized_name = ? LIMIT 1",
        (normalized_name,),
    ).fetchone()


def upsert_company(
    conn: sqlite3.Connection,
    record: dict[str, Any],
) -> tuple[int, bool]:
    """Insert or update a company record idempotently.

    Returns (company_id, is_duplicate_or_existing).
    """
    now = utc_now_iso()
    existing = find_existing_company(
        conn,
        normalized_name=record["normalized_name"],
        domain=record.get("domain"),
        primary_source_url=record.get("primary_source_url"),
    )

    if existing is None:
        cur = conn.execute(
            """
            INSERT INTO companies (
                name, normalized_name, website, domain, description, industry,
                batch, headquarters, country, india_classification,
                india_classification_reason, active_status, primary_source_url,
                source_origin, enriched_at, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                record["name"],
                record["normalized_name"],
                record.get("website"),
                record.get("domain"),
                record.get("description"),
                record.get("industry"),
                record.get("batch"),
                record.get("headquarters"),
                record.get("country"),
                record["india_classification"],
                record["india_classification_reason"],
                record.get("active_status"),
                record["primary_source_url"],
                record["source_origin"],
                record.get("enriched_at"),
                now,
                now,
            ),
        )
        return int(cur.lastrowid), False

    # Merge non-null incoming fields without erasing richer existing fields
    candidate_domain = existing["domain"] or record.get("domain")
    if candidate_domain and candidate_domain != existing["domain"]:
        owner = conn.execute(
            "SELECT id FROM companies WHERE domain = ? AND id != ? LIMIT 1",
            (candidate_domain, existing["id"]),
        ).fetchone()
        if owner is not None:
            candidate_domain = existing["domain"]

    merged = {
        "name": record["name"] or existing["name"],
        "website": record.get("website") or existing["website"],
        "domain": candidate_domain,
        "description": _prefer_richer_text(existing["description"], record.get("description")),
        "industry": record.get("industry") or existing["industry"],
        "batch": existing["batch"] or record.get("batch"),
        "headquarters": record.get("headquarters") or existing["headquarters"],
        "country": record.get("country") or existing["country"],
        "india_classification": _prefer_classification(
            existing["india_classification"], record["india_classification"]
        ),
        "india_classification_reason": (
            record["india_classification_reason"]
            if _classification_rank(record["india_classification"])
            >= _classification_rank(existing["india_classification"])
            else existing["india_classification_reason"]
        ),
        "active_status": record.get("active_status") or existing["active_status"],
        "enriched_at": record.get("enriched_at") or existing["enriched_at"],
    }

    conn.execute(
        """
        UPDATE companies
        SET name = ?, website = ?, domain = ?, description = ?, industry = ?,
            batch = ?, headquarters = ?, country = ?, india_classification = ?,
            india_classification_reason = ?, active_status = ?, enriched_at = ?,
            updated_at = ?
        WHERE id = ?
        """,
        (
            merged["name"],
            merged["website"],
            merged["domain"],
            merged["description"],
            merged["industry"],
            merged["batch"],
            merged["headquarters"],
            merged["country"],
            merged["india_classification"],
            merged["india_classification_reason"],
            merged["active_status"],
            merged["enriched_at"],
            now,
            existing["id"],
        ),
    )
    return int(existing["id"]), True


def upsert_founder(
    conn: sqlite3.Connection,
    record: dict[str, Any],
) -> tuple[int, bool]:
    """Insert or update a founder record idempotently within a company.

    Returns (founder_id, was_existing).
    """
    now = utc_now_iso()
    existing = conn.execute(
        "SELECT * FROM founders WHERE company_id = ? AND normalized_name = ? LIMIT 1",
        (record["company_id"], record["normalized_name"]),
    ).fetchone()

    if existing is None:
        cur = conn.execute(
            """
            INSERT INTO founders (
                company_id, full_name, normalized_name, current_role, biography,
                education, previous_employers, skills, linkedin_url,
                profile_source_url, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                record["company_id"],
                record["full_name"],
                record["normalized_name"],
                record.get("current_role"),
                record.get("biography"),
                record.get("education"),
                record.get("previous_employers"),
                record.get("skills"),
                record.get("linkedin_url"),
                record["profile_source_url"],
                now,
                now,
            ),
        )
        return int(cur.lastrowid), False

    conn.execute(
        """
        UPDATE founders
        SET full_name = ?,
            current_role = ?,
            biography = ?,
            education = ?,
            previous_employers = ?,
            skills = ?,
            linkedin_url = ?,
            profile_source_url = ?,
            updated_at = ?
        WHERE id = ?
        """,
        (
            record["full_name"] or existing["full_name"],
            record.get("current_role") or existing["current_role"],
            _prefer_richer_text(existing["biography"], record.get("biography")),
            _merge_delimited(existing["education"], record.get("education")),
            _merge_delimited(existing["previous_employers"], record.get("previous_employers")),
            _merge_delimited(existing["skills"], record.get("skills")),
            record.get("linkedin_url") or existing["linkedin_url"],
            existing["profile_source_url"] or record["profile_source_url"],
            now,
            existing["id"],
        ),
    )
    return int(existing["id"]), True


def record_source(
    conn: sqlite3.Connection,
    *,
    entity_type: str,
    entity_id: int,
    source_url: str,
    source_type: str,
    extraction_method: str,
    confidence: float,
    supporting_text: str | None = None,
    retrieved_at: str | None = None,
) -> int:
    """Insert or update a provenance source record idempotently."""
    ts = retrieved_at or utc_now_iso()
    cleaned_support = supporting_text[:1000] if supporting_text else None
    conn.execute(
        """
        INSERT INTO sources (
            entity_type, entity_id, source_url, source_type, retrieved_at,
            extraction_method, confidence, supporting_text
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(entity_type, entity_id, source_url, source_type, extraction_method)
        DO UPDATE SET
            retrieved_at = excluded.retrieved_at,
            confidence = MAX(sources.confidence, excluded.confidence),
            supporting_text = COALESCE(excluded.supporting_text, sources.supporting_text)
        """,
        (
            entity_type,
            entity_id,
            source_url,
            source_type,
            ts,
            extraction_method,
            max(0.0, min(1.0, float(confidence))),
            cleaned_support,
        ),
    )
    row = conn.execute(
        """
        SELECT id FROM sources
        WHERE entity_type = ? AND entity_id = ? AND source_url = ?
          AND source_type = ? AND extraction_method = ?
        """,
        (entity_type, entity_id, source_url, source_type, extraction_method),
    ).fetchone()
    return int(row["id"])


def _prefer_richer_text(existing: str | None, incoming: str | None) -> str | None:
    if not existing:
        return incoming
    if not incoming:
        return existing
    return incoming if len(incoming.strip()) > len(existing.strip()) else existing


def _classification_rank(classification: str) -> int:
    ranks = {
        "ambiguous": 1,
        "indian_founded_foreign_hq": 2,
        "india_operating_presence": 3,
        "india_hq": 4,
    }
    return ranks.get(classification, 0)


def _prefer_classification(existing: str, incoming: str) -> str:
    return incoming if _classification_rank(incoming) > _classification_rank(existing) else existing


def _merge_delimited(existing: str | None, incoming: str | None, sep: str = "; ") -> str | None:
    items: list[str] = []
    seen: set[str] = set()
    for raw in (existing, incoming):
        if not raw:
            continue
        for part in raw.split(";"):
            cleaned = part.strip()
            if cleaned and cleaned.lower() not in seen:
                seen.add(cleaned.lower())
                items.append(cleaned)
    return sep.join(items) if items else None


DISCOVERY_METHOD_PRIORITY = {
    "INFERRED_PATTERN": 1,
    "MANUAL_ENTRY": 2,
    "PUBLIC_DOCUMENT": 3,
    "OFFICIAL_WEBSITE": 4,
    "PUBLIC_FOUNDER_PROFILE": 5,
}

VERIFICATION_STATUS_PRIORITY = {
    "INVALID": 0,
    "UNKNOWN": 1,
    "INFERRED": 2,
    "CATCH_ALL": 3,
    "DOMAIN_VALID": 4,
    "PUBLICLY_CONFIRMED": 5,
}


def upsert_contact(
    conn: sqlite3.Connection,
    record: dict[str, Any],
) -> tuple[int, bool]:
    """Insert or update a founder contact candidate idempotently.

    Preserves higher-evidence discovery methods (e.g., never downgrades a
    PUBLICLY_CONFIRMED contact to INFERRED_PATTERN on re-run).
    Returns (contact_id, existed).
    """
    now = utc_now_iso()
    email_norm = record["email"].strip().lower()
    existing = conn.execute(
        "SELECT * FROM contacts WHERE founder_id = ? AND email = ? LIMIT 1",
        (record["founder_id"], email_norm),
    ).fetchone()

    if existing is None:
        cur = conn.execute(
            """
            INSERT INTO contacts (
                founder_id, email, discovery_method, source_url,
                verification_status, syntax_status, domain_status, mx_status,
                evidence, confidence, last_checked, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                record["founder_id"],
                email_norm,
                record["discovery_method"],
                record.get("source_url"),
                record["verification_status"],
                record["syntax_status"],
                record["domain_status"],
                record["mx_status"],
                record["evidence"],
                max(0.0, min(1.0, float(record["confidence"]))),
                record.get("last_checked") or now,
                now,
            ),
        )
        return int(cur.lastrowid), False

    # Keep stronger discovery/verification provenance if existing is stronger
    existing_method_rank = DISCOVERY_METHOD_PRIORITY.get(existing["discovery_method"], 0)
    incoming_method_rank = DISCOVERY_METHOD_PRIORITY.get(record["discovery_method"], 0)
    use_incoming_provenance = incoming_method_rank >= existing_method_rank

    # Always refresh technical validation checks unless incoming is strictly weaker on same valid email
    existing_status_rank = VERIFICATION_STATUS_PRIORITY.get(existing["verification_status"], 0)
    incoming_status_rank = VERIFICATION_STATUS_PRIORITY.get(record["verification_status"], 0)

    if record["verification_status"] == "INVALID":
        final_status = "INVALID"
    elif existing["verification_status"] == "PUBLICLY_CONFIRMED" and not use_incoming_provenance:
        final_status = "PUBLICLY_CONFIRMED"
    elif incoming_status_rank >= existing_status_rank or use_incoming_provenance:
        final_status = record["verification_status"]
    else:
        final_status = existing["verification_status"]

    final_method = record["discovery_method"] if use_incoming_provenance else existing["discovery_method"]
    final_source_url = (
        record.get("source_url") if use_incoming_provenance else existing["source_url"]
    ) or existing["source_url"] or record.get("source_url")
    final_evidence = record["evidence"] if use_incoming_provenance else existing["evidence"]
    final_confidence = (
        max(0.0, min(1.0, float(record["confidence"])))
        if use_incoming_provenance
        else max(float(existing["confidence"]), float(record["confidence"]))
    )

    conn.execute(
        """
        UPDATE contacts
        SET discovery_method = ?,
            source_url = ?,
            verification_status = ?,
            syntax_status = ?,
            domain_status = ?,
            mx_status = ?,
            evidence = ?,
            confidence = ?,
            last_checked = ?
        WHERE id = ?
        """,
        (
            final_method,
            final_source_url,
            final_status,
            record["syntax_status"],
            record["domain_status"],
            record["mx_status"],
            final_evidence,
            final_confidence,
            record.get("last_checked") or now,
            existing["id"],
        ),
    )
    return int(existing["id"]), True
