# FounderReach

An evidence-backed cold-emailing research and safe outreach tool for **Indian startups and their founders**, inspired by [Mapped (`mpped.com`)](https://mpped.com) and built as a locally runnable assignment prototype with strict source provenance, honest contact verification, explainable matching, and backend-enforced test-send safety.

> **Read the full Methodology Doc:** [docs/METHODOLOGY.md](docs/METHODOLOGY.md)  
> **Zero API keys required to evaluate:** FounderReach runs completely locally out of the box (deterministic CV extraction, explainable matching, grounded template drafts, and preview-only outreach). Optionally add a free `GROQ_API_KEY` for live `openai/gpt-oss-20b` inference and SMTP credentials for single-recipient self-test emails.

---

## Quick Start & Local Operating Guide (For Evaluators)

This repository is intentionally run locally rather than deployed. Follow the steps below to go from `git clone` to a live working application in ~3 minutes.

### Prerequisites
- **Python 3.11+** (tested on Python 3.13)
- **Node.js 18+** (with `pnpm` or `npm`)
- **Internet access** (only needed once to run the live public Indian startup ingestion & DNS/MX contact pipeline, and optionally if using Groq)

### Step 1 — Clone & Install Dependencies

**macOS / Linux:**
```bash
git clone <your-repo-url>
cd FounderReach

# Backend (Python)
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Frontend (Next.js)
cd frontend && npm install && cd ..
# (Or if you use pnpm: pnpm --dir frontend install)
```

**Windows (PowerShell):**
```powershell
git clone <your-repo-url>
cd FounderReach

# Backend (Python — using standard venv or uv)
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt

# Frontend (Next.js)
pnpm --dir frontend install
# (Or if pnpm is not installed: npm --prefix frontend install)
```

### Step 2 — Build the Local Indian Startup & Contact Database (~90 seconds)

`data/founderreach.db` is intentionally gitignored so no personal resumes or drafts are committed. Run the two idempotent pipeline commands below to source real Indian startups, enrich founders, and run DNS/MX contact discovery into `data/founderreach.db`:

**macOS / Linux (with `.venv` active):**
```bash
python -m backend.pipeline.ingest --max-yc-enrich 55
python -m backend.pipeline.contacts --max-subpages 2
```

**Windows (PowerShell):**
```powershell
.venv\Scripts\python.exe -m backend.pipeline.ingest --max-yc-enrich 55
.venv\Scripts\python.exe -m backend.pipeline.contacts --max-subpages 2
```

*What this creates:* ~245 classified Indian startups (YC + non-YC Wikipedia/official websites), ~138 founders, ~495 provenance rows, and ~297 contact candidates with Syntax/DNS/MX checks, plus freshly regenerated reports in `reports/`.

### Step 3 — Configure `.env` (Optional — Skip for Zero-Key Mode)

You can **skip this step completely** to evaluate the entire workflow with zero API keys (deterministic CV parsing + local matching + template drafting + email preview mode).

To enable live **`openai/gpt-oss-20b`** (Groq free tier) and/or **self-test SMTP delivery**:
```bash
cp .env.example .env
```
Then open `.env` and fill in only what you want to test:
- `GROQ_API_KEY=...` — free key from [console.groq.com](https://console.groq.com) (enables live `openai/gpt-oss-20b` CV extraction and cold email generation).
- `SAFE_TEST_RECIPIENT_EMAIL=your.own.email@example.com` — **required** for test sending. The backend hard-blocks every real founder email (`HTTP 403`) and only allows test delivery to this exact address.
- `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_USE_TLS`, `SMTP_FROM_EMAIL` — optional SMTP credentials (e.g., Gmail App Password on `smtp.gmail.com:587`). Leave blank for Preview-Only mode.

### Step 4 — Start Backend & Frontend (Two Terminals)

**Terminal 1 — FastAPI Backend (`http://127.0.0.1:8000`):**
```bash
# macOS / Linux
source .venv/bin/activate
uvicorn backend.api.app:app --port 8000

# Windows (PowerShell)
.venv\Scripts\python.exe -m uvicorn backend.api.app:app --port 8000
```
Quick check: open `http://127.0.0.1:8000/api/health` — it should return `"status": "ok"` along with live database counts and active LLM/SMTP status.

**Terminal 2 — Next.js Frontend (`http://localhost:3000`):**
```bash
# macOS / Linux / Windows (with pnpm)
pnpm --dir frontend run dev

# Or with npm
npm --prefix frontend run dev
```

Open **`http://localhost:3000`** in your browser.

---

### Step 5 — How to Operate the App (5-Minute Evaluator Walkthrough)

1. **Overview (`http://localhost:3000`)**
   - Verify live SQLite counts (Indian startups, founders, published vs. guessed emails, active safe-test indicator).
2. **My Profile (`/profile`)**
   - Upload any text-based **PDF resume** (or paste a manual background + target industries/cities).
   - Inspect the extracted fields (powered by **GPT-OSS 20B** if `GROQ_API_KEY` is set, or the local parser otherwise), edit any field, and click **Save Profile**.
3. **Discover Founders (`/discover`)**
   - Browse the 138 founders ranked automatically against your saved profile.
   - Test search, city/industry filters, contact-status filter (`Published email` vs `All`), and custom dimension weights.
4. **Founder Details (`/founders/[id]`)**
   - Click any founder to inspect their bio, company profile, visual 5-dimension match breakdown, clickable source URLs, and honest `Verified checks` vs `Not verified` contact details.
5. **Email Studio (`/studio`)**
   - Click **Draft Email** from a founder card (or select a founder in Studio), set your outreach goal and tone, and click **Generate Draft**.
   - Review the right-hand **Fact Check** & **Personalization Used** panels, edit the subject/body inline, click **Save Draft**, test **Preview**, or click **Send Test Email** (locked strictly to your `SAFE_TEST_RECIPIENT_EMAIL`).
6. **Outreach Tracker (`/tracker`)**
   - Inspect saved drafts and test sends, update manual status (`Ready for review`, `Replied`, `Follow-up needed`, `Closed`), add notes, and refresh the browser to confirm SQLite persistence.
7. **Data & Sources (`/data`)**
   - Inspect live ingestion provenance, India classification breakdown, contact verification distribution, and all `9/9` automated data-integrity checks.

### Running the Automated Test Suite
```bash
# macOS / Linux
pytest -v tests/

# Windows (PowerShell)
.venv\Scripts\python.exe -m pytest -v tests/
```
All **34 tests** run completely offline using local fixtures and mock SMTP/Groq responses (no API keys or network required).

### Troubleshooting Quick Reference

| Issue | Fix |
| :--- | :--- |
| Frontend shows API/network error | Confirm FastAPI is running on port `8000` (`http://127.0.0.1:8000/api/health`). If you use a different backend port, start the frontend with `BACKEND_ORIGIN=http://127.0.0.1:<PORT>`. |
| `0` founders shown after cloning | Run Step 2 (`python -m backend.pipeline.ingest --max-yc-enrich 55` and `python -m backend.pipeline.contacts --max-subpages 2`) to populate `data/founderreach.db`. |
| PDF upload says scanned / image-only | PyMuPDF reads selectable text PDFs (no OCR). Export your resume as a standard text PDF or use the **Paste / Manual** tab on `/profile`. |
| Email Studio shows *Template fallback* | Either `GROQ_API_KEY` is blank in `.env`, or the backend was started before editing `.env` — restart `uvicorn` after editing `.env`. |
| `Send Test Email` says preview-only or blocked | Set `SAFE_TEST_RECIPIENT_EMAIL` and `SMTP_*` in `.env` and restart `uvicorn`. Real founder addresses are always blocked (`403`) by design. |

---

## 1. Product Overview & Assignment Interpretation

Mapped helps investment banking candidates upload a CV, find relevant bankers ranked by shared background, inspect profiles, draft personalized cold emails, and track outreach. **FounderReach** adapts that workflow to **Indian startups** around four core engineering pillars:

1. **Self-sourced Indian startup & founder database:** Programmatically acquired from public sources, normalized, deduplicated, geographically classified, and backed by field-level URL provenance (zero fabricated companies, founders, or biographies).
2. **Honest founder contact discovery & verification:** Separates explicitly published emails from pattern-inferred research candidates, runs Syntax + DNS Domain + DNS MX checks without abusive SMTP probing, and explicitly measures cost per 1,000 founders.
3. **Explainable founder-to-user matching:** Deterministic configurable weighted rubric with sparse-data fairness and a lightweight TF-IDF semantic supplement—every match cites actual facts from both profiles.
4. **Grounded cold-email generation & safe test outreach:** Drafts concise emails via Groq `openai/gpt-oss-20b` (with an explicit deterministic fallback), runs an independent deterministic anti-hallucination verifier, and enforces a backend safety lock so test emails can **only** go to the user's own configured test address.

---

## 2. Main Features

- **Overview (`/`):** Live operational counts queried directly from SQLite (companies, founders, publicly confirmed vs. inferred contacts, profile completion, ranked matches, drafts, test sends) + active LLM/fallback and safe-send mode indicators.
- **My Profile (`/profile`):** PyMuPDF PDF CV extraction (multi-page, repeated header/footer stripping, explicit rejection of scanned/image-only/empty/malformed PDFs) + manual profile input + structured profile review/edit form + save & reopen.
- **Discover Founders (`/discover`):** Ranked founder discovery with search, industry/location/India-classification/contact-status filters, adjustable dimension weights, explainable match reasons, and distinct contact confidence badges.
- **Founder Details (`/founders/[id]`):** Complete founder biography, company profile + India classification reason, 5-dimension match breakdown, 6-point contact verification evidence (`checked` vs `unverified` + source link), and full provenance table.
- **Email Studio (`/studio`):** Grounded email generation (`groq:openai/gpt-oss-20b` or clearly labelled deterministic template fallback), inline subject/body editor, regeneration, deterministic fact/cliché/length verification sidebar, preview mode, and backend-locked self-test sending.
- **Outreach Tracker (`/tracker`):** Persistent 7-state manual lifecycle (`Draft`, `Ready for review`, `Test sent`, `Failed`, `Replied (manual)`, `Follow-up needed (manual)`, `Closed`), notes, preview/self-test actions, and activity log.
- **Data & Sources (`/data`):** Live SQLite audit of ingestion results, 4-tier India classification, source coverage, contact verification classifications, 9/9 data integrity checks, and missing-field tables.

---

## 3. Architecture & Technology Stack

```text
FounderReach/
├── backend/
│   ├── db.py                   # SQLite schema (12 tables), foreign keys, idempotent upserts
│   ├── pipeline/               # Polite YC + non-YC ingestion, India classifier, bio parser, CLI
│   ├── contacts/               # 5-source contact discovery, 4-stage DNS/MX validator, cost report
│   ├── profile/                # PyMuPDF PDF extractor, strict Pydantic schemas, extractor & repo
│   ├── matching/               # Hybrid deterministic weighted engine + pure-Python TF-IDF cosine
│   ├── llm/                    # Groq provider abstraction (openai/gpt-oss-20b) + fallback contract
│   ├── outreach/               # Context builder, email generator, deterministic verifier, safe sender, tracker
│   └── api/                    # FastAPI REST endpoints (overview, profiles, matches, emails, outreach)
├── frontend/                   # Next.js 15 (App Router) + React 19 + TypeScript + Tailwind CSS
│   └── src/app/api/[...path]/  # Runtime API proxy to FastAPI (BACKEND_ORIGIN)
├── data/founderreach.db        # Generated locally via pipeline (gitignored; 245 companies, 138 founders, 297 contacts)
├── docs/                       # Methodology doc, reference analysis, matching methodology, demo script
├── reports/                    # Dynamically generated data, contact-cost, QA, and final status reports
└── tests/                      # 34 isolated fixture, failure-mode, security, and E2E tests
```

**Technology Stack:** Python 3.13, FastAPI, Uvicorn, SQLite (`sqlite3` stdlib), `requests`, `beautifulsoup4`, `dnspython`, `pymupdf`, `pydantic` v2, Next.js 15, React 19, TypeScript, Tailwind CSS 3.4, `pytest`. No Redis, vector DB, microservices, or paid scraping APIs required.

---

## 4. Database Structure (SQLite — 12 Normalized Tables)

- **Core Sourced Data:** `companies` (with `india_classification` + `india_classification_reason`), `founders` (`company_id` FK), `sources` (URL, `source_type`, `retrieved_at`, `extraction_method`, `confidence`, `supporting_text`), `pipeline_runs`.
- **Contacts & Verification:** `contacts` (`founder_id` FK, `discovery_method`, `verification_status`, `syntax_status`, `domain_status`, `mx_status`, `evidence`, `confidence`, `last_checked`), `contact_runs`.
- **User Profiles:** `user_profiles` (`raw_extracted_text`, explicit scalar/list fields, `review_status`, `extraction_provider`) + normalized child tables: `profile_education`, `profile_work_experience`, `profile_projects`, `profile_achievements`, `profile_inferred_items`.
- **Outreach & Tracking:** `email_drafts` (structured JSON verification outputs, provider metadata, always saved as `DRAFT`), `outreach` (7-state lifecycle + notes), `outreach_events` (append-only audit timeline).

---

## 5. Data Acquisition & Founder Enrichment Methodology

- **Sources:**
  1. `https://yc-oss.github.io/api/companies/all.json` (6,415 YC companies retrieved live).
  2. Official YC company pages (`https://www.ycombinator.com/companies/<slug>`, parsed via server-rendered Inertia JSON with `BeautifulSoup`, polite pacing & `robots.txt` check).
  3. Non-YC Indian startups via public Wikipedia MediaWiki API (`https://en.wikipedia.org/w/api.php`) + Wikipedia person REST summaries (e.g., Zerodha, Sarvam AI, Ather Energy, Pixxel, Agnikul Cosmos, Skyroot Aerospace, PhonePe, Swiggy, Zoho, Dream11, BrowserStack, Freshworks, InMobi).
  4. Official startup websites (`BeautifulSoup` meta tags & JSON-LD, `robots.txt`-checked).
- **Explicit 4-Tier India Classification:** Distinguishes `india_hq` (**229**), `india_operating_presence` (**11**), `indian_founded_foreign_hq` (**2**), and `ambiguous` (**3**), while explicitly excluding non-India South Asia (**13** companies in Pakistan, Bangladesh, Nepal, etc.) and US substring false positives like `Indianapolis, IN`.
- **Zero-Hallucination Enrichment:** `bio_parser.py` extracts education, previous employers, and skills conservatively from retrieved biographies only. Unobserved fields remain `NULL`. Full live metrics are in [reports/data-acquisition-report.md](reports/data-acquisition-report.md).

---

## 6. Contact Discovery, Verification Limitations & Cost per 1,000 Founders

- **5-Source Priority Order:** (1) Official company homepage → (2) Official `/contact`, `/about`, `/team` pages → (3) Public founder biographies → (4) Company press/announcement pages → (5) Linked public GitHub organizations.
- **4-Stage Validation & 6-State Taxonomy:**
  - **Stage A:** RFC-aligned syntax check (`VALID` / `INVALID`)
  - **Stage B:** DNS domain resolution (`A`/`AAAA`/`NS`/`SOA` via `dnspython`)
  - **Stage C:** DNS `MX` record lookup + mail-provider identification (**no** SMTP `RCPT TO`/`VRFY` probing, no proxy rotation)
  - **Stage D:** Evidence classification: `PUBLICLY_CONFIRMED`, `DOMAIN_VALID`, `INFERRED`, `CATCH_ALL`, `UNKNOWN`, `INVALID`.
- **Verification Limitations:**
  - **DNS/MX ≠ mailbox proof:** An MX record proves only that a domain accepts email, *not* that `first@domain` exists or belongs to the founder.
  - **Public email scarcity:** Most founders omit direct work emails online; on our 138-founder sample, **19 distinct public emails** (3 personal founder + 16 published shared/founder inboxes = 33 `PUBLICLY_CONFIRMED` rows) were found, while **258** rows are clearly labelled `INFERRED` research candidates (`4 UNKNOWN`, `2 INVALID`).
  - **Catch-all domains & privacy:** Catch-all detection cannot be proven ethically without sending mail or using specialized third-party signals; websites protected by `robots.txt` or obfuscation are respected rather than bypassed.

### Cost per 1,000 Founders (Separated Across 4 Cost Categories)

Based on our measured run (**138 founders across 67 companies in 67.8s**, 173 HTTP pages, 66 DNS domains — full details in [reports/contact-discovery-cost-report.md](reports/contact-discovery-cost-report.md)):

| Cost Category | Measured (138 founders) | Extrapolated per 1,000 Founders | Notes & Assumptions |
| :--- | ---: | ---: | :--- |
| **1. External API charges** | **$0.00** | **$0.00** (tested stack) | Zero paid APIs used in tested configuration. Optional commercial bulk verification (~$2–$14/1k) or B2B enrichment (~$30–$100+/1k) would increase external spend if added in production. |
| **2. Hosting / infrastructure** | ~$0.0001 (67.8s) | **~$0.001** (0.14 hrs compute) + <$0.02/mo storage | Amortized on a $5/mo (1 vCPU) cloud worker; local laptop marginal cost is negligible. |
| **3. Domain & other paid services** | **$0.00** | **$0.00** (assignment) / ~$1–$2/mo amortized | No dedicated outreach domain or paid mailbox purchased during assignment testing. |
| **4. Human research & engineering time** | Reported separately | **~1.5 hrs QA audit** (+ ~18 hrs if manually researching ~80% non-public emails) | External API spend is $0.00, **not** total operational cost—human review and parser maintenance remain real costs. |

---

## 7. Matching Methodology

Primary ranking uses an adjustable deterministic weighted rubric ([docs/matching-methodology.md](docs/matching-methodology.md)):
- **Skills overlap (30%)**, **Education & prior experience (20%)**, **Industry relevance (20%)**, **Projects & background (15%)**, **Geography (15%)**.
- **Sparse-data fairness:** Missing dimensions receive a neutral prior (`0.40`) instead of `0.0` and are listed in `missing_information`, so founders with sparse public profiles are not unfairly penalized.
- **Supplementary semantic signal:** Pure-Python TF-IDF cosine similarity (no paid embeddings, no vector DB) supplements project/background overlap.
- **Honest scoring:** Presented as a `0–100` weighted relevance index—never a calibrated probability of reply or hiring success.

---

## 8. LLM Integration (`openai/gpt-oss-20b` via Groq)

- **Why `openai/gpt-oss-20b`:** Fast, open-weight 20B reasoning/instruction model well suited for structured JSON extraction and concise email drafting at low inference cost.
- **Groq API Key Disclosure:** Even though `openai/gpt-oss-20b` is an open-weight model, **Groq is an external inference API that requires a `GROQ_API_KEY`**. FounderReach does not claim to be keyless when using Groq; instead, it runs completely without a key using a transparent deterministic fallback.
- **What is sent to the model:** Only the compact context for the current task (either the single uploaded CV text, or the single reviewed user profile + target founder/company + verified match commonalities + source references). Never the entire database.
- **Validation & Fallback:** All model JSON outputs are validated with strict Pydantic v2 schemas (`StructuredProfile`, `LlmEmailOutput`). For `gpt-oss` models (which are reasoning models), `GroqProvider` explicitly sets `reasoning_effort: "low"` and `max_completion_tokens: 6144` so internal reasoning tokens never starve structured JSON output. On missing key, HTTP 401/5xx, timeout, or schema failure, the backend falls back cleanly to `deterministic_fallback` / `deterministic_template_fallback` and exposes `is_llm: false` + `fallback_reason` in both API and UI.
- **Why deterministic matching & verification are retained:** Deterministic ranking guarantees repeatable, explainable scores, and the independent deterministic email verifier (`backend/outreach/verifier.py`) catches fabricated relationships, funding claims, unverified universities/employers, AI clichés, and excessive length even if an LLM claims zero warnings.

---

## 9. Environment Variables

Copy `.env.example` to `.env` (already created locally and gitignored):

| Variable | Required? | Purpose |
| :--- | :--- | :--- |
| `FOUNDERREACH_DB_PATH` | Optional | SQLite path (default `data/founderreach.db`) |
| `GROQ_API_KEY` | Optional | Enables `openai/gpt-oss-20b` via Groq; blank = deterministic fallback |
| `GROQ_MODEL` | Optional | Default `openai/gpt-oss-20b` |
| `SAFE_TEST_RECIPIENT_EMAIL` | Required for self-test send | Backend safety lock: **only** address permitted to receive test emails |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_USE_TLS`, `SMTP_FROM_EMAIL` | Optional | Enables single-recipient self-test SMTP; blank = Preview-Only mode |

---

## 10. Verification & Production Build Commands

For full installation, database population, and local operating steps, see **[Quick Start & Local Operating Guide](#quick-start--local-operating-guide-for-evaluators)** at the top of this README.

```bash
# Run all 34 offline backend, failure-mode, security, and E2E tests
pytest -v tests/

# Verify frontend TypeScript types & production build
pnpm --dir frontend run typecheck
pnpm --dir frontend run build
```

---

## 11. Reports & Documentation

- [docs/METHODOLOGY.md](docs/METHODOLOGY.md) — Complete product, data, email-finding, matching, cost, and scale methodology
- [docs/reference-analysis.md](docs/reference-analysis.md) — Mapped (`mpped.com`) analysis, evidentiary boundaries, and PRD
- [docs/matching-methodology.md](docs/matching-methodology.md) — Scoring formula, weights, and sparse-data normalization
- [docs/demo-script.md](docs/demo-script.md) — 12-step live evaluation walkthrough
- [reports/data-acquisition-report.md](reports/data-acquisition-report.md) — Live SQLite ingestion & quality metrics
- [reports/contact-discovery-cost-report.md](reports/contact-discovery-cost-report.md) — Live contact verification & cost-per-1,000 analysis
- [reports/end-to-end-test-report.md](reports/end-to-end-test-report.md) — Independent QA, 14 failure modes, security audit
- [reports/final-status-report.md](reports/final-status-report.md) — Honest completion status & limitations

---

## 12. Known Limitations

1. **Assignment prototype, not production-ready:** Single-user local SQLite architecture with no authentication, rate-limiting middleware, or production observability.
2. **Scanned PDFs (no OCR):** PyMuPDF extracts text layers only; scanned image-only PDFs are rejected with an explicit message directing the user to upload a text-selectable PDF or use manual entry.
3. **Public data coverage:** Older YC batches often lack public founder bios (`37.7%` missing bio, `72.5%` missing education in current sample); non-YC startups currently cover 13 Wikipedia-verified Indian startups alongside 232 YC India startups.
4. **No live mailbox confirmation or reply tracking:** DNS/MX does not confirm mailbox existence, and outreach reply/follow-up statuses are updated manually.
5. **External credentials not exercised live in CI:** Groq API and SMTP relay paths are tested via mocks and unconfigured fallback/safe-failure paths; live external calls require adding credentials to local `.env`.
