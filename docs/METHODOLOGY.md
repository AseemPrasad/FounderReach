# FounderReach — Product & Engineering Methodology

**Assignment:** Cold-Emailing Tool for Indian Startups (Inspired by Mapped — `https://mpped.com`)  
**Product Built:** **FounderReach** — Evidence-grounded Indian startup discovery, explainable founder matching, and safe cold-outreach studio  
**Repository / Local Stack:** Next.js 15 + Tailwind CSS + FastAPI + SQLite + Groq (`openai/gpt-oss-20b`)

---

## Executive Summary

FounderReach adapts Mapped's five-step cold-outreach workflow from investment banking to **startups in India**, built end-to-end on a self-sourced Indian startup database with **$0.00 in paid external API spend**.

Rather than building a generic bulk-email wrapper around an LLM, every architectural decision optimizes for **truthfulness, frugality, and verifiable signal**:

| Dimension | Measured Result in FounderReach |
| :--- | :--- |
| **Indian Startup Database** | **245** verified companies (`229` India HQ, `11` India office, `2` Indian-founded foreign HQ, `3` ambiguous), filtered from **6,433** raw records |
| **Founders & Provenance** | **138** founders across **67** enriched companies, backed by **495** source provenance rows (`9/9` integrity checks passing) |
| **Contact Discovery** | **297** contact candidates across **136 / 138** founders (`19` distinct published public emails across `33` rows + `258` pattern-inferred candidates; `63 / 66` domains MX-valid) |
| **LLM & Offline Resilience** | Open-weight **`openai/gpt-oss-20b`** (Groq free tier) for CV extraction & cold-email drafting, with **100% zero-key local fallback** and deterministic fact-checking |
| **Outreach Safety** | Backend hard-blocks every real founder email (`HTTP 403`) and restricts test sending exclusively to the user's own configured inbox |
| **Automated Verification** | **34 / 34** automated backend & E2E tests passing + live full-stack verification on a real PDF resume, live Groq inference, and live SMTP self-test |

---

## 1. Approach: From Minimal Brief to Working Product

### Understanding the Core Problem
Studying Mapped (`mpped.com`) reveals why most cold-outreach tools fail candidates: generic tools optimize for **volume** (blast 500 templates), whereas high-stakes career outreach (banking or early-stage startups) is won on **relevance, truthfulness, and restraint**.

Mapped solves this through a tight five-screen loop:
1. **Add your background** — extract structured facts from a CV and a few targeting preferences.
2. **Find the right people** — rank real contacts by defensible overlap with the user.
3. **Profile view** — inspect each person's background and why they are relevant.
4. **Review and send emails** — generate a short, personalized email grounded in real commonalities, let the user edit it, and send safely.
5. **Track outreach** — monitor who was contacted and what happened next.

### Adapting Mapped to Indian Startups
Translating this to Indian startups introduces three domain-specific challenges that do not exist in a uniform investment-banking directory:
- **Messier public data:** Indian startups span YC batches, non-YC unicorns, and early-stage teams with inconsistent headquarters labels (e.g., Delaware-incorporated startups with Bengaluru engineering teams).
- **Sparse founder profiles:** Many early-stage founders do not publish detailed biographies or direct personal emails on their websites.
- **High hallucination risk:** Founders immediately spot fake familiarity, invented shared employers, or generic AI flattery ("I was truly inspired by your revolutionary journey").

### Build Sequence
To go from a minimal brief to a reliable end-to-end tool without cutting corners on credibility, I built FounderReach in strict layers:
1. **Reference teardown & schema design:** Mapped every required screen to a normalized 12-table SQLite schema (`companies`, `founders`, `sources`, `contacts`, `user_profiles` + child tables, `email_drafts`, `outreach`, `outreach_events`).
2. **Self-sourced Indian startup pipeline:** Built a polite, cached, idempotent ingestion and enrichment pipeline with row-level provenance and strict India classification.
3. **Honest contact discovery & validation:** Added multi-page public website discovery, pattern inference, DNS/MX validation, and an explicit 6-state verification taxonomy.
4. **CV ingestion & human-in-the-loop review:** Built PDF extraction (`PyMuPDF`) + structured LLM extraction (`openai/gpt-oss-20b`), forcing user review before outreach.
5. **Explainable hybrid matching:** Implemented a deterministic 5-dimension rubric plus lightweight local TF-IDF similarity and fair sparse-data handling.
6. **Evidence-grounded email drafting & deterministic verifier:** Paired compact single-founder LLM prompting with a code-based fact-checker that runs independently of the LLM.
7. **Safe outreach workflow & focused UI/UX:** Locked test sending on the backend to the user's own email and designed a clean, decluttered 7-screen Next.js interface.
8. **Independent QA & live verification:** Tested 14 failure modes, security boundaries, real PDF upload, live Groq inference, and live SMTP test delivery.

