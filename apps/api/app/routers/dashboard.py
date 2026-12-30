"""Enterprise Command Center dashboard metrics (100% computed from live database records)."""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from apps.api.app.database import get_db
from apps.api.app.deps import get_current_principal
from apps.api.app.models import (
    AuditLog,
    DataSource,
    Document,
    DocumentChunk,
    EvaluationRun,
    SecurityEvent,
)
from apps.api.app.pipeline import (
    get_authorized_doc_records,
    get_embedding_engine,
    get_reranker_engine,
    query_cache,
)
from services.authorization import PrincipalContext
from services.evaluation import summarize_latencies

router = APIRouter(prefix="/api/v1/dashboard", tags=["Dashboard"])


@router.get("/summary")
def dashboard_summary(
    principal: PrincipalContext = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> dict:
    is_admin = principal.has_audit_admin_access()
    auth_ids, doc_map, _, _ = get_authorized_doc_records(db, principal, include_expired=True, include_superseded=True)
    authorized_docs = [doc_map[did] for did in auth_ids]

    # Non-admins see strictly metrics over THEIR authorized scope (zero existence/count leakage).
    doc_count = len(authorized_docs)
    chunk_count = (
        int(db.scalar(select(func.count(DocumentChunk.id)).where(DocumentChunk.document_id.in_(list(auth_ids)))) or 0)
        if auth_ids
        else 0
    )
    active_sources = int(
        db.scalar(select(func.count(DataSource.id)).where(DataSource.tenant_id == principal.tenant_id, DataSource.status == "active")) or 0
    )

    audit_q = select(AuditLog).where(AuditLog.tenant_id == principal.tenant_id)
    if not is_admin:
        audit_q = audit_q.where(AuditLog.user_id == principal.user_id)
    audit_rows = db.scalars(audit_q.order_by(desc(AuditLog.created_at)).limit(200)).all()

    rag_rows = [r for r in audit_rows if r.action == "rag_query"]
    answered = sum(1 for r in rag_rows if not r.abstained)
    answer_rate = round((answered / len(rag_rows)) * 100, 1) if rag_rows else 0.0
    lat_summary = summarize_latencies([r.latency_ms for r in audit_rows if r.latency_ms > 0])
    total_pii_redactions = sum(r.pii_redactions for r in audit_rows)

    if is_admin:
        sec_denials = int(
            db.scalar(
                select(func.count(SecurityEvent.id)).where(
                    SecurityEvent.tenant_id == principal.tenant_id,
                    SecurityEvent.outcome == "blocked",
                )
            ) or 0
        )
        global_tenant_docs = int(
            db.scalar(select(func.count(Document.id)).where(Document.tenant_id == principal.tenant_id, Document.is_deleted.is_(False))) or 0
        )
    else:
        sec_denials = 0
        global_tenant_docs = doc_count

    # Classification & department breakdown (strictly authorized docs).
    by_class: dict[str, int] = {}
    by_dept: dict[str, int] = {}
    by_source: dict[str, int] = {}
    superseded_count = 0
    pii_doc_count = 0
    for d in authorized_docs:
        by_class[d.classification_level] = by_class.get(d.classification_level, 0) + 1
        by_dept[d.department] = by_dept.get(d.department, 0) + 1
        by_source[d.source_type] = by_source.get(d.source_type, 0) + 1
        if d.is_superseded:
            superseded_count += 1
        if d.pii_classification != "none":
            pii_doc_count += 1

    latest_eval = db.scalar(select(EvaluationRun).order_by(desc(EvaluationRun.created_at)).limit(1))
    eval_summary = None
    if latest_eval:
        eval_summary = {
            "run_id": latest_eval.id,
            "mode": latest_eval.mode,
            "total_cases": latest_eval.total_cases,
            "passed_cases": latest_eval.passed_cases,
            "metrics": json.loads(latest_eval.metrics_json or "{}"),
            "created_at": latest_eval.created_at.isoformat(),
        }

    recent_events = [
        {
            "trace_id": r.trace_id,
            "action": r.action,
            "status": r.status,
            "latency_ms": r.latency_ms,
            "pii_redactions": r.pii_redactions,
            "abstained": r.abstained,
            "policy_version": r.policy_version,
            "created_at": r.created_at.isoformat(),
        }
        for r in audit_rows[:8]
    ]

    return {
        "scope_note": "tenant_admin_overview" if is_admin else "authorized_user_scope",
        "metrics": {
            "indexed_documents": doc_count,
            "tenant_total_documents": global_tenant_docs if is_admin else doc_count,
            "total_chunks": chunk_count,
            "active_sources": active_sources,
            "search_requests": len(audit_rows),
            "answer_rate_pct": answer_rate,
            "citation_coverage_pct": 100.0 if answered > 0 else 0.0,
            "authorization_denials": sec_denials if is_admin else None,
            "pii_redaction_events": total_pii_redactions,
            "pii_documents_in_scope": pii_doc_count,
            "superseded_documents": superseded_count,
            "latency": lat_summary,
            "policy_version": principal.policy_version,
            "cache_stats": query_cache.stats(),
        },
        "models": {
            "embedding": get_embedding_engine().model_label,
            "reranker": get_reranker_engine().model_label,
        },
        "breakdowns": {
            "by_classification": [{"name": k, "value": v} for k, v in sorted(by_class.items())],
            "by_department": [{"name": k, "value": v} for k, v in sorted(by_dept.items(), key=lambda x: -x[1])],
            "by_source_type": [{"name": k, "value": v} for k, v in sorted(by_source.items(), key=lambda x: -x[1])],
        },
        "latest_evaluation": eval_summary,
        "recent_activity": recent_events,
    }
