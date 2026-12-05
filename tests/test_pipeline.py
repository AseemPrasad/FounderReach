"""Isolated fixture-based tests for the FounderReach data acquisition pipeline.

All tests run against pytest's tmp_path SQLite databases and local HTML/JSON fixtures
so test data is strictly separated from production-sourced records in data/founderreach.db.
"""

from __future__ import annotations

import json
from pathlib import Path

from backend.db import get_connection, init_db
from backend.pipeline.bio_parser import extract_bio_facts
from backend.pipeline.classifier import classify_company_india
from backend.pipeline.enrich import parse_company_website_html
from backend.pipeline.http_client import FetchResult
from backend.pipeline.ingest import run_ingestion_pipeline
from backend.pipeline.normalize import (
    extract_domain,
    normalize_company_name,
    normalize_country,
    normalize_linkedin_url,
    normalize_url,
)
from backend.pipeline.quality import run_quality_audit
from backend.pipeline.sources_non_yc import parse_wikipedia_company_html
from backend.pipeline.sources_yc import parse_yc_company_html

FIXTURES_DIR = Path(__file__).parent / "fixtures"


class StubHttpClient:
    """Offline HTTP client returning fixture responses for deterministic tests."""

    def __init__(self, responses: dict[str, str]) -> None:
        self.responses = responses

    def get(self, url: str, *, retrieved_at_fn, check_robots: bool = True, timeout: float | None = None) -> FetchResult:
        if url in self.responses:
            return FetchResult(
                url=url,
                final_url=url,
                status_code=200,
                text=self.responses[url],
                retrieved_at=retrieved_at_fn(),
            )
        return FetchResult(
            url=url,
            final_url=url,
            status_code=404,
            text="",
            retrieved_at=retrieved_at_fn(),
            error="HTTP 404",
        )


def test_normalization_and_validation() -> None:
    assert normalize_url("https://www.Razorpay.com/") == "https://www.razorpay.com"
    assert normalize_url("fixturepay.in") == "https://fixturepay.in"
    assert normalize_url("mailto:hi@example.com") is None
    assert normalize_url("not a url") is None

    assert extract_domain("https://www.clear.in/about") == "clear.in"
    assert extract_domain("https://linkedin.com/company/foo") is None
    assert extract_domain("https://lnkd.in/abc123") is None
    assert extract_domain("https://github.com/org", allow_non_company=True) == "github.com"

    assert normalize_company_name("FixturePay Inc.") == "fixturepay"
    assert normalize_company_name("FixturePay Technologies Pvt. Ltd.") == "fixturepay"
    assert normalize_country("IN") == "India"
    assert normalize_country("USA") == "United States"
    assert normalize_linkedin_url("https://www.linkedin.com/in/someone/") == "https://www.linkedin.com/in/someone"
    assert normalize_linkedin_url("https://twitter.com/someone") is None


def test_india_geographic_classification_rules() -> None:
    # 1. India HQ
    res_hq = classify_company_india(
        all_locations="Bengaluru, KA, India; Remote",
        regions=["India", "South Asia", "Remote"],
    )
    assert res_hq.classification == "india_hq"
    assert res_hq.country == "India"

    # 2. Foreign HQ + India operating presence
    res_ops = classify_company_india(
        all_locations="New York City, NY, USA; New Delhi, DL, India",
        regions=["United States of America", "India", "South Asia"],
    )
    assert res_ops.classification == "india_operating_presence"
    assert res_ops.country == "United States"

    # 3. Indian-founded, foreign HQ
    res_founded = classify_company_india(
        explicit_headquarters="San Francisco, CA, USA",
        founded_in_india=True,
        founded_in_india_evidence="Founded in Bengaluru, India",
    )
    assert res_founded.classification == "indian_founded_foreign_hq"
    assert res_founded.country == "United States"

    # 4. Ambiguous
    res_ambig = classify_company_india(
        all_locations="Remote",
        regions=["India", "Remote"],
    )
    assert res_ambig.classification == "ambiguous"

    # 5. Non-India South Asia MUST be excluded
    res_pk = classify_company_india(
        all_locations="Lahore, Punjab, Pakistan",
        regions=["Pakistan", "South Asia"],
    )
    assert res_pk.classification == "non_india"
    assert res_pk.is_non_india_south_asia is True

    # 6. Indianapolis / Indiana substring trap MUST be excluded
    res_indy = classify_company_india(
        all_locations="Indianapolis, IN, USA",
        regions=["United States of America"],
        description="Built in Indianapolis, Indiana.",
    )
    assert res_indy.classification == "non_india"
    assert res_indy.is_non_india_south_asia is False