---

## 2. Data Sourcing: Building the Indian Startup Database

### How the Database Was Sourced (Zero Paid Vendors)
Every company and founder in `data/founderreach.db` comes from real, publicly accessible sources — zero synthetic companies, zero scraped login-walled LinkedIn profiles, and zero paid data APIs:

1. **Y Combinator Open-Source Directory (`yc-oss/all.json`):** Retrieved **6,415** raw global startup records with structured location, batch, industry, description, website, and status fields.
2. **Public YC Company Pages (`ycombinator.com/companies/<slug>`):** Enriched active India-relevant companies with structured founder names, roles, biographies, and public LinkedIn URLs (`156` provenance rows).
3. **Non-YC Indian Startups via Wikipedia MediaWiki API:** To avoid a YC-only bubble and include marquee Indian tech companies builders actually want to join, I curated a non-YC Indian startup seed list (**18** seeds → **13** enriched companies including **Zoho Corporation, PhonePe, Swiggy, Sarvam AI, Agnikul Cosmos, Dream11, Freshworks, InMobi, BrowserStack**) and extracted verified infobox metadata, founding history, and founder profiles via the public MediaWiki API (`49` provenance rows).
4. **Official Startup Websites:** Fetched company websites through a polite HTTP client with local disk caching, per-domain rate limiting, custom User-Agent headers, and strict **`robots.txt` compliance** (`58` provenance rows; `9` unreachable or bot-protected sites were cleanly logged rather than bypassed).

### How Startups Worth Working At Were Chosen & Classified
Rather than naively substring-matching `"India"` (which falsely captures *Indianapolis, IN* or sweeps in non-India South Asia), I built a deterministic word-boundary location classifier (`backend/pipeline/classifier.py`) with four explicit categories:

| Classification | Count | Share | Meaning |
| :--- | ---: | ---: | :--- |
| **`india_hq`** | **229** | 93.5% | Primary headquarters explicitly verified in India (Bengaluru, Mumbai, Delhi NCR, Chennai, Hyderabad, Pune, etc.) |
| **`india_operating_presence`** | **11** | 4.5% | Foreign HQ (e.g., US/Dubai) with explicit operating/engineering presence in India (e.g., Leena AI, Aerotime, Inito, Zuddl) |
| **`indian_founded_foreign_hq`** | **2** | 0.8% | Verified Indian-founded startups now headquartered abroad (Freshworks, InMobi) |
| **`ambiguous`** | **3** | 1.2% | `.in` domain or India mention without confirmed structured HQ (e.g., Vouch, Weave, Wuri) |
| **Excluded (Non-India)** | **6,183** | — | Filtered out, including **13** non-India South Asia entries (Pakistan, Bangladesh, Nepal) and US cities like Indianapolis |

To focus on startups an ambitious engineer or builder would actually target, enrichment prioritized **active YC companies (including recent 2023–2026 AI, Fintech, DevTools, and SaaS batches like Bolna AI, Ressl AI, Clueso, ShortLoop, Retape, Lab0, SuperKalam)** alongside **category-defining non-YC Indian tech companies (Sarvam AI, Agnikul Cosmos, PhonePe, Swiggy, Zoho, BrowserStack)**.

### Measured Data Quality & Honesty
- **245** total startups, **138** founders across **67** enriched companies, **495** provenance rows in `sources`.
- **9 / 9 automated data-integrity checks pass:** `0` duplicate domains, `0` duplicate company names, `0` duplicate founders per company, `0` orphan foreign keys, `0` unattributed companies or founders, and `0` malformed URLs.
- **No fabricated backfill:** Where public pages omit founder biographies (`37.7%`), education (`72.5%`), or prior employers (`75.4%`), fields are deliberately left `NULL` instead of asking an LLM to guess.

