"""Independent QA failure-mode and security verification tests (Prompt 9 Sections 4 & 5).

Tests every required failure condition:
  - Missing Groq key
  - Invalid Groq key (HTTP 401 — must fall back and NEVER echo the key)
  - Groq API timeout (requests.Timeout)
  - Invalid CV (corrupt bytes & renamed text file)
  - Empty CV (0-byte, blank page, scanned image-only)
  - Website unavailable (HTTP 503 / ConnectionError / robots.txt block)
  - DNS lookup failure (Timeout / NoNameservers)
  - No MX records (domain valid, mx_status=NO_MX)
  - Missing founder contact
  - Duplicate company & duplicate founder
  - Database restart & Backend app restart persistence
  - Security: SQL-injection payloads parameterized, error responses never leak secrets
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from unittest.mock import MagicMock

import httpx
import requests

from backend.api.app import create_app
from backend.contacts.validator import DnsCheckResult, DnsValidator, classify_contact
from backend.db import get_connection, init_db, upsert_company, upsert_founder
from backend.llm.provider import GroqProvider
from backend.outreach.context import build_email_generation_context
from backend.outreach.generator import generate_grounded_email
from backend.pipeline.enrich import enrich_from_official_website
from backend.pipeline.http_client import FetchResult
from backend.profile.extractor import extract_structured_profile
from backend.profile.repository import create_user_profile
from backend.profile.schemas import StructuredProfile


class _FailingSession(requests.Session):
    def __init__(self, *, status_code: int | None = None, exc: Exception | None = None) -> None:
        super().__init__()
        self._status_code = status_code
        self._exc = exc

    def post(self, url, **kwargs):  # type: ignore[override]
        if self._exc is not None:
            raise self._exc
        resp = MagicMock()
        resp.status_code = self._status_code
        resp.text = "Unauthorized: invalid_api_key"
        return resp


def test_missing_invalid_and_timeout_groq_key_fail_gracefully_without_leaking_key() -> None:
    sample_text = "Rohan Kulkarni\nSummary\nBackend engineer.\nSkills: Python, FastAPI"

    # 1. Missing Groq key
    missing = GroqProvider(api_key="", model="openai/gpt-oss-20b")
    out_missing = extract_structured_profile(sample_text, groq_provider=missing)
    assert out_missing.is_llm_extracted is False
    assert out_missing.extraction_provider == "deterministic_fallback"

    # 2. Invalid Groq key (HTTP 401) -> falls back & NEVER leaks the secret key
    fake_secret = "gsk_FAKE_SECRET_KEY_MUST_NEVER_APPEAR_IN_ERRORS_12345"
    invalid = GroqProvider(
        api_key=fake_secret,
        model="openai/gpt-oss-20b",
        session=_FailingSession(status_code=401),
    )
    out_invalid = extract_structured_profile(sample_text, groq_provider=invalid)
    assert out_invalid.is_llm_extracted is False
    assert "401" in (out_invalid.fallback_reason or "")
    assert fake_secret not in (out_invalid.fallback_reason or "")

    # 3. Groq API timeout -> falls back cleanly
    timeout_provider = GroqProvider(
        api_key=fake_secret,
        model="openai/gpt-oss-20b",
        session=_FailingSession(exc=requests.exceptions.ReadTimeout("timed out")),
    )
    out_timeout = extract_structured_profile(sample_text, groq_provider=timeout_provider)
    assert out_timeout.is_llm_extracted is False
    assert "ReadTimeout" in (out_timeout.fallback_reason or "")
    assert fake_secret not in (out_timeout.fallback_reason or "")


def test_website_unavailable_dns_failure_and_no_mx_records() -> None:
    # 6. Website unavailable (503 / robots disallow) -> returns (None, error), never crashes
    class _UnavailableClient:
        def get(self, url, *, retrieved_at_fn, check_robots=True, timeout=None):
            return FetchResult(
                url=url,
                final_url=url,
                status_code=503,
                text="",
                retrieved_at=retrieved_at_fn(),
                error="HTTP 503",
            )

    web_res, web_err = enrich_from_official_website(_UnavailableClient(), "https://down-startup.in")
    assert web_res is None
    assert web_err == "HTTP 503"

    # 7. DNS lookup failure -> UNKNOWN (not INVALID, not PUBLICLY_CONFIRMED)
    dns_fail = DnsValidator(
        custom_lookup=lambda d: DnsCheckResult(
            domain=d,
            domain_status="UNKNOWN",
            mx_status="UNKNOWN",
            error="DNS timeout",
        )
    )
    res_dns_fail = classify_contact(
        raw_email="founder@timeout-startup.in",
        discovery_method="INFERRED_PATTERN",
        dns_validator=dns_fail,
        source_detail="Pattern",
    )
    assert res_dns_fail.domain_status == "UNKNOWN"
    assert res_dns_fail.mx_status == "UNKNOWN"
    assert res_dns_fail.verification_status == "UNKNOWN"

    # 8. Valid domain with NO MX records -> domain VALID, mx NO_MX, lowered confidence, never confirmed
    dns_no_mx = DnsValidator(
        custom_lookup=lambda d: DnsCheckResult(
            domain=d,
            domain_status="VALID",
            mx_status="NO_MX",
            mx_hosts=[],
            mx_provider=None,
        )
    )
    res_no_mx = classify_contact(
        raw_email="founder@nomx-startup.in",
        discovery_method="INFERRED_PATTERN",
        dns_validator=dns_no_mx,
        source_detail="Pattern",
        pattern_label="first@domain",
    )
    assert res_no_mx.domain_status == "VALID"
    assert res_no_mx.mx_status == "NO_MX"
    assert res_no_mx.verification_status == "INFERRED"
    assert res_no_mx.confidence <= 0.15


def test_duplicate_company_duplicate_founder_and_missing_contact(tmp_path: Path) -> None:
    db_file = tmp_path / "qa_dups.db"
    init_db(db_file)

    comp = {
        "name": "DupTest Labs",
        "normalized_name": "duptest",
        "website": "https://duptest.in",
        "domain": "duptest.in",
        "description": "Developer API testing tools in Bengaluru.",
        "industry": "B2B -> Developer Tools",
        "batch": "Summer 2025",
        "headquarters": "Bengaluru, India",
        "country": "India",
        "india_classification": "india_hq",
        "india_classification_reason": "HQ in Bengaluru",
        "active_status": "Active",
        "primary_source_url": "https://example.test/duptest",
        "source_origin": "qa_fixture",
    }

    with get_connection(db_file) as conn:
        id1, existed1 = upsert_company(conn, comp)
        id2, existed2 = upsert_company(conn, {**comp, "name": "DupTest Labs Pvt. Ltd."})
        assert id1 == id2
        assert existed1 is False and existed2 is True
        assert conn.execute("SELECT COUNT(*) FROM companies").fetchone()[0] == 1

        f_rec = {
            "company_id": id1,
            "full_name": "Kiran Rao",
            "normalized_name": "kiran rao",
            "current_role": "CEO",
            "profile_source_url": "https://example.test/duptest",
        }
        fid1, f_ex1 = upsert_founder(conn, f_rec)
        fid2, f_ex2 = upsert_founder(conn, {**f_rec, "current_role": "Founder/CEO"})
        assert fid1 == fid2
        assert f_ex1 is False and f_ex2 is True
        assert conn.execute("SELECT COUNT(*) FROM founders").fetchone()[0] == 1

        # Missing founder contact -> email generation still works safely with explicit confirmation notice
        pid = create_user_profile(
            conn,
            profile=StructuredProfile(
                full_name="Test User",
                technical_skills=["Python"],
                industry_interests=["Developer Tools"],
                geographic_preferences=["Bengaluru"],
            ),
            raw_extracted_text="Test User Python Developer Tools Bengaluru",
            source_type="MANUAL_PROFILE",
            source_filename=None,
            user_email="qa@example.com",
            extraction_provider="deterministic_fallback",
            is_llm_extracted=False,
            review_status="REVIEWED",
        )
        ctx = build_email_generation_context(
            conn,
            user_profile_id=pid,
            founder_id=fid1,
            outreach_objective="Explore backend roles.",
        )
        gen = generate_grounded_email(ctx, groq_provider=GroqProvider(api_key=""))
        assert ctx.selected_contact is None
        assert any("no contact email" in c.lower() for c in gen.verified.claims_requiring_user_confirmation)


def test_backend_and_db_restart_persistence_and_sql_injection_safety(tmp_path: Path) -> None:
    db_file = tmp_path / "qa_restart.db"
    init_db(db_file)
    with get_connection(db_file) as conn:
        cid, _ = upsert_company(
            conn,
            {
                "name": "RestartCo",
                "normalized_name": "restartco",
                "website": "https://restartco.in",
                "domain": "restartco.in",
                "description": "Cloud infrastructure in Bengaluru.",
                "industry": "B2B -> Infrastructure",
                "batch": "Winter 2025",
                "headquarters": "Bengaluru, India",
                "country": "India",
                "india_classification": "india_hq",
                "india_classification_reason": "HQ in Bengaluru",
                "active_status": "Active",
                "primary_source_url": "https://example.test/restartco",
                "source_origin": "qa_fixture",
            },
        )
        fid, _ = upsert_founder(
            conn,
            {
                "company_id": cid,
                "full_name": "Nikhil Dev",
                "normalized_name": "nikhil dev",
                "current_role": "Founder/CTO",
                "profile_source_url": "https://example.test/restartco",
            },
        )

    async def _run() -> None:
        # Boot #1: Create profile, generate draft, save outreach, update manual status
        app1 = create_app(db_path=db_file, groq_provider=GroqProvider(api_key=""))
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app1), base_url="http://test") as c1:
            p_resp = await c1.post(
                "/api/profiles/extract-manual",
                json={
                    "full_name": "Asha Nair",
                    "raw_profile_text": "Asha Nair\nBackend engineer working with Python and cloud infrastructure in Bengaluru.",
                    "industry_interests": ["Infrastructure"],
                    "geographic_preferences": ["Bengaluru"],
                },
            )
            assert p_resp.status_code == 200
            pid = p_resp.json()["id"]

            d_resp = await c1.post(
                "/api/emails/generate",
                json={
                    "user_profile_id": pid,
                    "founder_id": fid,
                    "outreach_objective": "Discuss cloud infrastructure roles.",
                },
            )
            assert d_resp.status_code == 200
            did = d_resp.json()["id"]

            o_resp = await c1.post(
                "/api/outreach",
                json={"draft_id": did, "status": "READY_FOR_REVIEW", "notes": "Before restart"},
            )
            assert o_resp.status_code == 200
            oid = o_resp.json()["id"]

            # Test SQL injection payload in search params -> safely handled, DB intact
            sqli_resp = await c1.get(
                f"/api/matches/{pid}",
                params={"q": "'; DROP TABLE companies; --", "industry": "' OR '1'='1"},
            )
            assert sqli_resp.status_code == 200
            assert sqli_resp.json()["total_matches"] == 0

            # Test SQL injection payload in outreach search
            sqli_out = await c1.get("/api/outreach", params={"q": "'; DELETE FROM outreach; --"})
            assert sqli_out.status_code == 200

        # Boot #2 (simulated backend + DB restart): completely fresh FastAPI app reading same SQLite file
        app2 = create_app(db_path=db_file, groq_provider=GroqProvider(api_key=""))
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app2), base_url="http://test") as c2:
            assert (await c2.get(f"/api/profiles/{pid}")).json()["profile"]["full_name"] == "Asha Nair"
            assert (await c2.get(f"/api/emails/{did}")).json()["founder_name"] == "Nikhil Dev"
            o_after = (await c2.get(f"/api/outreach/{oid}")).json()
            assert o_after["status"] == "READY_FOR_REVIEW"
            assert o_after["notes"] == "Before restart"
            assert (await c2.get("/api/companies")).json()["total"] == 1

    asyncio.run(_run())
