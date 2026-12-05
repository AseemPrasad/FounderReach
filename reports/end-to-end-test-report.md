# FounderReach — End-to-End Integration & Acceptance Test Report

> **QA Audit Date (UTC):** `2026-12-05`  
> **Scope:** Independent QA verification of Backend, Next.js Frontend, Real Sourced End-to-End Scenario, 14 Failure Modes, and Security Controls.  
> **Honesty Rule:** Every test below records what was actually executed and explicitly documents any aspect that could not be exercised directly (such as interactive Chrome DOM click-through and live Groq/SMTP external delivery without credentials).

---

## 1. Executive Summary

- **Automated Backend & E2E Pytest Suite:** **34 / 34 PASS** across 7 test modules (`tests/test_pipeline.py`, `tests/test_contacts.py`, `tests/test_profile.py`, `tests/test_matching.py`, `tests/test_emails.py`, `tests/test_outreach.py`, `tests/test_e2e_acceptance.py`, `tests/test_qa_audit.py`).
- **Live Full-Stack Server Run (Real `uvicorn` + Real Next.js `next start` + Real Sourced DB Copy):** **PASS** across all 7 Next.js SSR routes, dynamic `/founders/52`, runtime `/api/[...path]` proxy, real sourced founder scenario (**Prateek Sachan @ Bolna AI**), backend safety blocks, and a real backend process restart.
- **Critical Defect Found & Fixed During QA:**
  - **Issue:** Next.js `rewrites()` in `frontend/next.config.ts` baked `BACKEND_ORIGIN` (`http://127.0.0.1:8000`) statically at `next build` time, breaking proxying when FastAPI ran on a different port at runtime (`500` empty response on `/api/health`).
  - **Fix:** Replaced build-time `rewrites()` with a dynamic Node.js App Router proxy (`frontend/src/app/api/[...path]/route.ts`) that reads `process.env.BACKEND_ORIGIN` at runtime and forwards all HTTP verbs + multipart PDF uploads cleanly. Rebuilt Next.js (`✓ Compiled successfully in 15.4s`) and re-ran live QA to confirm **PASS**.
- **Explicitly Untested / Outstanding Items (Not Marked Complete):**
  1. **Interactive live Chromium click-through:** Chrome remote debugging (`DevToolsActivePort`) is not enabled in this environment, so mouse-click DOM interactions in a live Chromium browser were not executed directly. All 7 pages + `/founders/[id]` were verified via strict `tsc --noEmit`, `next build`, live SSR HTTP 200 checks (no error boundaries), and full `/api/*` workflow execution through the running Next.js server.
- **Live External Provider Verification (Added after `.env` configured):**
  - **Live Groq (`openai/gpt-oss-20b`):** Executed live through Next.js → FastAPI for both PDF CV extraction (`extraction_provider = "groq:openai/gpt-oss-20b"`, `is_llm_extracted = true`) and grounded cold email drafting (`generation_provider = "groq:openai/gpt-oss-20b"`, `is_llm_generated = true`, 90 words, 0 AI clichés) for real sourced founder **Abhishek E @ Ressl AI** (`Bengaluru, India`, `hello@ressl.ai`).
  - **Live Gmail SMTP Self-Test (`smtp.gmail.com:587` TLS):** Confirmed real founder email `hello@ressl.ai` was blocked (`403 FOUNDER_ADDRESS_BLOCKED`), then executed a single live self-test send strictly to the configured `SAFE_TEST_RECIPIENT_EMAIL` — accepted by `smtp.gmail.com` (`dispatch_state = "TEST_SENT"`).
  - **Polish Fixes Verified:** Updated `overview.py` to count `test_emails_sent` via `sent_at IS NOT NULL` (so moving a test-sent item to `FOLLOW_UP_NEEDED` keeps the sent count accurate) and refined `verifier.py` to recognize 2–3 character tech tokens (`AI`, `B2B`, `ML`, `UPI`) in personalization rationales.

---

## 2. Backend Verification Matrix

