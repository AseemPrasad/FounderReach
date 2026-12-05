# Reference Product Investigation & Requirements Mapping (`mpped.com` → FounderReach)

> **Date:** 2026-12-05  
> **Reference Product:** Mapped (`https://mpped.com`)  
> **Target Product:** FounderReach (Indian Startup & Founder Cold-Outreach Research Tool)

---

## 1. Investigation Scope & Evidentiary Boundaries

Strict epistemic separation is maintained throughout this document. No authenticated screen or live UI behavior has been invented.

### A. Directly Observed Behaviour (Live Interactive Session)
- **None completed in this session.** Attempting to inspect `https://mpped.com` via the Chrome DevTools browser agent failed before page load because Chrome remote debugging is not active on this machine (`DevToolsActivePort` missing at `C:\Users\aseem\AppData\Local\Google\Chrome\User Data\DevToolsActivePort`).
- No account registration was performed, and no authenticated screens were accessed.

### B. Behaviour Inferred from Publicly Available Descriptions
- Indexed public pages on `mpped.com` (landing/overview, feature descriptions, billing/terms, and privacy summaries retrieved via web search) plus the assignment specification describing Mapped's 5 core screens.
- All entries in Section 2 and Section 3 drawn from these sources are explicitly labeled **`Inferred (Public Descriptions)`**.

### C. Behaviour We Could Not Verify
- Live landing page visual layout, typography, navigation structure, and exact CTA copy.
- Registration/sign-up flow mechanics (e.g., whether Google OAuth, Microsoft OAuth, email/password, or magic-link login is used; whether a credit card or promo code is required for a free trial).
- All authenticated screens: CV parser UI and error handling, search/filter facet layout, ranking sort controls, exact match-reason presentation, individual banker profile schema, prompt/template editing controls, Gmail/Outlook OAuth consent flow, real-time bounce detection, and exact outreach tracker columns/views.
- **Recommended Human Verification Step:** The human developer can either enable Chrome remote debugging (`chrome://inspect/#remote-debugging`) or sign into `https://mpped.com` directly and inspect the authenticated screens (onboarding, people list, profile drawer, email studio, tracker) to confirm UI ergonomics and share any notes/screenshots before Milestone 7 (frontend polish).

---

## 2. Workflow Investigation Across the 10 Reference Areas

| # | Workflow Area | Evidence Tier | Findings & Limitations |
| :--- | :--- | :--- | :--- |
| 1 | **Landing page & product positioning** | `Inferred (Public Descriptions)` + `Unverified (Visuals)` | Positioned as an AI-powered networking and cold-outreach platform for students and early-career candidates recruiting into **investment banking** (focused on landing coffee chats and referrals). Exact visual hierarchy and screenshots could not be observed directly. |
| 2 | **Registration & onboarding** | `Inferred (Public Descriptions)` + `Unverified (Live Auth)` | Account sign-in/sign-up is hosted on `mpped.com`. Billing terms describe Pro subscriptions ($24.99/week, $49.99/month, $112.49/quarter) with promo/trial codes. Exact auth methods, trial gating, and onboarding wizard steps could not be verified without authenticating. |
| 3 | **User profile / background input** | `Inferred (Public Descriptions)` | Users upload a resume/CV (PDF drag-and-drop) parsed by LLMs to extract education, work history, and background, plus answer supplementary context questions (hometown, schools, languages, shared interests). Exact field editing UI is unverified. |
| 4 | **Search & discovery workflow** | `Inferred (Public Descriptions)` | Indexes investment banking professionals and surfaces a ranked list filtered/matched against the user's background (firm, group, office, alma mater, hometown, prior experience). Exact search bar, filter facets, and pagination UX are unverified. |
| 5 | **People / founder profile presentation** | `Inferred (Assignment Brief & Public Descriptions)` | Shows each target person's experience and background so the user can inspect context before emailing. Exact layout (side drawer vs. full page), external profile links, and data provenance display are unverified. |
| 6 | **Match relevance & commonality explanations** | `Inferred (Assignment Brief & Public Descriptions)` | Ranks contacts by what they share with the user (shared university/alma mater, hometown, prior companies, mutual interests) and presents the reason each person is relevant. Exact scoring transparency (numeric score vs. qualitative tags) is unverified. |
| 7 | **Email generation** | `Inferred (Public Descriptions)` | Drafts personalized first-outreach / coffee-chat cold emails built from the user's CV facts and shared commonalities with the recipient. Mentions custom templates, signatures, and prompt tweaks. Exact length/tone defaults and grounding safeguards are unverified. |
| 8 | **Email review & editing** | `Inferred (Public Descriptions)` | Users review and edit generated drafts before sending, can save drafts, and can attach their resume. Exact inline editor UX and regeneration controls are unverified. |
| 9 | **Sending workflow** | `Inferred (Public Descriptions)` | Connects directly to the user's Gmail or Outlook account to send without third-party branding, with send-time scheduling and automated multi-touch follow-ups (Day 7, 14, 21). Exact OAuth scopes and rate limits are unverified. |
| 10 | **Outreach tracking** | `Inferred (Public Descriptions)` | Tracks outreach lifecycle (sent, replies, bounces, follow-up reminders), prevents duplicate outreach to already-contacted people, syncs booked coffee chats to calendar, and stores interaction notes. Exact UI layout (table vs. Kanban) is unverified. |

