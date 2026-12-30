"""Centralized RBAC + ABAC + Document-Level Authorization Policy Engine."""
from services.authorization.cache import AuthorizationAwareCache
from services.authorization.policy import (
    CLASSIFICATION_RANK,
    AccessDecision,
    DocumentAccessRecord,
    PrincipalContext,
    compute_authorized_doc_ids,
    compute_scope_fingerprint,
    evaluate_document_access,
    validate_permission_metadata,
)

__all__ = [
    "CLASSIFICATION_RANK",
    "AccessDecision",
    "AuthorizationAwareCache",
    "DocumentAccessRecord",
    "PrincipalContext",
    "compute_authorized_doc_ids",
    "compute_scope_fingerprint",
    "evaluate_document_access",
    "validate_permission_metadata",
]
