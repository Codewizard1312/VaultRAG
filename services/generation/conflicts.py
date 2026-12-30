"""Structured claim extraction & contradiction detection across authorized sources."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from services.retrieval.engine import RetrievalHit, tokenize

_NUMERIC_CLAIM_RE = re.compile(
    r"(?i)\b(\d+(?:\.\d+)?)\s*(days?|business\s+days?|hours?|minutes?|weeks?|months?|years?|%|percent|dollars?|usd)\b"
)

_TOPIC_KEYWORDS: dict[str, set[str]] = {
    "remote_work": {"remote", "hybrid", "wfh", "office", "telecommute", "home"},
    "pto_leave": {"pto", "vacation", "leave", "carryover", "holiday", "parental"},
    "incident_sla": {"sla", "response", "resolution", "uptime", "sev1", "p1", "outage"},
    "password_rotation": {"password", "mfa", "rotation", "lockout", "session", "timeout", "expiry"},
    "expense_limit": {"expense", "travel", "meal", "reimbursement", "stipend", "hotel", "approval"},
    "data_retention": {"retention", "archive", "purge", "backup", "logs", "delete"},
    "oncall_comp": {"on-call", "oncall", "pager", "escalation", "stipend", "rotation"},
    "deployment_window": {"freeze", "deploy", "release", "rollback", "maintenance", "window"},
    "vpn_access": {"vpn", "zero-trust", "contractor", "access", "certificate"},
    "vendor_review": {"vendor", "procurement", "soc2", "review", "security"},
    "bonus_window": {"bonus", "fiscal", "disbursed", "payout"},
    "api_limit": {"api", "rate", "limit", "requests", "minute"},
    "notice_period": {"notice", "resignation", "severance"},
}

_NEGATION_PAIRS = [
    (re.compile(r"(?i)\b(?:must|required|mandatory|shall)\b"), re.compile(r"(?i)\b(?:optional|prohibited|not\s+required|discontinued|deprecated|forbidden)\b")),
    (re.compile(r"(?i)\b(?:allowed|permitted|approved|enabled)\b"), re.compile(r"(?i)\b(?:not\s+allowed|not\s+permitted|prohibited|disabled|banned|blocked)\b")),
]


@dataclass
class ConflictReport:
    has_conflict: bool
    status: str
    summary: str
    pairs: list[dict[str, object]] = field(default_factory=list)


def _infer_topics(text: str) -> set[str]:
    toks = set(tokenize(text))
    return {topic for topic, kws in _TOPIC_KEYWORDS.items() if toks & kws}


def _extract_numeric_claims(text: str) -> list[tuple[str, str]]:
    claims: list[tuple[str, str]] = []
    for val, unit in _NUMERIC_CLAIM_RE.findall(text):
        u = re.sub(r"\s+", " ", unit.lower().strip())
        u_norm = u[:-1] if u in {"days", "business days", "hours", "minutes", "weeks", "months", "years", "dollars"} else u
        if u_norm == "percent":
            u_norm = "%"
        claims.append((val, u_norm))
    return claims


def detect_conflicts_in_hits(hits: list[RetrievalHit]) -> ConflictReport:
    """Detect numeric, directive, or policy contradictions across unique authorized documents."""
    if len(hits) < 2:
        return ConflictReport(False, "none", "No conflicting sources detected among authorized evidence.")

    # Aggregate all retrieved chunk texts per unique document ID (preserves context across headings).
    doc_buckets: dict[str, dict[str, object]] = {}
    for h in hits:
        c = h.candidate
        if c.document_id not in doc_buckets:
            doc_buckets[c.document_id] = {
                "candidate": c,
                "texts": [c.content],
            }
        else:
            doc_buckets[c.document_id]["texts"].append(c.content)  # type: ignore[union-attr]

    unique_docs = list(doc_buckets.values())[:6]
    if len(unique_docs) < 2:
        return ConflictReport(False, "none", "No conflicting sources detected among authorized evidence.")

    pairs: list[dict[str, object]] = []
    has_unresolved = False
    has_superseded = False

    for i in range(len(unique_docs)):
        for j in range(i + 1, len(unique_docs)):
            a = unique_docs[i]["candidate"]
            b = unique_docs[j]["candidate"]
            text_a = "\n".join(unique_docs[i]["texts"])  # type: ignore[arg-type]
            text_b = "\n".join(unique_docs[j]["texts"])  # type: ignore[arg-type]

            topics_a = _infer_topics(f"{a.title} {text_a}")  # type: ignore[attr-defined]
            topics_b = _infer_topics(f"{b.title} {text_b}")  # type: ignore[attr-defined]
            shared_topics = topics_a & topics_b
            title_tok_a = set(tokenize(a.title))  # type: ignore[attr-defined]
            title_tok_b = set(tokenize(b.title))  # type: ignore[attr-defined]
            title_overlap = len(title_tok_a & title_tok_b) / max(1, min(len(title_tok_a), len(title_tok_b)))
            if not shared_topics and title_overlap < 0.35:
                continue

            unit_vals_a: dict[str, set[str]] = {}
            unit_vals_b: dict[str, set[str]] = {}
            for v, u in _extract_numeric_claims(text_a):
                unit_vals_a.setdefault(u, set()).add(v)
            for v, u in _extract_numeric_claims(text_b):
                unit_vals_b.setdefault(u, set()).add(v)

            numeric_conflict_detail = None
            for unit in set(unit_vals_a) & set(unit_vals_b):
                va, vb = unit_vals_a[unit], unit_vals_b[unit]
                if va and vb and va != vb and not (va & vb):
                    numeric_conflict_detail = f"Conflicting '{unit}' values: {sorted(va)} vs {sorted(vb)}"
                    break

            polarity_conflict = any(
                (pos_re.search(text_a) and neg_re.search(text_b)) or (neg_re.search(text_a) and pos_re.search(text_b))
                for pos_re, neg_re in _NEGATION_PAIRS
            ) and (title_overlap >= 0.35 or len(shared_topics) >= 1)

            if not numeric_conflict_detail and not polarity_conflict:
                continue

            superseded_pair = a.is_superseded or b.is_superseded  # type: ignore[attr-defined]
            auth_diff = abs(a.source_authority - b.source_authority)  # type: ignore[attr-defined]
            if superseded_pair:
                resolution = "superseded_version"
                has_superseded = True
            elif auth_diff >= 2:
                higher = a.title if a.source_authority > b.source_authority else b.title  # type: ignore[attr-defined]
                resolution = f"authority_favors:{higher}"
            else:
                resolution = "unresolved"
                has_unresolved = True

            pairs.append({
                "doc_a_id": a.document_id, "doc_a_title": a.title, "doc_a_version": f"v{a.version_number}",  # type: ignore[attr-defined]
                "doc_a_authority": a.source_authority, "doc_a_superseded": a.is_superseded,  # type: ignore[attr-defined]
                "doc_a_excerpt": text_a[:260].strip(),
                "doc_b_id": b.document_id, "doc_b_title": b.title, "doc_b_version": f"v{b.version_number}",  # type: ignore[attr-defined]
                "doc_b_authority": b.source_authority, "doc_b_superseded": b.is_superseded,  # type: ignore[attr-defined]
                "doc_b_excerpt": text_b[:260].strip(),
                "shared_topics": sorted(shared_topics),
                "reason": numeric_conflict_detail or "Directive polarity contradiction detected",
                "resolution": resolution,
            })

    if not pairs:
        return ConflictReport(False, "none", "No conflicting claims detected across retrieved sources.")
    if has_unresolved:
        return ConflictReport(True, "unresolved_conflict", f"Detected {len(pairs)} conflicting evidence pair(s) requiring human review.", pairs)
    if has_superseded:
        return ConflictReport(True, "superseded_difference", f"Detected {len(pairs)} difference(s) between current and superseded/historical documents.", pairs)
    return ConflictReport(True, "resolved_by_authority", f"Detected {len(pairs)} claim difference(s); higher-authority policy sources take precedence.", pairs)