---

## 3. Email-Finding Method, Verification & Cost per 1,000 Founders

### Discovery Cascade
For each of the **138** founders across **67** companies, `backend/contacts/discovery.py` runs an ordered, auditable pipeline:
1. **Official Website Public Scan (`OFFICIAL_WEBSITE`):** Checks `robots.txt` and scans up to 4 high-signal pages (`/`, `/about`, `/team`, `/contact` or `/contact-us`, `/press`) for `mailto:` links and visible email addresses, filtering out asset filenames, third-party vendor emails, and generic `noreply@` addresses.
2. **Public Founder Profiles & Documents (`PUBLIC_FOUNDER_PROFILE` / `PUBLIC_DOCUMENT`):** Extracts explicitly listed emails from stored founder biographies and public source snippets.
3. **Structured Pattern Inference (`INFERRED_PATTERN`):** When no direct personal founder email is published and the company has a valid corporate domain, generates conservative corporate patterns (`first@domain`, `first.last@domain`) explicitly tagged as **unverified research candidates** — never disguised as confirmed addresses.

### 4-Stage Validation & 6-State Honesty Taxonomy
Every candidate passes through four deterministic stages (`backend/contacts/validator.py`):
1. **Syntax check:** Strict RFC-style validation and domain normalization.
2. **DNS domain check:** `A` / `AAAA` / `NS` / `SOA` lookup via `dnspython` (distinguishing `NXDOMAIN` from transient `NoNameservers` / timeout).
3. **DNS MX check:** Queries mail exchanger records (`MX`) to confirm whether the domain publishes active mail servers (e.g., Google Workspace, Microsoft 365).
4. **Honest status classification:**
   - `PUBLICLY_CONFIRMED` — exact address observed on an official public page.
   - `DOMAIN_VALID` — non-inferred address on an MX-valid domain (mailbox unconfirmed).
   - `INFERRED` — pattern-constructed candidate; **never** marked verified even if MX is valid.
   - `CATCH_ALL` — domain known to accept any local part.
   - `UNKNOWN` — transient DNS failure or insufficient signal.
   - `INVALID` — failed syntax or `NXDOMAIN`.

**Critical verification honesty:** DNS and MX validation prove *only* that the company domain exists and accepts email. They do **not** prove that `first@domain` exists or belongs to that founder. I intentionally avoided unauthenticated SMTP `RCPT TO` probing because major providers (Google Workspace, Microsoft 365, Cloudflare Email Routing) either reject probes, report false-positive catch-alls, or blacklist probing IPs.

### Measured Sample Results (138 Founders, 67.8 Seconds Runtime)
- **Founders covered:** **136 / 138** (98.6%) have at least one contact candidate (**297** total rows across **173** HTTP pages checked and **66** unique DNS domains resolved).
- **Published public emails found:** **19 distinct public addresses** (**33** founder rows, 11.1%) — consisting of **3 direct personal founder emails** (`samrath@ecomp.so`, `shubham@kailashlabs.com`, `sahil@retape.ai`) and **16 official founder/company inboxes** (`founders@lab0.ai`, `founders@ramain.ai`, `founders@frekil.com`, `hello@bolna.ai`, `hello@ressl.ai`, `hello@superkalam.com`, `press@browserstack.com`, etc.).
- **Inferred candidates:** **258** rows (`INFERRED`, 86.9%), **4** `UNKNOWN` (1.3%), **2** `INVALID` (0.7%).
- **MX readiness:** **63 / 66** distinct startup domains (**95.5%**) have valid MX records.

### Cost per 1,000 Founders (Measured & Extrapolated)
Honest cost accounting separates **external vendor charges**, **compute/infrastructure**, **domain/sending services**, and **human time** (never claiming "free" when human review is required):

| Cost Component | Measured (`138` founders) | Extrapolated per `1,000` Founders | Notes |
| :--- | ---: | ---: | :--- |
| **1. External API / vendor spend** | $0.00 | **$0.00** | Public HTTP + `dnspython` only |
| **2. Compute infrastructure** | $0.0001 (67.8s) | **~$0.001** (0.14 hrs) | Amortized on a $5/mo 1-vCPU worker; <150 MB disk |
| **3. Domain & sending setup** | $0.00 | **$0.00** (local test) / ~$1–$2/mo amortized | Dedicated outreach domain optional for production |
| **4. Human QA & spot-checking** | ~15 mins | **~1.5 hours** | Auditing edge cases, broken domains, false positives |
| **4b. Optional manual research** | — | **~18 hours** (for top targets only) | Manually checking podcasts, Substacks, GitHub commits when no public email exists |

