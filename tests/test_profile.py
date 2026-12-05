"""Tests for PyMuPDF CV extraction, Groq + deterministic fallback, and profile review/reopen API.

Covers:
- Normal single-page PDF CVs
- Multi-page PDFs with repeated headers/footers, page numbers, and formatting noise
- Scanned / image-only PDFs (explicitly rejected with clear limitation explanation)
- Empty PDFs (blank pages) and 0-byte uploads
- Malformed / corrupt PDF files
- Groq openai/gpt-oss-20b structured JSON validation + honest deterministic fallback
- Full API workflow: upload CV -> see raw text & structured fields -> edit/correct -> save -> reopen later
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import fitz  # PyMuPDF
import httpx
import pytest

from backend.api.app import create_app
from backend.llm.provider import GroqProvider, LlmJsonResponse
from backend.profile.extractor import extract_structured_profile
from backend.profile.pdf_extractor import PdfExtractionError, extract_text_from_pdf_bytes


def _build_text_pdf(pages: list[str]) -> bytes:
    """Create a real multi-page PDF with selectable text in memory using PyMuPDF."""
    doc = fitz.open()
    for page_text in pages:
        page = doc.new_page(width=595, height=842)
        rect = fitz.Rect(50, 50, 545, 792)
        page.insert_textbox(rect, page_text, fontsize=11, fontname="helv")
    data = doc.tobytes()
    doc.close()
    return data


def _build_scanned_image_only_pdf() -> bytes:
    """Create a real PDF containing only an embedded raster image and zero text layer."""
    doc = fitz.open()
    page = doc.new_page(width=400, height=400)
    # Create a tiny solid RGB pixmap in memory and embed it onto the page
    pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 120, 120), False)
    pix.clear_with(200)
    page.insert_image(fitz.Rect(40, 40, 240, 240), pixmap=pix)
    data = doc.tobytes()
    doc.close()
    return data


def _build_blank_pdf() -> bytes:
    """Create a real PDF with a blank page and no text or images."""
    doc = fitz.open()
    doc.new_page(width=595, height=842)
    data = doc.tobytes()
    doc.close()
    return data


class StubGroqProvider(GroqProvider):
    """Offline stub for testing Groq success and error/schema-failure fallback paths."""

    def __init__(self, response: LlmJsonResponse) -> None:
        super().__init__(api_key="test-stub-key", model="openai/gpt-oss-20b")
        self._response = response

    def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.1,
        max_tokens: int = 2200,
    ) -> LlmJsonResponse:
        return self._response


SAMPLE_CV_TEXT = """Rohan Kulkarni
rohan.kulkarni@example.com | Bengaluru, India | github.com/rohank

Professional Summary
Backend and applied AI engineer building Python APIs, distributed systems, and fintech data pipelines.

Education
B.Tech in Computer Science, IIT Bombay | 2020 - 2024

Work Experience
Software Engineer Intern | Razorpay | May 2023 - Jul 2023
- Built low-latency UPI reconciliation pipelines using Python, FastAPI, and PostgreSQL.
- Reduced batch reconciliation latency by 38% across 1.2M daily transactions.

Projects
PayTrace: Real-time anomaly detector for merchant settlements using Python, Kafka, and scikit-learn.

Technical Skills
Python, FastAPI, PostgreSQL, Docker, AWS, PyTorch, SQL, Git

Achievements
- Winner, Smart India Hackathon 2023 for real-time fintech fraud detection.

