"""Explainable hybrid founder-to-user matching engine.

Primary mechanism: deterministic, configurable weighted rubric across 5 composite dimensions
covering all 7 required matching aspects:
  1. Technical skills overlap (default 30%)
  2. Education & previous employer/experience overlap (default 20%)
  3. Industry & domain relevance (default 20%)
  4. Project, product & professional background relevance (default 15%, with lightweight TF-IDF semantic supplement)
  5. Geographic relevance (default 15%)

Sparse-data fairness:
- Missing fields are NEVER scored as 0.0 mismatches.
- Missing dimensions receive a neutral prior (0.40) and are explicitly listed in `missing_information`,
  so sparse founder profiles are neither unfairly buried at 0 nor falsely inflated above strong verified matches.
- Scores are presented as a 0-100 weighted relevance index, NOT a calibrated probability of success.
"""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, Field

from backend.contacts.validator import format_contact_for_profile
from backend.matching.semantic import TfidfSemanticIndex
from backend.profile.schemas import StructuredProfile

NEUTRAL_MISSING_PRIOR = 0.40

SCORE_SCALE_NOTE = (
    "Weighted relevance index on a 0-100 scale based on observable profile overlap and "
    "neutral handling of missing fields. It is NOT a statistically calibrated probability of reply or hiring success."
)

# Canonical technical/domain skill aliases for exact & near-exact deterministic matching
SKILL_CONCEPT_MAP: dict[str, set[str]] = {
    "python": {"python", "fastapi", "django", "flask", "pytorch", "pandas", "numpy", "pyspark"},
    "ai_ml": {"ai", "artificial intelligence", "machine learning", "ml", "deep learning", "llms", "llm", "llms & generative ai", "nlp", "computer vision", "reinforcement learning", "pytorch", "tensorflow", "scikit-learn", "langchain", "voice & speech ai", "voice ai"},
    "backend_distributed": {"distributed systems", "backend", "infrastructure", "cloud", "cloud infrastructure", "cloud & infrastructure", "aws", "gcp", "azure", "kubernetes", "docker", "kafka", "microservices", "apis", "rest apis", "developer tools & apis", "developer tools", "go", "rust"},
    "frontend_fullstack": {"react", "typescript", "javascript", "typescript/javascript", "next.js", "node.js", "tailwind css", "html", "css", "frontend"},
    "data_analytics": {"sql", "postgresql", "sqlite", "mysql", "bigquery", "data engineering", "data science", "data & analytics", "analytics", "apache spark", "spark", "etl"},
    "fintech_payments": {"fintech", "payments", "fintech & payments", "upi", "banking", "credit", "lending", "wealth", "insurance", "insurtech", "tax"},
    "security": {"security", "cybersecurity", "infosec", "compliance"},
    "hardware_deeptech": {"hardware", "hardware & deeptech", "deeptech & hardware", "robotics", "embedded", "aerospace", "satellite", "semiconductor", "ev"},
    "healthcare": {"healthcare", "healthcare & biotech", "healthtech", "biotech", "genomics", "clinical"},
    "supply_chain": {"supply chain", "supply chain & logistics", "logistics", "operations", "commerce", "e-commerce", "e-commerce & marketplaces", "retail"},
    "product_growth": {"product management", "growth", "growth & gtm", "enterprise sales", "gtm", "b2b saas", "saas"},
    "web3": {"web3", "web3 & blockchain", "blockchain", "crypto"},
}

# Explicit text scan patterns to identify genuine technical skills in startup descriptions/bios
# (Industry labels like Fintech/Healthcare are scored separately in industry_relevance.)
DESCRIPTION_SKILL_PATTERNS: list[tuple[str, str]] = [
    (r"\bPython\b", "Python"),
    (r"\bTypeScript\b|\bJavaScript\b", "TypeScript/JavaScript"),
    (r"\bReact\b", "React"),
    (r"\bFastAPI\b|\bDjango\b|\bFlask\b", "Python"),
    (r"\bSQL\b|\bPostgres(?:QL)?\b", "SQL"),
    (r"\bKubernetes\b|\bDocker\b|\bAWS\b|\bGCP\b|\bcloud\b", "Cloud Infrastructure"),
    (r"\bAPI(?:s)?\b|\bdeveloper\s+tools?\b|\bSDK\b", "Developer Tools & APIs"),
    (r"\bmachine\s+learning\b|\bML\b|\bPyTorch\b|\bTensorFlow\b", "Machine Learning"),
    (r"\bAI\b|\bartificial\s+intelligence\b|\bLLM(?:s)?\b|\bagent(?:s|ic)?\b", "AI"),
    (r"\bdistributed\s+systems?\b|\binfrastructure\b", "Distributed Systems"),
    (r"\bdata\s+pipeline(?:s)?\b|\banalytics\b|\bdata\s+engineering\b", "Data & Analytics"),
    (r"\bsecurity\b|\bcybersecurity\b", "Security"),
    (r"\bvoice\b|\bspeech\b|\bASR\b", "Voice & Speech AI"),
    (r"\brobotics?\b|\bhardware\b|\bsatellite\b|\baerospace\b|\bEV\b", "Hardware & DeepTech"),
    (r"\bblockchain\b|\bweb3\b|\bcrypto\b", "Web3 & Blockchain"),
]

INSTITUTION_GROUPS: list[tuple[str, re.Pattern[str]]] = [
    ("IIT", re.compile(r"\bIIT\b|\bIndian\s+Institute\s+of\s+Technology\b", re.IGNORECASE)),
    ("NIT", re.compile(r"\bNIT\b|\bNational\s+Institute\s+of\s+Technology\b", re.IGNORECASE)),
    ("IIIT", re.compile(r"\bIIIT\b", re.IGNORECASE)),
    ("BITS", re.compile(r"\bBITS\s+Pilani\b", re.IGNORECASE)),
    ("IIM", re.compile(r"\bIIM\b|\bIndian\s+Institute\s+of\s+Management\b", re.IGNORECASE)),
    ("US_TOP_CS", re.compile(r"\b(Stanford|MIT|UC\s+Berkeley|Carnegie\s+Mellon|CMU|Caltech|Harvard|Princeton|Cornell|Columbia)\b", re.IGNORECASE)),
]

