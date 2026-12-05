# FounderReach — Explainable Matching Engine Methodology

This document explains how FounderReach scores and ranks Indian startup founders against a user's reviewed professional profile (`backend/matching/engine.py` and `backend/matching/semantic.py`).

---

## 1. Design Philosophy

1. **Deterministic rubric first:** Ranking is driven primarily by transparent, inspectable overlap across 5 composite dimensions covering 7 professional matching aspects.
2. **Supplementary semantic signal only:** Lightweight pure-Python TF-IDF cosine similarity (unigrams + bigrams over the founder/startup corpus) is used strictly as a supplementary signal inside the background/project dimension — requiring **no paid embedding API** and **no vector database**.
3. **Missing data ≠ mismatch:** Many public founder profiles (especially older YC batches) omit education, previous employers, or biographies. Missing fields are never scored as `0.0`; instead, missing dimensions receive a neutral prior (`0.40`) and are explicitly disclosed in `missing_information`.
4. **Honest score interpretation:** The resulting `overall_score` (`0.0 – 100.0`) is a **weighted relevance index**, *not* a statistically calibrated probability of reply, interview, or hiring success.
5. **Strict evidence grounding:** Every entry in `positive_commonalities` cites both `user_evidence` and `founder_evidence` taken verbatim from stored records. No commonality is ever invented.

---

## 2. Configurable Weights & Calculation

Default weights (configurable per query via `w_skills`, `w_edu_exp`, `w_industry`, `w_background`, `w_geo`, automatically normalized to sum to `1.0`):

| Dimension | Default Weight | What Is Evaluated |
| :--- | ---: | :--- |
| `skills_overlap` | **30%** | Exact + canonical concept overlap between user `technical_skills` (+ project technologies) and founder `skills` (+ technical terms explicitly present in company description/founder bio). |
| `education_and_experience` | **20%** | Average of two sub-scores (if only one is observable, the observed sub-score is used without penalizing the missing one):<br>• **Education similarity:** exact institution (`1.0`), same alumni tier such as IIT/NIT/BITS/IIM/US-CS (`0.65`), shared STEM/CS degree background (`0.35`).<br>• **Previous employer overlap:** exact shared prior company (`1.0`), both from scaled Indian startup ecosystem (`0.55`), both from global big-tech/consulting (`0.50`). |
| `industry_relevance` | **20%** | Cluster + lexical overlap between user `industry_interests`, `domain_expertise`, and `career_objectives` vs. company `industry` and `description`. Explicit `industry_interests` matches receive a bonus over passive domain mentions. |
| `background_and_project_relevance` | **15%** | Deterministic project-to-product keyword overlap (65% when matched) blended with supplementary corpus TF-IDF cosine similarity (35%, scaled against a `0.35` short-text cosine ceiling). |
| `geographic_relevance` | **15%** | Exact city match (`1.0`, e.g., Bengaluru ↔ Bengaluru), India preference + India HQ (`0.90`), Remote preference + India presence (`0.80`), Foreign HQ with India operating presence (`0.55`), different Indian city (`0.45`), Indian-founded foreign HQ (`0.30`), explicit mismatch (`0.15`). |

### Overall Formula & Sparse-Data Normalization

For each dimension $d \in \{1..5\}$ with normalized weight $w_d$:

$$
e_d =
\begin{cases}
s_d \in [0, 1] & \text{if dimension } d \text{ has observable data on both sides (`EVALUATED`)} \\
0.40 & \text{if either side lacks public data (`MISSING\_DATA`, neutral prior)}
\end{cases}
$$

$$
\text{overall\_score} = 100 \times \sum_{d=1}^{5} w_d \cdot e_d
$$

**Why `0.40` neutral prior works fairly:**
- A **strong multi-signal match** (`0.85–1.0` across all 5 dimensions) scores **85–95**, always ranking clearly at the top.
- A **sparse founder profile** (e.g., strong industry + Bengaluru HQ match = `0.90`, with education/experience/bio unavailable) scores around **55–62** — clearly surfaced as a solid potential lead instead of being buried at ~30, while remaining honestly ranked below verified multi-signal matches.
- A **weak match or explicit mismatch** (observable data present with `0.0–0.15` overlap) scores **5–25**, cleanly pushed to the bottom.

Tie-breaking order: `(overall_score, positive_commonalities_count, has_publicly_confirmed_email, best_contact_confidence, company_name)`.
