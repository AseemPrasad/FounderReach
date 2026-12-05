"""End-to-end acceptance test covering the full Prompt 8 user journey on real sourced data.

Flow verified without developer intervention:
  1. Upload PDF CV (PyMuPDF)
  2. Review, correct, and save profile
  3. Discover ranked founders (search & filters)
  4. Inspect founder match & source provenance
  5. Inspect contact discovery & verification evidence
  6. Generate evidence-grounded cold email (Groq or clearly labelled fallback)
  7. Edit, re-verify, and save draft
  8. Save to outreach tracker, preview, verify founder address is blocked, test-send to own address
  9. Update manual tracking status & confirm live Overview + Data/Sources metrics reflect real changes
"""

from __future__ import annotations

import asyncio
import shutil
from pathlib import Path

import fitz
import httpx

from backend.api.app import create_app
from backend.llm.provider import GroqProvider
from backend.outreach.sender import SmtpConfig
from tests.test_outreach import FakeSmtpServer


def _create_sample_cv_pdf() -> bytes:
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    text = (
        "Rohan Kulkarni\n"
        "rohan.test@example.com | Bengaluru, India\n\n"
        "Professional Summary\n"
        "Backend engineer building Python APIs, distributed systems, and UPI payments services.\n\n"
        "Education\n"
        "B.Tech in Computer Science, IIT Bombay | 2020 - 2024\n\n"
        "Work Experience\n"
        "Software Engineer Intern | Razorpay | May 2023 - Jul 2023\n"
        "- Built Python and FastAPI UPI reconciliation pipelines handling 1M daily events.\n\n"
        "Projects\n"
        "PayTrace: Real-time UPI settlement anomaly detection API built with Python and Kafka.\n\n"
        "Technical Skills\n"
        "Python, FastAPI, PostgreSQL, Kafka, Docker, AWS, SQL\n\n"
        "Interests\n"
        "Fintech, Payments, AI Infrastructure\n"
    )
    page.insert_textbox(fitz.Rect(50, 50, 545, 792), text, fontsize=11, fontname="helv")
    raw = doc.tobytes()
    doc.close()
    return raw


