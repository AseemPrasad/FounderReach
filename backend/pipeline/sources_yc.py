"""YC company directory and yc-oss API ingestion and founder extraction."""

from __future__ import annotations

import html as html_mod
import json
import re
from dataclasses import dataclass
from typing import Any

from bs4 import BeautifulSoup

from backend.db import utc_now_iso
from backend.pipeline.bio_parser import extract_bio_facts
from backend.pipeline.classifier import ClassificationResult, classify_company_india
from backend.pipeline.http_client import PoliteHttpClient
from backend.pipeline.normalize import (
    clean_text,
    extract_domain,
    normalize_company_name,
    normalize_country,
    normalize_linkedin_url,
    normalize_person_name,
    normalize_url,
    title_case_person_name,
)

YC_OSS_ALL_URL = "https://yc-oss.github.io/api/companies/all.json"
YC_COMPANY_BASE_URL = "https://www.ycombinator.com/companies"


@dataclass
class YcCompanyCandidate:
    raw: dict[str, Any]
    classification: ClassificationResult
    name: str
    normalized_name: str
    website: str | None
    domain: str | None
    description: str | None
    industry: str | None
    batch: str | None
    active_status: str | None
    primary_source_url: str
    slug: str
    launched_at: int
    top_company: bool


@dataclass
class YcPageEnrichment:
    source_url: str
    retrieved_at: str
    country: str | None
    headquarters: str | None
    website: str | None
    domain: str | None
    description: str | None
    active_status: str | None
    founders: list[dict[str, Any]]
    supporting_text: str


def fetch_yc_oss_feed(client: PoliteHttpClient, feed_url: str = YC_OSS_ALL_URL) -> tuple[list[dict[str, Any]], str]:
    """Retrieve the live yc-oss all.json feed."""
    res = client.get(feed_url, retrieved_at_fn=utc_now_iso, check_robots=False, timeout=45.0)
    if not res.ok:
        raise RuntimeError(f"Failed to fetch yc-oss feed from {feed_url}: {res.error}")
    data = json.loads(res.text)
    if not isinstance(data, list):
        raise ValueError("Unexpected yc-oss payload shape: expected a JSON list")
    return data, res.retrieved_at


def parse_yc_oss_records(
    raw_records: list[dict[str, Any]],
) -> tuple[list[YcCompanyCandidate], dict[str, int]]:
    """Normalize and India-classify raw yc-oss company entries."""
    candidates: list[YcCompanyCandidate] = []
    stats = {
        "total_retrieved": len(raw_records),
        "non_india_south_asia_excluded": 0,
        "non_india_excluded": 0,
    }

    for raw in raw_records:
        name = clean_text(raw.get("name"))
        if not name:
            continue

        website = normalize_url(raw.get("website"))
        domain = extract_domain(website)
        one_liner = clean_text(raw.get("one_liner"))
        long_desc = clean_text(raw.get("long_description"))
        description = long_desc or one_liner
        if one_liner and long_desc and one_liner.lower() not in long_desc.lower():
            description = f"{one_liner} — {long_desc}"

        classification = classify_company_india(
            all_locations=raw.get("all_locations"),
            regions=raw.get("regions") or [],
            description=description,
            website_domain=domain,
        )

        if classification.classification == "non_india":
            stats["non_india_excluded"] += 1
            if classification.is_non_india_south_asia:
                stats["non_india_south_asia_excluded"] += 1
            continue

        slug = clean_text(raw.get("slug")) or ""
        primary_url = normalize_url(raw.get("url")) or (
            f"{YC_COMPANY_BASE_URL}/{slug}" if slug else YC_OSS_ALL_URL
        )
        industry = clean_text(raw.get("subindustry")) or clean_text(raw.get("industry"))
        batch = clean_text(raw.get("batch"))
        active_status = clean_text(raw.get("status"))

        candidates.append(
            YcCompanyCandidate(
                raw=raw,
                classification=classification,
                name=name,
                normalized_name=normalize_company_name(name),
                website=website,
                domain=domain,
                description=description,
                industry=industry,
                batch=batch,
                active_status=active_status,
                primary_source_url=primary_url,
                slug=slug,
                launched_at=int(raw.get("launched_at") or 0),
                top_company=bool(raw.get("top_company")),
            )
        )

    return candidates, stats