---

## 3. Feature-by-Feature Requirements Mapping

| Feature | Evidence Tier | What the User Does (Mapped) | What the Product Displays (Mapped) | Data Required | FounderReach Equivalent Implementation | Priority / Scope |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Account Auth & Subscription Billing** | `Inferred` / `Unverified` | Signs up, selects Pro plan or trial code, manages subscription. | Sign-in gate, billing dashboard. | Auth credentials, Stripe/billing state. | **Skip billing & multi-tenant auth.** Single local user workspace with profile persistence in SQLite. | **Outside Assignment Scope** |
| **CV Upload & Background Extraction** | `Inferred` | Uploads PDF resume and answers short context prompts. | Extracted education, past companies, skills, interests. | Raw CV file/text + structured user profile JSON + questionnaire answers. | Upload `.pdf`/`.docx`/`.txt` CV or manual profile + 4 short answers; extract structured facts via `GroqProvider` (`openai/gpt-oss-20b`) or clearly labeled `DeterministicFallbackProvider`; allow user to review/edit extracted facts. | **Essential** |
| **Ranked People Discovery** | `Inferred` | Browses/filters ranked list of relevant contacts. | Ranked list with role, company, relevance reasons. | Normalized startups, founders, contact reliability metadata, computed match scores & shared facts. | Ranked list of **Indian startup founders** from our self-sourced SQLite DB, with filters (sector, city, stage, contact verification tier), transparent match score breakdown, shared-fact chips, and honest contact-status badge. | **Essential** |
| **Person & Company Profile View** | `Inferred` | Clicks a contact to inspect background before writing. | Contact experience, education, company context. | Founder bio, education, past companies, startup overview, provenance URLs, contact verification signals. | Detailed founder + startup view showing bio, education, prior companies, highlighted commonalities with user, **clickable provenance links**, and full **contact discovery & DNS verification panel**. | **Essential** |
| **Explainable Match Reasons** | `Inferred` | Reads why a specific person is recommended. | Commonality summary / tags. | User facts, founder/startup facts, weighted match rubric, matched pairs. | Deterministic weighted scoring across education, past companies/ecosystem, domain/sector, skills/tech, and interests/city, showing exact matched pairs + concise summary (`Groq` or `Deterministic Fallback`). | **Essential** |
| **Grounded Email Generation** | `Inferred` | Triggers personalized cold email draft for a chosen person. | Short personalized subject + email body. | User profile facts, founder/startup facts, shared facts, tone preference. | Draft concise, evidence-backed cold email using only verified/matched facts (citing exact facts used); supports `GroqProvider` (`openai/gpt-oss-20b`) with explicit `DeterministicFallbackProvider`; tone selector (concise / technical / warm). | **Essential** |
| **Email Review, Edit & Regeneration** | `Inferred` | Reviews draft, edits subject/body, optionally regenerates. | Editable subject/body, draft status, cited evidence. | Draft email record, edit history, cited facts. | Inline subject/body editor, cited-facts verification sidebar (flags any unverified claims), save draft, regenerate with tone/angle toggle. | **Essential** |
| **Safe Test Email Sending** | `Inferred` (Mapped uses Gmail/Outlook live send) | Sends approved email from Gmail/Outlook. | Sent confirmation / delivery schedule. | Recipient contact, user's own test email, optional local SMTP config. | **Hard-locked Safe Test-Send Gateway:** NEVER sends to real founders. Sends *only* to user's configured `SAFE_TEST_RECIPIENT_EMAIL` (via optional self-SMTP) or writes an inspectable `.eml` record to a local Dry-Run Outbox, clearly showing who the intended founder would be. | **Essential** (Safe Adaptation) |
| **Outreach Tracker** | `Inferred` | Views who was contacted and updates outcomes/notes. | Pipeline status per contact, timestamps, notes. | `outreach_emails` status, `outreach_events` audit log, user notes. | Clean tracker table/pipeline (`Draft` → `Reviewed` → `Test Sent` → `Replied` → `Interview` → `Closed`), duplicate-outreach indicator, editable follow-up notes, and timestamped event log. | **Essential** |
| **Multi-Touch Drip Sequences (Day 7/14/21)** | `Inferred` | Enables automated timed follow-up emails. | Sequence schedule & pending queue. | Cron scheduler, mailbox reply webhooks. | Manual follow-up note/reminder date field in tracker (no automated background emailing). | **Outside Assignment Scope** (Manual note only is Optional) |
| **Gmail / Outlook OAuth & Calendar Sync** | `Inferred` | Connects Google/Microsoft OAuth for sending & calendar booking. | Synced calendar meetings, inbox bounce detection. | OAuth client secrets, Google/Microsoft app verification. | Not built — violates assignment's frugal/no-real-sending/minimal-infra scope. | **Outside Assignment Scope** |
| **Networking Guides Library** | `Inferred` | Reads IB recruiting guides. | Static articles. | Static editorial content. | Replaced by a focused **Data, Verification & Cost-per-1,000-Founders Methodology** view directly answering the assignment rubric. | **Optional → Adapted** |

