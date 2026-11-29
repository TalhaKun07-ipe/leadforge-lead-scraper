"""Domain and email verification module (syntax, DNS/MX/SPF, provider, optional SMTP)."""

from __future__ import annotations

import re
import smtplib
import socket

import dns.exception
import dns.resolver

from .models import DomainVerification, EmailVerification
from .utils import extract_domain

EMAIL_SYNTAX_REGEX = re.compile(
    r"^[a-zA-Z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)+$"
)

ROLE_PREFIXES = {
    "admin",
    "administrator",
    "billing",
    "careers",
    "contact",
    "enquiries",
    "feedback",
    "hello",
    "help",
    "hr",
    "info",
    "information",
    "inquiries",
    "jobs",
    "mail",
    "marketing",
    "media",
    "no-reply",
    "noreply",
    "office",
    "orders",
    "press",
    "privacy",
    "reception",
    "sales",
    "security",
    "service",
    "support",
    "team",
    "webmaster",
}

DISPOSABLE_DOMAINS = {
    "10minutemail.com",
    "10minutemail.net",
    "dispostable.com",
    "fakeinbox.com",
    "getnada.com",
    "guerrillamail.biz",
    "guerrillamail.com",
    "guerrillamail.de",
    "guerrillamail.info",
    "guerrillamail.net",
    "guerrillamail.org",
    "maildrop.cc",
    "mailinator.com",
    "mailinator.net",
    "mailnesia.com",
    "mintemail.com",
    "mohmal.com",
    "sharklasers.com",
    "temp-mail.org",
    "tempail.com",
    "tempmail.com",
    "tempmail.net",
    "throwawaymail.com",
    "trashmail.com",
    "trashmail.de",
    "yopmail.com",
    "yopmail.fr",
    "yopmail.net",
}

PROVIDER_PATTERNS: tuple[tuple[str, str], ...] = (
    ("google.com", "Google Workspace"),
    ("googlemail.com", "Google Workspace"),
    ("protection.outlook.com", "Microsoft 365"),
    ("outlook.com", "Microsoft 365"),
    ("zoho.com", "Zoho Mail"),
    ("zoho.eu", "Zoho Mail"),
    ("zohomail", "Zoho Mail"),
    ("protonmail.ch", "Proton Mail"),
    ("proton.me", "Proton Mail"),
    ("mimecast.com", "Mimecast"),
    ("pphosted.com", "Proofpoint"),
    ("secureserver.net", "GoDaddy"),
    ("yahoodns.net", "Yahoo Mail"),
    ("icloud.com", "Apple iCloud"),
    ("fastmail.com", "Fastmail"),
    ("messagingengine.com", "Fastmail"),
    ("amazonses.com", "Amazon SES"),
    ("sendgrid.net", "SendGrid"),
    ("mailgun.org", "Mailgun"),
    ("privateemail.com", "Namecheap Private Email"),
    ("improvmx.com", "ImprovMX"),
    ("cloudflare.net", "Cloudflare Email Routing"),
)


def identify_mail_provider(mx_hosts: list[str]) -> str:
    """Identify the likely email hosting provider from MX hostnames."""
    joined = " ".join(mx_hosts).lower()
    for pattern, label in PROVIDER_PATTERNS:
        if pattern in joined:
            return label
    return "Custom / Self-hosted" if mx_hosts else ""