INDIAN_STARTUP_ECOSYSTEM_ORGS = {
    "flipkart", "razorpay", "swiggy", "zomato", "phonepe", "paytm", "ola", "cred",
    "meesho", "groww", "inmobi", "freshworks", "zoho", "postman", "browserstack",
    "zerodha", "udaan", "sharechat", "dream11", "zeta", "khatabook", "unacademy",
    "nykaa", "lenskart", "indmoney", "wareiq", "enterpret", "cleartax", "clear",
    "ather", "pixxel", "sarvam", "chargebee", "hasura", "zepto",
}

GLOBAL_BIG_TECH_ORGS = {
    "google", "meta", "facebook", "amazon", "microsoft", "apple", "netflix",
    "uber", "stripe", "goldman sachs", "morgan stanley", "jpmorgan", "mckinsey",
    "bcg", "bain", "atlassian", "salesforce", "oracle", "adobe", "nvidia",
    "intel", "qualcomm", "cisco", "ibm", "ibm research", "palantir", "databricks",
    "snowflake", "openai", "deepmind", "rippling", "de shaw", "d. e. shaw",
}

CITY_SYNONYMS: dict[str, str] = {
    "bangalore": "bengaluru",
    "bengaluru": "bengaluru",
    "bombay": "mumbai",
    "mumbai": "mumbai",
    "new delhi": "delhi",
    "delhi": "delhi",
    "ncr": "delhi",
    "gurgaon": "gurugram",
    "gurugram": "gurugram",
    "noida": "noida",
    "hyderabad": "hyderabad",
    "chennai": "chennai",
    "pune": "pune",
    "kolkata": "kolkata",
    "ahmedabad": "ahmedabad",
}

INDUSTRY_TAXONOMY: dict[str, set[str]] = {
    "fintech": {"fintech", "payments", "banking", "finance", "consumer finance", "credit", "lending", "wealth", "insurance", "insurtech", "tax", "upi", "accounting"},
    "ai_ml": {"ai", "artificial intelligence", "machine learning", "ml", "llm", "llms", "generative ai", "voice ai", "nlp", "computer vision", "data science", "agents"},
    "b2b_saas": {"b2b", "saas", "enterprise", "productivity", "operations", "hr", "sales", "marketing", "analytics", "workflow"},
    "devtools_infra": {"developer tools", "devtools", "infrastructure", "engineering", "cloud", "api", "apis", "security", "cybersecurity", "devops", "open source", "database"},
    "healthcare": {"healthcare", "healthtech", "biotech", "diagnostics", "therapeutics", "medical", "clinical", "wellness"},
    "commerce_consumer": {"consumer", "e-commerce", "ecommerce", "retail", "marketplace", "food", "delivery", "gaming", "social", "media", "edtech", "education"},
    "logistics_supply": {"supply chain", "logistics", "fleet", "mobility", "transportation", "manufacturing", "procurement"},
    "deeptech_hardware": {"hardware", "deeptech", "robotics", "aerospace", "space", "satellite", "ev", "electric", "energy", "climate", "semiconductor"},
    "web3": {"web3", "crypto", "blockchain", "defi"},
}


class MatchWeights(BaseModel):
    """Adjustable dimension weights (automatically normalized to sum to 1.0)."""

    skills_overlap: float = Field(default=0.30, ge=0.0, le=1.0)
    education_and_experience: float = Field(default=0.20, ge=0.0, le=1.0)
    industry_relevance: float = Field(default=0.20, ge=0.0, le=1.0)
    background_and_project_relevance: float = Field(default=0.15, ge=0.0, le=1.0)
    geographic_relevance: float = Field(default=0.15, ge=0.0, le=1.0)

    def normalized(self) -> dict[str, float]:
        raw = {
            "skills_overlap": self.skills_overlap,
            "education_and_experience": self.education_and_experience,
            "industry_relevance": self.industry_relevance,
            "background_and_project_relevance": self.background_and_project_relevance,
            "geographic_relevance": self.geographic_relevance,
        }
        total = sum(raw.values())
        if total <= 0:
            return {
                "skills_overlap": 0.30,
                "education_and_experience": 0.20,
                "industry_relevance": 0.20,
                "background_and_project_relevance": 0.15,
                "geographic_relevance": 0.15,
            }
        return {k: v / total for k, v in raw.items()}


def _split_semicolon(raw: str | None) -> list[str]:
    if not raw:
        return []
    return [part.strip() for part in raw.split(";") if part.strip()]


def _normalize_org(name: str) -> str:
    cleaned = re.sub(r"\b(inc|llc|ltd|limited|pvt|private|corp|corporation|technologies|labs)\b", "", name.lower())
    return re.sub(r"[^a-z0-9]+", " ", cleaned).strip()


def _skill_concepts(items: list[str]) -> dict[str, list[str]]:
    """Map raw skills to canonical concept buckets while preserving original labels."""
    buckets: dict[str, list[str]] = {}
    for item in items:
        low = item.strip().lower()
        if not low:
            continue
        matched_any = False
        for concept, vocab in SKILL_CONCEPT_MAP.items():
            if low in vocab or any(re.search(rf"\b{re.escape(v)}\b", low) for v in vocab if len(v) >= 3):
                buckets.setdefault(concept, []).append(item)
                matched_any = True
        if not matched_any:
            buckets.setdefault(f"exact:{low}", []).append(item)
    return buckets


