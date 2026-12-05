"""Repeatable CLI pipeline for Indian startup & founder data acquisition.

Usage:
    python -m backend.pipeline.ingest
    python -m backend.pipeline.ingest --max-yc-enrich 55 --db data/founderreach.db
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

from backend.db import (
    get_connection,
    init_db,
    record_source,
    upsert_company,
    upsert_founder,
    utc_now_iso,
)
from backend.pipeline.classifier import classify_company_india
from backend.pipeline.enrich import enrich_from_official_website
from backend.pipeline.http_client import PoliteHttpClient
from backend.pipeline.report import generate_acquisition_report
from backend.pipeline.sources_non_yc import fetch_non_yc_indian_startups
from backend.pipeline.sources_yc import (
    YC_OSS_ALL_URL,
    enrich_from_yc_page,
    fetch_yc_oss_feed,
    parse_yc_oss_records,
    select_yc_enrichment_candidates,
)


def run_ingestion_pipeline(
    *,
    db_path: str | Path | None = None,
    report_path: str | Path = Path("reports/data-acquisition-report.md"),
    max_yc_enrich: int = 55,
    include_non_yc: bool = True,
    enrich_websites: bool = True,
    use_cache: bool = True,
    yc_raw_records: list[dict[str, Any]] | None = None,
    non_yc_seeds: list[dict[str, str]] | None = None,
    client: PoliteHttpClient | None = None,
) -> dict[str, Any]:
    """Execute the full idempotent data acquisition, classification, and enrichment pipeline."""
    started_at = utc_now_iso()
    resolved_db = init_db(db_path)
    http_client = client or PoliteHttpClient(use_cache=use_cache)

    sources_used: list[str] = [YC_OSS_ALL_URL]
    if max_yc_enrich > 0:
        sources_used.append("https://www.ycombinator.com/companies/<slug>")
    if include_non_yc:
        sources_used.append("https://en.wikipedia.org/w/api.php (non-YC Indian startups)")
    if enrich_websites:
        sources_used.append("Official startup websites (robots.txt-checked)")

    # Step 1: Retrieve YC feed
    if yc_raw_records is None:
        raw_yc, yc_retrieved_at = fetch_yc_oss_feed(http_client)
    else:
        raw_yc = yc_raw_records
        yc_retrieved_at = utc_now_iso()

    # Step 2 & 3: Normalize and India-classify YC companies
    yc_candidates, yc_stats = parse_yc_oss_records(raw_yc)

    duplicates_removed = 0
    companies_enriched = 0
    enrichment_failed = 0
    non_yc_retrieved = 0

    with get_connection(resolved_db) as conn:
        # Step 4 & 5: Upsert all India-relevant YC companies with provenance
        yc_id_map: dict[str, int] = {}
        seen_batch_keys: set[str] = set()

        for cand in yc_candidates:
            dedup_token = cand.domain or cand.normalized_name
            is_in_batch_dup = dedup_token in seen_batch_keys
            seen_batch_keys.add(dedup_token)

            company_id, _ = upsert_company(
                conn,
                {
                    "name": cand.name,
                    "normalized_name": cand.normalized_name,
                    "website": cand.website,
                    "domain": cand.domain,
                    "description": cand.description,
                    "industry": cand.industry,
                    "batch": cand.batch,
                    "headquarters": cand.classification.headquarters,
                    "country": cand.classification.country,
                    "india_classification": cand.classification.classification,
                    "india_classification_reason": cand.classification.reason,
                    "active_status": cand.active_status,
                    "primary_source_url": cand.primary_source_url,
                    "source_origin": "yc_oss",
                    "enriched_at": None,
                },
            )
            if is_in_batch_dup:
                duplicates_removed += 1

            yc_id_map[cand.slug or cand.normalized_name] = company_id
            record_source(
                conn,
                entity_type="company",
                entity_id=company_id,
                source_url=YC_OSS_ALL_URL,
                source_type="yc_oss_api",
                retrieved_at=yc_retrieved_at,
                extraction_method="yc_oss_json",
                confidence=0.9,
                supporting_text=(
                    f"yc-oss record id={cand.raw.get('id')}, all_locations={cand.raw.get('all_locations')!r}, "
                    f"regions={cand.raw.get('regions')!r}, status={cand.active_status!r}"
                ),
            )

        # Step 6, 7 & 8: Enrich selected YC companies via official YC profile pages & official websites
        to_enrich = select_yc_enrichment_candidates(yc_candidates, max_yc_enrich)
        for cand in to_enrich:
            company_id = yc_id_map[cand.slug or cand.normalized_name]
            yc_page = enrich_from_yc_page(http_client, cand.primary_source_url)
            if yc_page is None:
                enrichment_failed += 1
                continue

            # Re-evaluate India classification with more precise YC page country/location
            refined_class = classify_company_india(
                all_locations=cand.raw.get("all_locations"),
                regions=cand.raw.get("regions") or [],
                explicit_country=yc_page.country,
                explicit_headquarters=yc_page.headquarters,
                description=yc_page.description or cand.description,
                website_domain=yc_page.domain or cand.domain,
            )
            effective_class = (
                refined_class
                if refined_class.classification != "non_india"
                else cand.classification
            )

            upsert_company(
                conn,
                {
                    "name": cand.name,
                    "normalized_name": cand.normalized_name,
                    "website": yc_page.website or cand.website,
                    "domain": yc_page.domain or cand.domain,
                    "description": yc_page.description or cand.description,
                    "industry": cand.industry,
                    "batch": cand.batch,
                    "headquarters": effective_class.headquarters or yc_page.headquarters,
                    "country": effective_class.country or yc_page.country,
                    "india_classification": effective_class.classification,
                    "india_classification_reason": effective_class.reason,
                    "active_status": yc_page.active_status or cand.active_status,
                    "primary_source_url": cand.primary_source_url,
                    "source_origin": "yc_oss",
                    "enriched_at": yc_page.retrieved_at,
                },
            )
            companies_enriched += 1

            record_source(
                conn,
                entity_type="company",
                entity_id=company_id,
                source_url=yc_page.source_url,
                source_type="yc_company_page",
                retrieved_at=yc_page.retrieved_at,
                extraction_method="yc_inertia_json",
                confidence=0.95,
                supporting_text=yc_page.supporting_text,
            )

            for founder in yc_page.founders:
                founder_id, _ = upsert_founder(
                    conn,
                    {**founder, "company_id": company_id},
                )
                record_source(
                    conn,
                    entity_type="founder",
                    entity_id=founder_id,
                    source_url=yc_page.source_url,
                    source_type="yc_company_page",
                    retrieved_at=yc_page.retrieved_at,
                    extraction_method="yc_inertia_json",
                    confidence=0.95,
                    supporting_text=(
                        f"{founder['full_name']} ({founder.get('current_role') or 'Founder'}) — "
                        f"{(founder.get('biography') or 'No bio listed on YC page')[:240]}"
                    ),
                )

            if enrich_websites:
                target_website = yc_page.website or cand.website
                if target_website:
                    web_enrichment, web_err = enrich_from_official_website(http_client, target_website)
                    if web_enrichment is not None:
                        record_source(
                            conn,
                            entity_type="company",
                            entity_id=company_id,
                            source_url=web_enrichment.final_url,
                            source_type="official_website",
                            retrieved_at=web_enrichment.retrieved_at,
                            extraction_method="html_meta_bs4",
                            confidence=0.85,
                            supporting_text=web_enrichment.supporting_text,
                        )
                        if not (yc_page.description or cand.description) and (
                            web_enrichment.jsonld_description or web_enrichment.meta_description
                        ):
                            conn.execute(
                                "UPDATE companies SET description = ?, updated_at = ? WHERE id = ?",
                                (
                                    web_enrichment.jsonld_description or web_enrichment.meta_description,
                                    utc_now_iso(),
                                    company_id,
                                ),
                            )
                    elif web_err:
                        enrichment_failed += 1

        # Step 9: Non-YC Indian startups expansion (Wikipedia MediaWiki API + official websites)
        if include_non_yc:
            non_yc_records, non_yc_retrieved = fetch_non_yc_indian_startups(
                http_client, seeds=non_yc_seeds
            )
            for rec in non_yc_records:
                dedup_token = rec.company.get("domain") or rec.company["normalized_name"]
                is_cross_source_dup = dedup_token in seen_batch_keys
                seen_batch_keys.add(dedup_token)
                company_id, _ = upsert_company(conn, rec.company)
                if is_cross_source_dup:
                    duplicates_removed += 1
                companies_enriched += 1

                for src in rec.sources:
                    record_source(
                        conn,
                        entity_type="company",
                        entity_id=company_id,
                        source_url=src["source_url"],
                        source_type=src["source_type"],
                        retrieved_at=src["retrieved_at"],
                        extraction_method=src["extraction_method"],
                        confidence=src["confidence"],
                        supporting_text=src.get("supporting_text"),
                    )

                for founder in rec.founders:
                    source_meta = founder.pop("_source_meta")
                    founder_id, _ = upsert_founder(
                        conn,
                        {**founder, "company_id": company_id},
                    )
                    record_source(
                        conn,
                        entity_type="founder",
                        entity_id=founder_id,
                        source_url=source_meta["source_url"],
                        source_type=source_meta["source_type"],
                        retrieved_at=source_meta["retrieved_at"],
                        extraction_method=source_meta["extraction_method"],
                        confidence=source_meta["confidence"],
                        supporting_text=source_meta["supporting_text"],
                    )

                if enrich_websites and rec.company.get("website"):
                    web_enrichment, web_err = enrich_from_official_website(
                        http_client, rec.company["website"]
                    )
                    if web_enrichment is not None:
                        record_source(
                            conn,
                            entity_type="company",
                            entity_id=company_id,
                            source_url=web_enrichment.final_url,
                            source_type="official_website",
                            retrieved_at=web_enrichment.retrieved_at,
                            extraction_method="html_meta_bs4",
                            confidence=0.85,
                            supporting_text=web_enrichment.supporting_text,
                        )
                        for jf in web_enrichment.jsonld_founders:
                            fid, _ = upsert_founder(conn, {**jf, "company_id": company_id})
                            record_source(
                                conn,
                                entity_type="founder",
                                entity_id=fid,
                                source_url=web_enrichment.final_url,
                                source_type="official_website",
                                retrieved_at=web_enrichment.retrieved_at,
                                extraction_method="html_json_ld",
                                confidence=0.85,
                                supporting_text=f"JSON-LD founder '{jf['full_name']}' on {web_enrichment.final_url}",
                            )
                    elif web_err:
                        enrichment_failed += 1

        finished_at = utc_now_iso()
        conn.execute(
            """
            INSERT INTO pipeline_runs (
                started_at, finished_at, sources_used, yc_total_retrieved,
                non_yc_total_retrieved, non_india_south_asia_excluded,
                non_india_excluded, duplicates_removed, companies_enriched,
                companies_enrichment_failed, notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                started_at,
                finished_at,
                "; ".join(sources_used),
                yc_stats["total_retrieved"],
                non_yc_retrieved,
                yc_stats["non_india_south_asia_excluded"],
                yc_stats["non_india_excluded"],
                duplicates_removed,
                companies_enriched,
                enrichment_failed,
                f"max_yc_enrich={max_yc_enrich}, include_non_yc={include_non_yc}, enrich_websites={enrich_websites}",
            ),
        )

    # Step 10: Generate report directly from live DB
    with get_connection(resolved_db) as conn:
        generated_report = generate_acquisition_report(conn, output_path=report_path)
        summary = {
            "db_path": str(resolved_db),
            "report_path": str(generated_report),
            "companies": conn.execute("SELECT COUNT(*) FROM companies").fetchone()[0],
            "founders": conn.execute("SELECT COUNT(*) FROM founders").fetchone()[0],
            "sources": conn.execute("SELECT COUNT(*) FROM sources").fetchone()[0],
            "duplicates_removed": duplicates_removed,
        }

    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="FounderReach Indian startup & founder data acquisition pipeline."
    )
    parser.add_argument(
        "--db",
        default=None,
        help="Path to SQLite database (defaults to FOUNDERREACH_DB_PATH or data/founderreach.db).",
    )
    parser.add_argument(
        "--report-path",
        default="reports/data-acquisition-report.md",
        help="Output path for generated Markdown data acquisition report.",
    )
    parser.add_argument(
        "--max-yc-enrich",
        type=int,
        default=55,
        help="Maximum number of YC India companies to enrich via YC profile pages & official websites.",
    )
    parser.add_argument(
        "--skip-non-yc",
        action="store_true",
        help="Skip non-YC Indian startup Wikipedia/website acquisition.",
    )
    parser.add_argument(
        "--skip-website-enrich",
        action="store_true",
        help="Skip fetching official startup websites during enrichment.",
    )
    parser.add_argument(
        "--no-cache",
        action="store_true",
        help="Disable local HTTP cache (data/cache) and re-fetch live pages.",
    )

    args = parser.parse_args(argv)
    summary = run_ingestion_pipeline(
        db_path=args.db,
        report_path=args.report_path,
        max_yc_enrich=args.max_yc_enrich,
        include_non_yc=not args.skip_non_yc,
        enrich_websites=not args.skip_website_enrich,
        use_cache=not args.no_cache,
    )
    print(
        f"Ingestion complete: {summary['companies']} companies, "
        f"{summary['founders']} founders, {summary['sources']} provenance sources "
        f"-> DB: {summary['db_path']} | Report: {summary['report_path']}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
