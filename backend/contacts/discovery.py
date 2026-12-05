"""Polite multi-source founder contact discovery and research pattern generator.

Source priority order (Prompt 3 Section 1):
  1. Official company website homepage (OFFICIAL_WEBSITE)
  2. Official company contact / about / team pages (OFFICIAL_WEBSITE)
  3. Publicly accessible founder biographies & profiles (PUBLIC_FOUNDER_PROFILE)
  4. Public company announcements / press pages (PUBLIC_DOCUMENT)
  5. Other legitimate public professional sources (e.g. linked public GitHub org -> PUBLIC_DOCUMENT)

When no personal email is publicly available, generates clearly-labelled research
candidates (INFERRED_PATTERN) that are NEVER marked PUBLICLY_CONFIRMED.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from backend.contacts.validator import (
    NOISE_DOMAINS,
    NOISE_LOCAL_PARTS,
    ROLE_INBOX_LOCAL_PARTS,
    DnsValidator,
    classify_contact,
    validate_syntax,
)
from backend.db import utc_now_iso
from backend.pipeline.http_client import PoliteHttpClient
from backend.pipeline.normalize import extract_domain, normalize_url

EMAIL_TEXT_RE = re.compile(
    r"\b([a-zA-Z0-9._%+-]{1,64}@[a-zA-Z0-9.-]{1,253}\.[a-zA-Z]{2,24})\b"
)

CONTACT_LINK_HINTS = ("contact", "about", "team", "founder", "leadership", "company", "connect")
PRESS_LINK_HINTS = ("press", "media", "newsroom", "news")


@dataclass
class DiscoveredEmail:
    email: str
    discovery_method: str  # OFFICIAL_WEBSITE | PUBLIC_FOUNDER_PROFILE | PUBLIC_DOCUMENT
    source_url: str
    source_detail: str


def _is_usable_public_email(raw_email: str) -> tuple[bool, str | None, str | None]:
    """Validate syntax and filter out obvious non-outreach noise/asset strings."""
    syntax_status, norm_email, domain, _ = validate_syntax(raw_email)
    if syntax_status != "VALID" or not domain:
        return False, None, None

    local = norm_email.split("@", 1)[0]
    if domain in NOISE_DOMAINS or any(domain.endswith(f".{nd}") for nd in NOISE_DOMAINS):
        return False, None, None
    if local in NOISE_LOCAL_PARTS:
        return False, None, None
    if any(local.startswith(prefix) for prefix in ("noreply", "no-reply", "donotreply", "do-not-reply")):
        return False, None, None
    # Skip long random hex/UUID-like local parts (e.g., Sentry/tracking hashes)
    if len(local) >= 24 and re.fullmatch(r"[0-9a-f-]+", local):
        return False, None, None

    return True, norm_email, domain


def extract_emails_from_text(text: str | None) -> list[str]:
    """Extract syntactically valid, non-noise email addresses from plain text."""
    if not text:
        return []
    found: list[str] = []
    seen: set[str] = set()
    for match in EMAIL_TEXT_RE.finditer(text):
        ok, norm, _ = _is_usable_public_email(match.group(1))
        if ok and norm and norm not in seen:
            seen.add(norm)
            found.append(norm)
    return found


def extract_emails_and_links_from_html(
    html_text: str,
    *,
    base_url: str,
    company_domain: str | None,
) -> tuple[list[str], list[str], list[str], str | None]:
    """Parse public emails, candidate contact/about URLs, press URLs, and GitHub org URL.

    Returns (emails, contact_urls, press_urls, github_org_url).
    """
    soup = BeautifulSoup(html_text, "html.parser")
    emails: list[str] = []
    seen_emails: set[str] = set()

    def _add_email(raw: str) -> None:
        ok, norm, _ = _is_usable_public_email(raw)
        if ok and norm and norm not in seen_emails:
            seen_emails.add(norm)
            emails.append(norm)

    # 1. Explicit mailto: links (highest signal)
    contact_urls: list[str] = []
    press_urls: list[str] = []
    seen_urls: set[str] = set()
    github_org_url: str | None = None

    for a in soup.find_all("a", href=True):
        href = (a.get("href") or "").strip()
        if not href:
            continue
        if href.lower().startswith("mailto:"):
            _add_email(href)
            continue

        abs_url = normalize_url(urljoin(base_url, href))
        if not abs_url:
            continue
        parsed = urlparse(abs_url)
        host = (parsed.hostname or "").lower()
        if host.startswith("www."):
            host = host[4:]

        # Capture official GitHub organization link if present
        if host == "github.com" and github_org_url is None:
            path_parts = [p for p in parsed.path.split("/") if p]
            if len(path_parts) == 1 and path_parts[0].lower() not in (
                "features", "pricing", "about", "login", "signup", "explore", "topics"
            ):
                github_org_url = f"https://github.com/{path_parts[0]}"

        if company_domain and (host == company_domain or host.endswith(f".{company_domain}")):
            path_low = parsed.path.lower()
            text_low = (a.get_text(" ", strip=True) or "").lower()
            if abs_url == normalize_url(base_url) or abs_url in seen_urls:
                continue
            if any(ext in path_low for ext in (".png", ".jpg", ".svg", ".pdf", ".zip", ".js", ".css")):
                continue

            if any(h in path_low or h == text_low for h in CONTACT_LINK_HINTS):
                seen_urls.add(abs_url)
                contact_urls.append(abs_url)
            elif any(h in path_low or h == text_low for h in PRESS_LINK_HINTS):
                seen_urls.add(abs_url)
                press_urls.append(abs_url)

    # 2. JSON-LD email fields
    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        raw = script.string or script.get_text()
        if not raw or not raw.strip():
            continue
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            continue
        for email_val in _iter_jsonld_emails(data):
            _add_email(email_val)

    # 3. Visible text (strip scripts/styles first to avoid JS bundle noise)
    for tag in soup.select("script, style, noscript, svg"):
        tag.decompose()
    visible_text = soup.get_text(" ", strip=True)
    for email_val in extract_emails_from_text(visible_text):
        _add_email(email_val)

    return emails, contact_urls, press_urls, github_org_url


def _iter_jsonld_emails(node: Any):
    if isinstance(node, dict):
        val = node.get("email")
        if isinstance(val, str):
            yield val
        elif isinstance(val, list):
            for item in val:
                if isinstance(item, str):
                    yield item
        for child in node.values():
            if isinstance(child, (dict, list)):
                yield from _iter_jsonld_emails(child)
    elif isinstance(node, list):
        for item in node:
            yield from _iter_jsonld_emails(item)


def name_tokens(full_name: str) -> tuple[str | None, str | None]:
    """Extract clean lowercase ASCII alphabetic (first, last) tokens from a founder's name."""
    raw_tokens = re.findall(r"[a-zA-Z]+", full_name or "")
    tokens = [t.lower() for t in raw_tokens if len(t) >= 2]
    if not tokens:
        return None, None
    first = tokens[0]
    last = tokens[-1] if len(tokens) >= 2 else None
    return first, last