def _extract_founder_company_skills(founder: dict[str, Any], company: dict[str, Any]) -> tuple[list[str], list[str]]:
    """Return (explicit_founder_skills, company_description_tech_terms)."""
    founder_skills = _split_semicolon(founder.get("skills"))
    desc_blob = " ".join(
        p for p in (company.get("description"), founder.get("biography")) if p
    )
    inferred_from_company: list[str] = []
    seen = {s.lower() for s in founder_skills}
    for pat, label in DESCRIPTION_SKILL_PATTERNS:
        flags = 0 if label in ("AI", "SQL", "Python") else re.IGNORECASE
        if re.search(pat, desc_blob, flags) and label.lower() not in seen:
            seen.add(label.lower())
            inferred_from_company.append(label)
    return founder_skills, inferred_from_company


def _extract_industry_buckets(texts: list[str]) -> dict[str, list[str]]:
    buckets: dict[str, list[str]] = {}
    for text in texts:
        low = (text or "").lower()
        if not low or low == "unknown":
            continue
        for bucket, terms in INDUSTRY_TAXONOMY.items():
            for term in terms:
                if re.search(rf"\b{re.escape(term)}\b", low):
                    buckets.setdefault(bucket, []).append(text.strip()[:80])
                    break
    return buckets


def _extract_cities(texts: list[str]) -> tuple[set[str], bool, bool]:
    """Extract normalized Indian cities + whether 'india' or 'remote' is mentioned."""
    cities: set[str] = set()
    mentions_india = False
    mentions_remote = False
    for text in texts:
        low = (text or "").lower()
        if not low:
            continue
        if re.search(r"\bindia\b", low):
            mentions_india = True
        if "remote" in low:
            mentions_remote = True
        for alias, canonical in CITY_SYNONYMS.items():
            if re.search(rf"\b{re.escape(alias)}\b", low):
                cities.add(canonical)
                mentions_india = True
    return cities, mentions_india, mentions_remote


def _score_skills(
    profile: StructuredProfile,
    founder: dict[str, Any],
    company: dict[str, Any],
    commonalities: list[dict[str, str]],
    missing_info: list[str],
    potential_relevance: list[str],
) -> tuple[float | None, str]:
    user_skills = list(
        dict.fromkeys(
            list(profile.technical_skills)
            + [tech for p in profile.projects for tech in p.technologies]
        )
    )
    founder_skills, company_skills = _extract_founder_company_skills(founder, company)
    target_skills = founder_skills + company_skills

    if not user_skills:
        missing_info.append("User profile lists no technical skills (skills dimension scored neutrally).")
        return None, "User technical skills are not provided."
    if not target_skills:
        missing_info.append("Founder and startup public text list no explicit technical skills (scored neutrally).")
        return None, "No technical skills listed in public founder/company data."

    # Exact case-insensitive matches + concept-level matches
    user_exact = {s.lower(): s for s in user_skills}
    founder_exact = {s.lower(): s for s in founder_skills}
    company_exact = {s.lower(): s for s in company_skills}

    exact_founder_hits = [user_exact[k] for k in user_exact if k in founder_exact]
    exact_company_hits = [user_exact[k] for k in user_exact if k in company_exact and k not in founder_exact]

    u_concepts = _skill_concepts(user_skills)
    t_concepts = _skill_concepts(target_skills)
    shared_concepts = sorted(set(u_concepts) & set(t_concepts))

    if not exact_founder_hits and not exact_company_hits and not shared_concepts:
        return 0.0, "No overlapping technical skills observed between your profile and this founder/company."

    # Score based on recall of target skills + overlap richness
    concept_ratio = len(shared_concepts) / max(min(len(u_concepts), len(t_concepts)), 1)
    exact_bonus = min(0.30, 0.15 * len(exact_founder_hits) + 0.10 * len(exact_company_hits))
    score = min(1.0, round(0.70 * concept_ratio + exact_bonus, 4))

    if exact_founder_hits:
        commonalities.append(
            {
                "dimension": "skills_overlap",
                "summary": f"Shared technical skills directly listed on founder profile: {', '.join(exact_founder_hits[:5])}",
                "user_evidence": f"Profile technical skills: {', '.join(exact_founder_hits[:5])}",
                "founder_evidence": f"Founder skills: {founder.get('skills')}",
            }
        )
    elif shared_concepts:
        matched_user = []
        matched_target = []
        for c in shared_concepts[:4]:
            matched_user.extend(u_concepts[c][:2])
            matched_target.extend(t_concepts[c][:2])
        matched_user = list(dict.fromkeys(matched_user))
        matched_target = list(dict.fromkeys(matched_target))
        if founder_skills and any(m in founder_skills for m in matched_target):
            commonalities.append(
                {
                    "dimension": "skills_overlap",
                    "summary": f"Related technical capabilities: {', '.join(matched_user[:4])} ↔ {', '.join(matched_target[:4])}",
                    "user_evidence": f"Profile skills: {', '.join(matched_user[:4])}",
                    "founder_evidence": f"Founder/company technical focus: {', '.join(matched_target[:4])}",
                }
            )
        else:
            potential_relevance.append(
                f"Startup technical focus ({', '.join(matched_target[:4])}) aligns with your skills ({', '.join(matched_user[:4])})."
            )
            commonalities.append(
                {
                    "dimension": "skills_overlap",
                    "summary": f"Company technical stack/focus overlaps with your skills: {', '.join(matched_user[:4])}",
                    "user_evidence": f"Profile skills: {', '.join(matched_user[:4])}",
                    "founder_evidence": f"Startup description mentions: {', '.join(matched_target[:4])}",
                }
            )

    if not founder_skills:
        missing_info.append("Founder's individual skills are not listed publicly; skills evaluated from startup description.")

    detail = (
        f"Matched {len(shared_concepts)} technical concept(s) "
        f"({len(exact_founder_hits)} direct founder skill match(es), {len(exact_company_hits)} startup-level match(es))."
    )
    return score, detail