def parse_yc_company_html(
    html_text: str,
    *,
    source_url: str,
    retrieved_at: str,
) -> YcPageEnrichment | None:
    """Parse structured Inertia data-page JSON from a YC company profile HTML page."""
    soup = BeautifulSoup(html_text, "html.parser")
    data_node = soup.find(attrs={"data-page": True})
    if data_node is None:
        # Fallback regex if BeautifulSoup misses an attribute variant
        match = re.search(r'data-page="([^"]+)"', html_text)
        if not match:
            return None
        raw_json = html_mod.unescape(match.group(1))
    else:
        raw_json = data_node.get("data-page", "")

    try:
        payload = json.loads(raw_json)
    except json.JSONDecodeError:
        return None

    company = (payload.get("props") or {}).get("company")
    if not isinstance(company, dict):
        return None

    company_name = clean_text(company.get("name")) or ""
    city = clean_text(company.get("city"))
    location = clean_text(company.get("location"))
    country = normalize_country(company.get("country"))
    headquarters = location or (", ".join(p for p in (city, country) if p) or None)

    website = normalize_url(company.get("website"))
    domain = extract_domain(website)
    one_liner = clean_text(company.get("one_liner"))
    long_desc = clean_text(company.get("long_description"))
    description = long_desc or one_liner
    if one_liner and long_desc and one_liner.lower() not in long_desc.lower():
        description = f"{one_liner} — {long_desc}"
    active_status = clean_text(company.get("ycdc_status"))

    founders_out: list[dict[str, Any]] = []
    for raw_founder in company.get("founders") or []:
        if not isinstance(raw_founder, dict):
            continue
        raw_name = clean_text(raw_founder.get("full_name"))
        if not raw_name:
            continue
        full_name = title_case_person_name(raw_name)
        bio = clean_text(raw_founder.get("founder_bio"))
        facts = extract_bio_facts(bio, current_company_name=company_name)
        founders_out.append(
            {
                "full_name": full_name,
                "normalized_name": normalize_person_name(full_name),
                "current_role": clean_text(raw_founder.get("title")),
                "biography": bio,
                "education": facts.education,
                "previous_employers": facts.previous_employers,
                "skills": facts.skills,
                "linkedin_url": normalize_linkedin_url(raw_founder.get("linkedin_url")),
                "profile_source_url": source_url,
            }
        )

    supporting = (
        f"YC profile page for {company_name}: location={headquarters or 'unknown'}, "
        f"country={country or 'unknown'}, status={active_status or 'unknown'}, "
        f"founders_listed={len(founders_out)}."
    )

    return YcPageEnrichment(
        source_url=source_url,
        retrieved_at=retrieved_at,
        country=country,
        headquarters=headquarters,
        website=website,
        domain=domain,
        description=description,
        active_status=active_status,
        founders=founders_out,
        supporting_text=supporting,
    )


def enrich_from_yc_page(
    client: PoliteHttpClient,
    yc_url: str,
) -> YcPageEnrichment | None:
    """Fetch and parse a single YC company page politely."""
    res = client.get(yc_url, retrieved_at_fn=utc_now_iso, check_robots=True, timeout=20.0)
    if not res.ok:
        return None
    return parse_yc_company_html(res.text, source_url=yc_url, retrieved_at=res.retrieved_at)


def select_yc_enrichment_candidates(
    candidates: list[YcCompanyCandidate],
    max_enrich: int,
) -> list[YcCompanyCandidate]:
    """Prioritize a diverse, high-signal set of YC candidates for page & website enrichment.

    Ensures all non-`india_hq` India categories (operating presence, ambiguous, foreign-HQ)
    plus top and most-recent active India-HQ startups are represented.
    """
    if max_enrich <= 0:
        return []
    if max_enrich >= len(candidates):
        return list(candidates)

    selected: list[YcCompanyCandidate] = []
    seen_slugs: set[str] = set()

    def _add(item: YcCompanyCandidate) -> None:
        key = item.slug or item.normalized_name
        if key not in seen_slugs and len(selected) < max_enrich:
            seen_slugs.add(key)
            selected.append(item)

    # 1. Include operating-presence / indian-founded / ambiguous records so every category is enriched
    for item in candidates:
        if item.classification.classification != "india_hq":
            _add(item)

    # 2. Include top Indian YC companies (e.g., Razorpay, Meesho, Groww, Zepto, etc.)
    top_india = [
        c for c in candidates
        if c.classification.classification == "india_hq" and c.top_company
    ]
    top_india.sort(key=lambda c: c.launched_at, reverse=True)
    for item in top_india:
        _add(item)

    # 3. Include most recent active India-HQ startups (richest YC founder_bio coverage)
    recent_active = [
        c for c in candidates
        if c.classification.classification == "india_hq" and (c.active_status or "").lower() == "active"
    ]
    recent_active.sort(key=lambda c: c.launched_at, reverse=True)
    for item in recent_active:
        _add(item)

    # 4. Fill remaining slots if any
    for item in candidates:
        _add(item)

    return selected
