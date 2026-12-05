# FounderReach — Data Acquisition Report

> **Generated at (UTC):** `2026-12-05T16:47:34+00:00`  
> **Latest pipeline run:** `2026-12-05T16:47:12+00:00` → `2026-12-05T16:47:34+00:00`  
> **Reporting guarantee:** Every figure in this document is queried directly from the SQLite database (`companies`, `founders`, `sources`, `pipeline_runs`).

## 1. Sources Used

- **Configured pipeline sources:** `https://yc-oss.github.io/api/companies/all.json; https://www.ycombinator.com/companies/<slug>; https://en.wikipedia.org/w/api.php (non-YC Indian startups); Official startup websites (robots.txt-checked)`
- **Provenance records stored in `sources` table:**
  - `yc_oss_api`: **232** provenance rows
  - `yc_company_page`: **156** provenance rows
  - `official_website`: **58** provenance rows
  - `wikipedia_company_infobox`: **30** provenance rows
  - `wikipedia_api`: **13** provenance rows
  - `wikipedia_person_summary`: **6** provenance rows

## 2. Acquisition & Classification Summary

| Metric | Count |
| :--- | ---: |
| Total raw company records retrieved (YC feed + non-YC seeds) | 6433 |
| — Retrieved from `yc-oss` (`all.json`) | 6415 |
| — Retrieved from non-YC Indian startup public sources | 18 |
| Non-India companies excluded total | 6183 |
| — Excluded non-India South Asia (Pakistan, Bangladesh, Nepal, etc.) | 13 |
| Duplicate company records deduplicated/merged | 0 |
| **Total companies stored in database** | **245** |
| — Classified as `india_hq` (India-based headquarters) | 229 (93.5%) |
| — Classified as `india_operating_presence` (Foreign HQ + India office) | 11 (4.5%) |
| — Classified as `indian_founded_foreign_hq` (Indian-founded, foreign HQ) | 2 (0.8%) |
| — Classified as `ambiguous` (Unclear / conflicting location) | 3 (1.2%) |
| Companies successfully enriched (YC page / Wikipedia / official website) | 67 (27.3%) |
| Official website enrichment failures / blocked / unreachable | 9 |
| Companies with >= 1 identified founder | 67 (27.3%) |
| **Total founders identified** | **138** |
| **Total provenance rows in `sources`** | **495** |

### Companies by Source Origin

| Source Origin | Companies |
| :--- | ---: |
| `yc_oss` | 232 |
| `wikipedia_non_yc` | 13 |

## 3. Data Quality & Integrity Checks

| Check | Violations | Status |
| :--- | ---: | :--- |
| Duplicate normalized domains in `companies` | 0 | PASS |
| Duplicate normalized names in `companies` | 0 | PASS |
| Duplicate `(company_id, normalized_name)` in `founders` | 0 | PASS |
| Orphan founders (broken `company_id` FK) | 0 | PASS |
| Companies missing source provenance | 0 | PASS |
| Founders missing source provenance | 0 | PASS |
| Invalid company website URLs | 0 | PASS |
| Invalid company domains | 0 | PASS |
| Invalid founder LinkedIn URLs | 0 | PASS |

## 4. Missing-Data Statistics

Missing fields are intentionally left `NULL` rather than filled via LLM guesswork.

### `companies` Missing Fields (out of 245 rows)

| Field | Missing Count | Missing % | Populated % |
| :--- | ---: | ---: | ---: |
| `website` | 11 | 4.5% | 95.5% |
| `domain` | 12 | 4.9% | 95.1% |
| `description` | 0 | 0.0% | 100.0% |
| `industry` | 0 | 0.0% | 100.0% |
| `batch` | 13 | 5.3% | 94.7% |
| `headquarters` | 2 | 0.8% | 99.2% |
| `country` | 2 | 0.8% | 99.2% |
| `active_status` | 0 | 0.0% | 100.0% |
| `enriched_at` | 178 | 72.7% | 27.3% |