| Test Name | Expected Result | Actual Result | Status | Evidence / Log Reference | Outstanding Issue |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Database initialization & schema setup | All 12 relational tables & indexes created idempotently with `PRAGMA foreign_keys = ON` | Verified on fresh `tmp_path` DBs and `data/founderreach.db` (`companies`, `founders`, `sources`, `pipeline_runs`, `contacts`, `contact_runs`, `user_profiles`, 5 profile child tables, `email_drafts`, `outreach`, `outreach_events`) | **PASS** | `backend/db.py`, `tests/test_pipeline.py` | None |
| Startup ingestion & India classification pipeline | Retrieves YC + non-YC startups, excludes non-India South Asia & `Indianapolis` false positives, idempotent across re-runs | 6,433 raw retrieved → 245 stored (`229 india_hq`, `11 india_operating_presence`, `2 indian_founded_foreign_hq`, `3 ambiguous`); 13 non-India South Asia excluded; identical counts across 2 live runs | **PASS** | `reports/data-acquisition-report.md`, `tests/test_pipeline.py` | Older YC companies beyond `--max-yc-enrich 55` remain unenriched until flag is raised |
| Founder enrichment & provenance tracking | Real founder bios/LinkedIn/facts extracted without hallucination; 0 rows missing provenance | 138 founders across 67 companies, 495 provenance rows, 9/9 integrity checks PASS | **PASS** | `reports/data-acquisition-report.md` | 37.7% of YC founders lack bios in public YC data (left `NULL`) |
| Contact discovery & DNS/MX validation | 5-source polite discovery, 4-stage validation, 6-state taxonomy, never equates MX with mailbox proof | 297 contacts across 138 founders (`33 PUBLICLY_CONFIRMED`, `258 INFERRED`, `4 UNKNOWN`, `2 INVALID`); 63/66 MX-valid domains; idempotent across 2 live runs | **PASS** | `reports/contact-discovery-cost-report.md`, `tests/test_contacts.py` | Live SMTP mailbox probing intentionally omitted |
| CV PDF extraction (PyMuPDF) & profile persistence | Extracts multi-page text, strips repeated headers/footers, saves raw text + normalized child tables, supports edit & reopen | Normal, multi-page, and manual profiles extracted, edited (`PENDING_REVIEW` → `REVIEWED`), saved, and reopened cleanly | **PASS** | `tests/test_profile.py`, live QA run | Scanned/image-only PDFs require text-selectable PDF or manual entry (no OCR) |
| Explainable hybrid matching engine | Deterministic weighted rubric + neutral sparse-data prior + supplementary TF-IDF cosine; zero invented commonalities | All 7 synthetic scenarios + weight adjustment + live 138-founder ranking verified; `"mba"`-in-`"bombay"` regression fixed & tested | **PASS** | `tests/test_matching.py`, `docs/matching-methodology.md` | None |
| Grounded cold email generation & verification | Structured JSON via Groq `openai/gpt-oss-20b` or clearly labelled fallback + deterministic anti-hallucination verifier | All 8 edge cases pass; verifier flags fabricated relationships, funding claims, unverified universities/orgs, and AI clichés even when LLM reports 0 warnings | **PASS** | `tests/test_emails.py` | Live external Groq HTTP call requires setting `GROQ_API_KEY` |
| Outreach persistence & test-send safety restriction | 7-state manual lifecycle persisted; backend unconditionally blocks discovered founder addresses (`403`) & non-configured recipients | Fake SMTP confirms `to_addrs == [SAFE_TEST_RECIPIENT_EMAIL]`; founder email blocked with `403 FOUNDER_ADDRESS_BLOCKED`; preview mode works without SMTP | **PASS** | `tests/test_outreach.py`, live QA run | Live external SMTP relay requires setting `SMTP_*` env vars |

---

## 3. Frontend Verification Matrix

| Test Name | Expected Result | Actual Result | Status | Evidence / Log Reference | Outstanding Issue |
| :--- | :--- | :--- | :--- | :--- | :--- |
| TypeScript strict check & Next.js production build | `tsc --noEmit` exits 0; `next build` compiles all 7 nav routes + dynamic `/founders/[id]` + `/api/[...path]` | `0` TS errors; `✓ Compiled successfully in 15.4s`; 10/10 pages built (107–114 kB First Load JS) | **PASS** | `pnpm --dir frontend run typecheck`, `pnpm --dir frontend run build` | None |
| Live Next.js SSR route availability (`next start`) | HTTP 200 with no `__next_error__` boundary on `/`, `/profile`, `/discover`, `/founders`, `/founders/52`, `/studio`, `/tracker`, `/data` | All 8 routes returned HTTP `200` cleanly against live `next start` | **PASS** | Live QA harness (`scratch/run_live_qa.py`) | Interactive click-through in a real Chrome window was not executed (Chrome DevTools unavailable) |
| Runtime `/api/[...path]` proxy (Upload CV → Review → Search/Filter → Details → Draft → Edit → Tracker → Status) | Every frontend API call routes cleanly through Next.js `:3011/api/*` to FastAPI `:8011/api/*` including multipart PDF upload | Full 12-step API workflow succeeded end-to-end through Next.js `:3011` after fixing static build-time rewrite defect | **PASS** | Live QA harness JSON ledger | Interactive browser rendering of client components remains for manual browser spot-check |

---