---

## 4. Adaptation Requirements — Capabilities Unique to FounderReach

Mapped operates on an opaque, pre-built investment banking directory where users never see where a banker's data or email came from. FounderReach's core assignment differentiator is building and proving a **self-sourced Indian startup & founder database**. Consequently, FounderReach requires six first-class capabilities that Mapped does not expose:

### 1. Polite, Reproducible Indian Startup Sourcing
- Curate and ingest a real, high-signal sample of **Indian startups** (target: 25–40 real companies, 40–60 real founders) from publicly accessible, authoritative sources (e.g., official startup websites `/about`, `/team`, `/contact`, `/press`, public Y Combinator directory entries filtered to India, public GitHub organizations, and official press/announcement pages).
- Respect `robots.txt`, send an honest User-Agent, throttle requests politely, and store raw/normalized snapshots so the database is reproducible without fragile live scraping during demos.

### 2. Evidence-Backed Founder Enrichment (Zero Fabrication)
- Extract only facts directly supported by public sources: founder name, role, startup, bio summary, education (when publicly listed), prior companies (when publicly listed), sector/domain tags, location, and public profile URLs (company page, GitHub, X/Twitter, personal site, LinkedIn URL if publicly linked).
- Missing fields remain explicitly `null`/unknown — never filled by LLM guesswork or fabricated biographies.

### 3. Honest Contact Discovery (Published vs. Inferred)
- Maintain a strict hierarchy of contact discovery methods:
  1. **`published_founder_site` / `published_company_site` / `published_github` / `published_press`**: Email explicitly found on a public authoritative source (`verification_status = verified_public`) with exact `source_url`.
  2. **`generic_company_inbox`**: Published founder/company inbox such as `founders@domain` or `hello@domain` (`verification_status = generic_public_inbox`).
  3. **`pattern_inferred`**: Standard corporate pattern (`first@domain`, `first.last@domain`) generated from a verified company domain when no personal email is published (`verification_status = inferred_domain_ready` or `inferred_unverified`). Never presented as verified.

### 4. Contact Confidence & Non-Abusive Verification (+ Cost per 1,000 Founders)
- Perform honest, low-impact technical checks per candidate:
  - RFC-compliant email syntax validation.
  - Role-account and disposable-domain detection.
  - DNS `MX` record lookup (plus mail provider identification: Google Workspace, Microsoft 365, Zoho, etc.), `SPF`, and `DMARC` TXT checks via `dnspython`.