Interests
Fintech, Developer Tools, Applied AI
"""


def test_normal_pdf_extraction_and_deterministic_structuring() -> None:
    pdf_bytes = _build_text_pdf([SAMPLE_CV_TEXT])
    extracted = extract_text_from_pdf_bytes(pdf_bytes, filename="rohan_cv.pdf")

    assert extracted.page_count == 1
    assert "Rohan Kulkarni" in extracted.text
    assert "IIT Bombay" in extracted.text
    assert "Razorpay" in extracted.text

    unconfigured_groq = GroqProvider(api_key="", model="openai/gpt-oss-20b")
    outcome = extract_structured_profile(
        extracted.text,
        groq_provider=unconfigured_groq,
        career_objectives="Join an early-stage Indian fintech or AI infrastructure startup as a backend engineer.",
    )

    assert outcome.is_llm_extracted is False
    assert outcome.extraction_provider == "deterministic_fallback"
    assert outcome.fallback_reason is not None

    prof = outcome.profile
    assert prof.full_name == "Rohan Kulkarni"
    assert "Backend and applied AI engineer" in prof.professional_summary
    assert len(prof.education) == 1
    assert "B.Tech" in prof.education[0].degree
    assert "IIT Bombay" in prof.education[0].institution
    assert prof.education[0].evidence_quote is not None

    assert len(prof.work_experience) == 1
    assert "Razorpay" in prof.previous_organizations
    assert "Python" in prof.technical_skills
    assert "FastAPI" in prof.technical_skills
    assert "Fintech & Payments" in prof.domain_expertise
    assert len(prof.projects) == 1
    assert prof.projects[0].name == "PayTrace"
    assert len(prof.relevant_achievements) == 1
    assert "Bengaluru" in prof.geographic_preferences
    assert "Fintech" in prof.industry_interests
    assert "early-stage Indian fintech" in prof.career_objectives
    # Explicit vs inferred separation
    assert len(prof.inferred_skills_and_interests) >= 1
    assert all(item.basis for item in prof.inferred_skills_and_interests)


def test_multipage_pdf_strips_repeated_headers_footers_and_fixes_hyphenation() -> None:
    page1 = (
        "CONFIDENTIAL RESUME - ROHAN KULKARNI\n"
        "Rohan Kulkarni\n"
        "Summary\n"
        "Experienced in building distribu-\n"
        "ted systems and fintech payment platforms.\n"
        "Page 1 of 2"
    )
    page2 = (
        "CONFIDENTIAL RESUME - ROHAN KULKARNI\n"
        "Education\n"
        "B.Tech Computer Science, NIT Surathkal | 2019 - 2023\n"
        "Skills: Python, PostgreSQL, Docker\n"
        "Page 2 of 2"
    )
    pdf_bytes = _build_text_pdf([page1, page2])
    extracted = extract_text_from_pdf_bytes(pdf_bytes, filename="multipage.pdf")

    assert extracted.page_count == 2
    assert "CONFIDENTIAL RESUME" not in extracted.text
    assert "Page 1 of 2" not in extracted.text
    assert "Page 2 of 2" not in extracted.text
    assert "distributed systems" in extracted.text
    assert len(extracted.removed_headers_footers) >= 2


def test_scanned_image_only_pdf_is_rejected_with_clear_explanation() -> None:
    scanned_bytes = _build_scanned_image_only_pdf()
    with pytest.raises(PdfExtractionError) as exc_info:
        extract_text_from_pdf_bytes(scanned_bytes, filename="scanned_cv.pdf")

    err = exc_info.value
    assert err.code == "SCANNED_OR_IMAGE_ONLY"
    assert err.image_count >= 1
    assert "scanned" in err.message.lower()
    assert "ocr" in err.message.lower()


def test_empty_and_malformed_pdfs_are_rejected() -> None:
    # 0-byte upload
    with pytest.raises(PdfExtractionError) as e_empty:
        extract_text_from_pdf_bytes(b"", filename="zero.pdf")
    assert e_empty.value.code == "EMPTY_FILE"

    # Blank PDF page with no text
    with pytest.raises(PdfExtractionError) as e_blank:
        extract_text_from_pdf_bytes(_build_blank_pdf(), filename="blank.pdf")
    assert e_blank.value.code == "EMPTY_TEXT"

    # Malformed / corrupt PDF bytes
    with pytest.raises(PdfExtractionError) as e_corrupt:
        extract_text_from_pdf_bytes(b"%PDF-1.7 corrupted garbage bytes not a real pdf", filename="broken.pdf")
    assert e_corrupt.value.code == "MALFORMED_PDF"


def test_groq_structured_extraction_and_honest_fallback() -> None:
    valid_groq_payload: dict[str, Any] = {
        "full_name": "Rohan Kulkarni",
        "professional_summary": "Backend engineer focused on Python and fintech systems.",
        "education": [
            {
                "degree": "B.Tech in Computer Science",
                "institution": "IIT Bombay",
                "year_or_period": "2020 - 2024",
                "evidence_quote": "B.Tech in Computer Science, IIT Bombay | 2020 - 2024",
            }
        ],
        "work_experience": [
            {
                "role": "Software Engineer Intern",
                "organization": "Razorpay",
                "duration": "May 2023 - Jul 2023",
                "highlights": ["Built UPI reconciliation pipelines"],
                "evidence_quote": "Software Engineer Intern | Razorpay | May 2023 - Jul 2023",
            }
        ],
        "previous_organizations": ["Razorpay"],
        "technical_skills": ["Python", "FastAPI", "PostgreSQL"],
        "domain_expertise": ["Fintech", "Distributed Systems"],
        "projects": [],
        "industry_interests": ["Fintech"],
        "geographic_preferences": ["Bengaluru"],
        "career_objectives": "unknown",
        "relevant_achievements": [],
        "inferred_skills_and_interests": [
            {
                "category": "interest",
                "value": "Payments Infrastructure Startups",
                "basis": "Worked on UPI reconciliation at Razorpay.",
            }
        ],
    }

    ok_stub = StubGroqProvider(
        LlmJsonResponse(
            ok=True,
            data=valid_groq_payload,
            provider_label="groq:openai/gpt-oss-20b",
            is_llm=True,
        )
    )
    ok_outcome = extract_structured_profile(SAMPLE_CV_TEXT, groq_provider=ok_stub)
    assert ok_outcome.is_llm_extracted is True
    assert ok_outcome.extraction_provider == "groq:openai/gpt-oss-20b"
    assert ok_outcome.fallback_reason is None
    assert ok_outcome.profile.full_name == "Rohan Kulkarni"
    assert ok_outcome.profile.career_objectives == "unknown"

    # Simulated Groq outage -> must cleanly fall back and NOT pretend to be an LLM
    fail_stub = StubGroqProvider(
        LlmJsonResponse(
            ok=False,
            data=None,
            provider_label="deterministic_fallback",
            is_llm=False,
            error="Groq API returned HTTP 503.",
        )
    )
    fb_outcome = extract_structured_profile(SAMPLE_CV_TEXT, groq_provider=fail_stub)
    assert fb_outcome.is_llm_extracted is False
    assert fb_outcome.extraction_provider == "deterministic_fallback"
    assert "HTTP 503" in (fb_outcome.fallback_reason or "")
    assert fb_outcome.profile.full_name == "Rohan Kulkarni"


def test_api_upload_review_correct_save_and_reopen_workflow(tmp_path: Path) -> None:
    db_file = tmp_path / "profile_api_test.db"
    unconfigured_groq = GroqProvider(api_key="", model="openai/gpt-oss-20b")
    app = create_app(db_path=db_file, groq_provider=unconfigured_groq)

    async def _run() -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            # 0. Health check
            health = await client.get("/api/health")
            assert health.status_code == 200
            assert health.json()["llm"]["is_llm"] is False

            # 1. Scanned PDF upload returns structured 422 error (not silently accepted)
            scanned_resp = await client.post(
                "/api/profiles/extract-pdf",
                files={"file": ("scan.pdf", _build_scanned_image_only_pdf(), "application/pdf")},
            )
            assert scanned_resp.status_code == 422
            assert scanned_resp.json()["detail"]["error_code"] == "SCANNED_OR_IMAGE_ONLY"

            # 2. Malformed PDF upload returns structured 422 error
            bad_resp = await client.post(
                "/api/profiles/extract-pdf",
                files={"file": ("corrupt.pdf", b"not a valid pdf file", "application/pdf")},
            )
            assert bad_resp.status_code == 422
            assert bad_resp.json()["detail"]["error_code"] == "MALFORMED_PDF"

            # 3. Normal PDF upload -> returns raw text + structured profile in PENDING_REVIEW state
            pdf_bytes = _build_text_pdf([SAMPLE_CV_TEXT])
            upload_resp = await client.post(
                "/api/profiles/extract-pdf",
                files={"file": ("rohan_cv.pdf", pdf_bytes, "application/pdf")},
                data={
                    "user_email": "rohan.test@example.com",
                    "industry_interests": "Fintech, AI Infrastructure",
                    "geographic_preferences": "Bengaluru, Remote",
                    "career_objectives": "Founding backend engineer at an Indian AI or fintech startup.",
                },
            )
            assert upload_resp.status_code == 200
            draft = upload_resp.json()
            profile_id = draft["id"]
            assert draft["review_status"] == "PENDING_REVIEW"
            assert draft["reviewed_at"] is None
            assert "Rohan Kulkarni" in draft["raw_extracted_text"]
            assert draft["profile"]["full_name"] == "Rohan Kulkarni"
            assert draft["is_llm_extracted"] is False

            # 4. User reviews and corrects mistakes, then saves
            edited_profile = dict(draft["profile"])
            edited_profile["full_name"] = "Rohan S. Kulkarni"
            edited_profile["technical_skills"] = list(
                dict.fromkeys(edited_profile["technical_skills"] + ["Kubernetes"])
            )
            edited_profile["career_objectives"] = "Founding engineer role in Bengaluru fintech startups."

            save_resp = await client.put(
                f"/api/profiles/{profile_id}",
                json={
                    "user_email": "rohan.test@example.com",
                    "profile": edited_profile,
                    "confirm_reviewed": True,
                },
            )
            assert save_resp.status_code == 200
            saved = save_resp.json()
            assert saved["review_status"] == "REVIEWED"
            assert saved["reviewed_at"] is not None
            assert saved["profile"]["full_name"] == "Rohan S. Kulkarni"
            assert "Kubernetes" in saved["profile"]["technical_skills"]

            # 5. Reopen saved profile later (both list and single GET)
            list_resp = await client.get("/api/profiles")
            assert list_resp.status_code == 200
            assert any(p["id"] == profile_id and p["review_status"] == "REVIEWED" for p in list_resp.json())

            reopen_resp = await client.get(f"/api/profiles/{profile_id}")
            assert reopen_resp.status_code == 200
            reopened = reopen_resp.json()
            assert reopened["raw_extracted_text"] == draft["raw_extracted_text"]
            assert reopened["profile"]["full_name"] == "Rohan S. Kulkarni"
            assert "Kubernetes" in reopened["profile"]["technical_skills"]
            assert reopened["review_status"] == "REVIEWED"

            # 6. Manual profile ingestion also works end-to-end
            manual_resp = await client.post(
                "/api/profiles/extract-manual",
                json={
                    "full_name": "Priya Nair",
                    "user_email": "priya.test@example.com",
                    "raw_profile_text": (
                        "Priya Nair\nSummary\nProduct analyst with 2 years experience in B2B SaaS.\n"
                        "Education\nB.E. Electronics, BITS Pilani | 2018 - 2022\n"
                        "Skills: SQL, Python, Analytics"
                    ),
                    "industry_interests": ["B2B SaaS"],
                    "geographic_preferences": ["Mumbai", "Bengaluru"],
                    "career_objectives": "Product role at a Series A Indian SaaS startup.",
                },
            )
            assert manual_resp.status_code == 200
            assert manual_resp.json()["source_type"] == "MANUAL_PROFILE"
            assert manual_resp.json()["profile"]["full_name"] == "Priya Nair"

    asyncio.run(_run())
