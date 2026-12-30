"""Knowledge Freshness, Version Lineage, Conflict Pairs, Audit Logs, and Admin Settings."""
from __future__ import annotations

import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from apps.api.app.config import get_settings
from apps.api.app.database import get_db
from apps.api.app.deps import get_current_principal, require_audit_admin, require_iam_admin
from apps.api.app.models import AuditLog, PolicyVersion, SystemSetting
from apps.api.app.pipeline import get_authorized_doc_records, query_cache
from services.authorization import PrincipalContext

freshness_router = APIRouter(prefix="/api/v1/freshness", tags=["Freshness & Conflicts"])
audit_router = APIRouter(prefix="/api/v1/audit", tags=["Observability & Audit"])
admin_router = APIRouter(prefix="/api/v1/admin", tags=["Administration"])


@freshness_router.get("/overview")
def freshness_overview(principal: PrincipalContext = Depends(get_current_principal), db: Session = Depends(get_db)) -> dict:
    auth_ids, doc_map, _, _ = get_authorized_doc_records(db, principal, include_expired=True, include_superseded=True)
    now = datetime.now(timezone.utc)
    expired_docs = []
    superseded_docs = []
    conflict_groups: dict[str, list] = {}

    for did in auth_ids:
        d = doc_map[did]
        exp = d.expiry_date
        if exp and exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        is_exp = bool(exp and exp < now)
        if is_exp:
            expired_docs.append({"id": d.id, "title": d.title, "department": d.department, "version": d.version_number, "expiry_date": exp.isoformat(), "superseded_by_id": d.superseded_by_id})
        if d.is_superseded:
            superseded_docs.append({"id": d.id, "title": d.title, "department": d.department, "version": d.version_number, "superseded_by_id": d.superseded_by_id, "authority": d.source_authority})
        if d.conflict_group:
            conflict_groups.setdefault(d.conflict_group, []).append(d)

    conflicts = []
    for cg, group_docs in sorted(conflict_groups.items()):
        if len(group_docs) < 2:
            continue
        group_docs.sort(key=lambda x: (-x.source_authority, x.is_superseded, -x.version_number))
        conflicts.append({
            "conflict_group": cg,
            "topic": group_docs[0].title.replace(" (v2 Current)", ""),
            "department": group_docs[0].department,
            "sources": [
                {
                    "id": gd.id, "title": gd.title, "source_type": gd.source_type,
                    "version_number": gd.version_number, "source_authority": gd.source_authority,
                    "is_superseded": gd.is_superseded,
                    "effective_date": gd.effective_date.isoformat() if gd.effective_date else None,
                    "expiry_date": gd.expiry_date.isoformat() if gd.expiry_date else None,
                    "excerpt": gd.full_text[:280].replace("\n", " "),
                }
                for gd in group_docs
            ],
        })

    return {
        "summary": {
            "total_authorized_docs": len(auth_ids),
            "expired_count": len(expired_docs),
            "superseded_count": len(superseded_docs),
            "conflict_groups_count": len(conflicts),
        },
        "expired_documents": expired_docs[:30],
        "superseded_documents": superseded_docs[:30],
        "conflict_groups": conflicts,
    }


@audit_router.get("/logs")
def list_audit_logs(principal: PrincipalContext = Depends(require_audit_admin), db: Session = Depends(get_db)) -> dict:
    rows = db.scalars(select(AuditLog).where(AuditLog.tenant_id == principal.tenant_id).order_by(desc(AuditLog.created_at)).limit(100)).all()
    return {
        "items": [
            {
                "id": r.id, "trace_id": r.trace_id, "user_id": r.user_id, "action": r.action,
                "status": r.status, "model_version": r.model_version, "prompt_version": r.prompt_version,
                "policy_version": r.policy_version, "latency_ms": r.latency_ms,
                "prompt_tokens": r.prompt_tokens, "completion_tokens": r.completion_tokens,
                "pii_redactions": r.pii_redactions, "abstained": r.abstained,
                "stages": json.loads(r.stages_json or "[]"), "sanitized_error": r.sanitized_error,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
    }


@audit_router.get("/policies")
def list_policy_versions(principal: PrincipalContext = Depends(require_audit_admin), db: Session = Depends(get_db)) -> dict:
    rows = db.scalars(select(PolicyVersion).order_by(desc(PolicyVersion.version)).limit(30)).all()
    return {"items": [{"version": p.version, "description": p.description, "changed_by": p.changed_by, "created_at": p.created_at.isoformat()} for p in rows]}


@admin_router.get("/settings")
def get_admin_settings(principal: PrincipalContext = Depends(require_iam_admin), db: Session = Depends(get_db)) -> dict:
    rows = db.scalars(select(SystemSetting)).all()
    settings_map = {r.key: json.loads(r.value_json) for r in rows}
    env = get_settings()
    settings_map["_runtime"] = {
        "demo_mode": env.demo_mode,
        "embedding_backend": env.embedding_backend,
        "reranker_backend": env.reranker_backend,
        "database_dialect": "sqlite" if env.database_url.startswith("sqlite") else "postgresql",
        "max_upload_mb": env.max_upload_mb,
        "cache_stats": query_cache.stats(),
    }
    return settings_map


class UpdateSettingsRequest(BaseModel):
    settings: dict


@admin_router.put("/settings")
def update_admin_settings(payload: UpdateSettingsRequest, principal: PrincipalContext = Depends(require_iam_admin), db: Session = Depends(get_db)) -> dict:
    allowed_keys = {"llm_provider", "chunk_strategy", "chunk_tokens", "chunk_overlap_tokens", "top_k", "rerank_depth", "allow_restricted_pii_external", "retention_days", "strict_fail_closed", "pii_redaction_mode"}
    for k, v in payload.settings.items():
        if k not in allowed_keys:
            continue
        row = db.get(SystemSetting, k)
        if row is None:
            db.add(SystemSetting(key=k, value_json=json.dumps(v), updated_by=principal.user_id))
        else:
            row.value_json = json.dumps(v)
            row.updated_by = principal.user_id
    db.commit()
    query_cache.invalidate_all()
    return {"status": "saved", "cache_invalidated": True}


@admin_router.post("/reset-demo")
def reset_demo(principal: PrincipalContext = Depends(require_iam_admin), db: Session = Depends(get_db)) -> dict:
    if not get_settings().demo_mode:
        raise HTTPException(status_code=403, detail="Demo reset disabled outside demo mode.")
    from apps.api.app.seed import seed_database

    summary = seed_database(db, force_reset=True)
    return {"status": "reset_complete", "summary": summary}
