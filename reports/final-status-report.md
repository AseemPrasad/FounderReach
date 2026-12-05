# FounderReach — Final Assignment Completion & Status Report

> **Date (UTC):** `2026-12-05`  
> **Project Status:** Assignment-complete local prototype (core end-to-end workflow implemented and verified; explicitly **not** claimed as production-ready SaaS).

---

## 1. Implemented Features

1. **Repeatable Indian Startup & Founder Acquisition Pipeline** (`backend/pipeline/ingest.py`):
   - Live `yc-oss` JSON feed (`6,415` records) + official YC company Inertia HTML pages + non-YC Indian startups via public Wikipedia MediaWiki API + official company websites (`robots.txt`-checked, polite pacing, retries, disk cache).
   - 4-tier India geographic classification (`india_hq`, `india_operating_presence`, `indian_founded_foreign_hq`, `ambiguous`) with explicit exclusion of non-India South Asia and US `Indianapolis`/`Indiana` substring traps.
   - Conservative deterministic founder bio parser + field-level `sources` provenance table + dynamic `reports/data-acquisition-report.md`.
2. **Founder Contact Discovery & Email Confidence Engine** (`backend/pipeline/contacts.py`, `backend/contacts/`):
   - 5-source polite discovery order + inferred naming patterns (`INFERRED_PATTERN`, never labelled verified).
   - 4-stage validation (Syntax → DNS Domain → DNS MX via `dnspython` → 6-state taxonomy: `PUBLICLY_CONFIRMED`, `DOMAIN_VALID`, `INFERRED`, `CATCH_ALL`, `UNKNOWN`, `INVALID`).
   - Founder Profile 6-point contact view model (`checked_items` vs `unverified_items` + evidence link) + dynamic 4-category cost report (`reports/contact-discovery-cost-report.md`).
3. **CV Ingestion & Structured Professional Profile** (`backend/profile/`, `backend/api/profiles.py`):
   - PyMuPDF text extraction handling multi-page PDFs, repeated headers/footers, hyphenated wraps, and explicit rejection of scanned/image-only/empty/malformed PDFs.
   - Groq `openai/gpt-oss-20b` structured JSON extractor + strict Pydantic v2 validation + clearly labelled deterministic fallback + normalized 6-table profile persistence + review/edit/reopen flow.
4. **Explainable Hybrid Founder Matching Engine** (`backend/matching/`, `backend/api/matches.py`):
   - Adjustable 5-dimension deterministic weighted rubric (`30/20/20/15/15`) + neutral missing-data prior (`0.40`) + supplementary pure-Python TF-IDF cosine similarity + grounded commonalities citing verbatim facts.
5. **Evidence-Grounded Cold Email Generation & Deterministic Verifier** (`backend/outreach/`, `backend/api/emails.py`):
   - Compact single-founder context builder, Groq `openai/gpt-oss-20b` structured JSON generator, clearly labelled deterministic template fallback, independent anti-hallucination/cliché/length verifier, draft editing, re-verification, and regeneration.
6. **Safe Self-Test Sending & Manual Outreach Tracker** (`backend/outreach/sender.py`, `backend/outreach/tracker.py`, `backend/api/outreach.py`):
   - Hard backend enforcement restricting sends strictly to `SAFE_TEST_RECIPIENT_EMAIL` and unconditionally blocking discovered founder emails (`403`).
   - Preview-only mode without SMTP credentials, honest SMTP relay acceptance notes, 7-state manual lifecycle, notes, and event timeline.
7. **Focused 7-View Next.js + Tailwind CSS Frontend** (`frontend/`):
   - Overview, My Profile, Discover Founders, Founder Details, Email Studio, Outreach Tracker, Data & Sources + runtime `/api/[...path]` proxy to FastAPI.

---

## 2. Verified Features

- **Database & Pipelines:** Verified live ingestion (`245 companies`, `138 founders`, `495 sources`) and live contact discovery (`297 contacts`, `66 DNS domains`) with back-to-back live idempotency runs and `9 / 9` integrity checks passing.
- **Automated Tests:** **`34 / 34` pytest tests passed** (`tests/test_pipeline.py`, `tests/test_contacts.py`, `tests/test_profile.py`, `tests/test_matching.py`, `tests/test_emails.py`, `tests/test_outreach.py`, `tests/test_e2e_acceptance.py`, `tests/test_qa_audit.py`).
- **Frontend Build & Typecheck:** `tsc --noEmit` (`0` errors) and `next build` (all 10 routes including `/api/[...path]` and `/founders/[id]` compiled cleanly).
- **Live Full-Stack Server Run (Unconfigured + Live `.env` Groq & Gmail SMTP):**
  - Verified full 12-step workflow + real `uvicorn` kill/restart persistence in unconfigured fallback/preview mode on **Prateek Sachan @ Bolna AI** (`hello@bolna.ai`).
  - Verified live **Groq `openai/gpt-oss-20b`** CV extraction & cold email drafting plus live **Gmail SMTP** self-test delivery strictly to the configured `SAFE_TEST_RECIPIENT_EMAIL` (with `hello@ressl.ai` blocked `403 FOUNDER_ADDRESS_BLOCKED`) on real sourced founder **Abhishek E @ Ressl AI**.
