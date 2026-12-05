"""Non-YC Indian startup acquisition adapter using public Wikipedia MediaWiki API & official websites.

Expands FounderReach beyond YC so the database represents the broader Indian startup ecosystem,
including both India-HQ startups and Indian-founded foreign-HQ startups (e.g. Postman, BrowserStack,
Freshworks, Chargebee). Every fact is parsed from live retrieved public documents with exact URL provenance.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

from bs4 import BeautifulSoup

from backend.db import utc_now_iso
from backend.pipeline.bio_parser import extract_bio_facts
from backend.pipeline.classifier import ClassificationResult, classify_company_india
from backend.pipeline.http_client import PoliteHttpClient
from backend.pipeline.normalize import (
    clean_text,
    extract_domain,
    normalize_company_name,
    normalize_person_name,
    normalize_url,
    title_case_person_name,
)

WIKIPEDIA_API_URL = "https://en.wikipedia.org/w/api.php"
WIKIPEDIA_PAGE_BASE = "https://en.wikipedia.org/wiki"

# Curated seed list of prominent non-YC Indian startups (only name + Wikipedia page title + official website seed).
# All descriptions, headquarters, founders, industries, and founder bios are retrieved live from public pages.
NON_YC_INDIAN_STARTUP_SEEDS: list[dict[str, str]] = [
    {"name": "Zerodha", "wiki_title": "Zerodha", "website": "https://zerodha.com"},
    {"name": "Ather Energy", "wiki_title": "Ather_Energy", "website": "https://www.atherenergy.com"},
    {"name": "Pixxel", "wiki_title": "Pixxel", "website": "https://www.pixxel.space"},
    {"name": "Agnikul Cosmos", "wiki_title": "Agnikul_Cosmos", "website": "https://agnikul.in"},
    {"name": "Skyroot Aerospace", "wiki_title": "Skyroot_Aerospace", "website": "https://skyroot.in"},
    {"name": "Swiggy", "wiki_title": "Swiggy", "website": "https://www.swiggy.com"},
    {"name": "PhonePe", "wiki_title": "PhonePe", "website": "https://www.phonepe.com"},
    {"name": "CRED", "wiki_title": "CRED_(company)", "website": "https://cred.club"},
    {"name": "Zoho Corporation", "wiki_title": "Zoho_Corporation", "website": "https://www.zoho.com"},
    {"name": "Postman", "wiki_title": "Postman_(software)", "website": "https://www.postman.com"},
    {"name": "BrowserStack", "wiki_title": "BrowserStack", "website": "https://www.browserstack.com"},
    {"name": "Freshworks", "wiki_title": "Freshworks", "website": "https://www.freshworks.com"},
    {"name": "Chargebee", "wiki_title": "Chargebee", "website": "https://www.chargebee.com"},
    {"name": "Hasura", "wiki_title": "Hasura", "website": "https://hasura.io"},
    {"name": "Sarvam AI", "wiki_title": "Sarvam_AI", "website": "https://www.sarvam.ai"},
    {"name": "Krutrim", "wiki_title": "Krutrim", "website": "https://www.olakrutrim.com"},
    {"name": "InMobi", "wiki_title": "InMobi", "website": "https://www.inmobi.com"},
    {"name": "Dream11", "wiki_title": "Dream11", "website": "https://www.dream11.com"},
]

INDIAN_FOUNDING_CITIES_RE = re.compile(
    r"\b(India|Bengaluru|Bangalore|Mumbai|Chennai|Hyderabad|New\s+Delhi|Delhi|Pune|Gurugram|Gurgaon|Noida|Kolkata)\b",
    re.IGNORECASE,
)


@dataclass
class NonYcCompanyRecord:
    company: dict[str, Any]
    classification: ClassificationResult
    founders: list[dict[str, Any]]
    sources: list[dict[str, Any]]


def _strip_citations(text: str) -> str:
    text = re.sub(r"\[\s*\d+\s*\]|\[\s*[a-z]+\s*\]", "", text)
    return clean_text(text) or ""


def parse_wikipedia_company_html(
    html_text: str,
    *,
    seed_name: str,
    seed_website: str | None,
    wiki_url: str,
    retrieved_at: str,
) -> dict[str, Any]:
    """Parse structured fields (HQ, industry, founders, website, summary) from Wikipedia HTML."""
    soup = BeautifulSoup(html_text, "html.parser")
    # Remove footnote superscripts, inline styles, and edit links before reading text
    for noise in soup.select("sup.reference, style, .mw-editsection, .noprint"):
        noise.decompose()

    # Lead paragraph summary
    summary = None
    for p in soup.select("p"):
        text = _strip_citations(p.get_text(" ", strip=True))
        if len(text) >= 60:
            summary = text[:700]
            break

    infobox = soup.select_one("table.infobox")
    hq: str | None = None
    all_hq_locations: str | None = None
    industry: str | None = None
    website: str | None = normalize_url(seed_website)
    founded_raw: str | None = None
    founder_entries: list[tuple[str, str | None]] = []

    if infobox:
        for row in infobox.select("tr"):
            th = row.find("th")
            td = row.find("td")
            if not th or not td:
                continue
            label = clean_text(th.get_text(" ", strip=True)) or ""
            label_low = label.lower()

            if "headquarters" in label_low and not hq:
                # Preserve multiple HQ lines separated by <br> or <li> (e.g. Pixxel: Bengaluru, India; El Segundo, CA)
                li_nodes = td.select("li")
                if li_nodes:
                    hq_parts = [_strip_citations(li.get_text(", ", strip=True)) for li in li_nodes]
                else:
                    raw_lines = _strip_citations(td.get_text(" | ", strip=True))
                    # Rejoin normal comma-separated location while splitting distinct <br>-separated HQs if needed
                    for br in td.find_all("br"):
                        br.replace_with("\n")
                    hq_parts = [
                        re.sub(r",\s*,+", ", ", _strip_citations(line)).strip(" ,")
                        for line in td.get_text(" ", strip=False).splitlines()
                        if _strip_citations(line)
                    ]
                    if not hq_parts and raw_lines:
                        hq_parts = [raw_lines]
                hq_parts = [re.sub(r"\s*,\s*", ", ", p).strip(" ,") for p in hq_parts if p]
                if hq_parts:
                    hq = hq_parts[0]
                    all_hq_locations = "; ".join(hq_parts)
            elif "industry" in label_low and not industry:
                industry = _strip_citations(td.get_text(", ", strip=True))
                industry = re.sub(r",\s*,+", ", ", industry).strip(" ,")
            elif "founded" in label_low and not founded_raw:
                founded_raw = _strip_citations(td.get_text(" ", strip=True))
            elif "website" in label_low:
                link = td.find("a", href=True)
                if link:
                    norm = normalize_url(link["href"])
                    if norm and extract_domain(norm):
                        website = norm
            elif "founder" in label_low:
                founder_entries.extend(_extract_people_from_cell(td))

    # Deduplicate extracted founders
    dedup_founders: list[tuple[str, str | None]] = []
    seen_names: set[str] = set()
    for fname, wiki_href in founder_entries:
        norm = normalize_person_name(fname)
        if not norm or norm in seen_names:
            continue
        seen_names.add(norm)
        dedup_founders.append((fname, wiki_href))

    founded_in_india = bool(
        (founded_raw and INDIAN_FOUNDING_CITIES_RE.search(founded_raw))
        or (summary and re.search(r"\b(?:Indian|founded\s+in\s+(?:India|Bengaluru|Bangalore|Mumbai|Chennai|Hyderabad|Delhi))\b", summary, re.IGNORECASE))
    )
    founded_evidence = None
    if founded_raw and INDIAN_FOUNDING_CITIES_RE.search(founded_raw):
        founded_evidence = f"Wikipedia infobox Founded: '{founded_raw}'"
    elif founded_in_india and summary:
        founded_evidence = f"Wikipedia lead states Indian origin: '{summary[:180]}'"

    return {
        "name": seed_name,
        "website": website,
        "domain": extract_domain(website),
        "description": summary,
        "industry": industry,
        "headquarters": hq,
        "all_locations": all_hq_locations or hq,
        "founded_raw": founded_raw,
        "founded_in_india": founded_in_india,
        "founded_evidence": founded_evidence,
        "founder_entries": dedup_founders,
        "wiki_url": wiki_url,
        "retrieved_at": retrieved_at,
    }


def _extract_people_from_cell(td) -> list[tuple[str, str | None]]:
    """Extract person names and optional Wikipedia article URLs from an infobox cell."""
    results: list[tuple[str, str | None]] = []

    # Check list items first
    list_items = td.select("li")
    if list_items:
        for li in list_items:
            _parse_person_fragment(li, results)
        return results

    # Split on <br> or commas if no <li>
    anchors = td.find_all("a", href=True)
    if anchors:
        for a in anchors:
            href = a["href"]
            if href.startswith("#") or "cite_note" in href:
                continue
            name = _clean_person_candidate(a.get_text(" ", strip=True))
            if name:
                full_href = f"https://en.wikipedia.org{href}" if href.startswith("/wiki/") else None
                results.append((name, full_href))
        # Also catch unlinked plain text names separated by <br> or commas
        plain = _strip_citations(td.get_text("\n", strip=True))
        for line in re.split(r"[\n,;]+", plain):
            cand = _clean_person_candidate(line)
            if cand and not any(normalize_person_name(cand) == normalize_person_name(r[0]) for r in results):
                results.append((cand, None))
        return results

    plain = _strip_citations(td.get_text("\n", strip=True))
    for line in re.split(r"[\n,;]+", plain):
        cand = _clean_person_candidate(line)
        if cand:
            results.append((cand, None))
    return results


def _parse_person_fragment(node, out: list[tuple[str, str | None]]) -> None:
    link = node.find("a", href=True)
    href = None
    if link and link["href"].startswith("/wiki/") and "cite_note" not in link["href"]:
        href = f"https://en.wikipedia.org{link['href']}"
    text = _strip_citations(node.get_text(" ", strip=True))
    cand = _clean_person_candidate(text)
    if cand:
        out.append((cand, href))


def _clean_person_candidate(raw: str) -> str | None:
    cleaned = _strip_citations(raw)
    cleaned = re.sub(r"\([^)]*\)", "", cleaned).strip(" ,.;:-•")
    if not cleaned or len(cleaned) < 4 or len(cleaned) > 60:
        return None
    words = cleaned.split()
    if len(words) < 2 or len(words) > 5:
        return None
    if any(ch.isdigit() for ch in cleaned):
        return None
    low = cleaned.lower()
    if any(bad in low for bad in ("ceo", "cto", "founder", "inc", "limited", "india", "company", "present", "edit")):
        return None
    return title_case_person_name(cleaned)


def fetch_wikipedia_page_html(
    client: PoliteHttpClient,
    wiki_title: str,
) -> tuple[str | None, str, str]:
    """Fetch parsed Wikipedia page HTML via the official MediaWiki API."""
    api_url = (
        f"{WIKIPEDIA_API_URL}?action=parse&page={quote(wiki_title)}"
        f"&prop=text&format=json&formatversion=2&redirects=1"
    )
    page_url = f"{WIKIPEDIA_PAGE_BASE}/{quote(wiki_title)}"
    res = client.get(api_url, retrieved_at_fn=utc_now_iso, check_robots=False, timeout=20.0)
    if not res.ok:
        return None, page_url, res.retrieved_at
    try:
        payload = json.loads(res.text)
    except json.JSONDecodeError:
        return None, page_url, res.retrieved_at
    if "error" in payload or "parse" not in payload:
        return None, page_url, res.retrieved_at
    canonical_title = payload["parse"].get("title", wiki_title).replace(" ", "_")
    canonical_url = f"{WIKIPEDIA_PAGE_BASE}/{quote(canonical_title)}"
    return payload["parse"].get("text", ""), canonical_url, res.retrieved_at


def fetch_wikipedia_person_bio(
    client: PoliteHttpClient,
    person_wiki_url: str,
) -> tuple[str | None, str]:
    """Fetch a founder's public Wikipedia REST summary (lead biography) if an article exists."""
    title = person_wiki_url.rsplit("/wiki/", 1)[-1]
    summary_url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{title}"
    res = client.get(summary_url, retrieved_at_fn=utc_now_iso, check_robots=False, timeout=15.0)
    if not res.ok:
        return None, res.retrieved_at
    try:
        payload = json.loads(res.text)
    except json.JSONDecodeError:
        return None, res.retrieved_at
    if payload.get("type") == "disambiguation":
        return None, res.retrieved_at
    extract = clean_text(payload.get("extract"))
    return (extract[:1000] if extract else None), res.retrieved_at


