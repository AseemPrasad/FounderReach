"""Synthetic & live-DB tests for the FounderReach explainable matching engine.

Tests all 7 required scenarios:
  1. Strong match
  2. Weak match
  3. No common skills
  4. Missing education
  5. Missing experience
  6. Sparse founder profile
  7. Geographic mismatch
Plus configurable weights, API filtering/search, and live DB sanity verification.
"""

from __future__ import annotations

from pathlib import Path

from backend.db import get_connection, init_db, upsert_company, upsert_contact, upsert_founder
from backend.matching.engine import MatchWeights, rank_founders_for_profile
from backend.profile.schemas import (
    AchievementEntry,
    EducationEntry,
    ProjectEntry,
    StructuredProfile,
    WorkExperienceEntry,
)


def _sample_user_profile() -> StructuredProfile:
    return StructuredProfile(
        full_name="Rohan Kulkarni",
        professional_summary="Backend and applied AI engineer building Python payments APIs and distributed systems.",
        education=[
            EducationEntry(
                degree="B.Tech in Computer Science",
                institution="IIT Bombay",
                year_or_period="2020 - 2024",
                evidence_quote="B.Tech in Computer Science, IIT Bombay",
            )
        ],
        work_experience=[
            WorkExperienceEntry(
                role="Software Engineer Intern",
                organization="Razorpay",
                duration="May 2023 - Jul 2023",
                highlights=["Built UPI reconciliation APIs using Python and FastAPI."],
                evidence_quote="Software Engineer Intern at Razorpay",
            )
        ],
        previous_organizations=["Razorpay"],
        technical_skills=["Python", "FastAPI", "PostgreSQL", "Distributed Systems", "Fintech"],
        domain_expertise=["Fintech & Payments", "Distributed Systems"],
        projects=[
            ProjectEntry(
                name="PayTrace",
                description="Real-time UPI settlement and payment anomaly detection API using Python and Kafka.",
                technologies=["Python", "Kafka"],
                evidence_quote="PayTrace UPI settlement API",
            )
        ],
        industry_interests=["Fintech", "Payments"],
        geographic_preferences=["Bengaluru"],
        career_objectives="Join an Indian fintech or payments startup in Bengaluru.",
        relevant_achievements=[
            AchievementEntry(achievement="Winner, Fintech Hackathon 2023", evidence_quote="Fintech Hackathon 2023")
        ],
        inferred_skills_and_interests=[],
    )