### `founders` Missing Fields (out of 138 rows)

| Field | Missing Count | Missing % | Populated % |
| :--- | ---: | ---: | ---: |
| `current_role` | 0 | 0.0% | 100.0% |
| `biography` | 52 | 37.7% | 62.3% |
| `education` | 100 | 72.5% | 27.5% |
| `previous_employers` | 104 | 75.4% | 24.6% |
| `skills` | 87 | 63.0% | 37.0% |
| `linkedin_url` | 37 | 26.8% | 73.2% |

## 5. Non-India-HQ Categories (Operating Presence & Indian-Founded Foreign HQ)

| Company | Classification | Headquarters | Country | Reason |
| :--- | :--- | :--- | :--- | :--- |
| Aerotime | `india_operating_presence` | San Francisco | United States | Primary headquarters is outside India (San Francisco), with explicit India operating location(s): Bengaluru, KA, India. |
| Enerjazz | `india_operating_presence` | San Francisco | United States | Primary headquarters is outside India (San Francisco), with explicit India operating location(s): Delhi, DL, India. |
| EthosX | `india_operating_presence` | Claymont, DE | United States | Primary headquarters is outside India (Claymont, DE), with explicit India operating location(s): Bengaluru, KA, India, Mumbai, MH, India. |
| Inito | `india_operating_presence` | Dubai, United Arab Emirates | United Arab Emirates | Primary headquarters is outside India (Dubai, United Arab Emirates), with explicit India operating location(s): Bengaluru, KA, India. |
| Leena AI | `india_operating_presence` | New York City, NY | United States | Primary headquarters is outside India (New York City, NY), with explicit India operating location(s): New Delhi, DL, India. |
| Payfura | `india_operating_presence` | Delaware City, DE | United States | Primary headquarters is outside India (Delaware City, DE), with explicit India operating location(s): Delhi, DL, India. |
| RedBrick AI | `india_operating_presence` | Claymont, DE | United States | Primary headquarters is outside India (Claymont, DE), with explicit India operating location(s): MH, India. |
| Sanitation and Health Rights in India (SHRI) | `india_operating_presence` | Boston | United States | Primary headquarters is outside India (Boston), with explicit India operating location(s): BR, India. |
| Swadesh | `india_operating_presence` | New York City, NY | United States | Primary headquarters is outside India (New York City, NY), with explicit India operating location(s): New Delhi, DL, India. |
| Zeo Route Planner | `india_operating_presence` | San Francisco | United States | Primary headquarters is outside India (San Francisco), with explicit India operating location(s): MH, India. |
| Zuddl | `india_operating_presence` | San Francisco | United States | Primary headquarters is outside India (San Francisco), with explicit India operating location(s): TS, India. |
| Freshworks | `indian_founded_foreign_hq` | San Mateo, California, United States | United States | Primary headquarters is outside India (San Mateo, California, United States), but verified as Indian-founded (Wikipedia infobox Founded: '2010 ( 2010 ) in Chennai , India (as Freshdesk)'). |
| InMobi | `indian_founded_foreign_hq` | Singapore | Singapore | Primary headquarters is outside India (Singapore), but verified as Indian-founded (Wikipedia lead states Indian origin: 'InMobi (formerly mKhoj ) is an Indian multinational technology company , based in Bengaluru . Originally an SMS-based search engine, it now operates a mobile-first platform to enab'). |

## 6. Ambiguous Location Records

| Company | Headquarters | Country | Reason |
| :--- | :--- | :--- | :--- |
| Vouch | — | — | Description references India, but no structured headquarters location is available. |
| Weave | San Francisco | United States | Uses Indian '.in' domain (weave.in), but headquarters location (San Francisco) does not confirm India HQ. |
| Wuri | — | — | Uses Indian '.in' domain (wuri.in), but headquarters location (unknown) does not confirm India HQ. |

## 7. Sample Enriched Companies & Founder Counts