**If upgraded for production bounce-rate reduction (optional paid tiers):**

| Tier | Approach | Estimated External Cost / 1,000 Founders | Trade-Off |
| :--- | :--- | ---: | :--- |
| **Tier 0 (Built & Tested)** | Public HTML + DNS/MX | **$0.00** | Zero API cost; direct mailboxes unverified |
| **Tier 1 (Recommended Production)** | Tier 0 + pay-as-you-go bulk email verifier (e.g., MillionVerifier / Bouncer) run *only* on ~1,800 `INFERRED` candidates | **$2 – $14** | Adds vendor-managed mailbox & catch-all scoring without risky self-hosted SMTP probing |
| **Tier 2 (Commercial B2B APIs)** | Hunter / Apollo / Prospeo credits ($0.03–$0.10/contact) | **$30 – $100+** | Higher direct-email recall, though coverage still drops on very early Indian startups |

---

## 4. Matching and Personalisation

### Explainable Hybrid Matching Engine
Rather than black-box LLM ranking (which is expensive, non-deterministic, and hard to explain), ranking in `backend/matching/engine.py` uses a **transparent 5-dimension weighted rubric** (all weights configurable per query):

| Dimension | Default Weight | What Is Compared |
| :--- | ---: | :--- |
| **Skills Overlap** | **30%** | Exact + canonical concept overlap between user skills/project tech and founder skills/company product stack |
| **Education & Experience** | **20%** | Exact institution (`1.0`), alumni tier such as IIT/NIT/BITS/IIM (`0.65`), shared STEM background (`0.35`); exact shared employer (`1.0`), Indian startup ecosystem (`0.55`), global big-tech (`0.50`) |
| **Industry Relevance** | **20%** | Cluster + lexical overlap between user target industries/domains/goals and company sector & description |
| **Background & Project Relevance** | **15%** | 65% deterministic project-to-product keyword overlap + **35% pure-Python TF-IDF cosine similarity** (unigrams + bigrams over the startup corpus — zero embedding APIs or vector DBs) |
| **Geographic Relevance** | **15%** | Exact Indian city match (`1.0`, e.g. Bengaluru ↔ Bengaluru), India preference + India HQ (`0.90`), Remote + India (`0.80`), Foreign HQ with India office (`0.55`), different city (`0.45`) |

**Handling Sparse Public Data Fairly:**
Public founder profiles frequently miss education or past-employer details. Scoring missing data as `0.0` would unfairly bury strong startups whose founders simply have sparse YC bios. Instead, any dimension missing observable public data receives a **neutral prior (`0.40`)** and is explicitly disclosed under `missing_information`:
- Strong verified multi-signal matches score **85–95**.
- High-fit sparse profiles (e.g., exact Bengaluru + AI match, blank bio) score **55–62** — surfaced honestly below verified multi-signal matches without getting buried.
- Actual mismatches score **5–25**.

During QA, testing also caught and fixed a real matching bug: substring matching `"mba"` inside `"IIT BoMBAy"`. Matching now uses strict word-boundary token checks with a dedicated regression test.

### Keeping Every Email True, Concise, and Personal
Email generation (`backend/outreach/context.py`, `generator.py`, `verifier.py`) uses a **three-layer anti-hallucination design**:
1. **Scoped Context Only:** The LLM never receives the full database. It receives a compact JSON object for a *single* `(user_profile, founder, company)` pair containing only reviewed profile facts, verified match commonalities, contact reliability, source URLs, and the user's outreach goal.
2. **Strict Structured Output:** Groq (`openai/gpt-oss-20b`) must return a Pydantic-validated JSON object containing `subject`, `body`, `personalization_points_used`, `evidence_references`, `claims_requiring_user_confirmation`, and `unsupported_claim_warnings`. Prompt instructions enforce 65–145 words and ban AI clichés (*"hope this finds you well"*, *"truly inspiring"*, *"game-changing"*, *"synergy"*).
3. **Independent Deterministic Fact-Checker (`verifier.py`):** The LLM is **never** trusted as its own sole fact-checker. Before displaying any draft, deterministic Python code checks:
   - Word count and conciseness bounds.
   - Banned AI cliché / flattery phrases.
   - Fabricated familiarity (*"great meeting you"*, *"following up on our call"*, *"referred by"*).
   - Unverified funding/acquisition/revenue claims not present in source text.
   - Unverified institutions, employers, or personalization points missing evidence tokens.
   - Missing founder email or unreviewed CV status (`PENDING_REVIEW`).