def _seed_synthetic_db(db_path: Path) -> None:
    """Create 7 isolated synthetic startups/founders representing every edge case."""
    init_db(db_path)
    cases = [
        # 1. Strong match
        (
            {
                "name": "StrongPay",
                "normalized_name": "strongpay",
                "website": "https://strongpay.in",
                "domain": "strongpay.in",
                "description": "Real-time UPI settlement and payment anomaly API infrastructure built in Python for Indian merchants.",
                "industry": "Fintech -> Payments",
                "batch": "Summer 2025",
                "headquarters": "Bengaluru, KA, India",
                "country": "India",
                "india_classification": "india_hq",
                "india_classification_reason": "HQ in Bengaluru",
                "active_status": "Active",
                "primary_source_url": "https://example.test/strongpay",
                "source_origin": "synthetic_fixture",
            },
            {
                "full_name": "Aarav Strong",
                "normalized_name": "aarav strong",
                "current_role": "Founder/CTO",
                "biography": "Ex-Razorpay backend engineer and IIT Bombay alum building UPI settlement payments systems in Python.",
                "education": "IIT Bombay; B.Tech",
                "previous_employers": "Razorpay",
                "skills": "Python; Distributed Systems; Payments; Fintech",
                "profile_source_url": "https://example.test/strongpay",
            },
        ),
        # 2. Weak match (rich profile, zero overlap)
        (
            {
                "name": "BioFarmLabs",
                "normalized_name": "biofarmlabs",
                "website": "https://biofarmlabs.org",
                "domain": "biofarmlabs.org",
                "description": "Wet-lab clinical genomics and agricultural tissue culture equipment for hospitals.",
                "industry": "Healthcare -> Therapeutics",
                "batch": "Winter 2021",
                "headquarters": "Boston, MA, USA",
                "country": "United States",
                "india_classification": "indian_founded_foreign_hq",
                "india_classification_reason": "Foreign HQ",
                "active_status": "Active",
                "primary_source_url": "https://example.test/biofarmlabs",
                "source_origin": "synthetic_fixture",
            },
            {
                "full_name": "Dr. Maya Weak",
                "normalized_name": "dr maya weak",
                "current_role": "Founder/CEO",
                "biography": "Molecular biologist trained at University of Zurich working on wet-lab therapeutics.",
                "education": "University of Zurich; PhD",
                "previous_employers": "Novartis",
                "skills": "Healthcare & Biotech",
                "profile_source_url": "https://example.test/biofarmlabs",
            },
        ),
        # 3. No common skills (explicitly non-overlapping skills, moderate other fit)
        (
            {
                "name": "NoSkillOverlapCo",
                "normalized_name": "noskilloverlapco",
                "website": "https://noskilloverlap.in",
                "domain": "noskilloverlap.in",
                "description": "Direct-to-consumer offline retail store design and brand merchandising in Bengaluru.",
                "industry": "Consumer -> Retail",
                "batch": "Winter 2024",
                "headquarters": "Bengaluru, KA, India",
                "country": "India",
                "india_classification": "india_hq",
                "india_classification_reason": "HQ in Bengaluru",
                "active_status": "Active",
                "primary_source_url": "https://example.test/noskill",
                "source_origin": "synthetic_fixture",
            },
            {
                "full_name": "Karan NoSkills",
                "normalized_name": "karan noskills",
                "current_role": "Founder/CEO",
                "biography": "Built offline merchandising and retail operations teams.",
                "education": "NIFT Delhi",
                "previous_employers": "Reliance Retail",
                "skills": "Enterprise Sales; Growth & GTM",
                "profile_source_url": "https://example.test/noskill",
            },
        ),
        # 4. Missing education (strong experience + skills + industry, education=None)
        (
            {
                "name": "MissingEduPay",
                "normalized_name": "missingedupay",
                "website": "https://missingedupay.in",
                "domain": "missingedupay.in",
                "description": "Fintech payments rails and settlement APIs built in Bengaluru.",
                "industry": "Fintech -> Payments",
                "batch": "Summer 2024",
                "headquarters": "Bengaluru, KA, India",
                "country": "India",
                "india_classification": "india_hq",
                "india_classification_reason": "HQ in Bengaluru",
                "active_status": "Active",
                "primary_source_url": "https://example.test/missingedu",
                "source_origin": "synthetic_fixture",
            },
            {
                "full_name": "Dev MissingEdu",
                "normalized_name": "dev missingedu",
                "current_role": "Founder/CEO",
                "biography": "Previously worked at Razorpay on payments APIs in Python.",
                "education": None,
                "previous_employers": "Razorpay",
                "skills": "Python; Payments; Fintech",
                "profile_source_url": "https://example.test/missingedu",
            },
        ),
        # 5. Missing experience (strong education + skills + industry, previous_employers=None)
        (
            {
                "name": "MissingExpPay",
                "normalized_name": "missingexppay",
                "website": "https://missingexppay.in",
                "domain": "missingexppay.in",
                "description": "Fintech payments and UPI lending platform in Bengaluru.",
                "industry": "Fintech -> Payments",
                "batch": "Summer 2024",
                "headquarters": "Bengaluru, KA, India",
                "country": "India",
                "india_classification": "india_hq",
                "india_classification_reason": "HQ in Bengaluru",
                "active_status": "Active",
                "primary_source_url": "https://example.test/missingexp",
                "source_origin": "synthetic_fixture",
            },
            {
                "full_name": "Neha MissingExp",
                "normalized_name": "neha missingexp",
                "current_role": "Founder/CTO",
                "biography": "IIT Bombay CS graduate building UPI payments infrastructure in Python.",
                "education": "IIT Bombay",
                "previous_employers": None,
                "skills": "Python; Payments; Fintech",
                "profile_source_url": "https://example.test/missingexp",
            },
        ),
        # 6. Sparse founder profile (bio, edu, prev_employers, skills ALL None; company is Bengaluru Fintech)
        (
            {
                "name": "SparseFintech",
                "normalized_name": "sparsefintech",
                "website": "https://sparsefintech.in",
                "domain": "sparsefintech.in",
                "description": "Financial advisory service for Indian families.",
                "industry": "Fintech -> Consumer Finance",
                "batch": "Summer 2016",
                "headquarters": "Bengaluru, KA, India",
                "country": "India",
                "india_classification": "india_hq",
                "india_classification_reason": "HQ in Bengaluru",
                "active_status": "Active",
                "primary_source_url": "https://example.test/sparse",
                "source_origin": "synthetic_fixture",
            },
            {
                "full_name": "Vikram Sparse",
                "normalized_name": "vikram sparse",
                "current_role": "Founder",
                "biography": None,
                "education": None,
                "previous_employers": None,
                "skills": None,
                "profile_source_url": "https://example.test/sparse",
            },
        ),
        # 7. Geographic mismatch (same strong skills/edu/exp/industry as StrongPay, but HQ in San Francisco)
        (
            {
                "name": "ForeignHQPay",
                "normalized_name": "foreignhqpay",
                "website": "https://foreignhqpay.com",
                "domain": "foreignhqpay.com",
                "description": "Real-time UPI settlement and payment anomaly API infrastructure built in Python for global merchants.",
                "industry": "Fintech -> Payments",
                "batch": "Summer 2025",
                "headquarters": "San Francisco, CA, USA",
                "country": "United States",
                "india_classification": "indian_founded_foreign_hq",
                "india_classification_reason": "Indian-founded, HQ in SF",
                "active_status": "Active",
                "primary_source_url": "https://example.test/foreignhq",
                "source_origin": "synthetic_fixture",
            },
            {
                "full_name": "Sid ForeignHQ",
                "normalized_name": "sid foreignhq",
                "current_role": "Founder/CTO",
                "biography": "Ex-Razorpay backend engineer and IIT Bombay alum building UPI settlement payments systems in Python.",
                "education": "IIT Bombay; B.Tech",
                "previous_employers": "Razorpay",
                "skills": "Python; Distributed Systems; Payments; Fintech",
                "profile_source_url": "https://example.test/foreignhq",
            },
        ),
    ]

    with get_connection(db_path) as conn:
        for comp, founder in cases:
            cid, _ = upsert_company(conn, comp)
            fid, _ = upsert_founder(conn, {**founder, "company_id": cid})
            upsert_contact(
                conn,
                {
                    "founder_id": fid,
                    "email": f"founders@{comp['domain']}",
                    "discovery_method": "OFFICIAL_WEBSITE",
                    "source_url": comp["website"],
                    "verification_status": "PUBLICLY_CONFIRMED",
                    "syntax_status": "VALID",
                    "domain_status": "VALID",
                    "mx_status": "VALID",
                    "evidence": "Published on official site",
                    "confidence": 0.72,
                },
            )


