# FounderReach — Contact Discovery & Cost Analysis Report

> **Generated at (UTC):** `2026-12-05T19:25:25+00:00`  
> **Latest contact run:** `2026-12-05T17:00:12+00:00` → `2026-12-05T17:01:20+00:00` (67.8s)  
> **Honesty guarantee:** Every count below is queried directly from SQLite (`contacts`, `contact_runs`, `founders`, `companies`). DNS/MX validation is never equated with confirmed mailbox existence.

## 1. Measured Pipeline Output

| Metric | Measured Value |
| :--- | ---: |
| Companies processed (with >= 1 founder) | 67 |
| Founders processed | 138 |
| Founders with >= 1 contact record | 136 (98.6%) |
| Total contact candidate rows stored | 297 |
| **Public emails discovered (distinct addresses)** | **19** (3 personal founder + 16 published company/founder inboxes) |
| Public email contact rows attributed to founders | 33 (covering 33 founders) |
| **Inferred pattern candidates** (`INFERRED_PATTERN`) | **264** |
| **Domain-valid addresses** (`domain_status = 'VALID'`) | **291** (98.0%) |
| **MX-valid domains** (distinct domains with `mx_status = 'VALID'`) | **63 / 66** (95.5%) |
| Contact rows on MX-valid domains | 287 (96.6%) |
| **Invalid addresses** (`verification_status = 'INVALID'`) | **2** (0.7%) |
| HTTP pages checked during run | 173 |
| Unique DNS domains resolved | 66 |

### Breakdown by Verification Status Taxonomy

| Verification Status | Contact Rows | Share | Meaning |
| :--- | ---: | ---: | :--- |
| `PUBLICLY_CONFIRMED` | 33 | 11.1% | Exact address observed on a credible public source (website, bio, press, or GitHub org). |
| `DOMAIN_VALID` | 0 | 0.0% | Syntax, DNS domain, and MX passed for a non-inferred address, but mailbox is unconfirmed. |
| `INFERRED` | 258 | 86.9% | Constructed from a corporate naming pattern (`first@domain` / `first.last@domain`); NEVER verified. |
| `CATCH_ALL` | 0 | 0.0% | Domain explicitly flagged as catch-all; individual mailbox existence remains uncertain. |
| `UNKNOWN` | 4 | 1.3% | Insufficient evidence or inconclusive DNS lookup. |
| `INVALID` | 2 | 0.7% | Email syntax or DNS domain resolution failed (e.g., NXDOMAIN). |

### Breakdown by Discovery Method

| Discovery Method | Contact Rows | Share |
| :--- | ---: | ---: |
| `OFFICIAL_WEBSITE` | 33 | 11.1% |
| `PUBLIC_FOUNDER_PROFILE` | 0 | 0.0% |
| `PUBLIC_DOCUMENT` | 0 | 0.0% |
| `INFERRED_PATTERN` | 264 | 88.9% |
| `MANUAL_ENTRY` | 0 | 0.0% |

## 2. Sample Explicitly Published Public Emails Discovered

| Company | Founder | Email | Type | Discovery Method | MX Status | Source |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Efficient Computation Inc. | Samrath Chadha | `samrath@ecomp.so` | Personal Founder | `OFFICIAL_WEBSITE` | `VALID` | https://ecomp.so/ |
| Kailash Labs | Shubham Sharma | `shubham@kailashlabs.com` | Personal Founder | `OFFICIAL_WEBSITE` | `VALID` | https://www.kailashlabs.com/ |
| Retape | Sahil Singla | `sahil@retape.ai` | Personal Founder | `OFFICIAL_WEBSITE` | `VALID` | https://retape.ai/ |
| Aerotime | Piyush Narwani | `hello@aerotime.com` | Shared/Company Inbox | `OFFICIAL_WEBSITE` | `VALID` | https://www.aerotime.com/ |
| Bolna AI | Maitreya Wagh | `hello@bolna.ai` | Shared/Company Inbox | `OFFICIAL_WEBSITE` | `VALID` | https://www.bolna.ai/contact-us |
| BrowserStack | Ritesh Arora | `press@browserstack.com` | Shared/Company Inbox | `OFFICIAL_WEBSITE` | `VALID` | https://www.browserstack.com:443/ |
| Enerjazz | Ravi Bharihoke | `founders@enerjazz.tech` | Shared/Company Inbox | `OFFICIAL_WEBSITE` | `VALID` | https://www.enerjazz.tech/ |
| EthosX | Deepanshu . | `team@ethosx.finance` | Shared/Company Inbox | `OFFICIAL_WEBSITE` | `VALID` | https://www.ethosx.finance/ |
| Floworks | Sarthak Shrivastava | `business@floworks.ai` | Shared/Company Inbox | `OFFICIAL_WEBSITE` | `VALID` | https://www.floworks.ai/ |
| Frekil | Nikhil Tiwari | `founders@frekil.com` | Shared/Company Inbox | `OFFICIAL_WEBSITE` | `VALID` | https://www.frekil.com/ |
| Lab0 | Onkar Borade | `founders@lab0.ai` | Shared/Company Inbox | `OFFICIAL_WEBSITE` | `VALID` | https://lab0.ai/ |
| RamAIn | Shourya Vir Jain | `founders@ramain.ai` | Shared/Company Inbox | `OFFICIAL_WEBSITE` | `VALID` | https://ramain.ai/contact |
| Redapto | Anirudh Pupneja | `hello@redapto.com` | Shared/Company Inbox | `OFFICIAL_WEBSITE` | `VALID` | https://www.redapto.com/ |
| Ressl AI | Arushi Gandhi | `hello@ressl.ai` | Shared/Company Inbox | `OFFICIAL_WEBSITE` | `VALID` | https://ressl.ai/ |
| SuperKalam | Vimal Singh Rathore | `hello@superkalam.com` | Shared/Company Inbox | `OFFICIAL_WEBSITE` | `VALID` | https://superkalam.com/ |
| SureBright | Manish Chauhan | `hello@surebright.com` | Shared/Company Inbox | `OFFICIAL_WEBSITE` | `VALID` | https://www.surebright.com/contactus |
| Vouch | Arnav Ghatiwala | `hello@vouchwealth.com` | Shared/Company Inbox | `OFFICIAL_WEBSITE` | `VALID` | https://www.vouchwealth.com/ |
| Waybill | Rishi Laddha | `hello@waybill.to` | Shared/Company Inbox | `OFFICIAL_WEBSITE` | `VALID` | https://www.waybill.to/ |
| xPay | Aniket Gupta | `hello@xpaycheckout.com` | Shared/Company Inbox | `OFFICIAL_WEBSITE` | `VALID` | https://www.xpaycheckout.com/ |