def email_matches_founder(email: str, founder_full_name: str) -> bool:
    """Return True if an email's local part plausibly belongs to this specific founder."""
    first, last = name_tokens(founder_full_name)
    if not first:
        return False
    local = email.split("@", 1)[0].lower()
    if local in ROLE_INBOX_LOCAL_PARTS:
        return False

    candidates = {first}
    if last:
        candidates.update(
            {
                f"{first}.{last}",
                f"{first}{last}",
                f"{first}_{last}",
                f"{first}-{last}",
                f"{first[0]}{last}",
                f"{first[0]}.{last}",
                f"{first}{last[0]}",
                f"{last}.{first}",
                last,
            }
        )
    return local in candidates


def is_company_role_inbox(email: str, company_domain: str | None) -> bool:
    """Return True if email is a published founder/general outreach inbox on the company domain."""
    local, domain = email.split("@", 1)
    if local not in ROLE_INBOX_LOCAL_PARTS:
        return False
    if not company_domain:
        return True
    return domain == company_domain or domain.endswith(f".{company_domain}")


def generate_inferred_candidates(
    founder_full_name: str,
    company_domain: str | None,
) -> list[tuple[str, str]]:
    """Generate up to 2 standard corporate naming pattern candidates for research purposes.

    Returns list of (email, pattern_label). Never labelled verified.
    """
    if not company_domain:
        return []
    first, last = name_tokens(founder_full_name)
    if not first:
        return []

    out: list[tuple[str, str]] = [(f"{first}@{company_domain}", "first@domain")]
    if last and last != first:
        out.append((f"{first}.{last}@{company_domain}", "first.last@domain"))
    return out


