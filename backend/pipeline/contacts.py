"""Repeatable CLI pipeline for founder contact discovery, validation, and cost analysis.

Usage:
    python -m backend.pipeline.contacts
    python -m backend.pipeline.contacts --db data/founderreach.db --report-path reports/contact-discovery-cost-report.md
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path
from typing import Any

from backend.contacts.discovery import build_founder_contacts, discover_company_public_emails
from backend.contacts.report import generate_contact_cost_report
from backend.contacts.validator import DnsValidator
from backend.db import get_connection, init_db, upsert_contact, utc_now_iso
from backend.pipeline.http_client import PoliteHttpClient


def run_contact_discovery_pipeline(
    *,
    db_path: str | Path | None = None,
    report_path: str | Path = Path("reports/contact-discovery-cost-report.md"),
    max_subpages: int = 3,
    check_github: bool = True,
    use_cache: bool = True,
    client: PoliteHttpClient | None = None,
    dns_validator: DnsValidator | None = None,
) -> dict[str, Any]:
    """Discover, validate, and store founder contacts idempotently for all companies with founders."""
    started_at = utc_now_iso()
    t0 = time.monotonic()

    resolved_db = init_db(db_path)
    http_client = client or PoliteHttpClient(use_cache=use_cache, timeout=10.0, max_retries=2)
    dns_val = dns_validator or DnsValidator()

    companies_processed = 0
    founders_processed = 0
    pages_fetched = 0
    contacts_upserted = 0

    with get_connection(resolved_db) as conn:
        company_rows = conn.execute(
            """
            SELECT DISTINCT c.*
            FROM companies c
            JOIN founders f ON f.company_id = c.id
            ORDER BY c.id ASC
            """
        ).fetchall()

        for comp_row in company_rows:
            company = dict(comp_row)
            founder_rows = conn.execute(
                "SELECT * FROM founders WHERE company_id = ? ORDER BY id ASC",
                (company["id"],),
            ).fetchall()
            founders = [dict(r) for r in founder_rows]
            if not founders:
                continue

            companies_processed += 1
            founders_processed += len(founders)

            public_emails, fetched = discover_company_public_emails(
                company=company,
                founders=founders,
                client=http_client,
                max_subpages=max_subpages,
                check_github=check_github,
            )
            pages_fetched += fetched

            checked_at = utc_now_iso()
            contact_records = build_founder_contacts(
                company=company,
                founders=founders,
                public_emails=public_emails,
                dns_validator=dns_val,
                checked_at=checked_at,
            )
            for rec in contact_records:
                upsert_contact(conn, rec)
                contacts_upserted += 1

        elapsed = round(time.monotonic() - t0, 2)
        finished_at = utc_now_iso()
        conn.execute(
            """
            INSERT INTO contact_runs (
                started_at, finished_at, elapsed_seconds, companies_processed,
                founders_processed, pages_fetched, dns_domains_checked,
                external_api_spend_usd, notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                started_at,
                finished_at,
                elapsed,
                companies_processed,
                founders_processed,
                pages_fetched,
                dns_val.domains_checked_count,
                0.0,
                f"max_subpages={max_subpages}, check_github={check_github}, use_cache={use_cache}",
            ),
        )

    with get_connection(resolved_db) as conn:
        generated_report = generate_contact_cost_report(conn, output_path=report_path)
        total_contacts = conn.execute("SELECT COUNT(*) FROM contacts").fetchone()[0]
        public_confirmed = conn.execute(
            "SELECT COUNT(*) FROM contacts WHERE verification_status = 'PUBLICLY_CONFIRMED'"
        ).fetchone()[0]
        inferred = conn.execute(
            "SELECT COUNT(*) FROM contacts WHERE verification_status = 'INFERRED'"
        ).fetchone()[0]
        invalid = conn.execute(
            "SELECT COUNT(*) FROM contacts WHERE verification_status = 'INVALID'"
        ).fetchone()[0]

    return {
        "db_path": str(resolved_db),
        "report_path": str(generated_report),
        "companies_processed": companies_processed,
        "founders_processed": founders_processed,
        "total_contacts": total_contacts,
        "publicly_confirmed": public_confirmed,
        "inferred": inferred,
        "invalid": invalid,
        "dns_domains_checked": dns_val.domains_checked_count,
        "elapsed_seconds": elapsed,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="FounderReach contact discovery, validation, and cost analysis pipeline."
    )
    parser.add_argument(
        "--db",
        default=None,
        help="Path to SQLite database (defaults to FOUNDERREACH_DB_PATH or data/founderreach.db).",
    )
    parser.add_argument(
        "--report-path",
        default="reports/contact-discovery-cost-report.md",
        help="Output path for generated cost analysis Markdown report.",
    )
    parser.add_argument(
        "--max-subpages",
        type=int,
        default=3,
        help="Maximum official contact/about/team subpages checked per company.",
    )
    parser.add_argument(
        "--skip-github",
        action="store_true",
        help="Skip public GitHub organization email checks.",
    )
    parser.add_argument(
        "--no-cache",
        action="store_true",
        help="Disable local HTTP cache (data/cache).",
    )

    args = parser.parse_args(argv)
    summary = run_contact_discovery_pipeline(
        db_path=args.db,
        report_path=args.report_path,
        max_subpages=args.max_subpages,
        check_github=not args.skip_github,
        use_cache=not args.no_cache,
    )
    print(
        f"Contact discovery complete: {summary['companies_processed']} companies, "
        f"{summary['founders_processed']} founders -> {summary['total_contacts']} contacts "
        f"({summary['publicly_confirmed']} PUBLICLY_CONFIRMED, {summary['inferred']} INFERRED, "
        f"{summary['invalid']} INVALID; {summary['dns_domains_checked']} DNS domains checked in "
        f"{summary['elapsed_seconds']}s) | Report: {summary['report_path']}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
