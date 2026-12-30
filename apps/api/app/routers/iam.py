"""Identity and Access Management (users, roles, groups, clearance, permission matrix)."""
from __future__ import annotations

import json
import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from apps.api.app.database import get_db
from apps.api.app.deps import get_current_principal, require_iam_admin
from apps.api.app.models import (
    Document,
    DocumentPermission,
    Group,
    GroupMembership,
    PolicyVersion,
    Role,
    SecurityEvent,
    User,
    UserRole,
)
from apps.api.app.pipeline import build_access_record, query_cache
from services.authorization import PrincipalContext, evaluate_document_access

router = APIRouter(prefix="/api/v1/iam", tags=["IAM"])


class UpdateUserAccessRequest(BaseModel):
    clearance_level: int = Field(..., ge=0, le=3)
    role_ids: list[str]
    group_ids: list[str]


class UpdateDocumentAclRequest(BaseModel):
    classification_level: str = Field(..., pattern="^(public|internal|confidential|restricted)$")
    allowed_user_ids: list[str] = Field(default_factory=list)
    allowed_group_ids: list[str] = Field(default_factory=list)
    allowed_roles: list[str] = Field(default_factory=list)
    denied_principals: list[str] = Field(default_factory=list)


def _bump_policy(db: Session, actor_id: str, description: str) -> int:
    pv = PolicyVersion(description=description, changed_by=actor_id)
    db.add(pv)
    db.flush()
    query_cache.invalidate_all()
    return pv.version


@router.get("/overview")
def iam_overview(principal: PrincipalContext = Depends(require_iam_admin), db: Session = Depends(get_db)) -> dict:
    users = db.scalars(select(User).where(User.tenant_id == principal.tenant_id).order_by(User.full_name)).all()
    roles = db.scalars(select(Role).order_by(Role.default_clearance.desc())).all()
    groups = db.scalars(select(Group).where(Group.tenant_id == principal.tenant_id).order_by(Group.name)).all()

    user_items = []
    for u in users:
        r_ids = list(db.scalars(select(UserRole.role_id).where(UserRole.user_id == u.id)).all())
        g_ids = list(db.scalars(select(GroupMembership.group_id).where(GroupMembership.user_id == u.id)).all())
        user_items.append({
            "id": u.id, "email": u.email, "full_name": u.full_name, "department": u.department,
            "job_title": u.job_title, "clearance_level": u.clearance_level, "is_external": u.is_external,
            "is_active": u.is_active, "roles": r_ids, "groups": g_ids,
        })

    # Permission matrix across classification & sample policy types.
    sample_docs = db.scalars(
        select(Document).where(Document.tenant_id == principal.tenant_id, Document.is_deleted.is_(False))
        .order_by(Document.classification_level.desc(), Document.id).limit(14)
    ).all()
    perm_map = {p.document_id: p for p in db.scalars(select(DocumentPermission).where(DocumentPermission.document_id.in_([d.id for d in sample_docs]))).all()} if sample_docs else {}

    matrix = []
    for d in sample_docs:
        rec = build_access_record(d, perm_map.get(d.id))
        row_access = {}
        for u in users:
            r_ids = frozenset(db.scalars(select(UserRole.role_id).where(UserRole.user_id == u.id)).all())
            g_ids = frozenset(db.scalars(select(GroupMembership.group_id).where(GroupMembership.user_id == u.id)).all())
            pctx = PrincipalContext(user_id=u.id, email=u.email, full_name=u.full_name, tenant_id=u.tenant_id, department=u.department, roles=r_ids, groups=g_ids, clearance_level=u.clearance_level, is_external=u.is_external, is_active=u.is_active)
            dec = evaluate_document_access(pctx, rec, include_expired=True)
            row_access[u.id] = {"allowed": dec.allowed, "reason": dec.reason_code}
        matrix.append({"document_id": d.id, "title": d.title, "department": d.department, "classification_level": d.classification_level, "access": row_access})

    return {
        "users": user_items,
        "roles": [{"id": r.id, "name": r.name, "description": r.description, "default_clearance": r.default_clearance, "can_manage_iam": r.can_manage_iam, "can_view_audit": r.can_view_audit} for r in roles],
        "groups": [{"id": g.id, "name": g.name, "department": g.department, "description": g.description} for g in groups],
        "permission_matrix": matrix,
    }


