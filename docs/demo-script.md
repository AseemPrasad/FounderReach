# FounderReach — 12-Step Evaluation Demo Script

> **Estimated duration:** 6–8 minutes  
> **Prerequisites:**
> 1. FastAPI running: `.venv\Scripts\python.exe -m uvicorn backend.api.app:app --reload --port 8000`
> 2. Next.js running: `pnpm --dir frontend run dev` (open `http://localhost:3000`)
> 3. Optional: Populate `GROQ_API_KEY`, `SAFE_TEST_RECIPIENT_EMAIL`, and `SMTP_*` in local `.env` before starting `uvicorn` to demonstrate live Groq `openai/gpt-oss-20b` and live self-test SMTP delivery (if left blank, the app demonstrates the clearly labelled deterministic fallback and Preview-Only mode).

---

### Step 1 — Show the Startup Database and Its Sources
- Open **Overview** (`/`) and then **Data & Sources** (`/data`).
- Point out live SQLite metrics (zero hardcoded numbers): **245 companies** (`229 india_hq`, `11 india_operating_presence`, `2 indian_founded_foreign_hq`, `3 ambiguous`), **138 founders**, and **495 provenance rows** across `yc_oss_api`, `yc_company_page`, `wikipedia_api`, and `official_website`.
- Highlight that **13 non-India South Asia companies** (Pakistan, Bangladesh, Nepal) and US false positives (`Indianapolis, IN`) were explicitly excluded, and all **9/9 data integrity checks** pass.

### Step 2 — Show Founder Profiles and Contact Evidence
- Navigate to **Founder Details** (`/founders`) or open a founder with a publicly confirmed email (e.g., **Prateek Sachan @ Bolna AI** — `hello@bolna.ai`, or **Shubham Sharma @ Kailash Labs** — `shubham@kailashlabs.com`).
- Show the **Contact Discovery & Verification Evidence** panel: email address, discovery method, verification badge (`Publicly Confirmed` vs `Inferred Pattern`), **What Was Actually Checked** (syntax, DNS domain, DNS MX), **What Remains Unverified** (no SMTP probing), and the clickable **Evidence Source** URL.

### Step 3 — Upload a CV
- Navigate to **My Profile** (`/profile`).
- Upload a text-selectable PDF CV (optionally also demonstrate uploading a blank/corrupt PDF to show the explicit HTTP `422` rejection instead of silent empty extraction).
- Fill in Industry Interests (e.g., `Fintech, AI Infrastructure`), Geographic Preferences (`Bengaluru`), and Career Objectives, then click **Extract CV & Structure Profile**.

### Step 4 — Review the Extracted Professional Profile
- Show the side-by-side **Original Extracted Text** (from PyMuPDF) and the **Editable Structured Profile** (`PENDING_REVIEW` badge + transparent Groq vs. Deterministic Fallback badge).
- Point out that explicit skills/domains are separated from the amber **Inferred Skills & Interests** box.
- Make a quick edit (e.g., add a skill or refine the objective) and click **Confirm & Save Reviewed Profile** → status updates to **Confirmed & Reviewed**. Refresh or switch profiles in the right sidebar to show SQLite reopen persistence.

### Step 5 — Show Ranked Founder Matches and Commonalities
- Navigate to **Discover Founders** (`/discover`).
- Show the ranked list sorted by the `0–100` Weighted Relevance Index (noting it is *not* a calibrated reply probability).
- Demonstrate live search, city/industry filters, the **Only founders with publicly confirmed email** toggle, and clicking **Adjust Weights** to show configurable dimension weights.

### Step 6 — Open a Founder Profile
- Click **Inspect Details** on a top-ranked match (e.g., **Bolna AI**, **xPay**, **Kailash Labs**, or **Gullak Money**).
- Walk through the 5-dimension **Explainable Match Breakdown**, **Verified Positive Commonalities** (`Your profile` ↔ `Founder/Company`), **Missing Information** (scored neutrally rather than as `0`), and the **Source Provenance** table.

### Step 7 — Generate a Personalized Email
- Click **Open in Email Studio** from the Founder Details page.
- Confirm the selected founder strip, customize the **Outreach Objective** or **Tone** (`Concise Professional` / `Technical & Direct`), and click **Generate Grounded Draft**.
- Show the active provider badge (`LLM · groq:openai/gpt-oss-20b` if `GROQ_API_KEY` is set, or `Deterministic Fallback (Not LLM)` if unset).

### Step 8 — Inspect Its Evidence and Edit It
- Review the right-hand **Deterministic Fact Verification** sidebar: `Grounding Passed`, word count (`CONCISE`), **Personalization Rationale**, **Requires Your Confirmation**, and clickable **Source Evidence**.
- Briefly edit the subject or body (optionally type `"Congrats on your $50M Series C round!"` and click **Save & Re-Verify Draft** to show the deterministic verifier immediately flagging the unsupported company claim, then remove it and save cleanly!).

### Step 9 — Save the Draft
- Click **Save to Tracker** to persist the reviewed draft into the `outreach` table (`Ready for review`).

### Step 10 — Demonstrate a Test Email to the User's Own Address
- Click **Preview Test Email** to display the safety-bannered RFC-2822 preview showing `Intended Founder (NOT EMAILED)`.
- Click **Test-Send to My Address**:
  - If `SAFE_TEST_RECIPIENT_EMAIL` and `SMTP_*` are configured in `.env`, the message transmits strictly to your own inbox and displays the honest SMTP relay acceptance note (clarifying acceptance ≠ guaranteed delivery).
  - If unconfigured, it fails safely with `[SMTP_NOT_CONFIGURED]` and directs to Preview mode.
  - Mention that any direct attempt to pass a discovered founder email to `/api/outreach/{id}/test-send` is unconditionally blocked on the backend with HTTP `403 FOUNDER_ADDRESS_BLOCKED`.

### Step 11 — Show Outreach Tracking
- Navigate to **Outreach Tracker** (`/tracker`).
- Show the saved/test-sent record with Founder, Company, Contact badge, Draft Subject, Status dropdown, timestamps, and explicit notice that reply tracking is manual.
- Change status manually (e.g., to **Follow-up needed (manual)**), add a note, click **Save Note**, and expand **Activity Log** to show the persisted audit trail.

### Step 12 — Explain Contact Discovery Costs and Limitations
- Return to **Data & Sources** (`/data`) or open [reports/contact-discovery-cost-report.md](../reports/contact-discovery-cost-report.md).
- Summarize the 4-category cost breakdown per 1,000 founders: **$0.00 external API spend** in the tested configuration, **~$0.0033 compute**, **$0.00 domain**, plus **~1.5 hrs QA audit labour** (reported separately — never claiming zero total cost), alongside the honest limitations of public email availability, catch-all domains, and DNS/MX ≠ mailbox proof.