- **Critical Honesty Rule:** Clearly display in both the API and UI that **`MX present` proves only that the domain accepts email—NOT that a specific mailbox exists**. Do *not* perform aggressive SMTP `VRFY`/`RCPT TO` enumeration or catch-all probing.
- Provide a transparent **Cost per 1,000 Founders** analysis comparing:
  - Tier 0 (Free / Local DIY): Public extraction + DNS/MX/SPF/DMARC checks ($0 direct API cost; compute/time only; lower individual mailbox certainty).
  - Tier 1 (Budget Bulk Verification APIs): e.g., MillionVerifier / Bouncer / ZeroBounce pay-as-you-go for syntax + safe mailbox/catch-all checks (~$1–$8 per 1,000 emails).
  - Tier 2 (Commercial Enrichment + Verification): e.g., Hunter / Apollo / Prospeo credits (~$30–$100+ per 1,000 verified founder contacts).

### 5. Field-Level Source Attribution & Provenance
- Every startup, founder, and published contact links to `sources` and `entity_evidence` records storing `source_url`, `fetched_at`, `fact_type` (`verified` vs. `inferred`), and `snippet`.
- The UI exposes clickable source links and verified/inferred badges directly on the Founder Profile View so reviewers can audit any claim in one click.

### 6. Transparent, Explainable Matching
- Rather than an opaque "AI match score", FounderReach computes a deterministic, inspectable weighted breakdown:
  - Domain / Sector Alignment
  - Skills & Technical Overlap
  - Shared Education / Alma Mater
  - Shared Prior Companies / Ecosystem
  - Shared Location / Interests / Target Role Fit
- Every ranked card and profile view displays the exact `(user_fact ↔ founder/startup_fact)` pairs driving the score, optionally accompanied by a concise natural-language summary from Groq `openai/gpt-oss-20b` (or deterministic fallback).

---

## 5. Concise Product Requirements Document (PRD)

### Problem Statement
Job seekers and builders targeting Indian startups waste hours manually researching founders, guessing email reliability, and writing generic cold emails. Existing outreach tools like Mapped target investment banking behind paid subscriptions and opaque databases. FounderReach provides an auditable, frugal, end-to-end research-to-outreach workflow tailored to Indian startups.

### Target User
A candidate (engineer, PM, analyst, or early-career builder) looking to connect with founders of Indian startups they want to work at, using their CV and preferences to find high-relevance founders and draft grounded, personal cold emails.

### Functional Requirements
- **FR1 — Local Indian Startup & Founder Database:** Reproducible Python pipeline + SQLite store containing >= 25 real Indian startups and >= 40 real founders with deduplication and source URL provenance.
- **FR2 — Contact Discovery & Verification Engine:** Separates published emails, generic inboxes, and pattern-inferred emails; records syntax + DNS (`MX`, `SPF`, `DMARC`, mail provider) checks and confidence explanations without claiming MX proves mailbox existence.
- **FR3 — User Background Ingestion:** Supports uploading `.pdf`/`.docx`/`.txt` CVs or filling a profile form + preference answers, extracting structured facts (`education`, `past_companies`, `skills`, `interests`) with user-editable review.
- **FR4 — Explainable Ranking & Search:** Ranks all founders against the active user profile with filterable facets (sector, city, stage, contact tier) and inspectable score breakdowns + matched facts.
- **FR5 — Founder & Startup Profile View:** Displays full startup/founder facts, highlighted commonalities, clickable provenance URLs, and contact verification breakdown.
- **FR6 — Grounded Cold-Email Generation & Editing:** Generates short, personalized emails referencing only real matched facts, supports inline editing, tone selection, and regeneration, and surfaces exact cited facts.
- **FR7 — Safe Test-Send Workflow:** Hard-locked backend gateway allowing test delivery *only* to the user's own configured email (`SAFE_TEST_RECIPIENT_EMAIL`) via optional SMTP or to a local Dry-Run `.eml` Outbox—making real-founder sends technically impossible during the assignment.
- **FR8 — Outreach Tracking & Methodology View:** Tracks draft/reviewed/test-sent/replied/interview/closed statuses with notes and event audit history, plus an in-app summary of data sourcing, verification honesty, and cost per 1,000 founders.