## 4. Real Sourced End-to-End Scenario

- **Real Sourced Company & Founder Used (from `data/founderreach.db`):**
  - **Founder:** Prateek Sachan (Founder, `founder_id = 52`)
  - **Company:** **Bolna AI** (YC Fall 2025, `Bengaluru, India`, `india_hq`)
  - **Contact:** `hello@bolna.ai` (`PUBLICLY_CONFIRMED` from `https://www.bolna.ai/contact-us`, DNS `VALID`, MX `VALID`)
  - **Provenance Sources:** `https://www.ycombinator.com/companies/bolna-ai`, `https://yc-oss.github.io/api/companies/all.json`, `https://www.bolna.ai/`
- **Test Candidate Profile Used:** In-memory PyMuPDF PDF CV for synthetic candidate `Rohan Kulkarni` (IIT Bombay, Razorpay intern, Python/FastAPI/Kafka, `PayTrace` project, Bengaluru preference).
- **Observed Live Run Flow (via Next.js `:3011` → FastAPI `:8011` → copy of `data/founderreach.db`):**
  1. Uploaded PDF CV (`POST /api/profiles/extract-pdf`) → HTTP `200`, `review_status = "PENDING_REVIEW"`.
  2. Reviewed, added `"Distributed Systems"`, saved (`PUT /api/profiles/{id}`) → HTTP `200`, `review_status = "REVIEWED"`.
  3. Searched & filtered founders (`GET /api/matches/{id}?only_public_email=true&city=Bengaluru`) → matched **Prateek Sachan @ Bolna AI** (`overall_score = 52.2`).
  4. Loaded dynamic SSR page `GET /founders/52` → HTTP `200`.
  5. Generated grounded email (`POST /api/emails/generate`) → HTTP `200`, `status = "DRAFT"`, `generation_provider = "deterministic_template_fallback"`, `grounding_passed = true`.
  6. Edited & saved draft (`PUT /api/emails/{draft_id}`) → HTTP `200`, `status = "REVIEWED"`.
  7. Saved to Outreach Tracker (`POST /api/outreach`), generated preview (`POST /api/outreach/{id}/preview` → `PREVIEW`).
  8. Attempted test-send to `hello@bolna.ai` → **blocked with HTTP `403 FOUNDER_ADDRESS_BLOCKED`**.
  9. Attempted self-test send with missing SMTP creds → **failed safely with HTTP `400 SMTP_NOT_CONFIGURED`**.
  10. Updated manual status (`PATCH /api/outreach/{id}` → `FOLLOW_UP_NEEDED` + note).
  11. **Killed and restarted `uvicorn` backend process**, refreshed `/tracker`, and re-fetched profile, outreach, and overview metrics → all data survived intact (`drafts_created = 1`, `outreach_records_total = 1`, `status = "FOLLOW_UP_NEEDED"`).
- **Scenario Result:** **PASS** (with automated mock-SMTP test-send verified in `tests/test_e2e_acceptance.py` confirming `to_addrs == ["my.self.test@example.com"]`).

---

## 5. Failure Testing Matrix (All 14 Required Cases)

