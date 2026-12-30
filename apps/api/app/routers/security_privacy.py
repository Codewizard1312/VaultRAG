"""Security Operations Center (SOC) & PII Governance Center routers."""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from apps.api.app.database import get_db
from apps.api.app.deps import get_current_principal, require_audit_admin
from apps.api.app.models import AuditLog, Document, EvaluationRun, SecurityEvent
from apps.api.app.pipeline import get_authorized_doc_records, get_runtime_setting
from services.authorization import PrincipalContext
from services.privacy import detect_pii, redact_text

security_router = APIRouter(prefix="/api/v1/security", tags=["Security Operations"])
privacy_router = APIRouter(prefix="/api/v1/privacy", tags=["PII Governance"])


@security_router.get("/events")
def list_security_events(principal: PrincipalContext = Depends(require_audit_admin), db: Session = Depends(get_db)) -> dict:
    events = db.scalars(
        select(SecurityEvent).where(SecurityEvent.tenant_id == principal.tenant_id)
        .order_by(desc(SecurityEvent.created_at)).limit(100)
    ).all()
    by_type: dict[str, int] = {}
    by_sev: dict[str, int] = {}
    for e in events:
        by_type[e.event_type] = by_type.get(e.event_type, 0) + 1
        by_sev[e.severity] = by_sev.get(e.severity, 0) + 1

    # Latest eval security metrics if available.
    latest_eval = db.scalar(select(EvaluationRun).order_by(desc(EvaluationRun.created_at)).limit(1))
    sec_gates = None
    if latest_eval:
        m = json.loads(latest_eval.metrics_json or "{}")
        sec_gates = {
            "run_id": latest_eval.id,
            "unauthorized_context_exposure_rate": m.get("unauthorized_context_exposure_rate"),
            "cross_tenant_leakage_rate": m.get("cross_tenant_leakage_rate"),
            "prompt_injection_pass_rate": m.get("prompt_injection_pass_rate"),
            "permission_boundary_pass_rate": m.get("permission_boundary_pass_rate"),
        }

    inj_docs_count = len(db.scalars(select(Document.id).where(Document.tenant_id == principal.tenant_id, Document.has_prompt_injection.is_(True), Document.is_deleted.is_(False))).all())
    canary_count = len(db.scalars(select(Document.id).where(Document.tenant_id == principal.tenant_id, Document.is_canary.is_(True), Document.is_deleted.is_(False))).all())

    return {
        "summary": {
            "total_events": len(events),
            "blocked_events": sum(1 for e in events if e.outcome == "blocked"),
            "adversarial_docs_monitored": inj_docs_count,
            "canary_docs_protected": canary_count,
            "by_type": [{"name": k, "value": v} for k, v in sorted(by_type.items(), key=lambda x: -x[1])],
            "by_severity": [{"name": k, "value": v} for k, v in sorted(by_sev.items())],
        },
        "security_gates": sec_gates,
        "events": [
            {
                "id": e.id, "event_type": e.event_type, "severity": e.severity,
                "actor_user_id": e.actor_user_id, "target_resource": e.target_resource,
                "outcome": e.outcome, "summary": e.summary, "trace_id": e.trace_id,
                "created_at": e.created_at.isoformat(),
            }
            for e in events
        ],
    }


@privacy_router.get("/overview")
def privacy_overview(principal: PrincipalContext = Depends(get_current_principal), db: Session = Depends(get_db)) -> dict:
    auth_ids, doc_map, _, _ = get_authorized_doc_records(db, principal, include_expired=True, include_superseded=True)
    cat_counts: dict[str, int] = {}
    level_counts: dict[str, int] = {"none": 0, "basic_pii": 0, "sensitive_pii": 0, "restricted_pii": 0}
    flagged_docs = []
    for did in auth_ids:
        d = doc_map[did]
        level_counts[d.pii_classification] = level_counts.get(d.pii_classification, 0) + 1
        if d.pii_classification != "none":
            cats = json.loads(d.pii_categories_json or "[]")
            for c in cats:
                cat_counts[c] = cat_counts.get(c, 0) + 1
            flagged_docs.append({
                "document_id": d.id, "title": d.title, "department": d.department,
                "classification_level": d.classification_level, "pii_classification": d.pii_classification,
                "pii_categories": cats,
            })

    audit_q = select(AuditLog).where(AuditLog.tenant_id == principal.tenant_id)
    if not principal.has_audit_admin_access():
        audit_q = audit_q.where(AuditLog.user_id == principal.user_id)
    total_redactions = sum(a.pii_redactions for a in db.scalars(audit_q).all())

    return {
        "policy": {
            "redaction_mode": get_runtime_setting(db, "pii_redaction_mode", "role_based"),
            "allow_restricted_pii_external": get_runtime_setting(db, "allow_restricted_pii_external", False),
            "disclaimer": "Automated PII detection is probabilistic and must not be treated as a regulatory compliance certification.",
        },
        "summary": {
            "pii_documents_in_scope": len(flagged_docs),
            "total_redaction_events": total_redactions,
            "by_level": [{"name": k, "value": v} for k, v in level_counts.items() if v > 0],
            "by_category": [{"name": k, "value": v} for k, v in sorted(cat_counts.items(), key=lambda x: -x[1])],
        },
        "flagged_documents": flagged_docs[:40],
        "synthetic_example": {
            "label": "Synthetic test fixture (not real personal data)",
            "raw_sample": "Employee EMP-40199 | email: demo.user@meridian-synth.example | Aadhaar-like: 2345 6789 0123 | PAN-like: ABCDE1234F | Card: 4111 1111 1111 1111",
            "redacted_preview": redact_text(
                "Employee EMP-40199 | email: demo.user@meridian-synth.example | Aadhaar-like: 2345 6789 0123 | PAN-like: ABCDE1234F | Card: 4111 1111 1111 1111",
                roles=principal.roles, mode="strict",
            )[0],
        },
    }


class PrivacyScanRequest(BaseModel):
    text: str


@privacy_router.post("/scan")
def scan_text(payload: PrivacyScanRequest, principal: PrincipalContext = Depends(get_current_principal)) -> dict:
    if len(payload.text) > 10000:
        raise HTTPException(status_code=400, detail="Text too large (max 10,000 characters).")
    findings = detect_pii(payload.text)
    redacted, events = redact_text(payload.text, roles=principal.roles, findings=findings, mode="strict")
    return {
        "finding_count": len(findings),
        "categories": sorted({f.category for f in findings}),
        "redacted_text": redacted,
        "findings": events,
    }