## 3. Actual Expenses & Cost per 1,000 Founders

### A. Tested Local Configuration (Measured)

- **Actual external API / service charges:** **$0.00** in the tested configuration (public HTTP + standard DNS queries via `dnspython` only; no paid contact databases or paid verification APIs called).
- **Important honesty note:** While external API spend was **$0.00** in the tested configuration, **the entire operation is NOT zero-cost** — it consumes compute/bandwidth infrastructure and human engineering/QA time, reported separately below.

| Cost Component | Measured on Current Sample (`138` founders) | Extrapolated per 1,000 Founders | Notes |
| :--- | ---: | ---: | :--- |
| 1. External API / data-vendor charges | $0.00 | **$0.00** | Zero paid APIs used in tested configuration |
| 2. Hosting & compute infrastructure (cloud VM equivalent) | $0.0001 (67.8s) | **$0.0009** (0.14 hrs) | Amortized on a $5/mo (1 vCPU) cloud worker; local laptop marginal cost is negligible |
| 2b. Storage (SQLite + HTTP cache) | < 20 MB | < 150 MB (~$0.00–$0.02/mo) | Negligible disk footprint |
| 3. Domain & other paid services (custom domain, sending inbox, DNS) | $0.00 | **$0.00** (local test) / ~$1–$2/mo amortized if dedicated outreach domain added | No custom domain or paid sending service purchased for this assignment |

### B. 4. Estimated Human Research & Engineering Time (Reported Separately)

| Labour Activity | Estimated Time per 1,000 Founders | Why It Is Needed |
| :--- | ---: | :--- |
| Automated run QA & spot-check audit | ~1.5 hours | Auditing false-positive scraped addresses, broken sites, and domain anomalies |
| Optional manual founder-email verification (top priority targets without public email) | ~18.0 hours | Manually checking podcast bios, Substack, conference talks, or warm intro paths where websites omit founder emails |
| Initial pipeline engineering & maintenance | One-time + ~1–2 hrs/quarter | Updating parsers when source HTML/site structures evolve |

### C. Optional Production Scaling Comparison (If Paid Verification/Enrichment Were Added)

If this pipeline were scaled to production outreach where bounce-rate reduction matters, external verification APIs could be layered *only* onto `INFERRED` candidates (~1.5–2 candidates per founder without a public email):

| Production Tier | Estimated External Spend per 1,000 Founders | What You Gain |
| :--- | ---: | :--- |
| **Tier 0 (Current tested stack):** Public HTML + DNS/MX | **$0.00** (+ ~$0.01 compute + QA labour) | Honest public discovery + domain/MX readiness; individual mailboxes remain unverified |
| **Tier 1 (Add pay-as-you-go bulk email verifier):** e.g., MillionVerifier / Bouncer / ZeroBounce (~$1–$8 per 1,000 checks × ~1,800 inferred candidates) | **~$2 – $14** | Vendor-managed catch-all detection & mailbox-level bounce scoring without running your own risky SMTP probes |
| **Tier 2 (Commercial B2B contact APIs):** e.g., Hunter / Apollo / Prospeo credits (~$0.03–$0.10 per verified contact) | **~$30 – $100+** | Higher recall on direct personal work emails, subject to vendor coverage gaps in early-stage Indian startups |

## 4. Technical Limitations & Honesty Guarantees

1. **Public email availability:** Most startup founders deliberately omit direct personal work emails from public web pages to avoid spam. Consequently, public discovery finds a mix of direct personal emails (rare) and official company/founder shared inboxes (`founders@`, `hello@`, `contact@`, `press@`), while most individual founder addresses remain pattern-inferred research candidates.
2. **Domain & MX validation ≠ mailbox verification:** Stage B (DNS A/AAAA/NS/SOA) and Stage C (DNS MX) prove only that the startup's domain exists and publishes mail servers (e.g., Google Workspace or Microsoft 365). They do **not** confirm that `first@domain` exists, is active, or belongs to that founder.
3. **Catch-all domains:** Many startups configure Google Workspace or Cloudflare Email Routing as catch-all domains that accept mail for any local part (or silently drop/bounce later). Without sending mail or using specialized third-party signals, catch-all behavior cannot be proven reliably—and we intentionally avoid aggressive SMTP `RCPT TO` probing that violates provider anti-abuse policies.
4. **Mailbox privacy & anti-harvesting protections:** Websites behind Cloudflare Email Obfuscation, JavaScript-only contact forms, or `robots.txt` disallows intentionally block automated email harvesting. FounderReach respects `robots.txt` and never attempts to bypass anti-bot protections.
5. **Safe assignment boundary:** None of the discovered or inferred addresses are contacted during this assignment; all test sends are strictly locked to the user's own email address.