---

## 5. Tools and AI Used

### Models & External Services
- **Open-Weight LLM — `openai/gpt-oss-20b` (via Groq API free tier):** Used for two bounded structured-JSON tasks: (1) extracting structured fields with verbatim `evidence_quote` snippets from uploaded PDF resumes, and (2) drafting concise cold emails from compact single-founder context.
  - **Honest disclosure:** While `gpt-oss-20b` is open-weight, calling it through Groq's hosted endpoint requires a free `GROQ_API_KEY`. To strictly respect the *"no API keys needed"* constraint, **every LLM path has a transparent, first-class local deterministic fallback** (`deterministic_fallback` for CV parsing and `deterministic_template_fallback` for email drafting) so any evaluator can run the full tool locally with zero keys.
  - **Real-world engineering fix during live testing:** `openai/gpt-oss-20b` is a **reasoning model** whose internal reasoning tokens share the completion token budget. On a rich real-world PDF resume, an initial `max_tokens: 1600–2200` budget was consumed entirely by internal reasoning, causing empty content and Groq `HTTP 400 (json_validate_failed)`. Setting `reasoning_effort: "low"` and `max_completion_tokens: 6144` (plus a single schema-validated retry) cut email generation to **~0.5 seconds** and resolved extraction cleanly across complex multi-project resumes.
- **Gmail SMTP (`smtp.gmail.com:587`, optional):** Used exclusively for single-recipient self-test delivery to `SAFE_TEST_RECIPIENT_EMAIL`; when unconfigured, the app runs cleanly in preview-only mode.

### Free & Open-Source Software Stack
- **Backend & Data:** Python 3.13, `uv`, FastAPI, Uvicorn, Pydantic v2, SQLite3, `pymupdf` (PyMuPDF for fast local PDF text extraction), `dnspython`, `beautifulsoup4`, `requests`, `pytest`.
- **Frontend:** Next.js 15 (App Router), React 19, TypeScript, Tailwind CSS 3.4, `lucide-react`, `pnpm`.
- **AI Coding Workflow:** Used **Antigravity** (AI coding assistant) iteratively to plan the architecture, implement modular backend/frontend services, write 34 automated unit/integration/QA tests, catch edge-case defects, and refine UI copy — while validating live against real data, a real personal PDF resume, live Groq responses, and live SMTP test sending.

---

## 6. Tech Stack and Architecture

### System Architecture Flow
1. **Browser UI (Next.js 15 + Tailwind CSS, port 3000):** Renders 7 focused workspaces — Overview, My Profile, Discover Founders, Founder Details, Email Studio, Outreach Tracker, and Data & Sources — with zero secrets in client bundles.
2. **Runtime API Proxy (`frontend/src/app/api/[...path]/route.ts`):** Forwards all `/api/*` requests (including multipart PDF uploads) dynamically to `BACKEND_ORIGIN` at runtime, avoiding CORS fragility and Next.js build-time port lock-in.
3. **Application API (FastAPI, port 8000):** Five clean routers (`overview`, `profiles`, `matches`, `emails`, `outreach`) enforcing Pydantic validation, backend test-send restrictions (`403` on real founder addresses), and secret-free error handling.
4. **Core Domain Services (`backend/`):**
   - `pipeline/` — YC + Wikipedia + official website ingestion, India classifier, bio parser, quality auditor.
   - `contacts/` — polite website discovery, pattern generator, DNS/MX validator, cost reporter.
   - `profile/` — PyMuPDF extractor, Groq/deterministic structured parser, repository.
   - `matching/` — weighted rubric engine + pure-Python TF-IDF semantic helper.
   - `outreach/` — compact context builder, Groq/template generator, deterministic verifier, safe SMTP sender, tracker.