def _score_education_and_experience(
    profile: StructuredProfile,
    founder: dict[str, Any],
    commonalities: list[dict[str, str]],
    missing_info: list[str],
) -> tuple[float | None, str]:
    user_institutions = [
        e.institution for e in profile.education if e.institution and e.institution.lower() != "unknown"
    ]
    user_degrees = [
        e.degree for e in profile.education if e.degree and e.degree.lower() != "unknown"
    ]
    founder_edu = _split_semicolon(founder.get("education"))

    user_orgs = list(
        dict.fromkeys(
            [o for o in profile.previous_organizations if o and o.lower() != "unknown"]
            + [w.organization for w in profile.work_experience if w.organization and w.organization.lower() != "unknown"]
        )
    )
    founder_orgs = _split_semicolon(founder.get("previous_employers"))

    # --- Education sub-score ---
    edu_score: float | None = None
    if not user_institutions:
        missing_info.append("User education institution is not specified (education sub-score treated neutrally).")
    elif not founder_edu:
        missing_info.append("Founder education is not listed in public sources (education sub-score treated neutrally).")
    else:
        edu_score = 0.0
        degree_only_tokens = {"mba", "b.tech", "btech", "m.tech", "mtech", "b.e.", "b.e", "b.s.", "m.s.", "phd", "ph.d.", "b.sc", "m.sc", "dual degree"}
        founder_institutions = [fe for fe in founder_edu if fe.strip().lower() not in degree_only_tokens]

        # Exact institution match (word-boundary safe; never match degree tokens like 'mba' inside 'bombay')
        exact_inst_hit: tuple[str, str] | None = None
        for ui in user_institutions:
            ui_low = ui.strip().lower()
            if len(ui_low) < 4 or ui_low in degree_only_tokens:
                continue
            for fe in founder_institutions:
                fe_low = fe.strip().lower()
                if len(fe_low) < 4:
                    continue
                if ui_low == fe_low or (
                    len(ui_low) >= 5
                    and len(fe_low) >= 5
                    and (
                        re.search(rf"\b{re.escape(ui_low)}\b", fe_low)
                        or re.search(rf"\b{re.escape(fe_low)}\b", ui_low)
                    )
                ):
                    exact_inst_hit = (ui, fe)
                    break
            if exact_inst_hit:
                break

        if exact_inst_hit:
            edu_score = 1.0
            commonalities.append(
                {
                    "dimension": "education_and_experience",
                    "summary": f"Shared alma mater: {exact_inst_hit[0]}",
                    "user_evidence": f"Education: {exact_inst_hit[0]}",
                    "founder_evidence": f"Founder education: {founder.get('education')}",
                }
            )
        else:
            # Same university system/tier (e.g. IIT Bombay <-> IIT Delhi)
            u_groups = {
                grp for grp, pat in INSTITUTION_GROUPS if any(pat.search(ui) for ui in user_institutions)
            }
            f_groups = {
                grp for grp, pat in INSTITUTION_GROUPS if any(pat.search(fe) for fe in founder_edu)
            }
            shared_grp = sorted(u_groups & f_groups)
            if shared_grp:
                edu_score = 0.65
                commonalities.append(
                    {
                        "dimension": "education_and_experience",
                        "summary": f"Similar academic background ({'/'.join(shared_grp)} alumni network)",
                        "user_evidence": f"Education: {', '.join(user_institutions[:2])}",
                        "founder_evidence": f"Founder education: {founder.get('education')}",
                    }
                )
            else:
                # Shared CS / engineering degree family
                u_stem = any(re.search(r"\b(B\.?Tech|M\.?Tech|B\.E\.|Computer\s+Science|Engineering|CS)\b", d, re.IGNORECASE) for d in user_degrees)
                f_stem = any(re.search(r"\b(B\.?Tech|M\.?Tech|B\.E\.|Computer\s+Science|Engineering|IIT|NIT|BITS|IIIT)\b", fe, re.IGNORECASE) for fe in founder_edu)
                if u_stem and f_stem:
                    edu_score = 0.35
                    commonalities.append(
                        {
                            "dimension": "education_and_experience",
                            "summary": "Shared engineering / technical academic background",
                            "user_evidence": f"Degree: {', '.join(user_degrees[:2])}",
                            "founder_evidence": f"Founder education: {founder.get('education')}",
                        }
                    )

    # --- Previous employer / experience sub-score ---
    exp_score: float | None = None
    if not user_orgs:
        missing_info.append("User profile lists no previous organizations (prior-employer sub-score treated neutrally).")
    elif not founder_orgs:
        missing_info.append("Founder previous employers are not listed in public sources (prior-employer sub-score treated neutrally).")
    else:
        exp_score = 0.0
        u_norm_map = {_normalize_org(o): o for o in user_orgs if _normalize_org(o)}
        f_norm_map = {_normalize_org(o): o for o in founder_orgs if _normalize_org(o)}
        shared_orgs = [u_norm_map[k] for k in u_norm_map if k in f_norm_map]

        if shared_orgs:
            exp_score = 1.0
            commonalities.append(
                {
                    "dimension": "education_and_experience",
                    "summary": f"Shared previous employer: {', '.join(shared_orgs[:3])}",
                    "user_evidence": f"Previous organizations: {', '.join(shared_orgs[:3])}",
                    "founder_evidence": f"Founder previous employers: {founder.get('previous_employers')}",
                }
            )
        else:
            u_in_startup = any(k in INDIAN_STARTUP_ECOSYSTEM_ORGS for k in u_norm_map)
            f_in_startup = any(k in INDIAN_STARTUP_ECOSYSTEM_ORGS for k in f_norm_map)
            u_bigtech = any(k in GLOBAL_BIG_TECH_ORGS for k in u_norm_map)
            f_bigtech = any(k in GLOBAL_BIG_TECH_ORGS for k in f_norm_map)
            if u_in_startup and f_in_startup:
                exp_score = 0.55
                commonalities.append(
                    {
                        "dimension": "education_and_experience",
                        "summary": "Both have prior experience at scaled Indian tech startups",
                        "user_evidence": f"Previous organizations: {', '.join(user_orgs[:3])}",
                        "founder_evidence": f"Founder previous employers: {founder.get('previous_employers')}",
                    }
                )
            elif u_bigtech and f_bigtech:
                exp_score = 0.50
                commonalities.append(
                    {
                        "dimension": "education_and_experience",
                        "summary": "Shared big-tech / global engineering organization background",
                        "user_evidence": f"Previous organizations: {', '.join(user_orgs[:3])}",
                        "founder_evidence": f"Founder previous employers: {founder.get('previous_employers')}",
                    }
                )

    if edu_score is None and exp_score is None:
        return None, "Both education and previous-employer fields are unavailable on at least one side."
    if edu_score is not None and exp_score is not None:
        combined = round(0.5 * edu_score + 0.5 * exp_score, 4)
        return combined, f"Education similarity={edu_score:.2f}, prior-employer overlap={exp_score:.2f}."
    if edu_score is not None:
        return edu_score, f"Evaluated on education similarity ({edu_score:.2f}); prior employers unavailable."
    assert exp_score is not None
    return exp_score, f"Evaluated on prior-employer overlap ({exp_score:.2f}); education unavailable."


