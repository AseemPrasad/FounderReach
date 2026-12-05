"""Explicit India geographic classification for startup companies.

Distinguishes:
- india_hq: Primary headquarters is located in India.
- india_operating_presence: Primary HQ is outside India, with a verified operating presence/office in India.
- indian_founded_foreign_hq: Founded in India / by Indian founders, currently headquartered outside India.
- ambiguous: Conflicting or incomplete India signals without reliable HQ confirmation.
- non_india: Excluded (including non-India South Asia like Pakistan, Bangladesh, Nepal, Sri Lanka,
  and US false positives like 'Indianapolis' or 'Indiana').
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from backend.pipeline.normalize import clean_text, normalize_country, parse_locations

NON_INDIA_SOUTH_ASIA_COUNTRIES = {
    "pakistan",
    "bangladesh",
    "nepal",
    "sri lanka",
    "bhutan",
    "maldives",
    "afghanistan",
}

INDIAN_CITIES = {
    "bengaluru",
    "bangalore",
    "mumbai",
    "new delhi",
    "delhi",
    "gurugram",
    "gurgaon",
    "noida",
    "hyderabad",
    "chennai",
    "pune",
    "kolkata",
    "ahmedabad",
    "jaipur",
    "kochi",
    "cochin",
    "indore",
    "chandigarh",
    "coimbatore",
    "thiruvananthapuram",
    "trivandrum",
    "surat",
    "vadodara",
    "nagpur",
    "bhubaneswar",
    "lucknow",
    "mysuru",
    "mysore",
    "visakhapatnam",
    "guwahati",
    "patna",
    "navi mumbai",
    "thane",
    "faridabad",
    "ghaziabad",
}

INDIAN_STATE_CODES_WITH_INDIA = {
    "ka", "mh", "dl", "hr", "ts", "tg", "tn", "wb", "gj", "rj", "kl",
    "up", "mp", "pb", "br", "or", "od", "ap", "ga", "jk", "uk", "hp", "jh", "cg",
}

# Exact word boundary match for India, explicitly NOT Indianapolis / Indiana
INDIA_WORD_RE = re.compile(r"\bindia\b", re.IGNORECASE)
INDIAN_FOUNDED_TEXT_RE = re.compile(
    r"\b(?:founded\s+in\s+(?:india|bengaluru|bangalore|mumbai|delhi|new\s+delhi|chennai|hyderabad|pune|gurugram|gurgaon|noida|kolkata)|"
    r"headquartered\s+in\s+(?:bengaluru|bangalore|mumbai|delhi|new\s+delhi|chennai|hyderabad|pune|gurugram|gurgaon|noida|kolkata)|"
    r"started\s+in\s+(?:india|bengaluru|bangalore|mumbai|chennai|delhi))\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ClassificationResult:
    classification: str  # india_hq | india_operating_presence | indian_founded_foreign_hq | ambiguous | non_india
    country: str | None
    headquarters: str | None
    reason: str
    is_non_india_south_asia: bool = False


def location_is_india(location: str) -> bool:
    """Return True iff a single location string unambiguously refers to India."""
    loc = location.strip()
    if not loc or loc.lower() in ("remote", "partly remote", "fully remote"):
        return False

    parts = [p.strip() for p in loc.split(",") if p.strip()]
    if not parts:
        return False

    last_part = parts[-1].lower()
    # Explicitly reject US Indiana / Indianapolis or other countries
    if last_part in ("usa", "us", "united states", "canada", "uk", "united kingdom"):
        return False
    if last_part in NON_INDIA_SOUTH_ASIA_COUNTRIES:
        return False

    if last_part == "india":
        return True

    # Single-token Indian city (e.g. "Bengaluru") when no foreign country suffix is attached
    if len(parts) == 1 and parts[0].lower() in INDIAN_CITIES:
        return True

    # Two-part "City, State" only if city is unambiguously an Indian city and state isn't US
    if len(parts) == 2 and parts[0].lower() in INDIAN_CITIES and parts[1].lower() in INDIAN_STATE_CODES_WITH_INDIA:
        return True

    return False


def extract_country_from_location(location: str | None) -> str | None:
    """Extract normalized country from a location string like 'Bengaluru, KA, India'."""
    if not location:
        return None
    loc = location.strip()
    if not loc or loc.lower() in ("remote", "partly remote", "fully remote"):
        return None
    parts = [p.strip() for p in loc.split(",") if p.strip()]
    if not parts:
        return None
    if location_is_india(loc):
        return "India"
    return normalize_country(parts[-1])


def classify_company_india(
    *,
    all_locations: str | None = None,
    regions: list[str] | None = None,
    explicit_country: str | None = None,
    explicit_headquarters: str | None = None,
    founded_in_india: bool = False,
    founded_in_india_evidence: str | None = None,
    description: str | None = None,
    website_domain: str | None = None,
) -> ClassificationResult:
    """Classify a company's relationship to India with explicit reasoning."""
    regions_list = [r.strip() for r in (regions or []) if r and r.strip()]
    regions_lower = {r.lower() for r in regions_list}

    locations = parse_locations(all_locations)
    non_remote_locations = [
        loc for loc in locations if loc.lower() not in ("remote", "partly remote", "fully remote")
    ]
    primary_location = explicit_headquarters or (non_remote_locations[0] if non_remote_locations else None)

    norm_explicit_country = normalize_country(explicit_country)
    primary_country = norm_explicit_country or extract_country_from_location(primary_location)

    india_locations = [loc for loc in non_remote_locations if location_is_india(loc)]
    non_india_locations = [loc for loc in non_remote_locations if not location_is_india(loc)]

    has_india_region = "india" in regions_lower
    has_south_asia_region = "south asia" in regions_lower

    # Check non-India South Asia countries explicitly (Pakistan, Bangladesh, Nepal, Sri Lanka, etc.)
    is_other_south_asia = bool(
        (primary_country and primary_country.lower() in NON_INDIA_SOUTH_ASIA_COUNTRIES)
        or (regions_lower & NON_INDIA_SOUTH_ASIA_COUNTRIES)
    )
    if is_other_south_asia and not india_locations and not has_india_region and not founded_in_india:
        return ClassificationResult(
            classification="non_india",
            country=primary_country,
            headquarters=primary_location,
            reason=(
                f"Excluded non-India South Asia company "
                f"(primary location: {primary_location or 'unknown'}, regions: {regions_list})."
            ),
            is_non_india_south_asia=True,
        )

    # 1. India-based headquarters
    if norm_explicit_country == "India" or (primary_location and location_is_india(primary_location)):
        reason_parts = []
        if primary_location and location_is_india(primary_location):
            reason_parts.append(f"Primary headquarters listed in India ({primary_location})")
        if norm_explicit_country == "India":
            reason_parts.append("explicit country code/name is India")
        if has_india_region:
            reason_parts.append("directory region includes 'India'")
        return ClassificationResult(
            classification="india_hq",
            country="India",
            headquarters=primary_location or (india_locations[0] if india_locations else "India"),
            reason="; ".join(reason_parts) + ".",
        )

    # 2. Indian-founded but foreign-headquartered (explicitly verified origin)
    text_founded_match = INDIAN_FOUNDED_TEXT_RE.search(description or "")
    if (founded_in_india or text_founded_match) and primary_country and primary_country != "India":
        evidence_note = founded_in_india_evidence or (
            f"public description states '{text_founded_match.group(0)}'" if text_founded_match else "verified Indian founding origin"
        )
        return ClassificationResult(
            classification="indian_founded_foreign_hq",
            country=primary_country,
            headquarters=primary_location,
            reason=(
                f"Primary headquarters is outside India ({primary_location or primary_country}), "
                f"but verified as Indian-founded ({evidence_note})."
            ),
        )

    # 3. India-based operating presence (foreign primary HQ + explicit India office/location)
    if india_locations and non_india_locations:
        return ClassificationResult(
            classification="india_operating_presence",
            country=primary_country,
            headquarters=primary_location,
            reason=(
                f"Primary headquarters is outside India ({primary_location}), "
                f"with explicit India operating location(s): {', '.join(india_locations)}."
            ),
        )

    # 4. Ambiguous India signals (e.g., tagged 'India' in regions but missing/Remote-only/foreign-only location,
    #    or .in domain with non-Indian/missing HQ, or description mentions India while HQ is unclear)
    if has_india_region:
        return ClassificationResult(
            classification="ambiguous",
            country=primary_country,
            headquarters=primary_location,
            reason=(
                f"Directory regions tag includes 'India', but primary location is "
                f"{primary_location or 'missing/remote-only'} without explicit India HQ confirmation."
            ),
        )

    if website_domain and website_domain.endswith(".in") and primary_country != "India":
        return ClassificationResult(
            classification="ambiguous",
            country=primary_country,
            headquarters=primary_location,
            reason=(
                f"Uses Indian '.in' domain ({website_domain}), but headquarters location "
                f"({primary_location or 'unknown'}) does not confirm India HQ."
            ),
        )

    if has_south_asia_region and not is_other_south_asia and not primary_location:
        return ClassificationResult(
            classification="ambiguous",
            country=None,
            headquarters=None,
            reason="Tagged 'South Asia' without country or city-level headquarters information.",
        )

    # Check weak text-only mention of India ONLY if headquarters is missing/remote
    cleaned_desc = clean_text(description) or ""
    if not primary_location and INDIA_WORD_RE.search(cleaned_desc):
        return ClassificationResult(
            classification="ambiguous",
            country=None,
            headquarters=None,
            reason="Description references India, but no structured headquarters location is available.",
        )

    return ClassificationResult(
        classification="non_india",
        country=primary_country,
        headquarters=primary_location,
        reason="No verified India headquarters, operating presence, or founding signal.",
        is_non_india_south_asia=is_other_south_asia,
    )