| Company | Classification | Headquarters | Batch | Domain | Origin | Founders |
| :--- | :--- | :--- | :--- | :--- | :--- | ---: |
| Zoho Corporation | `india_hq` | Chennai, Tamil Nadu, India | Non-YC | `zohocorp.com` | `wikipedia_non_yc` | 6 |
| InMobi | `indian_founded_foreign_hq` | Singapore | Non-YC | `inmobi.com` | `wikipedia_non_yc` | 4 |
| Agnikul Cosmos | `india_hq` | National Centre for Combustion Research and Development, IIT Madras, Chennai, Tamil Nadu, India | Non-YC | `agnikul.in` | `wikipedia_non_yc` | 4 |
| Groww | `india_hq` | Bengaluru, India | Winter 2018 | `groww.in` | `yc_oss` | 4 |
| PhonePe | `india_hq` | Salarpuria Softzone, Bengaluru, Karnataka, India | Non-YC | `phonepe.com` | `wikipedia_non_yc` | 3 |
| Swiggy | `india_hq` | Bengaluru, Karnataka, India | Non-YC | `swiggy.com` | `wikipedia_non_yc` | 3 |
| Gullak Money | `india_hq` | Bengaluru, India | Summer 2022 | `gullak.money` | `yc_oss` | 3 |
| Retape | `india_hq` | Bengaluru, India | Winter 2023 | `retape.ai` | `yc_oss` | 3 |
| ShortLoop | `india_hq` | Bengaluru, India | Winter 2023 | `shortloop.dev` | `yc_oss` | 3 |
| Clueso | `india_hq` | Bengaluru, India | Winter 2023 | `clueso.io` | `yc_oss` | 3 |
| Lab0 | `india_hq` | Bengaluru, India | Spring 2026 | `lab0.ai` | `yc_oss` | 3 |
| Leena AI | `india_operating_presence` | New York City, NY | Summer 2018 | `leena.ai` | `yc_oss` | 3 |
| Dream11 | `india_hq` | Mumbai, Maharashtra, India | Non-YC | `dream11.com` | `wikipedia_non_yc` | 2 |
| Sarvam AI | `india_hq` | Bengaluru, Karnataka, India | Non-YC | `sarvam.ai` | `wikipedia_non_yc` | 2 |
| Freshworks | `indian_founded_foreign_hq` | San Mateo, California, United States | Non-YC | `freshworks.com` | `wikipedia_non_yc` | 2 |

## 8. Known Source Limitations

1. **YC directory enrichment budget:** All India-relevant YC companies from `yc-oss/all.json` are ingested into `companies`, while individual YC company page & official website fetches are bounded by `--max-yc-enrich` to stay polite and fast. Unenriched older/inactive YC rows therefore have `0` founder rows until enriched.
2. **Older YC founder biographies:** Many older YC batches (e.g., 2012–2019) have `founder_bio: null` on their public YC profile page, so `education`, `previous_employers`, and `skills` remain `NULL` unless stated explicitly in the retrieved public text.
3. **Deterministic bio extraction recall vs. precision:** `bio_parser.py` uses conservative pattern matching so it never hallucinates degrees, employers, or skills. Unusual university or startup names written without explicit phrasing may be left blank (`NULL`) rather than guessed.
4. **Non-YC coverage scope:** Non-YC Indian startups are sourced from a curated seed list enriched via the public Wikipedia MediaWiki API and official websites. Startups without Wikipedia articles or machine-readable website metadata require additional public sources.
5. **Website reachability & `robots.txt`:** Some startup domains are inactive, redirect behind bot protection (HTTP 403/429), or disallow automated crawlers in `robots.txt`; these are respected and logged as enrichment failures rather than bypassed.
6. **LinkedIn URL availability:** Public YC pages frequently expose founder LinkedIn URLs, whereas Wikipedia company infoboxes do not; founder LinkedIn profiles are never scraped directly.