def test_full_end_to_end_user_workflow_on_real_sourced_db(tmp_path: Path) -> None:
    src_db = Path("data/founderreach.db")
    assert src_db.exists(), "Production sourced DB data/founderreach.db must exist before E2E test."
    test_db = tmp_path / "e2e_founderreach.db"
    shutil.copy2(src_db, test_db)

    fake_smtp = FakeSmtpServer()
    smtp_cfg = SmtpConfig(
        safe_test_recipient="my.self.test@example.com",
        host="smtp.test.local",
        port=587,
        username="my.self.test@example.com",
        password="test-password-never-leaked",
        use_tls=True,
        from_email="my.self.test@example.com",
    )
    app = create_app(
        db_path=test_db,
        groq_provider=GroqProvider(api_key="", model="openai/gpt-oss-20b"),
        smtp_config=smtp_cfg,
        smtp_factory=lambda h, p, t: fake_smtp,
    )

    async def _run() -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            # 0. Overview & Data/Sources return live sourced counts
            ov0 = (await client.get("/api/overview")).json()
            assert ov0["metrics"]["companies_total"] >= 200
            assert ov0["metrics"]["founders_identified"] >= 100
            assert ov0["metrics"]["publicly_confirmed_contacts"] >= 1

            ds = (await client.get("/api/data-sources")).json()
            assert ds["ingestion"]["total_companies"] == ov0["metrics"]["companies_total"]
            assert ds["data_quality"]["integrity"]["duplicate_domains"] == 0

            # 1. Upload PDF CV
            up = await client.post(
                "/api/profiles/extract-pdf",
                files={"file": ("rohan_cv.pdf", _create_sample_cv_pdf(), "application/pdf")},
                data={
                    "user_email": "my.self.test@example.com",
                    "industry_interests": "Fintech, Payments",
                    "geographic_preferences": "Bengaluru",
                    "career_objectives": "Join an Indian fintech startup in Bengaluru as a backend engineer.",
                },
            )
            assert up.status_code == 200
            draft_prof = up.json()
            profile_id = draft_prof["id"]
            assert draft_prof["review_status"] == "PENDING_REVIEW"

            # 2. Review & save profile
            prof_body = draft_prof["profile"]
            prof_body["technical_skills"] = list(
                dict.fromkeys(prof_body["technical_skills"] + ["Distributed Systems"])
            )
            rev = await client.put(
                f"/api/profiles/{profile_id}",
                json={
                    "user_email": "my.self.test@example.com",
                    "profile": prof_body,
                    "confirm_reviewed": True,
                },
            )
            assert rev.status_code == 200
            assert rev.json()["review_status"] == "REVIEWED"

            # 3. Discover ranked founders (filter to publicly confirmed contacts too)
            disc = await client.get(
                f"/api/matches/{profile_id}",
                params={"only_public_email": "true", "limit": 20},
            )
            assert disc.status_code == 200
            matches = disc.json()["matches"]
            assert len(matches) >= 1
            top_founder_id = matches[0]["founder"]["id"]

            # 4 & 5. Inspect founder match + contact evidence + provenance
            detail = (await client.get(f"/api/matches/{profile_id}/founders/{top_founder_id}")).json()
            assert detail["rank"] >= 1
            assert len(detail["match"]["contacts"]) >= 1
            top_contact = detail["match"]["contacts"][0]
            assert top_contact["is_explicitly_published"] is True
            assert len(top_contact["checked_items"]) >= 3
            assert len(top_contact["unverified_items"]) >= 1
            assert len(detail["match"]["source_references"]) >= 1

            # 6. Generate grounded cold email
            gen = await client.post(
                "/api/emails/generate",
                json={
                    "user_profile_id": profile_id,
                    "founder_id": top_founder_id,
                    "outreach_objective": "Explore backend engineering roles on your payments team.",
                    "tone": "concise_professional",
                },
            )
            assert gen.status_code == 200
            email_draft = gen.json()
            draft_id = email_draft["id"]
            assert email_draft["status"] == "DRAFT"
            assert email_draft["quality_assessment"]["grounding_passed"] is True

            # 7. Edit & save draft
            edited = await client.put(
                f"/api/emails/{draft_id}",
                json={
                    "subject": f"{email_draft['subject']} (reviewed)",
                    "body": email_draft["body"],
                    "status": "REVIEWED",
                },
            )
            assert edited.status_code == 200
            assert edited.json()["status"] == "REVIEWED"

            # 8. Save to outreach tracker, preview, confirm founder address blocked, then test-send to self
            created_out = await client.post(
                "/api/outreach",
                json={"draft_id": draft_id, "status": "READY_FOR_REVIEW", "notes": "E2E verified"},
            )
            assert created_out.status_code == 200
            outreach_id = created_out.json()["id"]

            prev = await client.post(f"/api/outreach/{outreach_id}/preview")
            assert prev.status_code == 200
            assert prev.json()["preview"]["dispatch_state"] == "PREVIEW"

            # Backend MUST reject attempting to send to the real founder email
            blocked = await client.post(
                f"/api/outreach/{outreach_id}/test-send",
                json={"requested_recipient": top_contact["email"]},
            )
            assert blocked.status_code == 403
            assert blocked.json()["detail"]["error_code"] == "FOUNDER_ADDRESS_BLOCKED"
            assert len(fake_smtp.sent_calls) == 0

            # Valid test-send goes ONLY to my.self.test@example.com
            sent = await client.post(f"/api/outreach/{outreach_id}/test-send", json={})
            assert sent.status_code == 200
            assert sent.json()["dispatch_state"] == "TEST_SENT"
            assert sent.json()["test_recipient_email"] == "my.self.test@example.com"
            assert fake_smtp.sent_calls[0]["to_addrs"] == ["my.self.test@example.com"]

            # 9. Track status manually & confirm Overview metrics reflect live counts
            upd = await client.patch(
                f"/api/outreach/{outreach_id}",
                json={"status": "FOLLOW_UP_NEEDED", "notes": "Reviewed self-test copy in inbox"},
            )
            assert upd.status_code == 200
            assert upd.json()["status"] == "FOLLOW_UP_NEEDED"

            ov1 = (await client.get(f"/api/overview?profile_id={profile_id}")).json()
            assert ov1["profile_completion"]["review_status"] == "REVIEWED"
            assert ov1["metrics"]["matches_generated"] >= 100
            assert ov1["metrics"]["drafts_created"] >= 1
            assert ov1["metrics"]["outreach_records_total"] >= 1

    asyncio.run(_run())