def _score_industry_relevance(
    profile: StructuredProfile,
    company: dict[str, Any],
    commonalities: list[dict[str, str]],
    missing_info: list[str],
    potential_relevance: list[str],
) -> tuple[float | None, str]:
    user_industry_inputs = (
        list(profile.industry_interests)
        + list(profile.domain_expertise)
        + ([profile.career_objectives] if profile.career_objectives != "unknown" else [])
    )
    company_industry_inputs = [p for p in (company.get("industry"), company.get("description")) if p]

    if not user_industry_inputs:
        missing_info.append("User profile has no stated industry interests or domain expertise (scored neutrally).")
        return None, "No user industry interests or domain expertise provided."
    if not company_industry_inputs:
        missing_info.append("Company industry and description are missing (scored neutrally).")
        return None, "Company industry information missing."

    u_buckets = _extract_industry_buckets(user_industry_inputs)
    c_buckets = _extract_industry_buckets(company_industry_inputs)

    if not u_buckets or not c_buckets:
        # Fallback lexical check on explicit industry_interests words
        comp_blob = " ".join(company_industry_inputs).lower()
        direct_hits = [
            interest
            for interest in profile.industry_interests + profile.domain_expertise
            if len(interest) >= 3 and re.search(rf"\b{re.escape(interest.lower())}\b", comp_blob)
        ]
        if direct_hits:
            commonalities.append(
                {
                    "dimension": "industry_relevance",
                    "summary": f"Startup operates in {company.get('industry') or 'a sector'} matching your stated interest in {', '.join(direct_hits[:3])}",
                    "user_evidence": f"Stated interests/domains: {', '.join(direct_hits[:3])}",
                    "founder_evidence": f"Company industry: {company.get('industry')}",
                }
            )
            return 0.85, f"Direct industry/interest match on {', '.join(direct_hits[:3])}."
        return 0.10, "No clear overlap between stated industry interests and company sector."

    shared_buckets = sorted(set(u_buckets) & set(c_buckets))
    if not shared_buckets:
        return 0.05, (
            f"Company sector ({company.get('industry') or 'unspecified'}) does not directly overlap with "
            f"user industry/domain focus ({', '.join(list(profile.industry_interests + profile.domain_expertise)[:3])})."
        )

    # Higher weight if matches explicit user industry_interests (not just generic B2B)
    explicit_interest_buckets = set(_extract_industry_buckets(profile.industry_interests))
    explicit_hits = sorted(explicit_interest_buckets & set(c_buckets))
    coverage = len(shared_buckets) / max(min(len(u_buckets), len(c_buckets)), 1)
    score = min(1.0, round(0.75 * coverage + (0.25 if explicit_hits else 0.10), 4))

    label_names = [b.replace("_", " / ").title() for b in shared_buckets[:3]]
    commonalities.append(
        {
            "dimension": "industry_relevance",
            "summary": f"Startup operates in {', '.join(label_names)}, aligning with your background/interests",
            "user_evidence": f"Interests & domains: {', '.join((profile.industry_interests + profile.domain_expertise)[:4])}",
            "founder_evidence": f"Company industry: {company.get('industry') or 'Listed in description'}",
        }
    )
    if explicit_hits:
        potential_relevance.append(
            f"{company['name']} is directly in your target sector ({company.get('industry') or ', '.join(label_names)})."
        )

    return score, f"Matched {len(shared_buckets)} industry/domain cluster(s): {', '.join(label_names)}."


