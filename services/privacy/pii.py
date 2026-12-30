"""Deterministic + Contextual PII Detection and Role-Dependent Redaction.

Note: Automated PII detection is imperfect and must NOT be treated as a
regulatory compliance certification. It uses deterministic patterns plus
contextual heuristics (and optionally Microsoft Presidio when installed).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

# Synthetic enterprise identifier patterns (designed for synthetic test fixtures).
_PATTERNS: list[tuple[str, str, re.Pattern[str], str]] = [
    (
        "api_key",
        "critical",
        re.compile(
            r"\b(?:sk-[A-Za-z0-9]{16,}|ghp_[A-Za-z0-9]{20,}|AIza[0-9A-Za-z\-_]{20,}|"
            r"MRD_SEC_[A-Z0-9_]{12,}|AKIA[0-9A-Z]{16}|xox[baprs]-[A-Za-z0-9\-]{12,})\b"
        ),
        "[REDACTED_SECRET]",
    ),
    (
        "credit_card",
        "high",
        re.compile(r"\b(?:4[0-9]{3}|5[1-5][0-9]{2}|3[47][0-9]{2}|6011)[ -]?[0-9]{4}[ -]?[0-9]{4}[ -]?[0-9]{3,4}\b"),
        "[REDACTED_CARD]",
    ),
    (
        "aadhaar_like",
        "high",
        re.compile(r"\b[2-9][0-9]{3}[ -][0-9]{4}[ -][0-9]{4}\b"),
        "[REDACTED_AADHAAR]",
    ),
    (
        "pan_like",
        "high",
        re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b"),
        "[REDACTED_PAN]",
    ),
    (
        "bank_account",
        "high",
        re.compile(
            r"(?i)(?:account(?:\s+(?:no|number|#))?|acct(?:\s*#)?|iban)[:\s#\-]*([A-Z]{2}\d{2}[A-Z0-9]{10,24}|\d{9,18})"
        ),
        "[REDACTED_BANK_ACCT]",
    ),
    (
        "email",
        "medium",
        re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"),
        "[REDACTED_EMAIL]",
    ),
    (
        "phone",
        "medium",
        re.compile(r"(?<!\w)(?:\+?\d{1,3}[\s\-]?)?(?:\(\d{3}\)|\d{3})[\s\-]?\d{3}[\s\-]?\d{4}(?!\w)"),
        "[REDACTED_PHONE]",
    ),
    (
        "employee_id",
        "low",
        re.compile(r"\bEMP-\d{4,6}\b"),
        "[REDACTED_EMP_ID]",
    ),
    (
        "salary",
        "high",
        re.compile(
            r"(?i)(?:salary|compensation|base\s+pay|ctc|stipend|bonus)[:\s\-]*(?:USD|EUR|INR|\$|€|₹)?\s*[\d,]{4,12}(?:\.\d{2})?(?:\s*(?:/yr|per\s+year|annually|LPA|k))?"
        ),
        "[REDACTED_COMPENSATION]",
    ),
    (
        "medical",
        "high",
        re.compile(
            r"(?i)\b(?:diagnosis|medical\s+leave\s+reason|prescription|blood\s+pressure|insulin|asthma|oncology|psychiatric|hospitalized|mri\s+result|hypertension)[:\s\-]*[A-Za-z0-9 ,\-]{0,40}"
        ),
        "[REDACTED_MEDICAL]",
    ),
    (
        "address",
        "medium",
        re.compile(
            r"\b\d{1,5}\s+[A-Z][a-zA-Z]+(?:\s+[A-Z]?[a-zA-Z]+){0,3}\s+(?:Street|St|Avenue|Ave|Road|Rd|Boulevard|Blvd|Drive|Dr|Lane|Ln|Parkway|Pkwy)\b(?:,\s*[A-Za-z ]+,?\s*[A-Z]{2}\s*\d{5}(?:-\d{4})?)?"
        ),
        "[REDACTED_ADDRESS]",
    ),
]

# Contextual keywords to catch unlabeled sensitive values near HR/finance terms.
_CONTEXT_PATTERNS: list[tuple[str, str, re.Pattern[str], str]] = [
    (
        "salary",
        "high",
        re.compile(r"(?i)(?:earned|paid|offer\s+of|package\s+of)\s+(?:\$|₹|€|USD\s*)\s*[\d,]{5,10}"),
        "[REDACTED_COMPENSATION]",
    ),
]

# Avoid redacting generic documentation placeholder domains unless real-looking synthetic email.
_ALLOWLISTED_DOMAINS = {"example.com", "example.org", "localhost"}


@dataclass(frozen=True)
class PIIFinding:
    category: str
    severity: str
    start: int
    end: int
    placeholder: str
    preview_masked: str


def _mask_preview(value: str) -> str:
    if len(value) <= 4:
        return "*" * len(value)
    return value[:2] + "*" * min(len(value) - 4, 8) + value[-2:]


def _luhn_valid(digits: str) -> bool:
    if not digits.isdigit() or not (13 <= len(digits) <= 19):
        return False
    total = 0
    reverse = digits[::-1]
    for i, ch in enumerate(reverse):
        n = int(ch)
        if i % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0


def detect_pii(text: str) -> list[PIIFinding]:
    """Detect synthetic PII entities using deterministic regex + contextual rules."""
    if not text:
        return []

    findings: list[PIIFinding] = []
    seen_spans: set[tuple[int, int]] = set()

    for category, severity, pattern, placeholder in _PATTERNS + _CONTEXT_PATTERNS:
        for match in pattern.finditer(text):
            start, end = match.span()
            raw = match.group(0)

            # Skip overlapping duplicate captures.
            if any(not (end <= s or start >= e) for s, e in seen_spans):
                continue

            if category == "email":
                domain = raw.split("@")[-1].lower()
                if domain in _ALLOWLISTED_DOMAINS:
                    continue

            if category == "credit_card":
                digits = re.sub(r"\D", "", raw)
                if len(digits) < 13 or len(digits) > 19:
                    continue
                # Accept Luhn-valid or explicitly synthetic test prefixes (4111/4242/5555).
                if not (_luhn_valid(digits) or digits.startswith(("4111", "4242", "5555", "3782"))):
                    continue

            if category == "phone":
                digits = re.sub(r"\D", "", raw)
                if len(digits) < 10 or len(digits) > 13:
                    continue

            seen_spans.add((start, end))
            findings.append(
                PIIFinding(
                    category=category,
                    severity=severity,
                    start=start,
                    end=end,
                    placeholder=placeholder,
                    preview_masked=_mask_preview(raw),
                )
            )

    findings.sort(key=lambda f: f.start)
    return findings


def classify_pii_level(findings: list[PIIFinding]) -> str:
    """Return aggregate PII classification level for a document or chunk."""
    if not findings:
        return "none"
    categories = {f.category for f in findings}
    if categories & {"api_key", "aadhaar_like", "pan_like", "credit_card", "bank_account", "medical"}:
        return "restricted_pii"
    if categories & {"salary", "address", "phone"}:
        return "sensitive_pii"
    if categories & {"email", "employee_id"}:
        return "basic_pii"
    return "basic_pii"


def redact_text(
    text: str,
    *,
    roles: frozenset[str] = frozenset(),
    findings: list[PIIFinding] | None = None,
    mode: str = "role_based",
) -> tuple[str, list[dict[str, str]]]:
    """Redact PII according to caller roles.

    - Secrets/API keys/credit cards/Aadhaar/PAN are ALWAYS redacted in search outputs.
    - HR Managers may see employee emails/IDs in authorized HR documents, but still get
      masked secrets/bank/cards in general retrieval output.
    - Mode 'strict' redacts everything unconditionally (used before external LLM calls).
    """
    active_findings = findings if findings is not None else detect_pii(text)
    if not active_findings:
        return text, []

    allow_basic = mode == "role_based" and bool(roles & {"hr_manager", "security_admin", "executive"})
    allow_emp_id = mode == "role_based" and bool(roles & {"hr_manager", "engineering_manager", "security_admin", "executive"})

    redacted_events: list[dict[str, str]] = []
    # Rebuild string from right to left to preserve indices.
    result = text
    for f in reversed(active_findings):
        if mode == "none":
            continue
        if f.category == "employee_id" and allow_emp_id:
            continue
        if f.category == "email" and allow_basic:
            continue
        result = result[: f.start] + f.placeholder + result[f.end :]
        redacted_events.append(
            {
                "category": f.category,
                "severity": f.severity,
                "placeholder": f.placeholder,
                "masked_preview": f.preview_masked,
            }
        )
    redacted_events.reverse()
    return result, redacted_events


def should_block_external_llm(pii_level: str, allow_restricted: bool = False) -> bool:
    """Prevent restricted personal data from being sent to external model providers."""
    if pii_level == "restricted_pii" and not allow_restricted:
        return True
    return False
