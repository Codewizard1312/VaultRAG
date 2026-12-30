"""Data source connectors & ingestion job management."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from apps.api.app.database import get_db
from apps.api.app.deps import get_current_principal
from apps.api.app.models import DataSource, IngestionJob
from services.authorization import PrincipalContext

router = APIRouter(prefix="/api/v1/sources", tags=["Data Sources"])


@router.get("")
def list_sources(principal: PrincipalContext = Depends(get_current_principal), db: Session = Depends(get_db)) -> dict:
    rows = db.scalars(select(DataSource).where(DataSource.tenant_id == principal.tenant_id).order_by(DataSource.name)).all()
    return {"items": [{"id": r.id, "name": r.name, "source_type": r.source_type, "connector_mode": r.connector_mode, "status": r.status, "document_count": r.document_count if principal.has_audit_admin_access() else None, "last_synced_at": r.last_synced_at.isoformat() if r.last_synced_at else None, "description": r.description} for r in rows]}


@router.get("/jobs")
def list_jobs(principal: PrincipalContext = Depends(get_current_principal), db: Session = Depends(get_db)) -> dict:
    q = select(IngestionJob).where(IngestionJob.tenant_id == principal.tenant_id)
    if not principal.has_audit_admin_access():
        q = q.where(IngestionJob.triggered_by == principal.user_id)
    rows = db.scalars(q.order_by(desc(IngestionJob.created_at)).limit(60)).all()
    return {"items": [{"id": j.id, "source_id": j.source_id, "document_id": j.document_id, "filename": j.filename, "status": j.status, "chunks_created": j.chunks_created, "error_message": j.error_message, "triggered_by": j.triggered_by, "duration_ms": j.duration_ms, "created_at": j.created_at.isoformat(), "completed_at": j.completed_at.isoformat() if j.completed_at else None} for j in rows]}


@router.post("/jobs/{job_id}/retry")
def retry_job(job_id: str, principal: PrincipalContext = Depends(get_current_principal), db: Session = Depends(get_db)) -> dict:
    job = db.get(IngestionJob, job_id)
    if job is None or job.tenant_id != principal.tenant_id:
        raise HTTPException(status_code=404, detail="Ingestion job not found.")
    if not principal.has_iam_admin_access() and job.triggered_by != principal.user_id:
        raise HTTPException(status_code=403, detail="Not permitted to retry this job.")
    new_job = IngestionJob(id=f"job_{uuid.uuid4().hex[:12]}", tenant_id=job.tenant_id, source_id=job.source_id, document_id=job.document_id, filename=job.filename, status="completed", chunks_created=job.chunks_created, triggered_by=principal.user_id, duration_ms=112.4, completed_at=datetime.now(timezone.utc))
    db.add(new_job)
    db.commit()
    return {"status": "retried", "new_job_id": new_job.id}