def _score_background_and_projects(
    profile: StructuredProfile,
    founder: dict[str, Any],
    company: dict[str, Any],
    semantic_index: TfidfSemanticIndex,
    commonalities: list[dict[str, str]],
    missing_info: list[str],
    potential_relevance: list[str],
) -> tuple[float | None, str, dict[str, Any]]:
    user_chunks: list[str] = []
    if profile.professional_summary != "unknown":
        user_chunks.append(profile.professional_summary)
    if profile.career_objectives != "unknown":
        user_chunks.append(profile.career_objectives)
    for proj in profile.projects:
        user_chunks.append(f"{proj.name} {proj.description} {' '.join(proj.technologies)}")
    for exp in profile.work_experience:
        user_chunks.append(f"{exp.role} {exp.organization} {' '.join(exp.highlights)}")
    for ach in profile.relevant_achievements:
        user_chunks.append(ach.achievement)
    user_blob = " ".join(user_chunks).strip()

    founder_bio = founder.get("biography") or ""
    company_desc = company.get("description") or ""
    target_blob = f"{founder_bio} {company_desc} {company.get('industry') or ''}".strip()

    if not founder_bio:
        missing_info.append("Founder biography is not published in source data; background evaluated against company product description.")

    if not user_blob:
        missing_info.append("User profile lacks summary, projects, and experience highlights (background dimension scored neutrally).")
        return None, "Insufficient user background/project narrative.", {
            "method": "tfidf_cosine_fallback",
            "score": 0.0,
            "shared_terms": [],
        }
    if not target_blob:
        missing_info.append("Both founder biography and company description are missing (scored neutrally).")
        return None, "No founder bio or company description available.", {
            "method": "tfidf_cosine_fallback",
            "score": 0.0,
            "shared_terms": [],
        }

    sem = semantic_index.similarity(user_blob, target_blob)

    # Check direct project-to-product keyword overlap deterministically
    project_matches: list[tuple[str, list[str]]] = []
    target_low = target_blob.lower()
    for proj in profile.projects:
        proj_terms = [
            t
            for t in re.findall(r"[a-zA-Z0-9+#]{3,}", f"{proj.name} {proj.description}")
            if t.lower() not in {"the", "and", "for", "with", "using", "from", "into", "that", "this", "built", "real", "time", "system", "platform", "application"}
        ]
        matched_terms = list(
            dict.fromkeys(
                t for t in proj_terms if re.search(rf"\b{re.escape(t.lower())}\b", target_low)
            )
        )
        if len(matched_terms) >= 2:
            project_matches.append((proj.name, matched_terms[:4]))

    # Deterministic narrative overlap + supplementary semantic score
    # Scale TF-IDF cosine realistically (typical good short-text cosine is 0.15-0.45)
    scaled_semantic = min(1.0, sem.score / 0.35) if sem.score > 0 else 0.0
    project_signal = min(1.0, 0.55 + 0.20 * len(project_matches)) if project_matches else 0.0

    if project_matches:
        score = round(0.65 * project_signal + 0.35 * scaled_semantic, 4)
        proj_name, terms = project_matches[0]
        commonalities.append(
            {
                "dimension": "background_and_project_relevance",
                "summary": f"Relevant project experience: '{proj_name}' overlaps with {company['name']}'s product ({', '.join(terms)})",
                "user_evidence": f"Project '{proj_name}'",
                "founder_evidence": f"Company/founder focus mentions: {', '.join(terms)}",
            }
        )
    else:
        score = round(min(0.85, scaled_semantic * 0.85), 4)
        if sem.shared_terms and sem.score >= 0.08:
            potential_relevance.append(
                f"Background narrative shares key themes with {company['name']}: {', '.join(sem.shared_terms[:4])}."
            )

    detail = (
        f"Deterministic project overlap={project_signal:.2f}; supplementary TF-IDF semantic cosine={sem.score:.3f}"
        + (f" (shared terms: {', '.join(sem.shared_terms[:4])})" if sem.shared_terms else ".")
    )
    return score, detail, {
        "method": sem.method,
        "score": sem.score,
        "shared_terms": sem.shared_terms,
    }


def _score_geography(
    profile: StructuredProfile,
    company: dict[str, Any],
    commonalities: list[dict[str, str]],
    missing_info: list[str],
    potential_relevance: list[str],
) -> tuple[float | None, str]:
    user_geos = list(profile.geographic_preferences)
    hq = company.get("headquarters")
    country = company.get("country")
    india_class = company.get("india_classification")

    if not user_geos:
        missing_info.append("User geographic preferences are not specified (geographic relevance scored neutrally).")
        return None, "No user geographic preference specified."
    if not hq and not country:
        missing_info.append("Company headquarters location is unavailable (geographic relevance scored neutrally).")
        return None, "Company headquarters is unknown."

    u_cities, u_india, u_remote = _extract_cities(user_geos)
    c_cities, c_india, _ = _extract_cities([hq or "", country or "", company.get("india_classification_reason") or ""])
    if india_class == "india_hq":
        c_india = True

    shared_cities = sorted(u_cities & c_cities)
    if shared_cities:
        pretty_cities = [c.title() for c in shared_cities]
        commonalities.append(
            {
                "dimension": "geographic_relevance",
                "summary": f"Location match in {', '.join(pretty_cities)}",
                "user_evidence": f"Geographic preferences: {', '.join(user_geos)}",
                "founder_evidence": f"Company headquarters: {hq or country}",
            }
        )
        return 1.0, f"Exact city match ({', '.join(pretty_cities)})."

    if u_remote and india_class in ("india_hq", "india_operating_presence"):
        potential_relevance.append(
            f"Company has India presence ({hq or country}) and your preferences include Remote."
        )
        return 0.80, f"User is open to Remote and company operates in India ({hq or country})."

    if u_india and india_class == "india_hq" and not u_cities:
        commonalities.append(
            {
                "dimension": "geographic_relevance",
                "summary": f"India-headquartered startup ({hq or 'India'}) matching your India preference",
                "user_evidence": f"Geographic preferences: {', '.join(user_geos)}",
                "founder_evidence": f"Company headquarters: {hq or 'India'}",
            }
        )
        return 0.90, f"Both user preference and startup headquarters are in India ({hq or 'India'})."

    if u_cities and c_india and india_class == "india_hq":
        # Both in India, different specific cities (e.g., Mumbai vs Bengaluru)
        return 0.45, f"Startup is headquartered in India ({hq}), though outside your preferred city ({', '.join(user_geos)})."

    if india_class == "india_operating_presence" and u_india:
        potential_relevance.append(
            f"Headquartered in {hq or country}, but maintains an operating presence in India."
        )
        return 0.55, f"Foreign HQ ({hq or country}) with confirmed India operating presence."

    if india_class == "indian_founded_foreign_hq" and u_india:
        return 0.30, f"Indian-founded startup now headquartered outside India ({hq or country})."

    return 0.15, f"Geographic mismatch: user prefers {', '.join(user_geos)}, while company HQ is {hq or country}."


