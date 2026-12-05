"""Structured professional profile extraction via Groq (openai/gpt-oss-20b) + deterministic fallback.

Enforces:
- Extract ONLY information supported by the supplied text
- Return 'unknown' for missing scalar fields and [] for missing lists
- Never invent work experience, degrees, organizations, or achievements
- Separate explicit skills/domains/interests from inferred_skills_and_interests
- Strict Pydantic validation of returned JSON
- Transparent provider labelling (never pretends fallback is an LLM)
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from pydantic import ValidationError

from backend.llm.provider import GroqProvider
from backend.profile.schemas import (
    AchievementEntry,
    EducationEntry,
    InferredItem,
    ProjectEntry,
    StructuredProfile,
    WorkExperienceEntry,
)

PROFILE_EXTRACTION_SYSTEM_PROMPT = """You are a strict, evidence-only CV and professional profile extractor.
Your job is to convert the supplied CV/profile text into a single valid JSON object matching the exact schema below.

NON-NEGOTIABLE RULES:
1. Extract ONLY facts directly supported by the supplied text.
2. NEVER invent experience, organizations, degrees, projects, skills, or achievements.
3. For any missing scalar string field, return the exact string "unknown". For any missing list field, return [].
4. Keep explicit facts (technical_skills, domain_expertise, industry_interests) strictly separate from inferred_skills_and_interests.
5. For every item in education, work_experience, projects, and relevant_achievements, include a brief "evidence_quote" (under 15 words) copied verbatim from the supplied text.
6. Keep highlights concise (at most 2 short bullets per role) and output ONLY valid JSON with no markdown commentary.

