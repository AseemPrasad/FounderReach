"""Conservative deterministic extractor for founder education, prior employers, and skills.

Extracts ONLY facts explicitly stated in a founder's verified biography text.
Never invents or infers missing facts. Returns None when nothing matches.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from backend.pipeline.normalize import normalize_company_name

# Known universities / institutions (Indian & global) frequently appearing in startup founder bios
EDUCATION_PATTERNS: list[re.Pattern[str]] = [
    re.compile(
        r"\b(IIT\s+(?:Bombay|Delhi|Madras|Kanpur|Kharagpur|Roorkee|Guwahati|Hyderabad|BHU|Indore|Patna|Gandhinagar|Ropar|Mandi|Jodhpur|Varanasi|Dhanbad|Tirupati|Palakkad|Bhilai))\b",
        re.IGNORECASE,
    ),
    re.compile(r"\b(IIT-[A-Z][a-zA-Z]+)\b"),
    re.compile(r"\b(IIT\s*[A-Z]{1,4})\b"),
    re.compile(
        r"\b(BITS\s+Pilani(?:\s*(?:Goa|Hyderabad|Pilani))?|NIT\s+[A-Z][a-zA-Z]+|IIIT\s+[A-Z][a-zA-Z]+|IIIT-[A-Z][a-zA-Z]+)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(IIM\s+(?:Ahmedabad|Bangalore|Calcutta|Lucknow|Indore|Kozhikode|Shillong|Trichy|Ranchi|Rohtak|Udaipur))\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(IISc(?:\s+Bangalore|\s+Bengaluru)?|ISB(?:\s+Hyderabad)?|DTU|NSIT|NSUT|VIT\s+Vellore|SRM\s+University|Manipal\s+Institute\s+of\s+Technology|COEP|VJTI|Jadavpur\s+University|Anna\s+University|Ashoka\s+University|Plaksha\s+University)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(Stanford(?:\s+University)?|MIT|Harvard(?:\s+(?:University|Business\s+School))?|UC\s+Berkeley|Carnegie\s+Mellon(?:\s+University)?|CMU|Caltech|Cornell(?:\s+University)?|Columbia(?:\s+University)?|Princeton(?:\s+University)?|Yale(?:\s+University)?|University\s+of\s+Oxford|Oxford\s+University|University\s+of\s+Cambridge|Cambridge\s+University|ETH\s+Zurich|Georgia\s+Tech|UT\s+Austin|University\s+of\s+Waterloo|NUS|NTU|KAIST|Wharton|INSEAD)\b"
    ),
    re.compile(
        r"\b((?:University|Institute|College|School)\s+of\s+[A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+){0,2})\b"
    ),
    re.compile(
        r"\b([A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+){0,2}\s+(?:University|Institute\s+of\s+Technology|Business\s+School))\b"
    ),
]

# Case-sensitive degree patterns so ordinary words like "be" or "ms" never match
DEGREE_RE = re.compile(
    r"\b(B\.?Tech|M\.?Tech|B\.E\.|B\.S\.|M\.S\.|MBA|Ph\.?D\.?|B\.?Sc|M\.?Sc|Dual\s+Degree)\b"
)

# Explicit prior-employer phrases (e.g. "Ex-Google", "previously at FlipKart", "worked at Amazon")
EX_EMPLOYER_RE = re.compile(
    r"\bex[- ]([A-Z][A-Za-z0-9&.+/-]{1,28}(?:\s+[A-Z][A-Za-z0-9&.+/-]{1,20})?)"
)
PREV_EMPLOYER_RE = re.compile(
    r"\b(?:previously|formerly|worked|engineer|researcher|intern|analyst|consultant|manager|lead|director|vp|architect|built(?:\s+[a-z\s]{0,25})?)\s+(?:at|with|for)\s+([A-Z][A-Za-z0-9&.+/-]{1,28}(?:\s+[A-Z][A-Za-z0-9&.+/-]{1,20}){0,2})",
    re.IGNORECASE,
)
WELL_KNOWN_EMPLOYERS = [
    "Google", "Meta", "Facebook", "Amazon", "Microsoft", "Apple", "Netflix",
    "Uber", "Stripe", "Goldman Sachs", "Morgan Stanley", "JPMorgan", "McKinsey",
    "BCG", "Bain", "Flipkart", "Razorpay", "Swiggy", "Zomato", "PhonePe",
    "Paytm", "Ola", "CRED", "Meesho", "Groww", "InMobi", "Freshworks", "Zoho",
    "Postman", "BrowserStack", "Atlassian", "Salesforce", "Oracle", "Adobe",
    "Nvidia", "Intel", "Qualcomm", "Cisco", "IBM", "Palantir", "Databricks",
    "Snowflake", "OpenAI", "DeepMind", "ISRO", "DRDO", "Morgan Stanley",
    "Tower Research", "Jane Street", "Citadel", "D. E. Shaw", "DE Shaw",
    "INDmoney", "WareIQ", "Enterpret", "Meesho", "Udaan", "ShareChat",
    "Dream11", "Zeta", "Khatabook", "Unacademy", "Nykaa", "Lenskart",
]

# Explicit domain/technical skill terms (matched with word boundaries, case-insensitive)
SKILL_KEYWORDS: list[tuple[str, str]] = [
    (r"\bmachine\s+learning\b|\bML\b", "Machine Learning"),
    (r"\bdeep\s+learning\b", "Deep Learning"),
    (r"\bartificial\s+intelligence\b|\bAI\b", "AI"),
    (r"\bLLMs?\b|\blarge\s+language\s+models?\b", "LLMs"),
    (r"\bNLP\b|\bnatural\s+language\s+processing\b", "NLP"),
    (r"\bcomputer\s+vision\b", "Computer Vision"),
    (r"\breinforcement\s+learning\b|\boffline\s+RL\b", "Reinforcement Learning"),
    (r"\brobotics?\b|\brobot\s+learning\b", "Robotics"),
    (r"\bdistributed\s+systems?\b", "Distributed Systems"),
    (r"\binfrastructure\b", "Infrastructure"),
    (r"\bcloud\b|\bAWS\b|\bGCP\b|\bKubernetes\b", "Cloud Infrastructure"),
    (r"\bpayments?\b", "Payments"),
    (r"\bfintech\b", "Fintech"),
    (r"\bsupply\s+chain\b|\blogistics\b", "Supply Chain & Logistics"),
    (r"\bhealthcare\b|\bbiotech\b|\bgenomics\b|\bclinical\b", "Healthcare & Biotech"),
    (r"\bdeveloper\s+tools?\b|\bdevtools\b|\bAPIs?\b", "Developer Tools & APIs"),
    (r"\bcybersecurity\b|\bsecurity\b", "Security"),
    (r"\bdata\s+engineering\b|\bdata\s+science\b|\banalytics\b", "Data & Analytics"),
    (r"\bproduct\s+management\b|\bproduct\s+manager\b", "Product Management"),
    (r"\bgrowth\b|\bGTM\b|\bgo-to-market\b", "Growth & GTM"),
    (r"\bsales\b|\benterprise\s+sales\b", "Enterprise Sales"),
    (r"\bhardware\b|\bembedded\b|\bsemiconductor\b|\baerospace\b|\bsatellite\b|\bEV\b", "Hardware & DeepTech"),
    (r"\bvoice\s+AI\b|\bspeech\b|\bASR\b", "Voice & Speech AI"),
    (r"\bblockchain\b|\bweb3\b|\bcrypto\b", "Web3 & Blockchain"),
    (r"\bPython\b", "Python"),
    (r"\bRust\b", "Rust"),
    (r"\bC\+\+\b", "C++"),
    (r"\bTypeScript\b|\bJavaScript\b", "TypeScript/JavaScript"),
    (r"\bGo(?:lang)?\b", "Go"),
]

EMPLOYER_STOPWORDS = {
    "the", "a", "an", "my", "our", "his", "her", "their", "this", "that",
    "india", "usa", "stanford", "mit", "harvard", "iit", "bits", "nit",
    "scale", "home", "work", "age", "year", "years", "startup", "startups",
    "stealth", "series", "seed", "vc", "yc", "y combinator",
}


@dataclass(frozen=True)
class ExtractedBioFacts:
    education: str | None
    previous_employers: str | None
    skills: str | None


def _dedup_preserve_order(items: list[str], *, drop_substrings: bool = False) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        cleaned = re.sub(r"\s+", " ", item).strip(" ,.;:-")
        if not cleaned:
            continue
        key = cleaned.lower()
        if key not in seen:
            seen.add(key)
            out.append(cleaned)
    if drop_substrings and len(out) > 1:
        filtered: list[str] = []
        for item in out:
            low = item.lower()
            if any(
                low != other.lower() and re.search(rf"\b{re.escape(low)}\b", other.lower())
                for other in out
            ):
                continue
            filtered.append(item)
        return filtered
    return out


def extract_bio_facts(
    biography: str | None,
    *,
    current_company_name: str | None = None,
) -> ExtractedBioFacts:
    """Deterministically extract education, previous employers, and skills from a bio."""
    if not biography or not biography.strip():
        return ExtractedBioFacts(education=None, previous_employers=None, skills=None)

    text = biography.strip()
    current_company_lower = (current_company_name or "").strip().lower()
    current_company_norm = normalize_company_name(current_company_name) if current_company_name else ""

    # 1. Education
    edu_hits: list[str] = []
    for pat in EDUCATION_PATTERNS:
        for match in pat.finditer(text):
            val = match.group(1).strip()
            # Filter noisy generic matches
            if len(val) < 3 or val.lower() in ("university of", "institute of"):
                continue
            edu_hits.append(val)
    # Include explicit degree only if paired or clearly present
    degrees = _dedup_preserve_order([m.group(1) for m in DEGREE_RE.finditer(text)])
    edu_list = _dedup_preserve_order(edu_hits, drop_substrings=True)
    if degrees and edu_list:
        # Keep degrees as supplemental info without polluting institution names
        edu_list = edu_list + [d for d in degrees if d.lower() not in " ".join(edu_list).lower()]
    elif degrees:
        edu_list = degrees

    # 2. Previous employers
    emp_hits: list[str] = []
    for emp in WELL_KNOWN_EMPLOYERS:
        emp_norm = normalize_company_name(emp)
        if current_company_lower and (
            emp.lower() == current_company_lower
            or (current_company_norm and emp_norm == current_company_norm)
        ):
            continue
        if re.search(rf"\b{re.escape(emp)}\b", text):
            emp_hits.append(emp)

    for match in EX_EMPLOYER_RE.finditer(text):
        cand = match.group(1).strip(" ,.;:()")
        if _is_valid_employer_candidate(cand, current_company_lower, current_company_norm, edu_list):
            emp_hits.append(cand)

    for match in PREV_EMPLOYER_RE.finditer(text):
        cand = match.group(1).strip(" ,.;:()")
        # Stop at trailing connector words like "building", "working", "after", "where"
        cand = re.split(
            r"\b(?:building|working|leading|scaling|managing|where|after|before|from|to|until|during|and|on|in|for|with|as)\b",
            cand,
            maxsplit=1,
            flags=re.IGNORECASE,
        )[0].strip(" ,.;:()")
        if _is_valid_employer_candidate(cand, current_company_lower, current_company_norm, edu_list):
            emp_hits.append(cand)

    emp_list = _dedup_preserve_order(emp_hits, drop_substrings=True)

    # 3. Skills
    skill_hits: list[str] = []
    for pattern, label in SKILL_KEYWORDS:
        flags = 0 if label in ("AI", "ML", "LLMs", "NLP", "Python", "Rust", "C++", "Go") else re.IGNORECASE
        if re.search(pattern, text, flags):
            skill_hits.append(label)
    skill_list = _dedup_preserve_order(skill_hits)

    return ExtractedBioFacts(
        education="; ".join(edu_list) if edu_list else None,
        previous_employers="; ".join(emp_list) if emp_list else None,
        skills="; ".join(skill_list) if skill_list else None,
    )


def _is_valid_employer_candidate(
    candidate: str,
    current_company_lower: str,
    current_company_norm: str,
    edu_list: list[str],
) -> bool:
    if not candidate or len(candidate) < 2 or len(candidate) > 40:
        return False
    low = candidate.lower()
    if low in EMPLOYER_STOPWORDS:
        return False
    if current_company_lower and (
        low == current_company_lower
        or low in current_company_lower
        or (current_company_norm and normalize_company_name(candidate) == current_company_norm)
    ):
        return False
    if any(low in edu.lower() or edu.lower() in low for edu in edu_list):
        return False
    if not candidate[0].isupper():
        return False
    return True