5. **Persistence (`data/founderreach.db` — SQLite):** Single portable relational file with `PRAGMA foreign_keys = ON`, parameterized queries throughout, 12 normalized tables, and idempotent upserts.

### Why These Choices
- **SQLite over Postgres/Mongo for v1:** Zero setup friction for an evaluator cloning the repo, instant local durability across restarts, full relational integrity, and sub-10ms queries across hundreds of startups.
- **FastAPI + Next.js over Streamlit:** Gives strict API boundaries, real frontend UX polish in the spirit of Mapped, clean separation between server-side secrets (`.env`) and browser code, and straightforward production scalability.
- **Pure-Python TF-IDF over vector databases:** Delivers genuine semantic matching across project descriptions and company bios with zero RAM bloat, zero external embedding API keys, and zero latency overhead.

---

## 7. Costs: Current Run vs. Production Scale

### Current Tested Setup (Measured)
- **External API charges:** **$0.00** (Groq free tier + free public sources + free DNS + Gmail App Password for self-testing).
- **Infrastructure:** **$0.00** local execution (equivalent to **~$0.001** in cloud compute for 1,000 founders on a $5/mo VM).
- **Storage:** **< 20 MB** total SQLite database + cached HTML.

### Estimated Cost at Production Scale
Assuming a live SaaS product serving **1,000 Monthly Active Users** (each researching ~50 founders and generating ~25 emails/month = **25,000 emails + 1,000 CV extractions/month**, plus refreshing **10,000 startup founders/month**):

| Cost Category | 1,000 Founders (Batch / MVP) | 10,000 Founders / 1,000 MAU (Production) | Assumptions |
| :--- | ---: | ---: | :--- |
| **LLM Inference (`openai/gpt-oss-20b` on Groq paid tier)** | **~$0.75 – $1.50** | **~$20 – $35 / mo** | ~2,500 input + ~500 output tokens per email (~$0.075/M in, $0.30/M out ≈ $0.0003–$0.001/email) |
| **App + DB Hosting** | $0 (local) or $5/mo VPS | **$35 – $65 / mo** | Managed Postgres ($15–$25) + API/worker container ($15–$25) + Vercel/Frontend ($0–$20) |
| **Email Verification (Tier 1 bulk verifier, cached 30d)** | **$2 – $14** | **$20 – $140 / mo** | Only verifying `INFERRED` addresses once and caching globally across all users |
| **Domain, Transactional Email & Monitoring** | $0 | **$15 – $30 / mo** | Custom domain, Resend/Postmark, Sentry/logging |
| **Total External Infrastructure Spend** | **~$3 – $16** | **~$90 – $270 / mo** | Roughly **$0.09 – $0.27 per active user/month** |

Because contact verification and startup enrichment are **shared across all users**, unit economics improve sharply with scale: verifying a founder's email once serves every candidate targeting that startup.

---

## 8. Limitations and Trade-Offs

Being transparent about what was deliberately cut — and why — is essential to sound product judgment:

1. **No mailbox-level SMTP verification or catch-all probing:** DNS/MX proves domain readiness, not individual inbox ownership. I intentionally skipped live `RCPT TO` probing to remain compliant with provider anti-abuse rules and avoid fake certainty; in production, a Tier-1 bulk verification API solves this cleanly for ~$2–$14 per 1,000 founders.
2. **Manual outreach status tracking (no automatic Gmail reply sync):** Reply detection requires Google OAuth app verification, inbox scopes, and webhook infrastructure. For an assignment where real founders must never be emailed, a clean manual 7-state tracker (`Draft` → `Test sent` → `Replied` / `Follow-up needed` / `Closed`) delivers the workflow honestly without overclaiming automation.
3. **No OCR for scanned image-only PDFs:** PyMuPDF extracts standard text-based resumes cleanly in milliseconds. Scanned image PDFs return a clear `422` message guiding users to upload a text PDF or paste text manually rather than bloating installation with Tesseract/vision OCR dependencies.
4. **Polite enrichment cap (`--max-yc-enrich 55`):** All **245** India-relevant companies are stored, while **67** are currently enriched with founder details to keep ingestion polite (~22 seconds). Raising the CLI flag enriches the remaining companies with zero code changes.
5. **Public bio sparsity:** 37.7% of YC founders lack biographies in public directory pages, and LinkedIn profiles are never scraped behind login walls. Leaving fields `NULL` and applying a `0.40` neutral matching prior trades recall for strict zero-hallucination trustworthiness.
6. **No bulk campaigns or auto-follow-ups:** Deliberately omitted to guarantee safety during evaluation and align with high-craft, one-to-one outreach.