REQUIRED JSON SCHEMA:
{
  "full_name": "string or 'unknown'",
  "professional_summary": "string or 'unknown'",
  "education": [
    {"degree": "string or 'unknown'", "institution": "string or 'unknown'", "year_or_period": "string or 'unknown'", "evidence_quote": "verbatim snippet"}
  ],
  "work_experience": [
    {"role": "string or 'unknown'", "organization": "string or 'unknown'", "duration": "string or 'unknown'", "highlights": ["string"], "evidence_quote": "verbatim snippet"}
  ],
  "previous_organizations": ["string"],
  "technical_skills": ["explicitly mentioned technical skills only"],
  "domain_expertise": ["explicitly mentioned domain areas only"],
  "projects": [
    {"name": "string", "description": "string", "technologies": ["string"], "evidence_quote": "verbatim snippet"}
  ],
  "industry_interests": ["explicitly stated target industries/sectors only"],
  "geographic_preferences": ["explicitly stated cities/regions/remote preferences"],
  "career_objectives": "string or 'unknown'",
  "relevant_achievements": [
    {"achievement": "string", "evidence_quote": "verbatim snippet"}
  ],
  "inferred_skills_and_interests": [
    {"category": "skill|interest|domain", "value": "string", "basis": "short explanation citing the CV text"}
  ]
}
"""

SECTION_HEADERS: dict[str, re.Pattern[str]] = {
    "summary": re.compile(r"^(?:professional\s+)?(?:summary|profile|about(?:\s+me)?|overview)\b", re.IGNORECASE),
    "objective": re.compile(r"^(?:career\s+)?(?:objective|objectives|goal|goals)\b", re.IGNORECASE),
    "education": re.compile(r"^(?:education|academic\s+background|qualifications)\b", re.IGNORECASE),
    "experience": re.compile(
        r"^(?:work\s+experience|professional\s+experience|experience|employment|internships?|career\s+history)\b",
        re.IGNORECASE,
    ),
    "projects": re.compile(r"^(?:projects?|selected\s+projects?|key\s+projects?|personal\s+projects?)\b", re.IGNORECASE),
    "skills": re.compile(r"^(?:technical\s+skills?|skills?|core\s+competencies|technologies|tech\s+stack)\b", re.IGNORECASE),
    "achievements": re.compile(r"^(?:achievements?|awards?|honors?|honours?|accomplishments?|certifications?)\b", re.IGNORECASE),
    "interests": re.compile(r"^(?:interests?|industry\s+interests?|preferences?|areas?\s+of\s+interest)\b", re.IGNORECASE),
}

EXPLICIT_TECH_SKILLS: list[tuple[str, str]] = [
    (r"\bPython\b", "Python"),
    (r"\bTypeScript\b", "TypeScript"),
    (r"\bJavaScript\b", "JavaScript"),
    (r"\bReact(?:\.js)?\b", "React"),
    (r"\bNext\.js\b", "Next.js"),
    (r"\bNode\.js\b", "Node.js"),
    (r"\bFastAPI\b", "FastAPI"),
    (r"\bDjango\b", "Django"),
    (r"\bFlask\b", "Flask"),
    (r"\bSQL\b", "SQL"),
    (r"\bPostgreSQL\b|\bPostgres\b", "PostgreSQL"),
    (r"\bSQLite\b", "SQLite"),
    (r"\bMySQL\b", "MySQL"),
    (r"\bMongoDB\b", "MongoDB"),
    (r"\bRedis\b", "Redis"),
    (r"\bDocker\b", "Docker"),
    (r"\bKubernetes\b|\bK8s\b", "Kubernetes"),
    (r"\bAWS\b", "AWS"),
    (r"\bGCP\b|\bGoogle\s+Cloud\b", "GCP"),
    (r"\bAzure\b", "Azure"),
    (r"\bPyTorch\b", "PyTorch"),
    (r"\bTensorFlow\b", "TensorFlow"),
    (r"\bscikit-learn\b", "scikit-learn"),
    (r"\bPandas\b", "Pandas"),
    (r"\bNumPy\b", "NumPy"),
    (r"\bLangChain\b", "LangChain"),
    (r"\bGit\b", "Git"),
    (r"\bLinux\b", "Linux"),
    (r"\bC\+\+\b", "C++"),
    (r"\bJava\b", "Java"),
    (r"\bRust\b", "Rust"),
    (r"\bGolang\b|\bGo\s+(?:lang|programming)\b", "Go"),
    (r"\bGraphQL\b", "GraphQL"),
    (r"\bREST\s+APIs?\b|\bRESTful\b", "REST APIs"),
    (r"\bSpark\b|\bPySpark\b", "Apache Spark"),
    (r"\bKafka\b", "Kafka"),
    (r"\bBigQuery\b", "BigQuery"),
    (r"\bTailwind(?:\s+CSS)?\b", "Tailwind CSS"),
    (r"\bHTML\b", "HTML"),
    (r"\bCSS\b", "CSS"),
]

EXPLICIT_DOMAINS: list[tuple[str, str]] = [
    (r"\bmachine\s+learning\b|\bML\b", "Machine Learning"),
    (r"\bdeep\s+learning\b", "Deep Learning"),
    (r"\bartificial\s+intelligence\b|\bAI\b", "AI"),
    (r"\bLLMs?\b|\blarge\s+language\s+models?\b|\bGenAI\b|\bgenerative\s+AI\b", "LLMs & Generative AI"),
    (r"\bNLP\b|\bnatural\s+language\s+processing\b", "NLP"),
    (r"\bcomputer\s+vision\b", "Computer Vision"),
    (r"\bdistributed\s+systems?\b", "Distributed Systems"),
    (r"\bdata\s+engineering\b|\bETL\b|\bdata\s+pipelines?\b", "Data Engineering"),
    (r"\bdata\s+science\b|\banalytics\b", "Data Science & Analytics"),
    (r"\bfintech\b|\bpayments?\b|\bUPI\b|\bbanking\b", "Fintech & Payments"),
    (r"\bB2B\s+SaaS\b|\bSaaS\b", "B2B SaaS"),
    (r"\bdeveloper\s+tools?\b|\bdevtools\b", "Developer Tools"),
    (r"\bcloud\s+infrastructure\b|\bDevOps\b|\bMLOps\b", "Cloud & Infrastructure"),
    (r"\bcybersecurity\b|\bsecurity\b", "Cybersecurity"),
    (r"\bhealthcare\b|\bhealthtech\b|\bbiotech\b", "Healthcare & Biotech"),
    (r"\be-?commerce\b|\bmarketplace\b", "E-Commerce & Marketplaces"),
    (r"\bsupply\s+chain\b|\blogistics\b", "Supply Chain & Logistics"),
    (r"\bproduct\s+management\b", "Product Management"),
    (r"\bgrowth\b|\bGTM\b|\bgo-to-market\b", "Growth & GTM"),
    (r"\brobotics?\b|\bembedded\b|\baerospace\b|\bEV\b", "DeepTech & Hardware"),
]

INDIA_LOCATIONS_RE = re.compile(
    r"\b(Bengaluru|Bangalore|Mumbai|New\s+Delhi|Delhi|NCR|Gurugram|Gurgaon|Noida|Hyderabad|Chennai|Pune|Kolkata|Ahmedabad|India|Remote)\b",
    re.IGNORECASE,
)

DATE_RANGE_RE = re.compile(
    r"((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?\s+\d{4}\s*[-–to]+\s*(?:Present|Current|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?\s+\d{4})|\b(?:19|20)\d{2}\s*[-–to]+\s*(?:Present|Current|(?:19|20)\d{2})\b|\b(?:19|20)\d{2}\b)",
    re.IGNORECASE,
)

DEGREE_LINE_RE = re.compile(
    r"\b(B\.?Tech|M\.?Tech|B\.E\.|M\.E\.|B\.S\.|M\.S\.|B\.Sc\.?|M\.Sc\.?|MBA|Ph\.?D\.?|Bachelor(?:'s)?|Master(?:'s)?|Dual\s+Degree|Diploma)\b",
    re.IGNORECASE,
)

INSTITUTION_LINE_RE = re.compile(
    r"\b(IIT\s+[A-Za-z]+|NIT\s+[A-Za-z]+|IIIT\s+[A-Za-z]+|BITS\s+Pilani(?:\s+[A-Za-z]+)?|IIM\s+[A-Za-z]+|IISc|ISB|University|Institute|College|School|Academy|Polytechnic)\b",
    re.IGNORECASE,
)

ROLE_HINT_RE = re.compile(
    r"\b(Engineer|Developer|Intern|Analyst|Scientist|Manager|Lead|Architect|Consultant|Researcher|Founder|Co-founder|Director|Associate|Specialist|Fellow|Designer|Coordinator)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ProfileExtractionOutcome:
    profile: StructuredProfile
    extraction_provider: str  # "groq:openai/gpt-oss-20b" | "deterministic_fallback"
    is_llm_extracted: bool
    fallback_reason: str | None = None


def _split_into_sections(text: str) -> dict[str, list[str]]:
    """Segment CV text into canonical sections while preserving a 'header' block at the top."""
    sections: dict[str, list[str]] = {"header": []}
    current = "header"

    for raw_line in text.splitlines():
        line = " ".join(raw_line.split()).strip()
        if not line:
            continue

        matched_section = None
        if len(line) <= 48 and not line.startswith("-"):
            clean_heading = line.rstrip(":").strip()
            for sec_name, pattern in SECTION_HEADERS.items():
                if pattern.match(clean_heading) and len(clean_heading.split()) <= 4:
                    matched_section = sec_name
                    break

        if matched_section:
            current = matched_section
            sections.setdefault(current, [])
            # Keep inline content after colon if e.g. "Skills: Python, SQL"
            if ":" in line:
                trailing = line.split(":", 1)[1].strip()
                if trailing:
                    sections[current].append(trailing)
            continue

        sections.setdefault(current, []).append(line)

    return sections


def _extract_full_name(header_lines: list[str], explicit_name: str | None = None) -> str:
    if explicit_name and explicit_name.strip():
        return " ".join(explicit_name.split()).strip()
    for line in header_lines[:4]:
        # Skip contact lines containing email, URL, or phone numbers
        if "@" in line or "http" in line.lower() or "linkedin" in line.lower() or "github" in line.lower():
            continue
        if sum(ch.isdigit() for ch in line) >= 5:
            continue
        # Remove trailing pipe/location parts if name + contact share line 1
        candidate = re.split(r"[|•]", line)[0].strip()
        words = [w for w in candidate.split() if re.match(r"^[A-Za-z][A-Za-z.'-]*$", w)]
        if 2 <= len(words) <= 4 and len(candidate) <= 50:
            return " ".join(words)
    return "unknown"


def _parse_education_section(lines: list[str]) -> list[EducationEntry]:
    entries: list[EducationEntry] = []
    i = 0
    while i < len(lines):
        line = lines[i].lstrip("- ").strip()
        if not line:
            i += 1
            continue
        has_deg = bool(DEGREE_LINE_RE.search(line))
        has_inst = bool(INSTITUTION_LINE_RE.search(line))
        if has_deg or has_inst:
            chunk = line
            # Pair with adjacent line if degree and institution are on consecutive lines
            if i + 1 < len(lines):
                nxt = lines[i + 1].lstrip("- ").strip()
                if (has_deg and not has_inst and INSTITUTION_LINE_RE.search(nxt)) or (
                    has_inst and not has_deg and DEGREE_LINE_RE.search(nxt)
                ):
                    chunk = f"{line} | {nxt}"
                    i += 1

            year_m = DATE_RANGE_RE.search(chunk)
            year_val = year_m.group(1).strip() if year_m else "unknown"
            chunk_no_date = DATE_RANGE_RE.sub("", chunk).strip(" ,|-–")

            parts = [p.strip(" ,-–") for p in re.split(r"[|,]", chunk_no_date) if p.strip(" ,-–")]
            degree = "unknown"
            institution = "unknown"
            for part in parts:
                if DEGREE_LINE_RE.search(part) and degree == "unknown":
                    degree = part
                elif INSTITUTION_LINE_RE.search(part) and institution == "unknown":
                    institution = part
            if degree == "unknown" and parts:
                deg_m = DEGREE_LINE_RE.search(chunk_no_date)
                if deg_m:
                    degree = deg_m.group(0)
            if institution == "unknown":
                for part in parts:
                    if part != degree:
                        institution = part
                        break

            entries.append(
                EducationEntry(
                    degree=degree,
                    institution=institution,
                    year_or_period=year_val,
                    evidence_quote=chunk[:240],
                )
            )
        i += 1
    return entries


def _parse_experience_section(lines: list[str]) -> tuple[list[WorkExperienceEntry], list[str]]:
    entries: list[WorkExperienceEntry] = []
    orgs: list[str] = []
    current: dict[str, Any] | None = None

    def _flush() -> None:
        nonlocal current
        if current is not None:
            entries.append(
                WorkExperienceEntry(
                    role=current["role"],
                    organization=current["organization"],
                    duration=current["duration"],
                    highlights=current["highlights"][:5],
                    evidence_quote=current["evidence_quote"][:240],
                )
            )
            if current["organization"] != "unknown":
                orgs.append(current["organization"])
            current = None

    for raw in lines:
        is_bullet = raw.startswith("-") or raw.startswith("*")
        text = raw.lstrip("-* ").strip()
        if not text:
            continue

        date_m = DATE_RANGE_RE.search(text)
        looks_like_header = (not is_bullet) and (
            bool(date_m)
            or " | " in text
            or " — " in text
            or " - " in text
            or (" at " in text.lower() and bool(ROLE_HINT_RE.search(text)))
        )

        if looks_like_header and len(text) <= 160:
            _flush()
            duration = date_m.group(1).strip() if date_m else "unknown"
            clean_head = DATE_RANGE_RE.sub("", text).strip(" ,|-–()")

            role = "unknown"
            org = "unknown"
            if re.search(r"\s+at\s+", clean_head, re.IGNORECASE):
                left, right = re.split(r"\s+at\s+", clean_head, maxsplit=1, flags=re.IGNORECASE)
                role = left.strip(" ,|-–") or "unknown"
                org = right.strip(" ,|-–") or "unknown"
            else:
                parts = [p.strip() for p in re.split(r"\s*[|—–]\s*|\s+-\s+|,\s+", clean_head) if p.strip()]
                if len(parts) >= 2:
                    if ROLE_HINT_RE.search(parts[0]) and not ROLE_HINT_RE.search(parts[1]):
                        role, org = parts[0], parts[1]
                    elif ROLE_HINT_RE.search(parts[1]) and not ROLE_HINT_RE.search(parts[0]):
                        org, role = parts[0], parts[1]
                    else:
                        role, org = parts[0], parts[1]
                elif len(parts) == 1:
                    if ROLE_HINT_RE.search(parts[0]):
                        role = parts[0]
                    else:
                        org = parts[0]

            current = {
                "role": role,
                "organization": org,
                "duration": duration,
                "highlights": [],
                "evidence_quote": text,
            }
        elif current is not None:
            current["highlights"].append(text)
        else:
            # Standalone experience sentence when no explicit role/date header exists
            current = {
                "role": "unknown",
                "organization": "unknown",
                "duration": "unknown",
                "highlights": [text],
                "evidence_quote": text,
            }

    _flush()
    return entries, orgs


def _parse_projects_section(lines: list[str]) -> list[ProjectEntry]:
    projects: list[ProjectEntry] = []
    current: dict[str, Any] | None = None

    def _flush() -> None:
        nonlocal current
        if current is not None:
            desc = " ".join(current["desc_parts"]).strip() or "unknown"
            full_blob = f"{current['name']} {desc}"
            techs = [
                label
                for pat, label in EXPLICIT_TECH_SKILLS
                if re.search(pat, full_blob, 0 if label in ("AI", "SQL", "AWS", "GCP", "Git", "C++", "Java", "Rust", "HTML", "CSS") else re.IGNORECASE)
            ]
            projects.append(
                ProjectEntry(
                    name=current["name"],
                    description=desc[:400],
                    technologies=techs,
                    evidence_quote=current["evidence_quote"][:240],
                )
            )
            current = None

    for raw in lines:
        is_bullet = raw.startswith("-") or raw.startswith("*")
        text = raw.lstrip("-* ").strip()
        if not text:
            continue

        has_header_sep = (":" in text) or (" - " in text) or (" | " in text)
        prev_incomplete = bool(
            current is not None
            and current["desc_parts"]
            and not current["desc_parts"][-1].rstrip().endswith((".", "!", "?"))
        )
        is_wrapped_continuation = bool(
            current is not None
            and not has_header_sep
            and (text[0].islower() or prev_incomplete)
        )

        if not is_bullet and not is_wrapped_continuation and len(text) <= 130:
            _flush()
            if ":" in text:
                left, right = text.split(":", 1)
                current = {
                    "name": left.strip(" -|"),
                    "desc_parts": [right.strip()] if right.strip() else [],
                    "evidence_quote": text,
                }
            elif " - " in text or " | " in text:
                parts = re.split(r"\s+[|-]\s+", text, maxsplit=1)
                current = {
                    "name": parts[0].strip(),
                    "desc_parts": [parts[1].strip()] if len(parts) > 1 and parts[1].strip() else [],
                    "evidence_quote": text,
                }
            else:
                current = {"name": text, "desc_parts": [], "evidence_quote": text}
        elif current is not None:
            current["desc_parts"].append(text)
        else:
            current = {"name": text[:70], "desc_parts": [text], "evidence_quote": text}

    _flush()
    return projects[:8]


def _parse_achievements_section(lines: list[str]) -> list[AchievementEntry]:
    out: list[AchievementEntry] = []
    for raw in lines:
        text = raw.lstrip("-* ").strip()
        if len(text) >= 12:
            out.append(AchievementEntry(achievement=text[:240], evidence_quote=text[:240]))
    return out[:8]


def extract_profile_deterministic(
    raw_text: str,
    *,
    explicit_full_name: str | None = None,
    industry_interests: list[str] | None = None,
    geographic_preferences: list[str] | None = None,
    career_objectives: str | None = None,
) -> StructuredProfile:
    """Deterministic, zero-hallucination CV/profile parser used when Groq is unconfigured/unavailable."""
    sections = _split_into_sections(raw_text)

    full_name = _extract_full_name(sections.get("header", []), explicit_full_name)

    summary_lines = sections.get("summary", [])
    professional_summary = " ".join(summary_lines)[:500] if summary_lines else "unknown"

    obj_lines = sections.get("objective", [])
    resolved_objectives = (
        career_objectives.strip()
        if career_objectives and career_objectives.strip()
        else (" ".join(obj_lines)[:400] if obj_lines else "unknown")
    )

    education = _parse_education_section(sections.get("education", []))
    work_experience, previous_organizations = _parse_experience_section(sections.get("experience", []))
    projects = _parse_projects_section(sections.get("projects", []))
    achievements = _parse_achievements_section(sections.get("achievements", []))

    # Explicit technical skills: vocabulary matches in full text + tokens inside Skills section
    tech_skills: list[str] = []
    for pat, label in EXPLICIT_TECH_SKILLS:
        flags = 0 if label in ("SQL", "AWS", "GCP", "Git", "C++", "Java", "Rust", "HTML", "CSS") else re.IGNORECASE
        if re.search(pat, raw_text, flags):
            tech_skills.append(label)
    for sk_line in sections.get("skills", []):
        cleaned_line = re.sub(r"^[A-Za-z\s/&]+:\s*", "", sk_line.lstrip("-* "))
        for tok in re.split(r"[,|;/]", cleaned_line):
            cand = tok.strip()
            if 2 <= len(cand) <= 32 and len(cand.split()) <= 3:
                tech_skills.append(cand)

    # Explicit domain expertise
    domains: list[str] = []
    for pat, label in EXPLICIT_DOMAINS:
        flags = 0 if label in ("AI", "NLP") else re.IGNORECASE
        if re.search(pat, raw_text, flags):
            domains.append(label)

    # Explicit industry interests (user answers + explicit Interests section)
    interests = list(industry_interests or [])
    for line in sections.get("interests", []):
        for tok in re.split(r"[,|;]", line.lstrip("-* ")):
            cand = tok.strip()
            if 2 <= len(cand) <= 45:
                interests.append(cand)

    # Geographic preferences (user answers + explicit location mentions in header/objective/interests)
    geos = list(geographic_preferences or [])
    geo_search_blob = "\n".join(
        sections.get("header", [])[:4] + sections.get("objective", []) + sections.get("interests", [])
    )
    for match in INDIA_LOCATIONS_RE.finditer(geo_search_blob):
        val = match.group(1).strip()
        if val.lower() == "bangalore":
            val = "Bengaluru"
        geos.append(val)

    # Clearly separated inferred items (derived from combinations of explicit facts, never claimed as explicit)
    inferred: list[InferredItem] = []
    tech_lower = {t.lower() for t in tech_skills}
    if {"python", "fastapi"} & tech_lower or {"node.js", "postgresql"} & tech_lower:
        inferred.append(
            InferredItem(
                category="skill",
                value="Backend API Engineering",
                basis="Inferred from backend frameworks/databases mentioned in CV text.",
            )
        )
    if {"pytorch", "tensorflow", "langchain"} & tech_lower or "LLMs & Generative AI" in domains:
        inferred.append(
            InferredItem(
                category="interest",
                value="Applied AI Startups",
                basis="Inferred from AI/ML tooling or domain terms in CV text.",
            )
        )
    if {"react", "typescript", "next.js"} & tech_lower:
        inferred.append(
            InferredItem(
                category="skill",
                value="Full-Stack / Frontend Product Engineering",
                basis="Inferred from frontend technologies mentioned in CV text.",
            )
        )

    return StructuredProfile(
        full_name=full_name,
        professional_summary=professional_summary,
        education=education,
        work_experience=work_experience,
        previous_organizations=previous_organizations,
        technical_skills=tech_skills,
        domain_expertise=domains,
        projects=projects,
        industry_interests=interests,
        geographic_preferences=geos,
        career_objectives=resolved_objectives,
        relevant_achievements=achievements,
        inferred_skills_and_interests=inferred,
    )


def _merge_user_answers(
    profile: StructuredProfile,
    *,
    explicit_full_name: str | None = None,
    industry_interests: list[str] | None = None,
    geographic_preferences: list[str] | None = None,
    career_objectives: str | None = None,
) -> StructuredProfile:
    """Apply explicit user questionnaire answers without erasing CV-extracted values."""
    data = profile.model_dump()
    if explicit_full_name and explicit_full_name.strip() and data["full_name"] == "unknown":
        data["full_name"] = explicit_full_name.strip()
    if industry_interests:
        data["industry_interests"] = list(dict.fromkeys(data["industry_interests"] + industry_interests))
    if geographic_preferences:
        data["geographic_preferences"] = list(dict.fromkeys(data["geographic_preferences"] + geographic_preferences))
    if career_objectives and career_objectives.strip():
        data["career_objectives"] = career_objectives.strip()
    # Keep previous_organizations synced with work_experience organizations
    exp_orgs = [
        e["organization"]
        for e in data["work_experience"]
        if e.get("organization") and e["organization"].lower() != "unknown"
    ]
    data["previous_organizations"] = list(dict.fromkeys(data["previous_organizations"] + exp_orgs))
    return StructuredProfile.model_validate(data)


def extract_structured_profile(
    raw_text: str,
    *,
    groq_provider: GroqProvider | None = None,
    explicit_full_name: str | None = None,
    industry_interests: list[str] | None = None,
    geographic_preferences: list[str] | None = None,
    career_objectives: str | None = None,
) -> ProfileExtractionOutcome:
    """Extract a schema-validated StructuredProfile using Groq (openai/gpt-oss-20b) or deterministic fallback."""
    provider = groq_provider if groq_provider is not None else GroqProvider()

    if provider.configured:
        extra_context_parts: list[str] = []
        if explicit_full_name:
            extra_context_parts.append(f"User-provided name: {explicit_full_name}")
        if industry_interests:
            extra_context_parts.append(f"User-stated industry interests: {', '.join(industry_interests)}")
        if geographic_preferences:
            extra_context_parts.append(f"User-stated geographic preferences: {', '.join(geographic_preferences)}")
        if career_objectives:
            extra_context_parts.append(f"User-stated career objectives: {career_objectives}")

        user_prompt = (
            "Extract the structured professional profile strictly from the following CV/profile text.\n"
            + ("\n".join(extra_context_parts) + "\n\n" if extra_context_parts else "\n")
            + "=== SOURCE CV / PROFILE TEXT ===\n"
            + raw_text[:14000]
        )
        llm_res = provider.complete_json(
            system_prompt=PROFILE_EXTRACTION_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            temperature=0.05,
        )
        if llm_res.ok and llm_res.data is not None:
            try:
                validated = StructuredProfile.model_validate(llm_res.data)
                merged = _merge_user_answers(
                    validated,
                    explicit_full_name=explicit_full_name,
                    industry_interests=industry_interests,
                    geographic_preferences=geographic_preferences,
                    career_objectives=career_objectives,
                )
                return ProfileExtractionOutcome(
                    profile=merged,
                    extraction_provider=llm_res.provider_label,
                    is_llm_extracted=True,
                    fallback_reason=None,
                )
            except ValidationError as exc:
                fallback_reason = f"Groq JSON failed strict schema validation ({exc.error_count()} error(s)); fell back to deterministic parser."
        else:
            fallback_reason = llm_res.error or "Groq unavailable; fell back to deterministic parser."
    else:
        fallback_reason = "GROQ_API_KEY is not configured; used deterministic local parser (not an LLM)."

    fallback_profile = extract_profile_deterministic(
        raw_text,
        explicit_full_name=explicit_full_name,
        industry_interests=industry_interests,
        geographic_preferences=geographic_preferences,
        career_objectives=career_objectives,
    )
    fallback_profile = _merge_user_answers(
        fallback_profile,
        explicit_full_name=explicit_full_name,
        industry_interests=industry_interests,
        geographic_preferences=geographic_preferences,
        career_objectives=career_objectives,
    )
    return ProfileExtractionOutcome(
        profile=fallback_profile,
        extraction_provider="deterministic_fallback",
        is_llm_extracted=False,
        fallback_reason=fallback_reason,
    )