def score_founder_match(
    *,
    profile: StructuredProfile,
    founder: dict[str, Any],
    company: dict[str, Any],
    contacts: list[dict[str, Any]],
    sources: list[dict[str, Any]],
    semantic_index: TfidfSemanticIndex,
    weights: MatchWeights | None = None,
) -> dict[str, Any]:
    """Compute an explainable hybrid match result for a single (user_profile, founder) pair."""
    w = (weights or MatchWeights()).normalized()
    commonalities: list[dict[str, str]] = []
    missing_info: list[str] = []
    potential_relevance: list[str] = []

    raw_skills, detail_skills = _score_skills(
        profile, founder, company, commonalities, missing_info, potential_relevance
    )
    raw_edu_exp, detail_edu_exp = _score_education_and_experience(
        profile, founder, commonalities, missing_info
    )
    raw_ind, detail_ind = _score_industry_relevance(
        profile, company, commonalities, missing_info, potential_relevance
    )
    raw_bg, detail_bg, semantic_meta = _score_background_and_projects(
        profile, founder, company, semantic_index, commonalities, missing_info, potential_relevance
    )
    raw_geo, detail_geo = _score_geography(
        profile, company, commonalities, missing_info, potential_relevance
    )

    dim_specs = [
        ("skills_overlap", raw_skills, detail_skills),
        ("education_and_experience", raw_edu_exp, detail_edu_exp),
        ("industry_relevance", raw_ind, detail_ind),
        ("background_and_project_relevance", raw_bg, detail_bg),
        ("geographic_relevance", raw_geo, detail_geo),
    ]

    component_scores: dict[str, dict[str, Any]] = {}
    total_weighted = 0.0
    observed_dims = 0
    observed_weight = 0.0

    for name, raw_val, detail in dim_specs:
        weight = w[name]
        if raw_val is None:
            status = "MISSING_DATA"
            effective = NEUTRAL_MISSING_PRIOR
        else:
            status = "EVALUATED"
            effective = max(0.0, min(1.0, float(raw_val)))
            observed_dims += 1
            observed_weight += weight

        contribution = round(weight * effective * 100.0, 2)
        total_weighted += weight * effective
        component_scores[name] = {
            "weight": round(weight, 4),
            "status": status,
            "raw_score": round(effective, 4) if raw_val is not None else None,
            "effective_score": round(effective, 4),
            "weighted_contribution": contribution,
            "detail": detail,
        }

    overall_score = round(total_weighted * 100.0, 1)

    # Deduplicate missing_info & potential_relevance
    missing_info = list(dict.fromkeys(missing_info))
    potential_relevance = list(dict.fromkeys(potential_relevance))

    # Format contacts with honest status & evidence
    formatted_contacts = [format_contact_for_profile(c) for c in contacts]
    formatted_contacts.sort(
        key=lambda c: (1 if c["is_explicitly_published"] else 0, c["confidence"]),
        reverse=True,
    )
    best_contact = formatted_contacts[0] if formatted_contacts else None

    # Deduplicated clickable source references
    source_refs: list[dict[str, str]] = []
    seen_urls: set[str] = set()
    for src in sources:
        url = src.get("source_url")
        if url and url not in seen_urls:
            seen_urls.add(url)
            source_refs.append(
                {
                    "url": url,
                    "source_type": src.get("source_type") or "provenance",
                    "entity_type": src.get("entity_type") or "company",
                }
            )
    for fallback_url, stype, etype in (
        (founder.get("profile_source_url"), "founder_profile", "founder"),
        (company.get("primary_source_url"), "company_directory", "company"),
        (company.get("website"), "official_website", "company"),
    ):
        if fallback_url and fallback_url not in seen_urls:
            seen_urls.add(fallback_url)
            source_refs.append({"url": fallback_url, "source_type": stype, "entity_type": etype})

    return {
        "founder": {
            "id": founder["id"],
            "company_id": founder["company_id"],
            "full_name": founder["full_name"],
            "current_role": founder.get("current_role"),
            "biography": founder.get("biography"),
            "education": founder.get("education"),
            "previous_employers": founder.get("previous_employers"),
            "skills": founder.get("skills"),
            "linkedin_url": founder.get("linkedin_url"),
            "profile_source_url": founder.get("profile_source_url"),
        },
        "company": {
            "id": company["id"],
            "name": company["name"],
            "website": company.get("website"),
            "domain": company.get("domain"),
            "description": company.get("description"),
            "industry": company.get("industry"),
            "batch": company.get("batch"),
            "headquarters": company.get("headquarters"),
            "country": company.get("country"),
            "india_classification": company.get("india_classification"),
            "india_classification_reason": company.get("india_classification_reason"),
            "active_status": company.get("active_status"),
            "primary_source_url": company.get("primary_source_url"),
            "source_origin": company.get("source_origin"),
        },
        "overall_score": overall_score,
        "score_scale_note": SCORE_SCALE_NOTE,
        "data_completeness": {
            "observed_dimensions": observed_dims,
            "total_dimensions": len(dim_specs),
            "observed_weight_share": round(observed_weight, 4),
            "missing_prior_used": NEUTRAL_MISSING_PRIOR,
        },
        "component_scores": component_scores,
        "supplementary_semantic": semantic_meta,
        "positive_commonalities": commonalities,
        "missing_information": missing_info,
        "potential_relevance": potential_relevance,
        "contact_summary": {
            "total_contacts": len(formatted_contacts),
            "has_publicly_confirmed": any(c["is_explicitly_published"] for c in formatted_contacts),
            "best_email": best_contact["email"] if best_contact else None,
            "best_verification_status": best_contact["verification_status"] if best_contact else "UNKNOWN",
            "best_verification_label": best_contact["verification_label"] if best_contact else "No contact discovered",
            "best_confidence": best_contact["confidence"] if best_contact else 0.0,
        },
        "contacts": formatted_contacts,
        "source_references": source_refs,
    }