def test_conservative_bio_parser() -> None:
    facts = extract_bio_facts(
        "Previously built ML systems at Flipkart and ex-Google. BTech from IIT Bombay. Focused on Python and distributed systems.",
        current_company_name="FixturePay",
    )
    assert facts.education is not None and "IIT Bombay" in facts.education
    assert facts.previous_employers is not None
    assert "Flipkart" in facts.previous_employers
    assert "Google" in facts.previous_employers
    assert facts.skills is not None and "Machine Learning" in facts.skills

    # Missing/empty bio must yield None rather than guessed values
    empty = extract_bio_facts(None, current_company_name="FixturePay")
    assert empty.education is None
    assert empty.previous_employers is None
    assert empty.skills is None

    # Regression: lowercase "be" must NOT match B.E. degree; current company suffix must be excluded;
    # substring education/employer duplicates must collapse.
    reg = extract_bio_facts(
        "He wanted to be a founder at Zoho; previously worked at IBM Research after Princeton University.",
        current_company_name="Zoho Corporation",
    )
    assert reg.education == "Princeton University"
    assert reg.previous_employers == "IBM Research"


def test_yc_and_wikipedia_and_website_parsers() -> None:
    yc_html = (FIXTURES_DIR / "yc_company_page.html").read_text(encoding="utf-8")
    enriched = parse_yc_company_html(
        yc_html,
        source_url="https://www.ycombinator.com/companies/fixturepay",
        retrieved_at="2026-12-05T12:00:00+00:00",
    )
    assert enriched is not None
    assert enriched.country == "India"
    assert len(enriched.founders) == 2
    assert enriched.founders[0]["full_name"] == "Ananya Rao"
    assert "IIT Bombay" in (enriched.founders[0]["education"] or "")
    assert enriched.founders[1]["education"] is None  # null bio stays None

    wiki_html = (FIXTURES_DIR / "wiki_company_page.html").read_text(encoding="utf-8")
    wiki_parsed = parse_wikipedia_company_html(
        wiki_html,
        seed_name="ExampleApiCo",
        seed_website="https://example-api-fixture.com",
        wiki_url="https://en.wikipedia.org/wiki/ExampleApiCo",
        retrieved_at="2026-12-05T12:00:00+00:00",
    )
    assert wiki_parsed["founded_in_india"] is True
    assert len(wiki_parsed["founder_entries"]) == 2
    assert wiki_parsed["headquarters"] == "San Francisco, California, United States"

    site_html = (
        '<html><head><title>FixturePay</title>'
        '<meta name="description" content="API-first payments platform for Indian SMEs.">'
        '<script type="application/ld+json">'
        '{"@type":"Organization","name":"FixturePay","founder":{"@type":"Person","name":"Ananya Rao"}}'
        "</script></head><body></body></html>"
    )
    site_info = parse_company_website_html(
        site_html,
        source_url="https://fixturepay.in",
        final_url="https://fixturepay.in",
        retrieved_at="2026-12-05T12:00:00+00:00",
    )
    assert site_info.meta_description == "API-first payments platform for Indian SMEs."
    assert len(site_info.jsonld_founders) == 1


def test_end_to_end_pipeline_idempotency_and_quality(tmp_path: Path) -> None:
    db_file = tmp_path / "fixture_test.db"
    report_file = tmp_path / "fixture_report.md"
    raw_yc = json.loads((FIXTURES_DIR / "yc_sample.json").read_text(encoding="utf-8"))
    yc_html = (FIXTURES_DIR / "yc_company_page.html").read_text(encoding="utf-8")

    stub_client = StubHttpClient(
        {
            "https://www.ycombinator.com/companies/fixturepay": yc_html,
            "https://fixturepay.in": "<html><head><title>FixturePay</title><meta name='description' content='Payments infrastructure built in Bengaluru for Indian SMEs.'></head></html>",
        }
    )

    first = run_ingestion_pipeline(
        db_path=db_file,
        report_path=report_file,
        max_yc_enrich=10,
        include_non_yc=False,
        enrich_websites=True,
        yc_raw_records=raw_yc,
        client=stub_client,
    )

    # 6 raw -> 2 excluded (Pakistan + Indianapolis), 1 duplicate merged (FixturePay Inc.) -> 3 unique companies
    assert first["companies"] == 3
    assert first["founders"] == 2
    assert first["duplicates_removed"] == 1
    assert report_file.exists()

    # Run a SECOND time against the same DB -> must be strictly idempotent
    second = run_ingestion_pipeline(
        db_path=db_file,
        report_path=report_file,
        max_yc_enrich=10,
        include_non_yc=False,
        enrich_websites=True,
        yc_raw_records=raw_yc,
        client=stub_client,
    )
    assert second["companies"] == first["companies"]
    assert second["founders"] == first["founders"]
    assert second["sources"] == first["sources"]

    # Audit DB integrity
    init_db(db_file)
    with get_connection(db_file) as conn:
        audit = run_quality_audit(conn)
        assert audit["classification_counts"] == {
            "india_hq": 1,
            "india_operating_presence": 1,
            "ambiguous": 1,
        }
        assert audit["integrity"]["duplicate_domains"] == 0
        assert audit["integrity"]["duplicate_founders"] == 0
        assert audit["integrity"]["orphan_founders"] == 0
        assert audit["integrity"]["companies_without_sources"] == 0
        assert audit["integrity"]["founders_without_sources"] == 0
        assert audit["latest_run"]["non_india_south_asia_excluded"] == 1

    report_text = report_file.read_text(encoding="utf-8")
    assert "Total companies stored in database" in report_text
    assert "| **Total companies stored in database** | **3** |" in report_text