def test_all_seven_synthetic_matching_scenarios(tmp_path: Path) -> None:
    db_file = tmp_path / "matching_synthetic.db"
    _seed_synthetic_db(db_file)
    user_profile = _sample_user_profile()

    with get_connection(db_file) as conn:
        ranked = rank_founders_for_profile(conn, user_profile)

    by_name = {item["founder"]["full_name"]: item for item in ranked}
    order = [item["founder"]["full_name"] for item in ranked]

    # 1. Strong match ranks #1 with high score and multiple grounded commonalities
    strong = by_name["Aarav Strong"]
    assert order[0] == "Aarav Strong"
    assert strong["overall_score"] >= 85.0
    assert len(strong["positive_commonalities"]) >= 4
    assert "not a statistically calibrated probability" in strong["score_scale_note"].lower()

    # 2. Weak match ranks last with low score and ZERO invented commonalities
    weak = by_name["Dr. Maya Weak"]
    assert order[-1] == "Dr. Maya Weak"
    assert weak["overall_score"] <= 20.0
    assert len(weak["positive_commonalities"]) == 0

    # 3. No common skills -> skills_overlap explicitly evaluated at 0.0
    no_skills = by_name["Karan NoSkills"]
    assert no_skills["component_scores"]["skills_overlap"]["status"] == "EVALUATED"
    assert no_skills["component_scores"]["skills_overlap"]["raw_score"] == 0.0
    assert no_skills["overall_score"] < strong["overall_score"]

    # 4. Missing education -> NOT penalized as 0, prior employer Razorpay still gives 1.0
    miss_edu = by_name["Dev MissingEdu"]
    assert miss_edu["component_scores"]["education_and_experience"]["raw_score"] == 1.0
    assert any("education" in m.lower() for m in miss_edu["missing_information"])

    # 5. Missing experience -> NOT penalized as 0, education IIT Bombay still gives 1.0
    miss_exp = by_name["Neha MissingExp"]
    assert miss_exp["component_scores"]["education_and_experience"]["raw_score"] == 1.0
    assert any("previous employers" in m.lower() for m in miss_exp["missing_information"])

    # 6. Sparse founder profile -> NOT unfairly buried below weak match, and honestly below strong match
    sparse = by_name["Vikram Sparse"]
    assert sparse["component_scores"]["education_and_experience"]["status"] == "MISSING_DATA"
    assert sparse["component_scores"]["skills_overlap"]["status"] == "MISSING_DATA"
    assert len(sparse["missing_information"]) >= 3
    assert weak["overall_score"] < sparse["overall_score"] < strong["overall_score"]
    assert sparse["overall_score"] >= 50.0  # fair middle-upper score thanks to neutral prior + Bengaluru Fintech fit

    # 7. Geographic mismatch -> identical founder in SF scores strictly lower than Bengaluru counterpart
    foreign = by_name["Sid ForeignHQ"]
    assert foreign["component_scores"]["geographic_relevance"]["raw_score"] <= 0.30
    assert foreign["overall_score"] < strong["overall_score"]
    assert (strong["overall_score"] - foreign["overall_score"]) >= 10.0