def fetch_non_yc_indian_startups(
    client: PoliteHttpClient,
    seeds: list[dict[str, str]] | None = None,
) -> tuple[list[NonYcCompanyRecord], int]:
    """Retrieve and parse real non-YC Indian startups from Wikipedia API + seed websites."""
    seed_list = seeds if seeds is not None else NON_YC_INDIAN_STARTUP_SEEDS
    records: list[NonYcCompanyRecord] = []
    attempted = len(seed_list)

    for seed in seed_list:
        html_text, wiki_url, retrieved_at = fetch_wikipedia_page_html(client, seed["wiki_title"])
        if not html_text:
            continue

        parsed = parse_wikipedia_company_html(
            html_text,
            seed_name=seed["name"],
            seed_website=seed.get("website"),
            wiki_url=wiki_url,
            retrieved_at=retrieved_at,
        )

        classification = classify_company_india(
            all_locations=parsed["all_locations"],
            explicit_headquarters=parsed["headquarters"],
            founded_in_india=parsed["founded_in_india"],
            founded_in_india_evidence=parsed["founded_evidence"],
            description=parsed["description"],
            website_domain=parsed["domain"],
        )
        if classification.classification == "non_india":
            continue

        company_dict = {
            "name": parsed["name"],
            "normalized_name": normalize_company_name(parsed["name"]),
            "website": parsed["website"],
            "domain": parsed["domain"],
            "description": parsed["description"],
            "industry": parsed["industry"],
            "batch": None,
            "headquarters": classification.headquarters or parsed["headquarters"],
            "country": classification.country,
            "india_classification": classification.classification,
            "india_classification_reason": classification.reason,
            "active_status": "Active",
            "primary_source_url": wiki_url,
            "source_origin": "wikipedia_non_yc",
            "enriched_at": retrieved_at,
        }

        founders_out: list[dict[str, Any]] = []
        for fname, person_wiki_url in parsed["founder_entries"]:
            bio: str | None = None
            profile_url = person_wiki_url or wiki_url
            bio_retrieved_at = retrieved_at
            if person_wiki_url:
                bio, bio_retrieved_at = fetch_wikipedia_person_bio(client, person_wiki_url)

            facts = extract_bio_facts(bio, current_company_name=parsed["name"])
            founders_out.append(
                {
                    "full_name": fname,
                    "normalized_name": normalize_person_name(fname),
                    "current_role": "Founder / Co-founder",
                    "biography": bio,
                    "education": facts.education,
                    "previous_employers": facts.previous_employers,
                    "skills": facts.skills,
                    "linkedin_url": None,
                    "profile_source_url": profile_url,
                    "_source_meta": {
                        "source_url": profile_url,
                        "source_type": "wikipedia_person_summary" if person_wiki_url and bio else "wikipedia_company_infobox",
                        "retrieved_at": bio_retrieved_at,
                        "extraction_method": "wikipedia_rest_summary" if person_wiki_url and bio else "wikipedia_infobox_parser",
                        "confidence": 0.9 if (person_wiki_url and bio) else 0.85,
                        "supporting_text": (bio[:300] if bio else f"Listed in Wikipedia infobox Founder(s) for {parsed['name']}"),
                    },
                }
            )

        sources_out = [
            {
                "source_url": wiki_url,
                "source_type": "wikipedia_api",
                "retrieved_at": retrieved_at,
                "extraction_method": "wikipedia_infobox_parser",
                "confidence": 0.9,
                "supporting_text": (
                    f"Wikipedia article for {parsed['name']}: HQ={parsed['headquarters'] or 'unknown'}; "
                    f"Founded={parsed['founded_raw'] or 'unknown'}; Industry={parsed['industry'] or 'unknown'}."
                ),
            }
        ]

        records.append(
            NonYcCompanyRecord(
                company=company_dict,
                classification=classification,
                founders=founders_out,
                sources=sources_out,
            )
        )

    return records, attempted
