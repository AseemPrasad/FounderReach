"""Deterministic fact-grounding and quality verification layer for cold emails.

The LLM is NEVER trusted to be its own unquestioned fact checker.
Every generated (and user-edited) draft is checked deterministically against the supplied
user profile, founder record, company record, verified commonalities, and source evidence.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from backend.outreach.context import EmailGenerationContext
from backend.outreach.schemas import (
    EmailQualityAssessment,
    EvidenceReference,
    LlmEmailOutput,
    PersonalizationPoint,
)

# 1. Fake familiarity / fabricated prior interaction phrases
FABRICATED_RELATIONSHIP_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bgreat\s+(?:meeting|speaking|chatting|talking)\s+(?:with\s+)?you\b", re.IGNORECASE), "Claims a prior meeting/conversation with the founder"),
    (re.compile(r"\bfollowing\s+up\s+on\s+our\s+(?:call|chat|meeting|conversation)\b", re.IGNORECASE), "Claims a prior call or conversation"),
    (re.compile(r"\bas\s+we\s+discussed\b|\bper\s+our\s+(?:conversation|chat|call)\b", re.IGNORECASE), "Claims prior discussion with the founder"),
    (re.compile(r"\b(?:mutual\s+friend|introduced\s+us|referred\s+me\s+to\s+you|told\s+me\s+to\s+reach\s+out)\b", re.IGNORECASE), "Claims an unverified referral or personal introduction"),
]

# 2. Claiming shared education / shared employer explicitly
SHARED_EDU_CLAIM_RE = re.compile(
    r"\b(?:fellow\s+[A-Za-z0-9\s]{2,25}\s+alum|we\s+both\s+(?:attended|graduated|studied)|same\s+(?:university|college|alma\s+mater)|shared\s+alma\s+mater)\b",
    re.IGNORECASE,
)
SHARED_EMP_CLAIM_RE = re.compile(
    r"\b(?:we\s+both\s+worked\s+at|fellow\s+ex-|both\s+spent\s+time\s+at|shared\s+time\s+at)\b",
    re.IGNORECASE,
)

# 3. Funding / announcement / valuation claims that are frequent LLM hallucinations
ANNOUNCEMENT_CLAIM_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bSeries\s+[A-F]\b", re.IGNORECASE), "funding round (Series A-F)"),
    (re.compile(r"\b(?:seed|pre-seed)\s+round\b", re.IGNORECASE), "seed/pre-seed funding round"),
    (re.compile(r"\b(?:just\s+raised|recently\s+raised|congrat(?:s|ulations)\s+on\s+(?:raising|your\s+(?:funding|round|launch|acquisition|IPO)))\b", re.IGNORECASE), "recent funding/launch/acquisition announcement"),
    (re.compile(r"\$\s*\d+(?:\.\d+)?\s*(?:M|B|million|billion)\b", re.IGNORECASE), "dollar funding/valuation figure"),
    (re.compile(r"\b(?:recent\s+acquisition|acquired\s+by|upcoming\s+IPO|went\s+public|unicorn\s+status)\b", re.IGNORECASE), "M&A / IPO / unicorn claim"),
]

# 4. Prominent universities & employers checked for unauthorized insertion
CHECKED_UNIVERSITIES_RE = re.compile(
    r"\b(IIT\s+(?:Bombay|Delhi|Madras|Kanpur|Kharagpur|Roorkee|Guwahati|Hyderabad|BHU)|"
    r"NIT\s+[A-Z][a-z]+|BITS\s+Pilani|IIM\s+(?:Ahmedabad|Bangalore|Calcutta|Lucknow|Indore|Kozhikode)|"
    r"Stanford|MIT|Harvard|UC\s+Berkeley|Carnegie\s+Mellon|Oxford|Cambridge|Plaksha\s+University|IISc|ISB)\b",
    re.IGNORECASE,
)

CHECKED_COMPANIES: list[str] = [
    "Google", "Meta", "Facebook", "Amazon", "Microsoft", "Apple", "Netflix",
    "Uber", "Stripe", "Goldman Sachs", "Morgan Stanley", "JPMorgan", "McKinsey",
    "BCG", "Bain", "Flipkart", "Razorpay", "Swiggy", "Zomato", "PhonePe",
    "Paytm", "Ola", "CRED", "Meesho", "Groww", "InMobi", "Freshworks", "Zoho",
    "Postman", "BrowserStack", "OpenAI", "DeepMind", "Nvidia", "Salesforce",
    "Atlassian", "Oracle", "Adobe", "Palantir", "Databricks", "Snowflake",
]

# 5. Generic AI enthusiasm / flattery / sales clichés
AI_CLICHE_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bi\s+hope\s+this\s+(?:email|message|note)\s+finds\s+you\s+well\b", re.IGNORECASE), "Generic opener ('hope this email finds you well')"),
    (re.compile(r"\b(?:truly\s+inspiring|incredible\s+journey|deeply\s+admire|blown\s+away|huge\s+fan)\b", re.IGNORECASE), "Excessive flattery"),
    (re.compile(r"\b(?:game[- ]changing|revolutionary|disrupting\s+the\s+industry|groundbreaking|world[- ]class)\b", re.IGNORECASE), "Hype / buzzword language"),
    (re.compile(r"\b(?:pick\s+your\s+brain|synergy|rockstar|ninja|guru|10x)\b", re.IGNORECASE), "Outreach cliché"),
    (re.compile(r"\b(?:thrilled\s+to|super\s+excited\s+to|passionate\s+about\s+leveraging)\b", re.IGNORECASE), "Artificially enthusiastic AI phrasing"),
]

MIN_CONCISE_WORDS = 40
MAX_CONCISE_WORDS = 185


@dataclass(frozen=True)
class VerifiedEmailBundle:
    subject: str
    body: str
    personalization_points_used: list[PersonalizationPoint]
    evidence_references: list[EvidenceReference]
    claims_requiring_user_confirmation: list[str]
    unsupported_claim_warnings: list[str]
    quality_assessment: EmailQualityAssessment


def _build_allowed_evidence_corpus(ctx: EmailGenerationContext) -> str:
    """Concatenate all verified facts from user profile, founder, company, and sources."""
    prof = ctx.saved_profile.profile
    founder = ctx.match_result["founder"]
    company = ctx.match_result["company"]
    parts = [
        ctx.saved_profile.raw_extracted_text,
        prof.full_name,
        prof.professional_summary,
        prof.career_objectives,
        " ".join(f"{e.degree} {e.institution}" for e in prof.education),
        " ".join(f"{w.role} {w.organization} {' '.join(w.highlights)}" for w in prof.work_experience),
        " ".join(prof.previous_organizations),
        " ".join(prof.technical_skills),
        " ".join(prof.domain_expertise),
        " ".join(f"{p.name} {p.description} {' '.join(p.technologies)}" for p in prof.projects),
        " ".join(prof.industry_interests),
        " ".join(prof.geographic_preferences),
        " ".join(a.achievement for a in prof.relevant_achievements),
        founder.get("full_name") or "",
        founder.get("current_role") or "",
        founder.get("biography") or "",
        founder.get("education") or "",
        founder.get("previous_employers") or "",
        founder.get("skills") or "",
        company.get("name") or "",
        company.get("industry") or "",
        company.get("batch") or "",
        company.get("headquarters") or "",
        company.get("description") or "",
        ctx.outreach_objective,
        " ".join((s.get("supporting_text") or "") for s in ctx.source_evidence_rows),
    ]
    return "\n".join(parts)


def _dedup_strings(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        cleaned = " ".join(item.split()).strip()
        if cleaned and cleaned.lower() not in seen:
            seen.add(cleaned.lower())
            out.append(cleaned)
    return out


def verify_email_draft(
    draft: LlmEmailOutput,
    ctx: EmailGenerationContext,
) -> VerifiedEmailBundle:
    """Deterministically audit subject, body, and claimed evidence against supplied facts."""
    full_text = f"{draft.subject}\n{draft.body}"
    corpus = _build_allowed_evidence_corpus(ctx)
    corpus_low = corpus.lower()

    company_desc_corpus = " ".join(
        [
            ctx.match_result["company"].get("description") or "",
            ctx.match_result["founder"].get("biography") or "",
            " ".join((s.get("supporting_text") or "") for s in ctx.source_evidence_rows),
        ]
    ).lower()

    warnings: list[str] = list(draft.unsupported_claim_warnings)
    confirmations: list[str] = list(draft.claims_requiring_user_confirmation)
    quality_notes: list[str] = list(draft.quality_notes)

    # Check 1: Fabricated prior relationship / interaction
    for pat, label in FABRICATED_RELATIONSHIP_PATTERNS:
        if pat.search(full_text):
            warnings.append(f"Potential fabricated relationship: {label} (no prior interaction in context).")

    # Check 2: Fabricated shared education claim
    commonalities = ctx.match_result["positive_commonalities"]
    has_verified_edu_overlap = any(
        c["dimension"] == "education_and_experience"
        and any(k in c["summary"].lower() for k in ("alma mater", "academic", "alumni"))
        for c in commonalities
    )
    if SHARED_EDU_CLAIM_RE.search(full_text) and not has_verified_edu_overlap:
        warnings.append(
            "Unsupported shared-education claim: email claims shared school/alma mater, "
            "but matching engine found no verified education overlap."
        )

    # Check 3: Fabricated shared employer claim
    has_verified_emp_overlap = any(
        c["dimension"] == "education_and_experience"
        and any(k in c["summary"].lower() for k in ("employer", "startup", "organization"))
        for c in commonalities
    )
    if SHARED_EMP_CLAIM_RE.search(full_text) and not has_verified_emp_overlap:
        warnings.append(
            "Unsupported shared-employer claim: email claims shared prior workplace, "
            "but matching engine found no verified employer overlap."
        )

    # Check 4: Unsupported funding / company announcements / metrics
    for pat, label in ANNOUNCEMENT_CLAIM_PATTERNS:
        match = pat.search(full_text)
        if match:
            snippet = match.group(0).lower()
            if snippet not in company_desc_corpus:
                warnings.append(
                    f"Unsupported company claim: mentions {label} ('{match.group(0)}') "
                    "which is not present in the supplied company or source evidence."
                )

    # Check 5: Named universities & well-known employers must exist in allowed evidence corpus
    for match in CHECKED_UNIVERSITIES_RE.finditer(full_text):
        uni = match.group(1)
        if not re.search(rf"\b{re.escape(uni.lower())}\b", corpus_low):
            warnings.append(
                f"Unverified education entity: email mentions '{uni}', which does not appear in either profile."
            )

    for org in CHECKED_COMPANIES:
        if re.search(rf"\b{re.escape(org)}\b", full_text) and not re.search(rf"\b{re.escape(org.lower())}\b", corpus_low):
            warnings.append(
                f"Unverified organization mention: email references '{org}', which is absent from supplied user and founder/company data."
            )

    # Check 6: AI clichés & flattery
    cliche_flags: list[str] = []
    for pat, label in AI_CLICHE_PATTERNS:
        if pat.search(full_text):
            cliche_flags.append(label)
    if cliche_flags:
        quality_notes.append(f"Detected {len(cliche_flags)} generic/AI-sounding phrase(s) recommended for tightening.")

    # Check 7: Word count & conciseness
    word_count = len(re.findall(r"\b\w+(?:['’-]\w+)?\b", draft.body))
    if word_count < MIN_CONCISE_WORDS:
        length_status = "TOO_SHORT"
        quality_notes.append(f"Body is very short ({word_count} words); consider adding one concrete detail.")
    elif word_count > MAX_CONCISE_WORDS:
        length_status = "TOO_LONG"
        quality_notes.append(
            f"Body is {word_count} words (target <= {MAX_CONCISE_WORDS} words for concise cold outreach)."
        )
        warnings.append(f"Email length ({word_count} words) exceeds concise cold-outreach threshold ({MAX_CONCISE_WORDS} words).")
    else:
        length_status = "CONCISE"
        quality_notes.append(f"Concise length ({word_count} words).")

    # Check 8: Operational & data-completeness confirmations required from user
    if ctx.saved_profile.review_status != "REVIEWED":
        confirmations.append(
            "Your extracted CV profile is still marked PENDING_REVIEW; confirm your profile facts before sending."
        )

    if ctx.selected_contact is None:
        confirmations.append(
            "No contact email exists for this founder in the database; confirm a valid recipient manually before outreach."
        )
    elif ctx.selected_contact["verification_status"] in ("INVALID", "UNKNOWN"):
        confirmations.append(
            f"Selected contact '{ctx.selected_contact['email']}' has status {ctx.selected_contact['verification_status']}; "
            "do not rely on this address without finding a valid public contact."
        )
    elif ctx.selected_contact["verification_status"] == "INFERRED":
        confirmations.append(
            f"Selected contact '{ctx.selected_contact['email']}' is INFERRED from a naming pattern (not publicly published); "
            "verify ownership before real-world use."
        )

    if not ctx.match_result["founder"].get("biography"):
        confirmations.append(
            "Founder biography is missing in public sources; this draft is grounded on company-level information and your profile."
        )

    if not ctx.saved_profile.profile.work_experience:
        confirmations.append(
            "No prior work experience is listed on your profile; draft emphasizes your projects, skills, and education."
        )

    if not commonalities:
        confirmations.append(
            "No strong direct commonalities were detected by the matching engine; review carefully to confirm relevance before sending."
        )

    # Check 9: Audit LLM-claimed personalization points against supplied facts
    verified_points: list[PersonalizationPoint] = []
    label_noise = {"company", "industry", "founder", "startup", "profile", "description", "focus", "shared", "background"}
    for pt in draft.personalization_points_used:
        raw_fact = re.sub(r"^[A-Za-z\s/]+:\s*", "", pt.founder_or_company_fact)
        tokens = [
            t.lower()
            for t in re.findall(r"[A-Za-z0-9]{2,}", raw_fact)
            if t.lower() not in label_noise
        ]
        if tokens and not any(re.search(rf"\b{re.escape(tok)}\b", corpus_low) for tok in tokens):
            warnings.append(
                f"Unverified personalization rationale: '{pt.point}' cites '{pt.founder_or_company_fact}', "
                "which could not be matched in supplied records."
            )
        else:
            verified_points.append(pt)

    # Ensure grounded evidence references always include actual provenance URLs
    evidence_refs = list(draft.evidence_references)
    seen_urls = {ref.source_url for ref in evidence_refs if ref.source_url}
    for src in ctx.match_result["source_references"][:3]:
        if src["url"] not in seen_urls:
            seen_urls.add(src["url"])
            evidence_refs.append(
                EvidenceReference(
                    claim=f"Verified {src['entity_type']} record ({ctx.match_result['company']['name']})",
                    source_type=src["source_type"],
                    source_url=src["url"],
                    snippet=None,
                )
            )

    warnings = _dedup_strings(warnings)
    confirmations = _dedup_strings(confirmations)
    quality_notes = _dedup_strings(quality_notes)

    quality = EmailQualityAssessment(
        word_count=word_count,
        length_status=length_status,
        ai_cliche_flags=cliche_flags,
        unsupported_claims_count=len(warnings),
        grounding_passed=(len(warnings) == 0 and length_status != "TOO_LONG"),
        notes=quality_notes,
    )

    return VerifiedEmailBundle(
        subject=draft.subject,
        body=draft.body,
        personalization_points_used=verified_points,
        evidence_references=evidence_refs,
        claims_requiring_user_confirmation=confirmations,
        unsupported_claim_warnings=warnings,
        quality_assessment=quality,
    )
