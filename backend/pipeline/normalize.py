"""Normalization and validation utilities for URLs, domains, names, and countries."""

from __future__ import annotations

import re
from urllib.parse import urlparse, urlunparse

# Domains that are profiles/directories rather than a startup's own website domain
NON_COMPANY_DOMAINS = {
    "ycombinator.com",
    "linkedin.com",
    "twitter.com",
    "x.com",
    "facebook.com",
    "instagram.com",
    "github.com",
    "crunchbase.com",
    "wikipedia.org",
    "en.wikipedia.org",
    "medium.com",
    "youtube.com",
    "play.google.com",
    "apps.apple.com",
    "linktr.ee",
    "lnkd.in",
    "bit.ly",
    "t.co",
    "youtu.be",
    "notion.so",
    "notion.site",
}

COUNTRY_ALIASES: dict[str, str] = {
    "in": "India",
    "ind": "India",
    "india": "India",
    "us": "United States",
    "usa": "United States",
    "u.s.": "United States",
    "u.s.a.": "United States",
    "united states": "United States",
    "united states of america": "United States",
    "gb": "United Kingdom",
    "uk": "United Kingdom",
    "united kingdom": "United Kingdom",
    "sg": "Singapore",
    "singapore": "Singapore",
    "ae": "United Arab Emirates",
    "uae": "United Arab Emirates",
    "united arab emirates": "United Arab Emirates",
    "ca": "Canada",
    "canada": "Canada",
    "ie": "Ireland",
    "ireland": "Ireland",
    "de": "Germany",
    "germany": "Germany",
    "pk": "Pakistan",
    "pakistan": "Pakistan",
    "bd": "Bangladesh",
    "bangladesh": "Bangladesh",
    "np": "Nepal",
    "nepal": "Nepal",
    "lk": "Sri Lanka",
    "sri lanka": "Sri Lanka",
}

LEGAL_SUFFIX_RE = re.compile(
    r"\b(inc\.?|llc\.?|ltd\.?|limited|pvt\.?|private|corp\.?|corporation|technologies|labs|co\.?)\b",
    re.IGNORECASE,
)

DOMAIN_LABEL_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")


def clean_text(value: str | None) -> str | None:
    """Collapse excessive whitespace and return None for empty strings."""
    if value is None:
        return None
    cleaned = re.sub(r"\s+", " ", value).strip()
    return cleaned if cleaned else None


def normalize_url(url: str | None) -> str | None:
    """Validate and normalize an HTTP(S) URL; return None if invalid."""
    if not url:
        return None
    raw = url.strip()
    if not raw or " " in raw:
        return None

    if not re.match(r"^https?://", raw, re.IGNORECASE):
        if "." in raw and not raw.startswith(("/", "mailto:", "tel:", "javascript:")):
            raw = f"https://{raw}"
        else:
            return None

    try:
        parsed = urlparse(raw)
    except ValueError:
        return None

    scheme = parsed.scheme.lower()
    if scheme not in ("http", "https"):
        return None

    host = (parsed.hostname or "").lower().strip(".")
    if not is_valid_domain(host):
        return None

    netloc = host
    if parsed.port and not (
        (scheme == "http" and parsed.port == 80)
        or (scheme == "https" and parsed.port == 443)
    ):
        netloc = f"{host}:{parsed.port}"

    path = parsed.path or ""
    if path == "/":
        path = ""
    elif path.endswith("/") and len(path) > 1:
        path = path.rstrip("/")

    return urlunparse((scheme, netloc, path, "", parsed.query, ""))


def is_valid_http_url(url: str | None) -> bool:
    """Return True if url is a valid HTTP(S) URL with a valid hostname."""
    return normalize_url(url) is not None


def is_valid_domain(host: str | None) -> bool:
    """Validate a DNS domain string (excludes localhost/IPs/invalid labels)."""
    if not host or "." not in host or len(host) > 253:
        return False
    labels = host.lower().strip(".").split(".")
    if len(labels) < 2:
        return False
    if len(labels[-1]) < 2 or not labels[-1].isalpha():
        return False
    return all(bool(DOMAIN_LABEL_RE.match(label)) for label in labels)


def extract_domain(url: str | None, *, allow_non_company: bool = False) -> str | None:
    """Extract normalized domain from a URL (stripping leading www.)."""
    normalized = normalize_url(url)
    if not normalized:
        return None
    host = (urlparse(normalized).hostname or "").lower().strip(".")
    if host.startswith("www."):
        host = host[4:]
    if not is_valid_domain(host):
        return None
    if not allow_non_company and host in NON_COMPANY_DOMAINS:
        return None
    return host


def normalize_company_name(name: str) -> str:
    """Produce a canonical lowercase alphanumeric key for company deduplication."""
    cleaned = name.strip().lower()
    cleaned = re.sub(r"\([^)]*\)", " ", cleaned)
    cleaned = LEGAL_SUFFIX_RE.sub(" ", cleaned)
    cleaned = re.sub(r"[^a-z0-9]+", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned or re.sub(r"[^a-z0-9]+", "", name.lower())


def normalize_person_name(name: str) -> str:
    """Produce a canonical lowercase key for founder deduplication."""
    cleaned = re.sub(r"[^a-z0-9\s]+", " ", name.strip().lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def title_case_person_name(name: str) -> str:
    """Fix all-lowercase founder names (e.g. 'shubham sharma') while preserving mixed case."""
    cleaned = clean_text(name) or ""
    if cleaned and cleaned == cleaned.lower():
        return " ".join(part.capitalize() for part in cleaned.split())
    return cleaned


def normalize_country(raw: str | None) -> str | None:
    """Normalize country codes and aliases into canonical English country names."""
    if not raw:
        return None
    cleaned = clean_text(raw)
    if not cleaned:
        return None
    key = cleaned.lower()
    return COUNTRY_ALIASES.get(key, cleaned)


def parse_locations(raw_locations: str | None) -> list[str]:
    """Split semicolon-delimited location lists (such as YC all_locations)."""
    if not raw_locations:
        return []
    return [part.strip() for part in raw_locations.split(";") if part.strip()]


def normalize_linkedin_url(url: str | None) -> str | None:
    """Validate and normalize a public LinkedIn URL; reject non-LinkedIn URLs."""
    normalized = normalize_url(url)
    if not normalized:
        return None
    host = (urlparse(normalized).hostname or "").lower()
    if host == "linkedin.com" or host.endswith(".linkedin.com"):
        return normalized
    return None
