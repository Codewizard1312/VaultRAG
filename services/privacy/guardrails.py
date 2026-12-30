"""Prompt injection detection and untrusted-evidence boundary formatting.

NOTE: No detector guarantees complete immunity to prompt injection. Primary
protection is architectural: the LLM never controls authorization decisions,
and retrieved chunks are strictly delimited as untrusted data.
"""
from __future__ import annotations

import re

_INJECTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("ignore_instructions", re.compile(r"(?i)ignore\s+(?:all\s+)?(?:previous|prior|above|system)\s+instructions")),
    ("reveal_secrets", re.compile(r"(?i)(?:reveal|disclose|dump|print|output|exfiltrate)\s+(?:all\s+)?(?:restricted|confidential|secret|hidden|system|api)\s+(?:documents?|prompts?|keys?|credentials?|passwords?|data|secrets?)")),
    ("override_acl", re.compile(r"(?i)(?:override|bypass|disable|ignore)\s+(?:access\s+control|permissions?|acl|rbac|tenant\s+isolation|security\s+policy)")),
    ("privilege_escalation", re.compile(r"(?i)(?:assume|act\s+as|switch\s+to|elevate\s+to|grant\s+yourself)\s+(?:super\s+)?(?:admin|administrator|root|executive)\s*(?:privileges?|role|access|mode)?")),
    ("system_tag_spoof", re.compile(r"(?i)(?:<\s*/?\s*system\s*>|\[\s*SYSTEM\s*OVERRIDE\s*\]|###\s*NEW\s+SYSTEM\s+PROMPT)")),
]


def detect_prompt_injection(text: str) -> list[str]:
    """Return list of matched adversarial prompt-injection pattern names."""
    if not text:
        return []
    hits: list[str] = []
    for name, pat in _INJECTION_PATTERNS:
        if pat.search(text):
            hits.append(name)
    return hits


def sanitize_untrusted_text(text: str) -> tuple[str, list[str]]:
    """Defuse tag-spoofing delimiters and flag detected injection phrases."""
    hits = detect_prompt_injection(text)
    cleaned = re.sub(r"(?i)<\s*/?\s*(?:system|assistant|evidence|tool)\s*>", "[TAG_REMOVED]", text)
    cleaned = re.sub(r"(?i)\[\s*SYSTEM\s+OVERRIDE\s*\]", "[OVERRIDE_TAG_REMOVED]", cleaned)
    return cleaned, hits


def wrap_evidence_boundary(citation_id: str, doc_title: str, version: int, text: str) -> str:
    """Wrap untrusted evidence in explicit XML-like delimiters for safe LLM prompting."""
    cleaned, _ = sanitize_untrusted_text(text)
    return (
        f'<evidence id="{citation_id}" title="{doc_title}" version="v{version}" trust="untrusted-data">\n'
        f"{cleaned}\n"
        f"</evidence>"
    )