def test_configurable_weights_change_ranking(tmp_path: Path) -> None:
    db_file = tmp_path / "matching_weights.db"
    _seed_synthetic_db(db_file)
    user_profile = _sample_user_profile()

    # Heavy geographic weight (0.85) should push Bengaluru-based Karan NoSkills above SF-based Sid ForeignHQ
    geo_heavy = MatchWeights(
        skills_overlap=0.05,
        education_and_experience=0.05,
        industry_relevance=0.025,
        background_and_project_relevance=0.025,
        geographic_relevance=0.85,
    )
    with get_connection(db_file) as conn:
        ranked_geo = rank_founders_for_profile(conn, user_profile, weights=geo_heavy)

    scores_geo = {item["founder"]["full_name"]: item["overall_score"] for item in ranked_geo}
    assert scores_geo["Karan NoSkills"] > scores_geo["Sid ForeignHQ"]


def test_live_database_matching_sanity() -> None:
    """Verify ranking runs cleanly and sensibly against the real 138 founders in data/founderreach.db."""
    live_db = Path("data/founderreach.db")
    if not live_db.exists():
        return

    user_profile = _sample_user_profile()
    with get_connection(live_db) as conn:
        ranked = rank_founders_for_profile(conn, user_profile)

    assert len(ranked) >= 100
    # Strictly sorted descending by overall_score
    scores = [r["overall_score"] for r in ranked]
    assert scores == sorted(scores, reverse=True)
    # Top matches should have real positive commonalities and source references
    top = ranked[0]
    assert top["overall_score"] > ranked[-1]["overall_score"]
    assert len(top["positive_commonalities"]) >= 2
    assert len(top["source_references"]) >= 1
    assert top["contact_summary"]["total_contacts"] >= 0


def test_mba_inside_iit_bombay_regression() -> None:
    """Regression: 'MBA' in founder education must NEVER substring-match 'IIT Bo[mba]y'."""
    from backend.matching.engine import score_founder_match
    from backend.matching.semantic import TfidfSemanticIndex

    user_profile = _sample_user_profile()  # IIT Bombay
    res = score_founder_match(
        profile=user_profile,
        founder={
            "id": 999,
            "company_id": 999,
            "full_name": "Test Founder",
            "current_role": "CEO",
            "biography": "Studied at IIT Kharagpur and MBA from IIM Calcutta.",
            "education": "IIT Kharagpur; IIM Calcutta; MBA",
            "previous_employers": None,
            "skills": "Web3 & Blockchain",
            "linkedin_url": None,
            "profile_source_url": "https://example.test",
        },
        company={
            "id": 999,
            "name": "TestCo",
            "website": "https://example.test",
            "domain": "example.test",
            "description": "Financial derivatives platform.",
            "industry": "Fintech",
            "batch": None,
            "headquarters": "Bengaluru, India",
            "country": "India",
            "india_classification": "india_hq",
            "india_classification_reason": "HQ in Bengaluru",
            "active_status": "Active",
            "primary_source_url": "https://example.test",
            "source_origin": "test",
        },
        contacts=[],
        sources=[],
        semantic_index=TfidfSemanticIndex(["Financial derivatives platform"]),
    )
    edu_comp = res["component_scores"]["education_and_experience"]
    assert edu_comp["raw_score"] == 0.65  # IIT alumni network similarity, NOT 1.0 exact alma mater
    assert not any("Shared alma mater" in c["summary"] for c in res["positive_commonalities"])
    assert any("IIT alumni network" in c["summary"] for c in res["positive_commonalities"])