---

## 9. Beyond the Product: Shaping FounderReach Beyond Mapped

Mapped proves that structured matching + personalized drafting beats blank-page cold outreach in a structured vertical like investment banking. If I were the founder or product owner taking FounderReach from this prototype into a breakout product for the startup ecosystem, here is how I would push well beyond Mapped:

### 1. From Static Resumes to "Why Reach Out This Week" (Trigger Signals)
In investment banking, shared school and firm pedigree drive replies. In early-stage startups, **timing and product insight** drive replies.
- **Trigger-Event Engine:** Continuously ingest lightweight public signals — fresh seed/Series A announcements, YC Demo Day launches, Product Hunt/Hacker News launches, new engineering blog posts, GitHub release tags, and founder hiring posts on X.
- **Dynamic Ranking Boost:** Surface founders with a live *"Why now"* tag (e.g., *"Raised Seed 12 days ago · just launched Voice API v2"*) so users reach out when the founder is actively feeling hiring or product pain.

### 2. Proof-of-Work Micro-Pitches (Instead of Bio Flattery)
Founders skim 50 generic *"I loved your journey"* emails a week and reply to the 1 person who actually used their product.
- **Product + Portfolio Synthesis:** Given a candidate's GitHub projects and the startup's public docs/landing page/changelog, help the candidate attach a **concrete 1-sentence proof-of-work observation** (e.g., a relevant side project benchmark, an SDK integration idea, or a sharp product edge case) — still verified against real URLs so nothing is fabricated.

### 3. Warm-Path First, Cold-Email Second
Cold outreach should be the fallback, not the default.
- **Warm Intro Graph:** Map 2nd-degree overlaps across alumni networks, former startup colleagues, and mutual angel/VC communities so FounderReach tells the user: *"You have a warm path via [Former Colleague] who overlapped with [Founder] at Razorpay — request an intro first, or draft a cold note."*

### 4. Closing the Outcome Loop & Self-Calibrating Ranking
- **Consented Gmail/Outlook Integration:** One-click draft creation in the user's real Gmail drafts (avoiding third-party relay spam flags), automatic bounce classification (feeding back to mark bad inferred emails `INVALID` globally), and thread-based reply detection.
- **Outcome-Trained Scoring:** Use anonymized reply outcomes (which commonality type, tone, hook length, and timing signal actually earn responses by startup stage) to calibrate matching weights from a heuristic index into a data-backed conversion model.

### 5. Scaling the Engineering Architecture
- **Data Plane:** Move from SQLite to **PostgreSQL + `pgvector`** (combining deterministic faceted filters with dense semantic recall) and **Redis + async worker queues** for scheduled weekly company refreshes and shared 30-day cached Tier-1 email verification across tenants.
- **Inference Plane:** Route structured extraction and drafting across open-weight models (`gpt-oss-20b` / Llama / Qwen via Groq or self-hosted vLLM) with prompt caching and strict JSON schema enforcement to keep LLM COGS under **$0.001 per draft**.
- **Anti-Spam & Deliverability Guardrails:** Enforce per-user daily outreach caps, per-founder cooldown windows (so 40 candidates do not flood the same seed founder in one week with identical hooks), and mandatory human review before send.

### 6. Product Positioning & North-Star Metric
- **What NOT to become:** Another mass-sequencer competing with Apollo or Instantly in a race to the bottom on spam deliverability.
- **Positioning:** The **high-craft career & founder outreach copilot** — starting with ambitious engineers, PMs, and operators targeting Seed–Series B startups in India, then expanding to global startup ecosystems, angel sourcing, and design-partner discovery.
- **North-Star Metric:** **Verified Positive Replies per 10 Emails Sent** (not raw emails sent). Every feature — trigger signals, proof-of-work hooks, shared contact verification, and zero-hallucination checking — directly serves that ratio.
