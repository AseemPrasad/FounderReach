"""Isolated fixture tests for FounderReach contact discovery, validation, and cost reporting.

Runs strictly against pytest tmp_path SQLite databases and stubbed HTTP/DNS clients so
production data in data/founderreach.db is untouched.
"""

from __future__ import annotations

from pathlib import Path

from backend.contacts.discovery import (
    email_matches_founder,
    extract_emails_and_links_from_html,
    generate_inferred_candidates,
)
from backend.contacts.validator import (
    DnsCheckResult,
    DnsValidator,
    classify_contact,
    format_contact_for_profile,
    identify_mx_provider,
    validate_syntax,
)
from backend.db import get_connection, init_db, upsert_company, upsert_founder
from backend.pipeline.contacts import run_contact_discovery_pipeline
from backend.pipeline.http_client import FetchResult


class StubHttpClient:
    def __init__(self, pages: dict[str, str]) -> None:
        self.pages = pages

    def get(self, url: str, *, retrieved_at_fn, check_robots: bool = True, timeout: float | None = None) -> FetchResult:
        if url in self.pages:
            return FetchResult(
                url=url,
                final_url=url,
                status_code=200,
                text=self.pages[url],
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


def _make_stub_dns(mapping: dict[str, DnsCheckResult]) -> DnsValidator:
    def lookup(domain: str) -> DnsCheckResult:
        return mapping.get(
            domain,
            DnsCheckResult(domain=domain, domain_status="INVALID", mx_status="NO_MX", error="NXDOMAIN"),
        )

    return DnsValidator(custom_lookup=lookup)


def test_stage_a_syntax_validation() -> None:
    assert validate_syntax("Harshil@Razorpay.com")[:3] == ("VALID", "harshil@razorpay.com", "razorpay.com")
    assert validate_syntax("mailto:founders@startup.in?subject=Hi")[:3] == (
        "VALID",
        "founders@startup.in",
        "startup.in",
    )
    assert validate_syntax("not-an-email")[0] == "INVALID"
    assert validate_syntax("two@@domain.com")[0] == "INVALID"
    assert validate_syntax("bad..dots@domain.com")[0] == "INVALID"
    assert validate_syntax("logo@2x.png")[0] == "INVALID"


def test_mx_provider_identification() -> None:
    assert identify_mx_provider(["aspmx.l.google.com"]) == "Google Workspace"
    assert identify_mx_provider(["acme-com.mail.protection.outlook.com"]) == "Microsoft 365"
    assert identify_mx_provider(["mx.zoho.in"]) == "Zoho Mail"
    assert identify_mx_provider([]) is None


def test_six_state_verification_taxonomy_and_honesty() -> None:
    dns_val = _make_stub_dns(
        {
            "startup.in": DnsCheckResult(
                domain="startup.in",
                domain_status="VALID",
                mx_status="VALID",
                mx_hosts=["aspmx.l.google.com"],
                mx_provider="Google Workspace",
            ),
            "dead-domain.in": DnsCheckResult(
                domain="dead-domain.in",
                domain_status="INVALID",
                mx_status="NO_MX",
                error="NXDOMAIN",
            ),
            "timeout.in": DnsCheckResult(
                domain="timeout.in",
                domain_status="UNKNOWN",
                mx_status="UNKNOWN",
                error="Timeout",
            ),
        }
    )

    # 1. PUBLICLY_CONFIRMED
    pub = classify_contact(
        raw_email="ananya@startup.in",
        discovery_method="OFFICIAL_WEBSITE",
        dns_validator=dns_val,
        source_detail="https://startup.in/team",
        is_personal_match=True,
    )
    assert pub.verification_status == "PUBLICLY_CONFIRMED"
    assert pub.mx_status == "VALID"
    assert pub.confidence >= 0.9

    # 2. INFERRED (MUST NEVER be PUBLICLY_CONFIRMED even when domain+MX are VALID)
    inf = classify_contact(
        raw_email="vikram@startup.in",
        discovery_method="INFERRED_PATTERN",
        dns_validator=dns_val,
        source_detail="Pattern derived from startup.in",
        pattern_label="first@domain",
    )
    assert inf.verification_status == "INFERRED"
    assert inf.domain_status == "VALID"
    assert inf.mx_status == "VALID"
    assert inf.confidence < 0.5
    assert "NOT published publicly" in inf.evidence

    # 3. DOMAIN_VALID (manual entry with valid DNS + MX, not publicly confirmed)
    dom = classify_contact(
        raw_email="ops@startup.in",
        discovery_method="MANUAL_ENTRY",
        dns_validator=dns_val,
        source_detail="User manual entry",
    )
    assert dom.verification_status == "DOMAIN_VALID"

    # 4. CATCH_ALL (when explicitly flagged)
    ca = classify_contact(
        raw_email="vikram@startup.in",
        discovery_method="INFERRED_PATTERN",
        dns_validator=dns_val,
        source_detail="Pattern",
        is_catch_all_known=True,
    )
    assert ca.verification_status == "CATCH_ALL"

    # 5. UNKNOWN (DNS timeout on inferred candidate)
    unk = classify_contact(
        raw_email="vikram@timeout.in",
        discovery_method="INFERRED_PATTERN",
        dns_validator=dns_val,
        source_detail="Pattern",
    )
    assert unk.verification_status == "UNKNOWN"

    # 6. INVALID (NXDOMAIN or bad syntax)
    inv_dom = classify_contact(
        raw_email="vikram@dead-domain.in",
        discovery_method="INFERRED_PATTERN",
        dns_validator=dns_val,
        source_detail="Pattern",
    )
    assert inv_dom.verification_status == "INVALID"
    inv_syn = classify_contact(
        raw_email="bad email",
        discovery_method="OFFICIAL_WEBSITE",
        dns_validator=dns_val,
        source_detail="Broken string",
    )
    assert inv_syn.verification_status == "INVALID"


def test_founder_profile_contact_presentation_model() -> None:
    pub_view = format_contact_for_profile(
        {
            "id": 1,
            "founder_id": 10,
            "email": "ananya@startup.in",
            "discovery_method": "OFFICIAL_WEBSITE",
            "source_url": "https://startup.in/team",
            "verification_status": "PUBLICLY_CONFIRMED",
            "syntax_status": "VALID",
            "domain_status": "VALID",
            "mx_status": "VALID",
            "evidence": "Explicitly published personal founder email",
            "confidence": 0.92,
            "last_checked": "2026-12-05T17:00:00+00:00",
        }
    )
    assert pub_view["is_explicitly_published"] is True
    assert pub_view["is_inferred"] is False
    assert pub_view["source_url"] == "https://startup.in/team"
    assert len(pub_view["checked_items"]) >= 4
    assert any("SMTP" in item for item in pub_view["unverified_items"])

    inf_view = format_contact_for_profile(
        {
            "id": 2,
            "founder_id": 11,
            "email": "vikram@startup.in",
            "discovery_method": "INFERRED_PATTERN",
            "source_url": "https://startup.in",
            "verification_status": "INFERRED",
            "syntax_status": "VALID",
            "domain_status": "VALID",
            "mx_status": "VALID",
            "evidence": "Inferred naming pattern",
            "confidence": 0.35,
            "last_checked": "2026-12-05T17:00:00+00:00",
        }
    )
    assert inf_view["is_explicitly_published"] is False
    assert inf_view["is_inferred"] is True
    assert any("NOT confirmed as published" in item for item in inf_view["unverified_items"])


def test_html_extraction_and_founder_matching() -> None:
    html = """
    <html><body>
      <a href="mailto:ananya@startup.in">Email Ananya</a>
      <a href="/contact">Contact Us</a>
      <a href="/press">Press</a>
      <a href="https://github.com/startup-hq">GitHub</a>
      <p>Reach us at founders@startup.in. Ignore noreply@startup.in and hash@sentry.io.</p>
      <script>const dummy = "bundle@startup.in";</script>
    </body></html>
    """
    emails, contact_urls, press_urls, gh = extract_emails_and_links_from_html(
        html,
        base_url="https://startup.in",
        company_domain="startup.in",
    )
    assert "ananya@startup.in" in emails
    assert "founders@startup.in" in emails
    assert "noreply@startup.in" not in emails
    assert "hash@sentry.io" not in emails
    assert "bundle@startup.in" not in emails  # script tags stripped
    assert "https://startup.in/contact" in contact_urls
    assert "https://startup.in/press" in press_urls
    assert gh == "https://github.com/startup-hq"

    assert email_matches_founder("ananya@startup.in", "Ananya Rao") is True
    assert email_matches_founder("ananya.rao@startup.in", "Ananya Rao") is True
    assert email_matches_founder("vikram@startup.in", "Ananya Rao") is False
    assert email_matches_founder("founders@startup.in", "Ananya Rao") is False
    assert generate_inferred_candidates("Vikram Mehta", "startup.in") == [
        ("vikram@startup.in", "first@domain"),
        ("vikram.mehta@startup.in", "first.last@domain"),
    ]


def test_end_to_end_contact_pipeline_idempotency_and_report(tmp_path: Path) -> None:
    db_file = tmp_path / "contacts_fixture.db"
    report_file = tmp_path / "cost_report.md"
    init_db(db_file)

    with get_connection(db_file) as conn:
        comp_id, _ = upsert_company(
            conn,
            {
                "name": "FixturePay",
                "normalized_name": "fixturepay",
                "website": "https://fixturepay.in",
                "domain": "fixturepay.in",
                "description": "Payments API",
                "industry": "Fintech",
                "batch": "Summer 2025",
                "headquarters": "Bengaluru, India",
                "country": "India",
                "india_classification": "india_hq",
                "india_classification_reason": "HQ in Bengaluru",
                "active_status": "Active",
                "primary_source_url": "https://www.ycombinator.com/companies/fixturepay",
                "source_origin": "yc_oss",
            },
        )
        upsert_founder(
            conn,
            {
                "company_id": comp_id,
                "full_name": "Ananya Rao",
                "normalized_name": "ananya rao",
                "current_role": "Founder/CEO",
                "biography": "Reach me at ananya@fixturepay.in for fintech partnerships.",
                "profile_source_url": "https://www.ycombinator.com/companies/fixturepay",
            },
        )
        upsert_founder(
            conn,
            {
                "company_id": comp_id,
                "full_name": "Vikram Mehta",
                "normalized_name": "vikram mehta",
                "current_role": "Founder/CTO",
                "biography": None,
                "profile_source_url": "https://www.ycombinator.com/companies/fixturepay",
            },
        )

    stub_http = StubHttpClient(
        {
            "https://fixturepay.in": "<html><body><a href='/contact'>Contact</a></body></html>",
            "https://fixturepay.in/contact": "<html><body>Email founders@fixturepay.in</body></html>",
        }
    )
    stub_dns = _make_stub_dns(
        {
            "fixturepay.in": DnsCheckResult(
                domain="fixturepay.in",
                domain_status="VALID",
                mx_status="VALID",
                mx_hosts=["aspmx.l.google.com"],
                mx_provider="Google Workspace",
            )
        }
    )

    first = run_contact_discovery_pipeline(
        db_path=db_file,
        report_path=report_file,
        client=stub_http,
        dns_validator=stub_dns,
        check_github=False,
    )
    # Ananya gets: founders@fixturepay.in (OFFICIAL_WEBSITE) + ananya@fixturepay.in (PUBLIC_FOUNDER_PROFILE) -> no inferred needed!
    # Vikram gets: founders@fixturepay.in (OFFICIAL_WEBSITE) + vikram@fixturepay.in + vikram.mehta@fixturepay.in (INFERRED)
    assert first["companies_processed"] == 1
    assert first["founders_processed"] == 2
    assert first["publicly_confirmed"] == 3
    assert first["inferred"] == 2
    assert first["total_contacts"] == 5
    assert report_file.exists()

    # Re-run to verify strict idempotency
    second = run_contact_discovery_pipeline(
        db_path=db_file,
        report_path=report_file,
        client=stub_http,
        dns_validator=stub_dns,
        check_github=False,
    )
    assert second["total_contacts"] == first["total_contacts"]
    assert second["publicly_confirmed"] == first["publicly_confirmed"]
    assert second["inferred"] == first["inferred"]

    report_text = report_file.read_text(encoding="utf-8")
    assert "external API spend was **$0.00**" in report_text
    assert "the entire operation is NOT zero-cost" in report_text
    assert "Domain & MX validation ≠ mailbox verification" in report_text
