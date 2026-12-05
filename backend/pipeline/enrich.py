"""Official company website enrichment using requests + BeautifulSoup.

Polite, robots.txt-aware extraction of canonical descriptions, JSON-LD Organization/Founder
metadata, and live website verification. Never invents data on HTTP failures.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from bs4 import BeautifulSoup

from backend.db import utc_now_iso
from backend.pipeline.http_client import PoliteHttpClient
from backend.pipeline.normalize import (
    clean_text,
    extract_domain,
    normalize_linkedin_url,
    normalize_person_name,
    normalize_url,
    title_case_person_name,
)


@dataclass
class WebsiteEnrichment:
    source_url: str
    final_url: str
    retrieved_at: str
    title: str | None
    meta_description: str | None
    jsonld_description: str | None
    jsonld_founders: list[dict[str, Any]]
    supporting_text: str


def parse_company_website_html(
    html_text: str,
    *,
    source_url: str,
    final_url: str,
    retrieved_at: str,
) -> WebsiteEnrichment:
    """Extract factual metadata and any explicit JSON-LD founders from a company homepage."""
    soup = BeautifulSoup(html_text, "html.parser")

    title = clean_text(soup.title.get_text(" ", strip=True)) if soup.title else None

    meta_desc = None
    for attrs in (
        {"name": "description"},
        {"property": "og:description"},
        {"name": "twitter:description"},
    ):
        tag = soup.find("meta", attrs=attrs)
        if tag and tag.get("content"):
            cand = clean_text(tag.get("content"))
            if cand and len(cand) >= 20:
                meta_desc = cand[:700]
                break

    jsonld_desc = None
    jsonld_founders: list[dict[str, Any]] = []
    seen_founders: set[str] = set()

    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        raw = script.string or script.get_text()
        if not raw or not raw.strip():
            continue
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            continue

        for node in _iter_jsonld_objects(data):
            node_type = node.get("@type")
            types = [node_type] if isinstance(node_type, str) else (node_type or [])
            types_low = {str(t).lower() for t in types}
            if types_low & {"organization", "corporation", "localbusiness", "softwareapplication"}:
                if not jsonld_desc and isinstance(node.get("description"), str):
                    cand = clean_text(node["description"])
                    if cand and len(cand) >= 20:
                        jsonld_desc = cand[:700]
                raw_founders = node.get("founder") or node.get("founders")
                if raw_founders:
                    items = raw_founders if isinstance(raw_founders, list) else [raw_founders]
                    for f in items:
                        parsed_f = _parse_jsonld_person(f, source_url=final_url or source_url)
                        if parsed_f and parsed_f["normalized_name"] not in seen_founders:
                            seen_founders.add(parsed_f["normalized_name"])
                            jsonld_founders.append(parsed_f)

    best_desc = jsonld_desc or meta_desc
    supporting_parts = [f"Official website reachable ({final_url})"]
    if title:
        supporting_parts.append(f"title='{title[:120]}'")
    if best_desc:
        supporting_parts.append(f"meta_desc='{best_desc[:220]}'")
    if jsonld_founders:
        supporting_parts.append(f"jsonld_founders={len(jsonld_founders)}")

    return WebsiteEnrichment(
        source_url=source_url,
        final_url=final_url,
        retrieved_at=retrieved_at,
        title=title,
        meta_description=meta_desc,
        jsonld_description=jsonld_desc,
        jsonld_founders=jsonld_founders,
        supporting_text="; ".join(supporting_parts),
    )


def _iter_jsonld_objects(data: Any):
    if isinstance(data, dict):
        yield data
        if "@graph" in data and isinstance(data["@graph"], list):
            for item in data["@graph"]:
                yield from _iter_jsonld_objects(item)
    elif isinstance(data, list):
        for item in data:
            yield from _iter_jsonld_objects(item)


def _parse_jsonld_person(item: Any, *, source_url: str) -> dict[str, Any] | None:
    if isinstance(item, str):
        name = title_case_person_name(item)
        if len(name.split()) < 2:
            return None
        return {
            "full_name": name,
            "normalized_name": normalize_person_name(name),
            "current_role": "Founder",
            "biography": None,
            "education": None,
            "previous_employers": None,
            "skills": None,
            "linkedin_url": None,
            "profile_source_url": source_url,
        }
    if isinstance(item, dict):
        raw_name = clean_text(item.get("name"))
        if not raw_name or len(raw_name.split()) < 2:
            return None
        name = title_case_person_name(raw_name)
        linkedin = None
        same_as = item.get("sameAs")
        if isinstance(same_as, str):
            linkedin = normalize_linkedin_url(same_as)
        elif isinstance(same_as, list):
            for s in same_as:
                if isinstance(s, str):
                    cand = normalize_linkedin_url(s)
                    if cand:
                        linkedin = cand
                        break
        return {
            "full_name": name,
            "normalized_name": normalize_person_name(name),
            "current_role": clean_text(item.get("jobTitle")) or "Founder",
            "biography": clean_text(item.get("description")),
            "education": None,
            "previous_employers": None,
            "skills": None,
            "linkedin_url": linkedin,
            "profile_source_url": normalize_url(item.get("url")) or source_url,
        }
    return None


def enrich_from_official_website(
    client: PoliteHttpClient,
    website_url: str | None,
) -> tuple[WebsiteEnrichment | None, str | None]:
    """Fetch and parse a company's official homepage politely.

    Returns (WebsiteEnrichment | None, error_message | None).
    """
    norm_url = normalize_url(website_url)
    if not norm_url or not extract_domain(norm_url):
        return None, "Invalid or missing company website URL"

    res = client.get(norm_url, retrieved_at_fn=utc_now_iso, check_robots=True, timeout=10.0)
    if not res.ok:
        return None, res.error or f"HTTP {res.status_code}"

    enrichment = parse_company_website_html(
        res.text,
        source_url=norm_url,
        final_url=res.final_url,
        retrieved_at=res.retrieved_at,
    )
    return enrichment, None