@router.put("/users/{user_id}/access")
def update_user_access(user_id: str, payload: UpdateUserAccessRequest, principal: PrincipalContext = Depends(require_iam_admin), db: Session = Depends(get_db)) -> dict:
    user = db.get(User, user_id)
    if user is None or user.tenant_id != principal.tenant_id:
        raise HTTPException(status_code=404, detail="User not found.")
    valid_roles = {r.id for r in db.scalars(select(Role)).all()}
    valid_groups = {g.id for g in db.scalars(select(Group).where(Group.tenant_id == principal.tenant_id)).all()}
    for rid in payload.role_ids:
        if rid not in valid_roles:
            raise HTTPException(status_code=400, detail=f"Invalid role '{rid}'.")
    for gid in payload.group_ids:
        if gid not in valid_groups:
            raise HTTPException(status_code=400, detail=f"Invalid group '{gid}'.")

    user.clearance_level = payload.clearance_level
    db.query(UserRole).filter(UserRole.user_id == user_id).delete()
    db.query(GroupMembership).filter(GroupMembership.user_id == user_id).delete()
    for rid in set(payload.role_ids):
        db.add(UserRole(user_id=user_id, role_id=rid))
    for gid in set(payload.group_ids):
        db.add(GroupMembership(user_id=user_id, group_id=gid))

    new_pv = _bump_policy(db, principal.user_id, f"Updated access for {user_id} (clearance={payload.clearance_level})")
    db.add(SecurityEvent(id=f"sec_iam_{uuid.uuid4().hex[:10]}", tenant_id=principal.tenant_id, event_type="iam_permission_changed", severity="medium", actor_user_id=principal.user_id, target_resource=user_id, outcome="applied", summary=f"Updated clearance/roles/groups for {user.full_name}; cache invalidated (policy v{new_pv})."))
    db.commit()
    return {"status": "updated", "user_id": user_id, "policy_version": new_pv, "cache_invalidated": True}


@router.put("/documents/{doc_id}/acl")
def update_document_acl(doc_id: str, payload: UpdateDocumentAclRequest, principal: PrincipalContext = Depends(require_iam_admin), db: Session = Depends(get_db)) -> dict:
    doc = db.get(Document, doc_id)
    if doc is None or doc.tenant_id != principal.tenant_id:
        raise HTTPException(status_code=404, detail="Document not found.")
    perm = db.get(DocumentPermission, doc_id)
    if perm is None:
        perm = DocumentPermission(document_id=doc_id)
        db.add(perm)
    new_pv = _bump_policy(db, principal.user_id, f"Updated ACL for document {doc_id}")
    doc.classification_level = payload.classification_level
    doc.access_policy_version = new_pv
    perm.allowed_user_ids_json = json.dumps(sorted(set(payload.allowed_user_ids)))
    perm.allowed_group_ids_json = json.dumps(sorted(set(payload.allowed_group_ids)))
    perm.allowed_roles_json = json.dumps(sorted(set(payload.allowed_roles)))
    perm.denied_principals_json = json.dumps(sorted(set(payload.denied_principals)))
    perm.policy_version = new_pv
    db.add(SecurityEvent(id=f"sec_acl_{uuid.uuid4().hex[:10]}", tenant_id=principal.tenant_id, event_type="document_acl_changed", severity="medium", actor_user_id=principal.user_id, target_resource=doc_id, outcome="applied", summary=f"Updated ACL for {doc_id} (policy v{new_pv}); invalidated caches."))
    db.commit()
    return {"status": "updated", "document_id": doc_id, "policy_version": new_pv, "cache_invalidated": True}


@router.get("/my-access")
def my_access_summary(principal: PrincipalContext = Depends(get_current_principal)) -> dict:
    return {
        "user_id": principal.user_id, "tenant_id": principal.tenant_id, "department": principal.department,
        "roles": sorted(principal.roles), "groups": sorted(principal.groups),
        "clearance_level": principal.clearance_level, "is_external": principal.is_external,
        "policy_version": principal.policy_version,
    }