def discover_company_public_emails(
    *,
    company: dict[str, Any],
    founders: list[dict[str, Any]],
    client: PoliteHttpClient,
    max_subpages: int = 3,
    check_github: bool = True,
) -> tuple[list[DiscoveredEmail], int]:
    """Investigate public sources in strict priority order for one company and its founders.

    Returns (discovered_emails, pages_fetched_count).
    """
    discovered: list[DiscoveredEmail] = []
    seen_pairs: set[tuple[str, str]] = set()
    pages_fetched = 0

    def _record(email: str, method: str, source_url: str, detail: str) -> None:
        key = (email.lower(), method)
        if key not in seen_pairs:
            seen_pairs.add(key)
            discovered.append(
                DiscoveredEmail(
                    email=email.lower(),
                    discovery_method=method,
                    source_url=source_url,
                    source_detail=detail,
                )
            )

    website = normalize_url(company.get("website"))
    domain = company.get("domain") or extract_domain(website)

    contact_urls: list[str] = []
    press_urls: list[str] = []
    github_org_url: str | None = None

    # 1. Official company website homepage
    if website and domain:
        res = client.get(website, retrieved_at_fn=utc_now_iso, check_robots=True, timeout=10.0)
        pages_fetched += 1
        if res.ok and res.text:
            emails, contact_urls, press_urls, github_org_url = extract_emails_and_links_from_html(
                res.text,
                base_url=res.final_url or website,
                company_domain=domain,
            )
            for em in emails:
                _record(
                    em,
                    "OFFICIAL_WEBSITE",
                    res.final_url or website,
                    f"Published on official company homepage ({res.final_url or website})",
                )

    # 2. Official company contact / about / team pages (capped politely)
    if domain:
        candidate_contact_pages = list(contact_urls[:max_subpages])
        if not candidate_contact_pages and website:
            candidate_contact_pages.append(urljoin(website.rstrip("/") + "/", "contact"))
        for page_url in candidate_contact_pages[:max_subpages]:
            res = client.get(page_url, retrieved_at_fn=utc_now_iso, check_robots=True, timeout=8.0)
            pages_fetched += 1
            if res.ok and res.text:
                sub_emails, _, sub_press, sub_gh = extract_emails_and_links_from_html(
                    res.text,
                    base_url=res.final_url or page_url,
                    company_domain=domain,
                )
                if not github_org_url and sub_gh:
                    github_org_url = sub_gh
                if not press_urls and sub_press:
                    press_urls.extend(sub_press[:1])
                for em in sub_emails:
                    _record(
                        em,
                        "OFFICIAL_WEBSITE",
                        res.final_url or page_url,
                        f"Published on official company page ({res.final_url or page_url})",
                    )

    # 3. Publicly accessible founder biographies & profile pages
    for founder in founders:
        bio_emails = extract_emails_from_text(founder.get("biography"))
        for em in bio_emails:
            _record(
                em,
                "PUBLIC_FOUNDER_PROFILE",
                founder.get("profile_source_url") or company.get("primary_source_url") or "",
                f"Published in founder biography for {founder['full_name']}",
            )

    # 4. Public company announcements / press pages (capped at 1 per domain)
    for press_url in press_urls[:1]:
        res = client.get(press_url, retrieved_at_fn=utc_now_iso, check_robots=True, timeout=8.0)
        pages_fetched += 1
        if res.ok and res.text:
            p_emails, _, _, _ = extract_emails_and_links_from_html(
                res.text,
                base_url=res.final_url or press_url,
                company_domain=domain,
            )
            for em in p_emails:
                _record(
                    em,
                    "PUBLIC_DOCUMENT",
                    res.final_url or press_url,
                    f"Published on company press/announcements page ({res.final_url or press_url})",
                )

    # 5. Linked public GitHub organization page (other legitimate public professional source)
    if check_github and github_org_url:
        org_name = github_org_url.rstrip("/").rsplit("/", 1)[-1]
        gh_api_url = f"https://api.github.com/orgs/{org_name}"
        res = client.get(gh_api_url, retrieved_at_fn=utc_now_iso, check_robots=False, timeout=8.0)
        pages_fetched += 1
        if res.ok and res.text:
            try:
                gh_data = json.loads(res.text)
                gh_email = gh_data.get("email")
                if isinstance(gh_email, str):
                    ok, norm, _ = _is_usable_public_email(gh_email)
                    if ok and norm:
                        _record(
                            norm,
                            "PUBLIC_DOCUMENT",
                            github_org_url,
                            f"Published on official GitHub organization profile ({github_org_url})",
                        )
            except json.JSONDecodeError:
                pass

    return discovered, pages_fetched