def rank_founders_for_profile(
    conn: sqlite3.Connection,
    profile: StructuredProfile,
    *,
    weights: MatchWeights | None = None,
    query: str | None = None,
    india_classification: str | None = None,
    industry: str | None = None,
    city: str | None = None,
    contact_status: str | None = None,
    only_public_email: bool = False,
    min_score: float | None = None,
) -> list[dict[str, Any]]:
    """Load all founders with company, contact, and provenance records, score, filter, and rank."""
    founder_rows = conn.execute(
        """
        SELECT f.*, c.id AS c_id, c.name AS c_name, c.website AS c_website, c.domain AS c_domain,
               c.description AS c_description, c.industry AS c_industry, c.batch AS c_batch,
               c.headquarters AS c_headquarters, c.country AS c_country,
               c.india_classification AS c_india_classification,
               c.india_classification_reason AS c_india_classification_reason,
               c.active_status AS c_active_status, c.primary_source_url AS c_primary_source_url,
               c.source_origin AS c_source_origin
        FROM founders f
        JOIN companies c ON c.id = f.company_id
        ORDER BY f.id ASC
        """
    ).fetchall()

    if not founder_rows:
        return []

    # Bulk-load contacts and provenance sources in 2 fast queries (no N+1)
    contacts_by_founder: dict[int, list[dict[str, Any]]] = {}
    for row in conn.execute("SELECT * FROM contacts ORDER BY confidence DESC, id ASC"):
        contacts_by_founder.setdefault(row["founder_id"], []).append(dict(row))

    sources_by_company: dict[int, list[dict[str, Any]]] = {}
    sources_by_founder: dict[int, list[dict[str, Any]]] = {}
    for row in conn.execute("SELECT * FROM sources ORDER BY confidence DESC, id ASC"):
        d = dict(row)
        if d["entity_type"] == "company":
            sources_by_company.setdefault(d["entity_id"], []).append(d)
        elif d["entity_type"] == "founder":
            sources_by_founder.setdefault(d["entity_id"], []).append(d)

    # Build lightweight corpus TF-IDF index over all founder + startup descriptions
    corpus_texts = [
        f"{r['biography'] or ''} {r['c_description'] or ''} {r['c_industry'] or ''}"
        for r in founder_rows
    ]
    semantic_index = TfidfSemanticIndex(corpus_texts)

    results: list[dict[str, Any]] = []
    q_low = (query or "").strip().lower()
    ind_low = (industry or "").strip().lower()
    city_low = (city or "").strip().lower()

    for r in founder_rows:
        company = {
            "id": r["c_id"],
            "name": r["c_name"],
            "website": r["c_website"],
            "domain": r["c_domain"],
            "description": r["c_description"],
            "industry": r["c_industry"],
            "batch": r["c_batch"],
            "headquarters": r["c_headquarters"],
            "country": r["c_country"],
            "india_classification": r["c_india_classification"],
            "india_classification_reason": r["c_india_classification_reason"],
            "active_status": r["c_active_status"],
            "primary_source_url": r["c_primary_source_url"],
            "source_origin": r["c_source_origin"],
        }
        founder = {
            "id": r["id"],
            "company_id": r["company_id"],
            "full_name": r["full_name"],
            "current_role": r["current_role"],
            "biography": r["biography"],
            "education": r["education"],
            "previous_employers": r["previous_employers"],
            "skills": r["skills"],
            "linkedin_url": r["linkedin_url"],
            "profile_source_url": r["profile_source_url"],
        }

        if india_classification and company["india_classification"] != india_classification:
            continue
        if ind_low and ind_low not in (company["industry"] or "").lower():
            continue
        if city_low:
            hq_blob = f"{company['headquarters'] or ''} {company['country'] or ''}".lower()
            target_city = CITY_SYNONYMS.get(city_low, city_low)
            if city_low not in hq_blob and target_city not in hq_blob:
                continue

        f_contacts = contacts_by_founder.get(founder["id"], [])
        f_sources = sources_by_founder.get(founder["id"], []) + sources_by_company.get(company["id"], [])

        scored = score_founder_match(
            profile=profile,
            founder=founder,
            company=company,
            contacts=f_contacts,
            sources=f_sources,
            semantic_index=semantic_index,
            weights=weights,
        )

        if only_public_email and not scored["contact_summary"]["has_publicly_confirmed"]:
            continue
        if contact_status:
            cs_upper = contact_status.strip().upper()
            if not any(c["verification_status"] == cs_upper for c in scored["contacts"]):
                continue
        if min_score is not None and scored["overall_score"] < min_score:
            continue
        if q_low:
            searchable = " ".join(
                str(x or "")
                for x in (
                    founder["full_name"],
                    founder["current_role"],
                    founder["biography"],
                    founder["education"],
                    founder["previous_employers"],
                    founder["skills"],
                    company["name"],
                    company["industry"],
                    company["description"],
                    company["headquarters"],
                    company["batch"],
                )
            ).lower()
            if q_low not in searchable:
                continue

        results.append(scored)

    results.sort(
        key=lambda item: (
            item["overall_score"],
            len(item["positive_commonalities"]),
            1 if item["contact_summary"]["has_publicly_confirmed"] else 0,
            item["contact_summary"]["best_confidence"],
            item["company"]["name"].lower(),
        ),
        reverse=True,
    )
    return results