class DomainEmailVerifier:
    """Performs DNS/MX/SPF domain checks and email deliverability assessments."""

    def __init__(self, dns_timeout: float = 5.0, smtp_timeout: float = 5.0) -> None:
        self.resolver = dns.resolver.Resolver()
        self.resolver.timeout = dns_timeout
        self.resolver.lifetime = dns_timeout
        self.smtp_timeout = smtp_timeout
        self._domain_cache: dict[str, DomainVerification] = {}

    def verify_domain(self, raw_domain: str) -> DomainVerification:
        """Verify domain DNS resolution, MX records, mail provider, and SPF record."""
        domain = extract_domain(raw_domain)
        if not domain:
            return DomainVerification(domain="", error="Empty domain")
        if domain in self._domain_cache:
            return self._domain_cache[domain]

        result = DomainVerification(domain=domain)
        errors: list[str] = []

        # 1. MX lookup
        try:
            mx_answers = self.resolver.resolve(domain, "MX")
            sorted_mx = sorted(mx_answers, key=lambda r: int(r.preference))
            result.mx_records = [str(r.exchange).rstrip(".").lower() for r in sorted_mx]
            result.has_mx = len(result.mx_records) > 0
            result.resolves = True
            result.mail_provider = identify_mail_provider(result.mx_records)
        except dns.resolver.NoAnswer:
            result.resolves = True
        except dns.resolver.NXDOMAIN:
            result.error = "Domain does not exist (NXDOMAIN)"
            self._domain_cache[domain] = result
            return result
        except (dns.exception.DNSException, OSError) as exc:
            errors.append(f"MX lookup: {exc}")

        # 2. A/AAAA fallback check if no MX was found
        if not result.resolves:
            for rtype in ("A", "AAAA"):
                try:
                    self.resolver.resolve(domain, rtype)
                    result.resolves = True
                    break
                except (dns.exception.DNSException, OSError):
                    continue

        # 3. SPF check via TXT
        try:
            txt_answers = self.resolver.resolve(domain, "TXT")
            for rdata in txt_answers:
                txt = "".join(
                    part.decode("utf-8", errors="ignore") if isinstance(part, bytes) else str(part)
                    for part in rdata.strings
                )
                if "v=spf1" in txt.lower():
                    result.has_spf = True
                    result.spf_record = txt
                    break
        except (dns.exception.DNSException, OSError):
            pass

        if errors and not result.has_mx:
            result.error = "; ".join(errors)

        self._domain_cache[domain] = result
        return result

    def verify_email(
        self,
        raw_email: str,
        company: str = "",
        smtp_verify: bool = False,
    ) -> EmailVerification:
        """Verify syntax, domain MX/SPF, role/disposable flags, and optional SMTP RCPT."""
        email = raw_email.strip().lower()
        local, _, domain = email.partition("@")
        syntax_valid = bool(EMAIL_SYNTAX_REGEX.fullmatch(email)) and len(email) <= 254

        if not syntax_valid:
            return EmailVerification(
                email=email,
                domain=domain,
                company=company,
                syntax_valid=False,
                status="invalid",
                reason="Invalid email syntax",
            )

        local_base = local.split("+", 1)[0]
        is_role = local_base in ROLE_PREFIXES
        is_disposable = domain in DISPOSABLE_DOMAINS

        domain_check = self.verify_domain(domain)
        smtp_status = "skipped"

        if not domain_check.resolves:
            return EmailVerification(
                email=email,
                domain=domain,
                company=company,
                syntax_valid=True,
                is_role_based=is_role,
                is_disposable=is_disposable,
                domain_has_mx=False,
                mx_records=[],
                mail_provider="",
                has_spf=False,
                smtp_status="skipped",
                status="invalid",
                reason=domain_check.error or "Domain does not resolve",
            )

        if not domain_check.has_mx:
            return EmailVerification(
                email=email,
                domain=domain,
                company=company,
                syntax_valid=True,
                is_role_based=is_role,
                is_disposable=is_disposable,
                domain_has_mx=False,
                mx_records=[],
                mail_provider="",
                has_spf=domain_check.has_spf,
                smtp_status="skipped",
                status="invalid",
                reason="Domain has no MX mail records",
            )

        if smtp_verify:
            smtp_status = self._check_smtp_rcpt(email, domain_check.mx_records[0])

        # Determine final status
        if is_disposable:
            status = "risky"
            reason = "Disposable email domain"
        elif smtp_status == "rejected":
            status = "invalid"
            reason = "SMTP server rejected recipient mailbox"
        elif smtp_status == "greylisted":
            status = "risky"
            reason = "SMTP temporary failure / greylisted"
        elif is_role:
            status = "risky"
            reason = "Valid MX; role-based address (e.g. info@/sales@)"
        elif smtp_status == "accepted":
            status = "valid"
            reason = "Syntax, MX, and SMTP RCPT verified"
        elif smtp_status == "unreachable":
            status = "valid"
            reason = "Valid syntax & MX (port 25 unreachable from local network)"
        else:
            status = "valid"
            reason = "Valid syntax and active MX records"

        return EmailVerification(
            email=email,
            domain=domain,
            company=company,
            syntax_valid=True,
            is_role_based=is_role,
            is_disposable=is_disposable,
            domain_has_mx=domain_check.has_mx,
            mx_records=domain_check.mx_records,
            mail_provider=domain_check.mail_provider,
            has_spf=domain_check.has_spf,
            smtp_status=smtp_status,
            status=status,
            reason=reason,
        )

    def _check_smtp_rcpt(self, email: str, mx_host: str) -> str:
        """Best-effort SMTP RCPT TO check; gracefully handles blocked port 25."""
        try:
            with smtplib.SMTP(host=mx_host, port=25, timeout=self.smtp_timeout) as server:
                server.ehlo_or_helo_if_needed()
                server.mail("verify@localhost")
                code, _ = server.rcpt(email)
                if 200 <= code < 300:
                    return "accepted"
                if 400 <= code < 500:
                    return "greylisted"
                if code >= 500:
                    return "rejected"
                return "unknown"
        except (smtplib.SMTPException, socket.timeout, OSError):
            return "unreachable"