def build_founder_contacts(
    *,
    company: dict[str, Any],
    founders: list[dict[str, Any]],
    public_emails: list[DiscoveredEmail],
    dns_validator: DnsValidator,
    checked_at: str,
) -> list[dict[str, Any]]:
    """Attribute public emails to founders, generate research patterns when absent, and validate."""
    domain = company.get("domain") or extract_domain(company.get("website"))
    contact_records: list[dict[str, Any]] = []

    for founder in founders:
        founder_id = founder["id"]
        full_name = founder["full_name"]
        has_personal_public_email = False
        seen_for_founder: set[str] = set()

        # First: attach explicitly published emails (personal matches first, then company role inboxes)
        for disc in public_emails:
            if disc.email in seen_for_founder:
                continue
            personal_match = email_matches_founder(disc.email, full_name)
            role_inbox = is_company_role_inbox(disc.email, domain)

            # Never attribute someone else's personal email to this founder
            if not personal_match and not role_inbox:
                continue

            if personal_match:
                has_personal_public_email = True

            validation = classify_contact(
                raw_email=disc.email,
                discovery_method=disc.discovery_method,
                dns_validator=dns_validator,
                source_detail=disc.source_detail,
                is_personal_match=personal_match,
                is_role_inbox=(role_inbox and not personal_match),
            )
            seen_for_founder.add(validation.email)
            contact_records.append(
                {
                    "founder_id": founder_id,
                    "email": validation.email,
                    "discovery_method": disc.discovery_method,
                    "source_url": disc.source_url,
                    "verification_status": validation.verification_status,
                    "syntax_status": validation.syntax_status,
                    "domain_status": validation.domain_status,
                    "mx_status": validation.mx_status,
                    "evidence": validation.evidence,
                    "confidence": validation.confidence,
                    "last_checked": checked_at,
                }
            )

        # Second: if no personal email was publicly published, generate inferred pattern candidates
        if not has_personal_public_email and domain:
            for cand_email, pattern_label in generate_inferred_candidates(full_name, domain):
                if cand_email in seen_for_founder:
                    continue
                validation = classify_contact(
                    raw_email=cand_email,
                    discovery_method="INFERRED_PATTERN",
                    dns_validator=dns_validator,
                    source_detail=f"Derived from company domain '{domain}' and founder name '{full_name}'",
                    pattern_label=pattern_label,
                )
                seen_for_founder.add(validation.email)
                contact_records.append(
                    {
                        "founder_id": founder_id,
                        "email": validation.email,
                        "discovery_method": "INFERRED_PATTERN",
                        "source_url": company.get("website") or company.get("primary_source_url"),
                        "verification_status": validation.verification_status,
                        "syntax_status": validation.syntax_status,
                        "domain_status": validation.domain_status,
                        "mx_status": validation.mx_status,
                        "evidence": validation.evidence,
                        "confidence": validation.confidence,
                        "last_checked": checked_at,
                    }
                )

    return contact_records