- **Security Controls:** Verified `.env` is gitignored, zero real secrets committed, zero server-only env vars in frontend source or compiled `.next/static` bundle, parameterized SQL queries, and non-leaking error responses.

---

## 3. Partially Implemented Features

- **Live Browser DOM Click-Through:** All Next.js routes were verified via `tsc`, `next build`, live SSR HTTP `200` checks, and full API workflow calls through Next.js's runtime proxy, but interactive mouse-click verification inside a live Chrome browser window was not executed in this session (`DevToolsActivePort` unavailable).

---

## 4. Unimplemented Features (Intentionally Out of Assignment Scope)

- Multi-user authentication, user accounts, and subscription billing.
- Gmail / Outlook OAuth inbox sending, automated multi-touch drip sequences, calendar sync, or automatic inbox reply/bounce tracking.
- OCR for scanned/image-only PDF resumes.
- Aggressive SMTP `RCPT TO` mailbox enumeration or catch-all probing.
- Vector databases, Redis, background job queues, or bulk sending.

---

## 5. Actual Database Statistics (`data/founderreach.db`)

| Table / Metric | Actual Measured Count |
| :--- | ---: |
| `companies` total | **245** (232 `yc_oss` + 13 `wikipedia_non_yc`) |
| — `india_hq` | **229** (93.5%) |
| — `india_operating_presence` | **11** (4.5%) |
| — `indian_founded_foreign_hq` | **2** (0.8% — Freshworks, InMobi) |
| — `ambiguous` | **3** (1.2% — Vouch, Weave, Wuri) |
| `founders` total | **138** (across 67 enriched companies) |
| `sources` total provenance rows | **495** |
| `contacts` total candidate rows | **297** (across 136 founders) |
| — `PUBLICLY_CONFIRMED` | **33** rows (**19** distinct public emails: 3 personal founder + 16 shared company/founder inboxes) |
| — `INFERRED` | **258** rows |
| — `UNKNOWN` | **4** rows (`wuri.in` DNS timeout) |
| — `INVALID` | **2** rows (`weave.in` NXDOMAIN) |
| MX-valid contact domains | **63 / 66** (95.5%) |
| Data integrity violations | **0 / 9 checks** |

---

## 6. Actual Test Results

- `pytest -v tests\` → **34 passed, 0 failed** (12.09s)
- `pnpm --dir frontend run typecheck` → **0 errors**
- `pnpm --dir frontend run build` → **Compiled successfully** (10/10 routes)
- Live Full-Stack QA (`uvicorn` + `next start` + real DB copy + restart) → **PASS** (exit code 0, all 8 routes HTTP 200, 12-step E2E + backend restart verified)

---

## 7. Known Limitations

1. **Not production-ready:** Intended strictly as an assignment research/outreach prototype running locally on SQLite.
2. **Sparse older YC bios:** 37.7% of stored founders have no public biography on YC; missing fields stay `NULL` and are handled neutrally by the matcher.
3. **DNS/MX ≠ mailbox proof:** Only publicly published addresses are `PUBLICLY_CONFIRMED`; inferred patterns remain unverified research candidates.
4. **Manual reply tracking:** `Replied` and `Follow-up needed` statuses are updated manually in Outreach Tracker.
5. **Local `.env` required for live external LLM/SMTP:** Without credentials, the system transparently uses deterministic fallback and Preview-Only mode.

---

## 8. Commands to Reproduce the Application

```powershell
# 1. Create Python environment & install backend dependencies
uv venv .venv
uv pip install --python .venv\Scripts\python.exe -r requirements.txt

# 2. Install frontend dependencies
pnpm --dir frontend install

# 3. (Optional) Re-run idempotent data acquisition & contact discovery pipelines
.venv\Scripts\python.exe -m backend.pipeline.ingest --max-yc-enrich 55
.venv\Scripts\python.exe -m backend.pipeline.contacts --max-subpages 2

# 4. Run full automated test suite & verify frontend build
.venv\Scripts\python.exe -m pytest -v tests\
pnpm --dir frontend run typecheck
pnpm --dir frontend run build

# 5. Add optional GROQ_API_KEY, SAFE_TEST_RECIPIENT_EMAIL, SMTP_* to local .env
# 6. Start backend & frontend in two terminals
.venv\Scripts\python.exe -m uvicorn backend.api.app:app --reload --port 8000
pnpm --dir frontend run dev
```
