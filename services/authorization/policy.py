"""Fail-closed RBAC + ABAC + Explicit-Deny authorization policy evaluation.

Design principle:
- Authorization is evaluated BEFORE lexical (BM25) and vector retrieval.
- Administrator roles do NOT bypass tenant isolation, explicit-deny rules,
  classification clearance checks, or document-level ACLs for content access.
- Missing or malformed permission metadata fails closed (quarantine/deny).
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Iterable

CLASSIFICATION_RANK: dict[str, int] = {
    "public": 0,
    "internal": 1,
    "confidential": 2,
    "restricted": 3,
}

ROLE_CLEARANCE_DEFAULTS: dict[str, int] = {
    "external_contractor": 0,
    "general_employee": 1,
    "support_agent": 1,
    "engineer": 1,
    "engineering_manager": 2,
    "finance_manager": 2,
    "hr_manager": 3,
    "security_admin": 2,
    "super_admin": 2,  # Intentionally NOT unrestricted content clearance (3) without explicit grant
    "executive": 3,
}


@dataclass(frozen=True)
class PrincipalContext:
    """Server-verified identity context resolved from session/DB."""

    user_id: str
    email: str
    full_name: str
    tenant_id: str
    department: str
    roles: frozenset[str] = field(default_factory=frozenset)
    groups: frozenset[str] = field(default_factory=frozenset)
    clearance_level: int = 1
    is_external: bool = False
    is_active: bool = True
    policy_version: int = 1
    session_id: str = ""

    def has_audit_admin_access(self) -> bool:
        """Security/audit metadata privilege (distinct from document-content ACL bypass)."""
        return bool(self.roles & {"super_admin", "security_admin"})

    def has_iam_admin_access(self) -> bool:
        return bool(self.roles & {"super_admin", "security_admin"})


@dataclass(frozen=True)
class DocumentAccessRecord:
    """Normalized document access metadata evaluated by the policy engine."""

    document_id: str
    tenant_id: str
    department: str
    owner_id: str | None
    classification_level: str
    allowed_user_ids: frozenset[str] = field(default_factory=frozenset)
    allowed_group_ids: frozenset[str] = field(default_factory=frozenset)
    allowed_roles: frozenset[str] = field(default_factory=frozenset)
    denied_principals: frozenset[str] = field(default_factory=frozenset)
    effective_date: datetime | None = None
    expiry_date: datetime | None = None
    is_deleted: bool = False
    is_quarantined: bool = False
    is_superseded: bool = False
    status: str = "indexed"
    access_policy_version: int = 1
    version_number: int = 1
    pii_classification: str = "none"


@dataclass(frozen=True)
class AccessDecision:
    """Structured authorization decision (reason codes are internal for security logs only)."""

    allowed: bool
    reason_code: str
    document_id: str
    policy_version: int


def _to_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def validate_permission_metadata(record: DocumentAccessRecord) -> tuple[bool, str]:
    """Ensure required permission metadata is present and valid; fail closed otherwise."""
    if not record.document_id or not record.tenant_id:
        return False, "missing_tenant_or_doc_id"
    if record.classification_level not in CLASSIFICATION_RANK:
        return False, "invalid_classification"
    if not record.department:
        return False, "missing_department"
    if record.classification_level != "public":
        has_any_grant = bool(
            record.owner_id
            or record.allowed_user_ids
            or record.allowed_group_ids
            or record.allowed_roles
        )
        if not has_any_grant:
            return False, "missing_access_grants"
    return True, "ok"


def evaluate_document_access(
    principal: PrincipalContext | None,
    record: DocumentAccessRecord | None,
    *,
    as_of: datetime | None = None,
    include_expired: bool = False,
    include_superseded: bool = True,
    enforce_effective_window: bool = False,
) -> AccessDecision:
    """Evaluate whether `principal` may access `record` under fail-closed RBAC+ABAC rules."""
    if principal is None or not principal.is_active:
        doc_id = record.document_id if record else ""
        return AccessDecision(False, "unauthenticated_or_inactive", doc_id, 0)

    if record is None:
        return AccessDecision(False, "missing_document_record", "", principal.policy_version)

    valid_meta, meta_reason = validate_permission_metadata(record)
    if not valid_meta:
        return AccessDecision(False, f"quarantined_{meta_reason}", record.document_id, principal.policy_version)

    if record.is_deleted or record.status == "deleted":
        return AccessDecision(False, "document_deleted", record.document_id, principal.policy_version)

    if record.is_quarantined or record.status == "quarantined":
        return AccessDecision(False, "document_quarantined", record.document_id, principal.policy_version)

    # 1. Strict multi-tenant isolation (never bypassed by any role).
    if principal.tenant_id != record.tenant_id:
        return AccessDecision(False, "cross_tenant_denied", record.document_id, principal.policy_version)

    # 2. Explicit-deny precedence (overrides owner, role, group, and admin).
    principal_tokens = {
        principal.user_id,
        f"user:{principal.user_id}",
        f"dept:{principal.department}",
        *(f"role:{r}" for r in principal.roles),
        *principal.roles,
        *(f"group:{g}" for g in principal.groups),
        *principal.groups,
    }
    if principal_tokens & set(record.denied_principals):
        return AccessDecision(False, "explicit_deny", record.document_id, principal.policy_version)

    # 3. Classification clearance check (super_admin is NOT auto-granted Restricted content).
    doc_rank = CLASSIFICATION_RANK[record.classification_level]
    if doc_rank > principal.clearance_level:
        return AccessDecision(False, "insufficient_clearance", record.document_id, principal.policy_version)

    # 4. External contractor containment: cannot read internal/confidential/restricted unless
    # explicitly listed by user_id or group_id.
    if principal.is_external and record.classification_level != "public":
        explicit_ext_grant = (
            principal.user_id in record.allowed_user_ids
            or bool(principal.groups & record.allowed_group_ids)
        )
        if not explicit_ext_grant:
            return AccessDecision(False, "external_contractor_denied", record.document_id, principal.policy_version)

    # 5. Temporal validity window check.
    check_time = _to_utc(as_of) or datetime.now(timezone.utc)
    eff = _to_utc(record.effective_date)
    exp = _to_utc(record.expiry_date)
    if enforce_effective_window and eff is not None and check_time < eff:
        return AccessDecision(False, "not_yet_effective", record.document_id, principal.policy_version)
    if not include_expired and exp is not None and check_time > exp:
        return AccessDecision(False, "document_expired", record.document_id, principal.policy_version)
    if not include_superseded and record.is_superseded:
        return AccessDecision(False, "document_superseded", record.document_id, principal.policy_version)

    # 6. Allow-list evaluation (RBAC + ABAC + Document-level ACL).
    if record.classification_level == "public":
        return AccessDecision(True, "public_same_tenant", record.document_id, principal.policy_version)

    if record.owner_id and record.owner_id == principal.user_id:
        return AccessDecision(True, "owner_grant", record.document_id, principal.policy_version)

    if principal.user_id in record.allowed_user_ids:
        return AccessDecision(True, "user_acl_grant", record.document_id, principal.policy_version)

    if principal.groups & record.allowed_group_ids:
        return AccessDecision(True, "group_acl_grant", record.document_id, principal.policy_version)

    if principal.roles & record.allowed_roles:
        # For confidential/restricted docs, role grants must still have passed clearance check above.
        return AccessDecision(True, "role_acl_grant", record.document_id, principal.policy_version)

    if "*" in record.allowed_roles and not principal.is_external:
        return AccessDecision(True, "all_employee_grant", record.document_id, principal.policy_version)

    return AccessDecision(False, "no_matching_grant", record.document_id, principal.policy_version)


def compute_authorized_doc_ids(
    principal: PrincipalContext | None,
    records: Iterable[DocumentAccessRecord],
    *,
    as_of: datetime | None = None,
    include_expired: bool = False,
    include_superseded: bool = True,
    enforce_effective_window: bool = False,
) -> tuple[set[str], dict[str, int]]:
    """Return authorized document IDs and internal denial reason counts.

    IMPORTANT: Never expose denial reason counts to ordinary users in API responses,
    because counts could leak the existence of restricted/cross-tenant documents.
    """
    authorized: set[str] = set()
    denial_reasons: dict[str, int] = {}
    for rec in records:
        decision = evaluate_document_access(
            principal,
            rec,
            as_of=as_of,
            include_expired=include_expired,
            include_superseded=include_superseded,
            enforce_effective_window=enforce_effective_window,
        )
        if decision.allowed:
            authorized.add(rec.document_id)
        else:
            denial_reasons[decision.reason_code] = denial_reasons.get(decision.reason_code, 0) + 1
    return authorized, denial_reasons


def compute_scope_fingerprint(
    principal: PrincipalContext,
    authorized_doc_ids: set[str],
    doc_versions: dict[str, int] | None = None,
) -> str:
    """Create a deterministic SHA-256 fingerprint of the authorized access scope."""
    sorted_ids = sorted(authorized_doc_ids)
    ver_pairs = [
        f"{did}:{doc_versions.get(did, 1) if doc_versions else 1}"
        for did in sorted_ids
    ]
    payload = {
        "tenant_id": principal.tenant_id,
        "user_id": principal.user_id,
        "roles": sorted(principal.roles),
        "groups": sorted(principal.groups),
        "clearance": principal.clearance_level,
        "policy_version": principal.policy_version,
        "scope": ver_pairs,
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:24]