### Non-Functional & Engineering Requirements
- **NFR1 — Provider Abstraction & Honesty:** Uses `openai/gpt-oss-20b` via Groq (`GROQ_API_KEY`) when configured, with a full deterministic fallback when unconfigured. Every response and UI view explicitly labels whether an LLM (`groq:openai/gpt-oss-20b`) or `deterministic_fallback` was used.
- **NFR2 — Zero Secrets Exposure:** No API keys or SMTP credentials in Git history, committed files, frontend bundles, or API logs.
- **NFR3 — Zero Fabricated Data:** No synthetic startups, founders, bios, emails, or URLs disguised as real sourced data.
- **NFR4 — Minimal Infrastructure:** Runs locally with Python (FastAPI + stdlib `sqlite3`) and React/Vite + TypeScript. No Docker, Redis, Postgres, or vector DB required.
- **NFR5 — Reproducibility:** Single-command DB bootstrap/seed, automated pytest suite, and clear `README.md`.

### Explicit Non-Goals
- Multi-user authentication, OAuth inbox integration (Gmail/Outlook), automated drip follow-up sequences, calendar sync, payment/subscription flows, aggressive SMTP mailbox probing, or large-scale scraping bypassing site restrictions.

---

## 6. Updated Implementation Plan

| Milestone | Deliverable | Key Acceptance Criteria |
| :--- | :--- | :--- |
| **M1. Foundation & Schema** | Isolated `git init` in `FounderReach/`, `.gitignore`, `.env.example`, Python `uv` environment, SQLite schema (`sources`, `startups`, `founders`, `entity_evidence`, `founder_contacts`, `user_profiles`, `match_results`, `outreach_emails`, `outreach_events`), FastAPI app skeleton + `/api/health`. | Clean DB bootstrap from zero; `/api/health` reports DB counts + Groq/SMTP config status safely without exposing secrets. |
| **M2. Indian Startup & Founder Pipeline** | Polite, rate-limited Python sourcing & normalization CLI (`pipeline/`) targeting authoritative public Indian startup sources; idempotent deduplication and field-level `entity_evidence` capture; committed seed snapshot (`data/`). | >= 25 real Indian startups and >= 40 real founders persisted with 100% source URL provenance; zero fabricated bios/URLs; re-running ingestion produces 0 duplicates. |
| **M3. Contact Discovery, Honest Verification & Cost Writeup** | Public email extractor + clearly-tagged pattern generator + `dnspython` MX/SPF/DMARC checker + honest confidence tiering + `docs/contact-verification-and-cost.md`. | Every contact explicitly distinguishes `verified_public` vs `generic_public_inbox` vs `inferred_*`; MX is never equated with confirmed mailbox existence; unit tests verify rules and cost-per-1,000 math is documented. |
| **M4. LLM Provider Abstraction & CV Extraction** | `GroqProvider` (`openai/gpt-oss-20b`) + `DeterministicFallbackProvider`; PDF/DOCX/TXT CV parser and `/api/profile` endpoints. | Works both with `GROQ_API_KEY` set and unset; API always returns `provider_used` and `is_llm`; user can edit and persist extracted profile facts. |
| **M5. Explainable Matching & Grounded Email Drafting** | Weighted deterministic matching engine + shared-fact pair builder + grounded email drafting & fact-citation check (`/api/matches`, `/api/emails/draft`). | Deterministic ranking with inspectable score breakdowns; drafts cite only real matched facts in both Groq and fallback modes; unit tests cover ranking and grounding. |
| **M6. Safe Test-Send Gateway & Outreach Tracker** | Hard-locked safe sender (local `.eml` dry-run + optional self-SMTP locked to `SAFE_TEST_RECIPIENT_EMAIL`) + outreach status & audit event APIs (`/api/outreach`). | Automated tests prove real founder emails can never be sent to; test sends succeed safely; outreach statuses and notes persist with event history. |
| **M7. Mapped-Inspired Frontend UI** | React + Vite + TypeScript SPA implementing all 5 workflow screens + provenance/verification panels + Methodology & Cost tab + transparent LLM/fallback badges. | Full end-to-end flow works smoothly in browser; production build passes with zero secrets in bundle. |
| **M8. End-to-End QA & Documentation** | Automated test suite, secret-leak audit, polished `README.md` with setup/reproducibility instructions and cost-per-1,000 summary. | All tests pass with and without `GROQ_API_KEY`; clean startup verified from scratch. |
