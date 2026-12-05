"""Four-stage honest email validation and contact confidence classification engine.

Stages:
  A. Syntax validation (structural RFC-aligned check)
  B. Domain validation (normalized domain + DNS resolution)
  C. MX validation (DNS MX record lookup + provider identification; NO SMTP RCPT probing)
  D. Evidence classification into the 6-state taxonomy:
     PUBLICLY_CONFIRMED | DOMAIN_VALID | INFERRED | CATCH_ALL | UNKNOWN | INVALID

DNS/MX success is NEVER treated as proof that an individual mailbox exists.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Callable

from backend.pipeline.normalize import is_valid_domain

try:
    import dns.exception
    import dns.resolver
except ImportError:  # pragma: no cover - handled gracefully if dnspython missing
    dns = None  # type: ignore[assignment]

LOCAL_PART_RE = re.compile(r"^[a-z0-9.!#$%&'*+/=?^_`{|}~-]+$", re.IGNORECASE)
IMAGE_OR_ASSET_EXT_RE = re.compile(
    r"\.(?:png|jpg|jpeg|gif|svg|webp|ico|css|js|woff2?|ttf|eot|mp4|pdf|zip)$",
    re.IGNORECASE,
)

PUBLIC_DISCOVERY_METHODS = {
    "OFFICIAL_WEBSITE",
    "PUBLIC_FOUNDER_PROFILE",
    "PUBLIC_DOCUMENT",
}

ROLE_INBOX_LOCAL_PARTS = {
    "founders",
    "founder",
    "hello",
    "hi",
    "hey",
    "contact",
    "team",
    "info",
    "press",
    "media",
    "partnerships",
    "partner",
    "business",
    "office",
    "connect",
    "talk",
    "reach",
    "inquiries",
    "enquiry",
    "enquiries",
}

NOISE_LOCAL_PARTS = {
    "noreply",
    "no-reply",
    "donotreply",
    "do-not-reply",
    "mailer-daemon",
    "postmaster",
    "hostmaster",
    "webmaster",
    "abuse",
    "spam",
    "privacy",
    "dpo",
    "grievance",
    "grievances",
    "nodal",
    "compliance",
    "legal",
    "security",
    "infosec",
    "careers",
    "jobs",
    "hr",
    "recruiting",
    "support",
    "help",
    "care",
    "customercare",
    "billing",
    "invoices",
    "accounts",
    "unsubscribe",
    "notifications",
    "alerts",
    "devnull",
}

NOISE_DOMAINS = {
    "example.com",
    "example.org",
    "example.net",
    "sentry.io",
    "sentry.wixpress.com",
    "wixpress.com",
    "domain.com",
    "email.com",
    "test.com",
    "localhost",
    "w3.org",
    "schema.org",
    "googleapis.com",
    "cloudflare.com",
}


@dataclass(frozen=True)
class DnsCheckResult:
    domain: str
    domain_status: str  # VALID | INVALID | UNKNOWN
    mx_status: str      # VALID | NO_MX | UNKNOWN
    mx_hosts: list[str] = field(default_factory=list)
    mx_provider: str | None = None
    error: str | None = None


@dataclass(frozen=True)
class ContactValidationResult:
    email: str
    domain: str | None
    syntax_status: str        # VALID | INVALID
    domain_status: str        # VALID | INVALID | UNKNOWN
    mx_status: str            # VALID | NO_MX | UNKNOWN
    verification_status: str  # PUBLICLY_CONFIRMED | DOMAIN_VALID | INFERRED | CATCH_ALL | UNKNOWN | INVALID
    confidence: float
    evidence: str
    mx_provider: str | None = None
    mx_hosts: list[str] = field(default_factory=list)


def validate_syntax(raw_email: str | None) -> tuple[str, str, str | None, str]:
    """Stage A: Check structural email validity without making network calls.

    Returns (syntax_status, normalized_email, domain_or_none, reason).
    """
    if not raw_email or not isinstance(raw_email, str):
        return "INVALID", "", None, "Empty email address."

    cleaned = raw_email.strip().lower()
    if cleaned.startswith("mailto:"):
        cleaned = cleaned[7:].split("?", 1)[0].strip()

    if not cleaned or len(cleaned) > 254 or cleaned.count("@") != 1:
        return "INVALID", cleaned, None, "Email must contain a single '@' and be <= 254 characters."

    local, domain = cleaned.split("@", 1)
    if not local or len(local) > 64:
        return "INVALID", cleaned, None, "Local part is empty or exceeds 64 characters."
    if local.startswith(".") or local.endswith(".") or ".." in local:
        return "INVALID", cleaned, None, "Local part has invalid dot placement."
    if not LOCAL_PART_RE.match(local):
        return "INVALID", cleaned, None, "Local part contains disallowed characters."

    domain = domain.strip(".")
    if IMAGE_OR_ASSET_EXT_RE.search(domain) or not is_valid_domain(domain):
        return "INVALID", cleaned, None, f"Domain '{domain}' is not a valid DNS domain."

    return "VALID", f"{local}@{domain}", domain, "Valid email syntax."


def identify_mx_provider(mx_hosts: list[str]) -> str | None:
    """Identify common mail hosting providers from MX target hostnames."""
    if not mx_hosts:
        return None
    joined = " ".join(h.lower() for h in mx_hosts)
    if "google.com" in joined or "googlemail.com" in joined:
        return "Google Workspace"
    if "protection.outlook.com" in joined or "mail.eo.outlook.com" in joined:
        return "Microsoft 365"
    if "zoho." in joined:
        return "Zoho Mail"
    if "protonmail.ch" in joined:
        return "Proton Mail"
    if "messagingengine.com" in joined:
        return "Fastmail"
    if "amazonaws.com" in joined:
        return "Amazon SES / WorkMail"
    if "mx.cloudflare.net" in joined:
        return "Cloudflare Email Routing"
    if "mimecast.com" in joined or "pphosted.com" in joined:
        return "Enterprise Mail Gateway (Mimecast/Proofpoint)"
    if "migadu.com" in joined:
        return "Migadu"
    if "improvmx.com" in joined or "forwardemail.net" in joined:
        return "Email Forwarding Service"
    if "secureserver.net" in joined:
        return "GoDaddy Mail"
    if "yahoodns.net" in joined:
        return "Yahoo Mail"
    return f"Custom / Other ({mx_hosts[0]})"


class DnsValidator:
    """Cached, non-abusive DNS domain and MX resolver (Stages B and C)."""

    def __init__(
        self,
        *,
        timeout: float = 4.0,
        lifetime: float = 6.0,
        custom_lookup: Callable[[str], DnsCheckResult] | None = None,
    ) -> None:
        self.timeout = timeout
        self.lifetime = lifetime
        self._custom_lookup = custom_lookup
        self._cache: dict[str, DnsCheckResult] = {}
        self.domains_checked_count = 0

    def check_domain(self, domain: str) -> DnsCheckResult:
        """Resolve domain existence (Stage B) and MX records (Stage C), cached per domain."""
        norm = domain.strip().lower().strip(".")
        if norm in self._cache:
            return self._cache[norm]

        self.domains_checked_count += 1
        if self._custom_lookup is not None:
            result = self._custom_lookup(norm)
            self._cache[norm] = result
            return result

        if not is_valid_domain(norm):
            result = DnsCheckResult(
                domain=norm,
                domain_status="INVALID",
                mx_status="NO_MX",
                error="Invalid domain syntax.",
            )
            self._cache[norm] = result
            return result

        if dns is None:  # pragma: no cover
            result = DnsCheckResult(
                domain=norm,
                domain_status="UNKNOWN",
                mx_status="UNKNOWN",
                error="dnspython is not installed.",
            )
            self._cache[norm] = result
            return result

        resolver = dns.resolver.Resolver()
        resolver.timeout = self.timeout
        resolver.lifetime = self.lifetime

        # Stage C first: MX lookup (an MX answer also proves the domain exists)
        mx_hosts: list[str] = []
        mx_status = "UNKNOWN"
        domain_status = "UNKNOWN"
        err_msg: str | None = None

        try:
            mx_answers = resolver.resolve(norm, "MX")
            for rdata in mx_answers:
                host = str(rdata.exchange).rstrip(".").lower()
                # RFC 7505 null MX (".") explicitly signals domain does not accept email
                if host:
                    mx_hosts.append(host)
            mx_hosts = sorted(set(mx_hosts))
            if mx_hosts:
                domain_status = "VALID"
                mx_status = "VALID"
            else:
                domain_status = "VALID"
                mx_status = "NO_MX"
        except dns.resolver.NXDOMAIN:
            domain_status = "INVALID"
            mx_status = "NO_MX"
            err_msg = "NXDOMAIN: domain does not exist in DNS."
        except dns.resolver.NoAnswer:
            mx_status = "NO_MX"
        except (dns.resolver.NoNameservers, dns.exception.Timeout):
            mx_status = "UNKNOWN"
            err_msg = "DNS MX lookup timed out or nameservers unavailable."
        except Exception as exc:
            mx_status = "UNKNOWN"
            err_msg = f"DNS MX error: {type(exc).__name__}"

        # Stage B fallback if domain_status is not yet confirmed VALID or INVALID
        if domain_status == "UNKNOWN":
            for rtype in ("A", "AAAA", "NS", "SOA"):
                try:
                    answers = resolver.resolve(norm, rtype)
                    if len(answers) > 0:
                        domain_status = "VALID"
                        break
                except dns.resolver.NXDOMAIN:
                    domain_status = "INVALID"
                    mx_status = "NO_MX"
                    err_msg = "NXDOMAIN: domain does not exist in DNS."
                    break
                except (dns.resolver.NoAnswer, dns.resolver.NoNameservers):
                    continue
                except dns.exception.Timeout:
                    err_msg = err_msg or f"DNS {rtype} lookup timed out."
                    continue
                except Exception:
                    continue

        result = DnsCheckResult(
            domain=norm,
            domain_status=domain_status,
            mx_status=mx_status,
            mx_hosts=mx_hosts,
            mx_provider=identify_mx_provider(mx_hosts),
            error=err_msg,
        )
        self._cache[norm] = result
        return result


def classify_contact(
    *,
    raw_email: str,
    discovery_method: str,
    dns_validator: DnsValidator,
    source_detail: str,
    is_personal_match: bool = False,
    is_role_inbox: bool = False,
    pattern_label: str | None = None,
    is_catch_all_known: bool = False,
) -> ContactValidationResult:
    """Run Stages A–D and assign an honest verification_status, confidence, and evidence summary."""
    syntax_status, norm_email, domain, syntax_reason = validate_syntax(raw_email)
    if syntax_status != "VALID" or not domain:
        return ContactValidationResult(
            email=norm_email or (raw_email or "").strip().lower(),
            domain=None,
            syntax_status="INVALID",
            domain_status="INVALID",
            mx_status="NO_MX",
            verification_status="INVALID",
            confidence=0.0,
            evidence=f"Syntax check failed: {syntax_reason}",
        )

    dns_res = dns_validator.check_domain(domain)
    mx_note = (
        f"MX valid ({dns_res.mx_provider}; hosts: {', '.join(dns_res.mx_hosts[:2])})"
        if dns_res.mx_status == "VALID"
        else ("No MX records published" if dns_res.mx_status == "NO_MX" else "MX lookup inconclusive/timeout")
    )

    # Demonstrably invalid domain overrides any discovery method
    if dns_res.domain_status == "INVALID":
        return ContactValidationResult(
            email=norm_email,
            domain=domain,
            syntax_status="VALID",
            domain_status="INVALID",
            mx_status="NO_MX",
            verification_status="INVALID",
            confidence=0.05,
            evidence=(
                f"{source_detail} | Syntax VALID; DNS domain resolution FAILED ({dns_res.error or 'NXDOMAIN'})."
            ),
        )

    # Explicitly known catch-all (only when externally flagged; never via abusive SMTP probing)
    if is_catch_all_known and discovery_method not in PUBLIC_DISCOVERY_METHODS:
        return ContactValidationResult(
            email=norm_email,
            domain=domain,
            syntax_status="VALID",
            domain_status=dns_res.domain_status,
            mx_status=dns_res.mx_status,
            verification_status="CATCH_ALL",
            confidence=0.25,
            evidence=(
                f"{source_detail} | Syntax VALID; Domain {dns_res.domain_status}; {mx_note}. "
                "Domain flagged as catch-all; individual mailbox existence remains uncertain."
            ),
            mx_provider=dns_res.mx_provider,
            mx_hosts=dns_res.mx_hosts,
        )

    # Stage D: Evidence classification
    if discovery_method in PUBLIC_DISCOVERY_METHODS:
        if is_personal_match:
            conf = 0.92 if dns_res.mx_status == "VALID" else 0.78
            inbox_note = "Explicitly published personal founder email"
        elif is_role_inbox:
            conf = 0.72 if dns_res.mx_status == "VALID" else 0.58
            inbox_note = "Explicitly published company/founder shared inbox (not a personal mailbox)"
        else:
            conf = 0.80 if dns_res.mx_status == "VALID" else 0.65
            inbox_note = "Explicitly published public email on official/public page"

        return ContactValidationResult(
            email=norm_email,
            domain=domain,
            syntax_status="VALID",
            domain_status=dns_res.domain_status,
            mx_status=dns_res.mx_status,
            verification_status="PUBLICLY_CONFIRMED",
            confidence=conf,
            evidence=(
                f"{inbox_note} ({source_detail}). Checked: syntax=VALID, "
                f"domain={dns_res.domain_status}, {mx_note}. "
                "Unverified: active mailbox delivery/monitoring (no SMTP probing performed)."
            ),
            mx_provider=dns_res.mx_provider,
            mx_hosts=dns_res.mx_hosts,
        )

    if discovery_method == "INFERRED_PATTERN":
        if dns_res.domain_status == "UNKNOWN":
            return ContactValidationResult(
                email=norm_email,
                domain=domain,
                syntax_status="VALID",
                domain_status="UNKNOWN",
                mx_status=dns_res.mx_status,
                verification_status="UNKNOWN",
                confidence=0.10,
                evidence=(
                    f"Inferred naming pattern ({pattern_label or 'company domain pattern'}; {source_detail}). "
                    f"Checked: syntax=VALID; DNS resolution inconclusive ({dns_res.error or 'timeout'}). "
                    "Unverified: never published publicly; mailbox existence and ownership NOT confirmed."
                ),
                mx_provider=dns_res.mx_provider,
                mx_hosts=dns_res.mx_hosts,
            )

        if dns_res.mx_status == "VALID":
            conf = 0.35 if pattern_label == "first@domain" else 0.28
        else:
            conf = 0.12

        return ContactValidationResult(
            email=norm_email,
            domain=domain,
            syntax_status="VALID",
            domain_status="VALID",
            mx_status=dns_res.mx_status,
            verification_status="INFERRED",
            confidence=conf,
            evidence=(
                f"Inferred research candidate using pattern '{pattern_label or 'standard'}' ({source_detail}). "
                f"Checked: syntax=VALID, domain=VALID, {mx_note}. "
                "Unverified: NOT published publicly; MX records only prove the domain accepts email, "
                "NOT that this specific mailbox exists or belongs to the founder."
            ),
            mx_provider=dns_res.mx_provider,
            mx_hosts=dns_res.mx_hosts,
        )

    # MANUAL_ENTRY or other non-inferred unconfirmed address
    if dns_res.domain_status == "VALID" and dns_res.mx_status == "VALID":
        return ContactValidationResult(
            email=norm_email,
            domain=domain,
            syntax_status="VALID",
            domain_status="VALID",
            mx_status="VALID",
            verification_status="DOMAIN_VALID",
            confidence=0.55,
            evidence=(
                f"{source_detail} | Checked: syntax=VALID, domain=VALID, {mx_note}. "
                "Unverified: public source confirmation and individual mailbox existence are NOT confirmed."
            ),
            mx_provider=dns_res.mx_provider,
            mx_hosts=dns_res.mx_hosts,
        )

    return ContactValidationResult(
        email=norm_email,
        domain=domain,
        syntax_status="VALID",
        domain_status=dns_res.domain_status,
        mx_status=dns_res.mx_status,
        verification_status="UNKNOWN",
        confidence=0.20,
        evidence=(
            f"{source_detail} | Checked: syntax=VALID, domain={dns_res.domain_status}, {mx_note}. "
            "Insufficient evidence to confirm mailbox or domain mail readiness."
        ),
        mx_provider=dns_res.mx_provider,
        mx_hosts=dns_res.mx_hosts,
    )


def format_contact_for_profile(contact: dict[str, Any]) -> dict[str, Any]:
    """Build the UI-ready Founder Profile contact presentation object (Prompt 3 Section 6).

    Ensures the UI always displays:
      - Email address
      - Discovery source
      - Verification classification
      - What was actually checked
      - What remains unverified
      - Link to the evidence source
    and immediately distinguishes explicitly published emails from inferred candidates.
    """
    status = contact["verification_status"]
    method = contact["discovery_method"]
    is_published = status == "PUBLICLY_CONFIRMED" and method in PUBLIC_DISCOVERY_METHODS
    is_inferred = status == "INFERRED" or method == "INFERRED_PATTERN"

    method_labels = {
        "OFFICIAL_WEBSITE": "Official Company Website",
        "PUBLIC_FOUNDER_PROFILE": "Public Founder Profile / Bio",
        "PUBLIC_DOCUMENT": "Public Company Document / Press Page",
        "INFERRED_PATTERN": "Inferred Naming Pattern (Not Published)",
        "MANUAL_ENTRY": "Manual Entry",
    }

    status_meta = {
        "PUBLICLY_CONFIRMED": ("Publicly Confirmed", "confirmed"),
        "DOMAIN_VALID": ("Domain & MX Valid (Unconfirmed Mailbox)", "domain_valid"),
        "INFERRED": ("Inferred Pattern (Unverified)", "inferred"),
        "CATCH_ALL": ("Catch-All Domain (Uncertain)", "catch_all"),
        "UNKNOWN": ("Unknown / Insufficient Evidence", "unknown"),
        "INVALID": ("Invalid Syntax or Domain", "invalid"),
    }
    status_label, badge_variant = status_meta.get(status, (status, "unknown"))

    checked_items = [
        f"Email syntax check: {contact['syntax_status']}",
        f"DNS domain resolution: {contact['domain_status']}",
        f"DNS MX mail-exchange lookup: {contact['mx_status']}",
    ]
    if is_published:
        checked_items.append(
            f"Public publication check: Exact address observed on {method_labels.get(method, method)}"
        )
    else:
        checked_items.append("Public publication check: Not found published verbatim on inspected pages")

    unverified_items: list[str] = []
    if is_inferred:
        unverified_items.append(
            "Founder ownership: Constructed from a naming pattern; NOT confirmed as published by the founder."
        )
    if status == "CATCH_ALL":
        unverified_items.append(
            "Catch-all uncertainty: Domain may accept any address; individual mailbox existence cannot be guaranteed."
        )
    if status != "INVALID":
        unverified_items.append(
            "Mailbox existence & deliverability: DNS/MX checks only verify domain mail readiness — "
            "no aggressive SMTP RCPT probing was performed."
        )
    if is_published and any(
        contact["email"].startswith(f"{role}@") for role in ROLE_INBOX_LOCAL_PARTS
    ):
        unverified_items.append(
            "Shared inbox routing: This is a published company/founders inbox rather than a private founder mailbox."
        )

    return {
        "id": contact.get("id"),
        "founder_id": contact["founder_id"],
        "email": contact["email"],
        "discovery_method": method,
        "discovery_source_label": method_labels.get(method, method),
        "verification_status": status,
        "verification_label": status_label,
        "badge_variant": badge_variant,
        "is_explicitly_published": is_published,
        "is_inferred": is_inferred,
        "confidence": float(contact["confidence"]),
        "checked_items": checked_items,
        "unverified_items": unverified_items,
        "evidence": contact["evidence"],
        "source_url": contact.get("source_url"),
        "last_checked": contact.get("last_checked"),
    }
