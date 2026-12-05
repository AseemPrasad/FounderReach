"""Dynamic Markdown report generator for `reports/data-acquisition-report.md`.

All metrics are queried directly from the SQLite database—zero hardcoded numbers.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from backend.db import utc_now_iso
from backend.pipeline.quality import run_quality_audit


def _pct(part: int, total: int) -> str:
    if total <= 0:
        return "0.0%"
    return f"{(part / total) * 100:.1f}%"


def generate_acquisition_report(
    conn: sqlite3.Connection,
    output_path: str | Path = Path("reports/data-acquisition-report.md"),
) -> Path:
    """Query actual SQLite tables and write a factual data acquisition report."""
    audit = run_quality_audit(conn)
    run = audit["latest_run"] or {}
    total_companies = audit["total_companies"]
    total_founders = audit["total_founders"]
    total_sources = audit["total_sources"]
    classes = audit["classification_counts"]

    india_hq = classes.get("india_hq", 0)
    india_presence = classes.get("india_operating_presence", 0)
    indian_founded_foreign = classes.get("indian_founded_foreign_hq", 0)
    ambiguous = classes.get("ambiguous", 0)

    yc_retrieved = run.get("yc_total_retrieved", 0)
    non_yc_retrieved = run.get("non_yc_total_retrieved", 0)
    total_retrieved = yc_retrieved + non_yc_retrieved
    non_india_sa_excluded = run.get("non_india_south_asia_excluded", 0)
    non_india_excluded = run.get("non_india_excluded", 0)
    duplicates_removed = run.get("duplicates_removed", 0)
    enrichment_failed = run.get("companies_enrichment_failed", 0)

    sample_rows = conn.execute(
        """
        SELECT c.name, c.india_classification, c.headquarters, c.country,
               c.batch, c.domain, c.source_origin,
               COUNT(f.id) AS founder_count
        FROM companies c
        LEFT JOIN founders f ON f.company_id = c.id
        GROUP BY c.id
        ORDER BY founder_count DESC, c.enriched_at DESC, c.name ASC
        LIMIT 15
        """
    ).fetchall()

    ambiguous_rows = conn.execute(
        """
        SELECT name, headquarters, country, india_classification_reason, primary_source_url
        FROM companies
        WHERE india_classification = 'ambiguous'
        ORDER BY name ASC
        LIMIT 10
        """
    ).fetchall()

    foreign_hq_rows = conn.execute(
        """
        SELECT name, india_classification, headquarters, country, india_classification_reason
        FROM companies
        WHERE india_classification IN ('india_operating_presence', 'indian_founded_foreign_hq')
        ORDER BY india_classification, name ASC
        LIMIT 15
        """
    ).fetchall()

    lines: list[str] = [
        "# FounderReach — Data Acquisition Report",
        "",
        f"> **Generated at (UTC):** `{utc_now_iso()}`  ",
        f"> **Latest pipeline run:** `{run.get('started_at', 'N/A')}` → `{run.get('finished_at', 'N/A')}`  ",
        "> **Reporting guarantee:** Every figure in this document is queried directly from the SQLite database (`companies`, `founders`, `sources`, `pipeline_runs`).",
        "",
        "## 1. Sources Used",
        "",
        f"- **Configured pipeline sources:** `{run.get('sources_used', 'N/A')}`",
        "- **Provenance records stored in `sources` table:**",
    ]
    for stype, cnt in audit["source_type_counts"].items():
        lines.append(f"  - `{stype}`: **{cnt}** provenance rows")

    lines.extend(
        [
            "",
            "## 2. Acquisition & Classification Summary",
            "",
            "| Metric | Count |",
            "| :--- | ---: |",
            f"| Total raw company records retrieved (YC feed + non-YC seeds) | {total_retrieved} |",
            f"| — Retrieved from `yc-oss` (`all.json`) | {yc_retrieved} |",
            f"| — Retrieved from non-YC Indian startup public sources | {non_yc_retrieved} |",
            f"| Non-India companies excluded total | {non_india_excluded} |",
            f"| — Excluded non-India South Asia (Pakistan, Bangladesh, Nepal, etc.) | {non_india_sa_excluded} |",
            f"| Duplicate company records deduplicated/merged | {duplicates_removed} |",
            f"| **Total companies stored in database** | **{total_companies}** |",
            f"| — Classified as `india_hq` (India-based headquarters) | {india_hq} ({_pct(india_hq, total_companies)}) |",
            f"| — Classified as `india_operating_presence` (Foreign HQ + India office) | {india_presence} ({_pct(india_presence, total_companies)}) |",
            f"| — Classified as `indian_founded_foreign_hq` (Indian-founded, foreign HQ) | {indian_founded_foreign} ({_pct(indian_founded_foreign, total_companies)}) |",
            f"| — Classified as `ambiguous` (Unclear / conflicting location) | {ambiguous} ({_pct(ambiguous, total_companies)}) |",
            f"| Companies successfully enriched (YC page / Wikipedia / official website) | {audit['companies_enriched']} ({_pct(audit['companies_enriched'], total_companies)}) |",
            f"| Official website enrichment failures / blocked / unreachable | {enrichment_failed} |",
            f"| Companies with >= 1 identified founder | {audit['companies_with_founders']} ({_pct(audit['companies_with_founders'], total_companies)}) |",
            f"| **Total founders identified** | **{total_founders}** |",
            f"| **Total provenance rows in `sources`** | **{total_sources}** |",
            "",
            "### Companies by Source Origin",
            "",
            "| Source Origin | Companies |",
            "| :--- | ---: |",
        ]
    )
    for origin, cnt in audit["origin_counts"].items():
        lines.append(f"| `{origin}` | {cnt} |")

    lines.extend(
        [
            "",
            "## 3. Data Quality & Integrity Checks",
            "",
            "| Check | Violations | Status |",
            "| :--- | ---: | :--- |",
        ]
    )
    integrity = audit["integrity"]
    for label, key in [
        ("Duplicate normalized domains in `companies`", "duplicate_domains"),
        ("Duplicate normalized names in `companies`", "duplicate_company_names"),
        ("Duplicate `(company_id, normalized_name)` in `founders`", "duplicate_founders"),
        ("Orphan founders (broken `company_id` FK)", "orphan_founders"),
        ("Companies missing source provenance", "companies_without_sources"),
        ("Founders missing source provenance", "founders_without_sources"),
        ("Invalid company website URLs", "invalid_websites"),
        ("Invalid company domains", "invalid_domains"),
        ("Invalid founder LinkedIn URLs", "invalid_linkedin"),
    ]:
        val = integrity[key]
        status = "PASS" if val == 0 else "WARN"
        lines.append(f"| {label} | {val} | {status} |")

    lines.extend(
        [
            "",
            "## 4. Missing-Data Statistics",
            "",
            "Missing fields are intentionally left `NULL` rather than filled via LLM guesswork.",
            "",
            f"### `companies` Missing Fields (out of {total_companies} rows)",
            "",
            "| Field | Missing Count | Missing % | Populated % |",
            "| :--- | ---: | ---: | ---: |",
        ]
    )
    for field, miss in audit["company_missing"].items():
        pop = total_companies - miss
        lines.append(
            f"| `{field}` | {miss} | {_pct(miss, total_companies)} | {_pct(pop, total_companies)} |"
        )

    lines.extend(
        [
            "",
            f"### `founders` Missing Fields (out of {total_founders} rows)",
            "",
            "| Field | Missing Count | Missing % | Populated % |",
            "| :--- | ---: | ---: | ---: |",
        ]
    )
    for field, miss in audit["founder_missing"].items():
        pop = total_founders - miss
        lines.append(
            f"| `{field}` | {miss} | {_pct(miss, total_founders)} | {_pct(pop, total_founders)} |"
        )

    if foreign_hq_rows:
        lines.extend(
            [
                "",
                "## 5. Non-India-HQ Categories (Operating Presence & Indian-Founded Foreign HQ)",
                "",
                "| Company | Classification | Headquarters | Country | Reason |",
                "| :--- | :--- | :--- | :--- | :--- |",
            ]
        )
        for row in foreign_hq_rows:
            reason = (row["india_classification_reason"] or "").replace("|", "/")
            lines.append(
                f"| {row['name']} | `{row['india_classification']}` | {row['headquarters'] or '—'} | "
                f"{row['country'] or '—'} | {reason} |"
            )

    lines.extend(
        [
            "",
            "## 6. Ambiguous Location Records",
            "",
        ]
    )
    if ambiguous_rows:
        lines.extend(
            [
                "| Company | Headquarters | Country | Reason |",
                "| :--- | :--- | :--- | :--- |",
            ]
        )
        for row in ambiguous_rows:
            reason = (row["india_classification_reason"] or "").replace("|", "/")
            lines.append(
                f"| {row['name']} | {row['headquarters'] or '—'} | {row['country'] or '—'} | {reason} |"
            )
    else:
        lines.append("No companies are currently classified as `ambiguous` in this database snapshot.")

    lines.extend(
        [
            "",
            "## 7. Sample Enriched Companies & Founder Counts",
            "",
            "| Company | Classification | Headquarters | Batch | Domain | Origin | Founders |",
            "| :--- | :--- | :--- | :--- | :--- | :--- | ---: |",
        ]
    )
    for row in sample_rows:
        lines.append(
            f"| {row['name']} | `{row['india_classification']}` | {row['headquarters'] or '—'} | "
            f"{row['batch'] or 'Non-YC'} | `{row['domain'] or '—'}` | `{row['source_origin']}` | {row['founder_count']} |"
        )

    lines.extend(
        [
            "",
            "## 8. Known Source Limitations",
            "",
            "1. **YC directory enrichment budget:** All India-relevant YC companies from `yc-oss/all.json` are ingested into `companies`, while individual YC company page & official website fetches are bounded by `--max-yc-enrich` to stay polite and fast. Unenriched older/inactive YC rows therefore have `0` founder rows until enriched.",
            "2. **Older YC founder biographies:** Many older YC batches (e.g., 2012–2019) have `founder_bio: null` on their public YC profile page, so `education`, `previous_employers`, and `skills` remain `NULL` unless stated explicitly in the retrieved public text.",
            "3. **Deterministic bio extraction recall vs. precision:** `bio_parser.py` uses conservative pattern matching so it never hallucinates degrees, employers, or skills. Unusual university or startup names written without explicit phrasing may be left blank (`NULL`) rather than guessed.",
            "4. **Non-YC coverage scope:** Non-YC Indian startups are sourced from a curated seed list enriched via the public Wikipedia MediaWiki API and official websites. Startups without Wikipedia articles or machine-readable website metadata require additional public sources.",
            "5. **Website reachability & `robots.txt`:** Some startup domains are inactive, redirect behind bot protection (HTTP 403/429), or disallow automated crawlers in `robots.txt`; these are respected and logged as enrichment failures rather than bypassed.",
            "6. **LinkedIn URL availability:** Public YC pages frequently expose founder LinkedIn URLs, whereas Wikipedia company infoboxes do not; founder LinkedIn profiles are never scraped directly.",
            "",
        ]
    )

    out_path = Path(output_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines), encoding="utf-8")
    return out_path