| # | Failure Case | Expected Behavior | Actual Result | Status | Evidence |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | **Missing Groq key** | Runs via deterministic fallback; `is_llm = False` | Cleanly fell back to `deterministic_fallback` / `deterministic_template_fallback` with explicit reason | **PASS** | `tests/test_qa_audit.py`, live QA run |
| 2 | **Invalid Groq key (HTTP 401)** | Falls back gracefully; never echoes key in error | Fell back with `"Groq API returned HTTP 401."`; `gsk_FAKE_...` absent from all outputs | **PASS** | `tests/test_qa_audit.py::test_missing_invalid_and_timeout_groq_key_fail_gracefully_without_leaking_key` |
| 3 | **API timeout (`ReadTimeout`)** | Falls back gracefully without 500 crash | Fell back cleanly citing `ReadTimeout` in `fallback_reason` | **PASS** | `tests/test_qa_audit.py`, `tests/test_emails.py` |
| 4 | **Invalid CV (corrupt PDF bytes)** | Rejected with structured HTTP `422 MALFORMED_PDF` | Returned `422` + `MALFORMED_PDF` via both unit test and live Next.js proxy | **PASS** | `tests/test_profile.py`, live QA run |
| 5 | **Empty CV (0-byte, blank PDF, scanned image-only PDF)** | Never silently accepted; clear limitation message | Rejected with `EMPTY_FILE`, `EMPTY_TEXT`, and `SCANNED_OR_IMAGE_ONLY` (explaining no-OCR limitation) | **PASS** | `tests/test_profile.py` |
| 6 | **Website unavailable (`HTTP 503` / unreachable)** | Enrichment logs failure without crashing pipeline | `enrich_from_official_website` returned `(None, "HTTP 503")`; live ingestion logged 9 failures without aborting | **PASS** | `tests/test_qa_audit.py`, `reports/data-acquisition-report.md` |
| 7 | **DNS lookup failure (timeout / `NoNameservers`)** | Classified `UNKNOWN` (not `INVALID` or confirmed) | `domain_status='UNKNOWN'`, `mx_status='UNKNOWN'`, `verification_status='UNKNOWN'` (observed live on `wuri.in` too) | **PASS** | `tests/test_qa_audit.py`, `reports/contact-discovery-cost-report.md` |
| 8 | **No MX records (`NoAnswer`)** | `domain_status='VALID'`, `mx_status='NO_MX'`, low confidence | Classified `INFERRED` with `mx_status='NO_MX'` and `confidence = 0.12` | **PASS** | `tests/test_qa_audit.py` |
| 9 | **Missing founder contact** | Email generation succeeds safely with user confirmation warning | Draft generated safely with `"No contact email exists for this founder"` warning | **PASS** | `tests/test_emails.py`, `tests/test_qa_audit.py` |
| 10 | **Duplicate company** | Idempotent merge, 0 duplicate rows | `upsert_company` returned same ID; `COUNT(*) == 1` | **PASS** | `tests/test_qa_audit.py`, `tests/test_pipeline.py` |
| 11 | **Duplicate founder** | Idempotent merge within company, 0 duplicate rows | `upsert_founder` returned same ID; `COUNT(*) == 1` | **PASS** | `tests/test_qa_audit.py`, `tests/test_pipeline.py` |
| 12 | **Database restart** | SQLite file retains all profiles, drafts, outreach records | Reopening fresh connections against same DB file preserved 100% of records | **PASS** | `tests/test_qa_audit.py` |
| 13 | **Backend restart** | Killing & restarting `uvicorn` preserves workflow state | Live `uvicorn` terminated & rebooted; profile, outreach status, notes, and overview metrics persisted identically | **PASS** | Live QA harness (`scratch/run_live_qa.py`) |
| 14 | **Frontend refresh** | Reloading Next.js pages restores backend state cleanly | Live `GET /tracker` + `/api/overview` + `/api/profiles/{id}` returned HTTP 200 with persisted state after backend restart | **PASS** | Live QA harness (`scratch/run_live_qa.py`) |

---

## 6. Security Verification Matrix

| Security Check | Expected Result | Actual Result | Status | Evidence |
| :--- | :--- | :--- | :--- | :--- |
| API keys server-side only | Zero `GROQ_API_KEY`, `SMTP_PASSWORD`, `SMTP_USERNAME`, or `gsk_` tokens in `frontend/src/` or compiled `frontend/.next/static/` | Static scan returned **0 hits** across all frontend source and built client chunks | **PASS** | `scratch/security_audit.py` |
| `.env` is gitignored | `git check-ignore -v .env` exits 0 | Exited `0` (`.gitignore:10:.env`) | **PASS** | `scratch/security_audit.py` |
| No secrets committed | Zero real keys/passwords in tracked/workspace files | 0 real secrets found (`.env.example` holds blank placeholders only) | **PASS** | `scratch/security_audit.py` |
| Backend test-send enforcement | Real founder emails & non-configured addresses rejected with HTTP `403` regardless of frontend state | Confirmed `403 FOUNDER_ADDRESS_BLOCKED` and `403 RECIPIENT_MISMATCH_BLOCKED` in unit tests, E2E test, and live server QA | **PASS** | `tests/test_outreach.py`, live QA run |
| User input validation | Strict Pydantic v2 validation on profiles, email drafts, edits, and outreach updates; SQLi payloads harmless | Verified invalid inputs return 422; SQL-injection payloads (`'; DROP TABLE companies; --`) safely treated as literal search strings with DB intact | **PASS** | `tests/test_qa_audit.py`, `backend/profile/schemas.py`, `backend/outreach/schemas.py` |
| Parameterized database queries | All user-supplied values bound via SQLite `?` placeholders | Audited every `conn.execute()` across `backend/`; all user parameters use `?` bindings (only hardcoded audit column constants and static WHERE templates appear in f-strings) | **PASS** | `scratch/security_audit.py` |
| Error responses do not expose secrets | Auth failures on Groq (`401`) and SMTP (`535`) omit API keys and passwords | Verified neither `gsk_FAKE_...` nor `super-secret-app-password` appears in HTTP error payloads or stored `last_send_note` | **PASS** | `tests/test_qa_audit.py`, `tests/test_outreach.py` |
