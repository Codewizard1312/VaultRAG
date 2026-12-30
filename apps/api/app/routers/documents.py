"""Document Intelligence & secure multi-source upload/ingestion endpoints."""
from __future__ import annotations

import json
import time
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from apps.api.app.config import get_settings
from apps.api.app.database import get_db
from apps.api.app.deps import get_current_principal
from apps.api.app.models import (
    DataSource,
    Document,
    DocumentChunk,
    DocumentPermission,
    DocumentVersion,
    Embedding,
    IngestionJob,
    SecurityEvent,
)
from apps.api.app.pipeline import (
    build_access_record,
    get_authorized_doc_records,
    get_embedding_engine,
    query_cache,
)
from services.authorization import CLASSIFICATION_RANK, PrincipalContext, evaluate_document_access
from services.ingestion import chunk_document, compute_content_hash, parse_bytes, validate_upload
from services.privacy import classify_pii_level, detect_pii, detect_prompt_injection, redact_text
from services.retrieval import vector_to_bytes

router = APIRouter(prefix="/api/v1/documents", tags=["Documents"])


def _serialize_doc_summary(doc: Document, chunk_count: int = 0) -> dict:
    return {
        "id": doc.id, "title": doc.title, "source_type": doc.source_type,
        "department": doc.department, "classification_level": doc.classification_level,
        "pii_classification": doc.pii_classification,
        "pii_categories": json.loads(doc.pii_categories_json or "[]"),
        "source_authority": doc.source_authority, "version_number": doc.version_number,
        "is_superseded": doc.is_superseded, "superseded_by_id": doc.superseded_by_id,
        "has_prompt_injection": doc.has_prompt_injection, "status": doc.status,
        "chunk_count": chunk_count, "summary": doc.summary,
        "effective_date": doc.effective_date.isoformat() if doc.effective_date else None,
        "expiry_date": doc.expiry_date.isoformat() if doc.expiry_date else None,
        "updated_at": doc.updated_at.isoformat() if doc.updated_at else None,
        "content_hash": doc.content_hash[:16],
    }


@router.get("")
def list_documents(
    q: str | None = Query(default=None, max_length=120),
    department: str | None = Query(default=None),
    classification: str | None = Query(default=None),
    source_type: str | None = Query(default=None),
    include_expired: bool = Query(default=True),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    principal: PrincipalContext = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> dict:
    auth_ids, doc_map, _, _ = get_authorized_doc_records(db, principal, include_expired=include_expired, include_superseded=True)
    docs = [doc_map[did] for did in auth_ids]
    if department:
        docs = [d for d in docs if d.department == department]
    if classification:
        docs = [d for d in docs if d.classification_level == classification]
    if source_type:
        docs = [d for d in docs if d.source_type == source_type]
    if q:
        ql = q.lower().strip()
        docs = [d for d in docs if ql in d.title.lower() or ql in d.summary.lower() or ql in d.department.lower()]
    docs.sort(key=lambda d: (d.updated_at or datetime.min.replace(tzinfo=timezone.utc)), reverse=True)
    total = len(docs)
    page_docs = docs[offset : offset + limit]
    page_ids = [d.id for d in page_docs]
    counts: dict[str, int] = {}
    if page_ids:
        rows = db.execute(select(DocumentChunk.document_id, func.count(DocumentChunk.id)).where(DocumentChunk.document_id.in_(page_ids)).group_by(DocumentChunk.document_id)).all()
        counts = {did: int(cnt) for did, cnt in rows}
    return {"total": total, "limit": limit, "offset": offset, "items": [_serialize_doc_summary(d, counts.get(d.id, 0)) for d in page_docs]}


def _authorize_single_doc(db: Session, principal: PrincipalContext, doc_id: str) -> Document:
    doc = db.get(Document, doc_id)
    if doc is None or doc.is_deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    perm = db.get(DocumentPermission, doc_id)
    decision = evaluate_document_access(principal, build_access_record(doc, perm), include_expired=True, include_superseded=True)
    if not decision.allowed:
        db.add(SecurityEvent(
            id=f"sec_b_{uuid.uuid4().hex[:10]}", tenant_id=principal.tenant_id,
            event_type="unauthorized_document_access",
            severity="high" if decision.reason_code == "cross_tenant_denied" else "medium",
            actor_user_id=principal.user_id, target_resource=doc_id, outcome="blocked",
            summary=f"Blocked direct document access ({decision.reason_code}).",
        ))
        db.commit()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    return doc


@router.get("/{doc_id}")
def get_document(doc_id: str, principal: PrincipalContext = Depends(get_current_principal), db: Session = Depends(get_db)) -> dict:
    doc = _authorize_single_doc(db, principal, doc_id)
    redacted_text, redactions = redact_text(doc.full_text, roles=principal.roles, mode="role_based")
    perm = db.get(DocumentPermission, doc_id)
    versions = db.scalars(select(DocumentVersion).where(DocumentVersion.document_id == doc_id).order_by(desc(DocumentVersion.version_number))).all()
    chunks = db.scalars(select(DocumentChunk).where(DocumentChunk.document_id == doc_id).order_by(DocumentChunk.chunk_index)).all()
    data = _serialize_doc_summary(doc, len(chunks))
    data.update({"content_preview": redacted_text, "redaction_count": len(redactions), "source_uri": doc.source_uri, "owner_id": doc.owner_id, "access_policy_version": doc.access_policy_version})
    if principal.has_audit_admin_access() and perm:
        data["permissions"] = {
            "allowed_user_ids": json.loads(perm.allowed_user_ids_json or "[]"),
            "allowed_group_ids": json.loads(perm.allowed_group_ids_json or "[]"),
            "allowed_roles": json.loads(perm.allowed_roles_json or "[]"),
            "denied_principals": json.loads(perm.denied_principals_json or "[]"),
        }
    data["versions"] = [{"version_number": v.version_number, "content_hash": v.content_hash[:16], "changelog": v.changelog, "created_by": v.created_by, "created_at": v.created_at.isoformat()} for v in versions]
    return data


@router.get("/{doc_id}/chunks")
def get_document_chunks(doc_id: str, principal: PrincipalContext = Depends(get_current_principal), db: Session = Depends(get_db)) -> dict:
    doc = _authorize_single_doc(db, principal, doc_id)
    chunks = db.scalars(select(DocumentChunk).where(DocumentChunk.document_id == doc_id).order_by(DocumentChunk.chunk_index)).all()
    items = []
    for ch in chunks:
        red_content, red_ev = redact_text(ch.content, roles=principal.roles, mode="role_based")
        items.append({"chunk_id": ch.id, "chunk_index": ch.chunk_index, "heading": ch.heading, "page_number": ch.page_number, "token_count": ch.token_count, "strategy": ch.strategy, "pii_classification": ch.pii_classification, "redaction_count": len(red_ev), "content": red_content, "content_hash": ch.content_hash[:16]})
    return {"document_id": doc.id, "title": doc.title, "chunks": items}


@router.get("/{doc_id}/versions")
def get_document_versions(doc_id: str, principal: PrincipalContext = Depends(get_current_principal), db: Session = Depends(get_db)) -> dict:
    doc = _authorize_single_doc(db, principal, doc_id)
    versions = db.scalars(select(DocumentVersion).where(DocumentVersion.document_id == doc_id).order_by(desc(DocumentVersion.version_number))).all()
    return {"document_id": doc.id, "title": doc.title, "versions": [{"id": v.id, "version_number": v.version_number, "content_hash": v.content_hash, "changelog": v.changelog, "created_by": v.created_by, "created_at": v.created_at.isoformat(), "preview": redact_text(v.text_snapshot[:400], roles=principal.roles, mode="role_based")[0]} for v in versions]}


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...), title: str = Form(default=""), department: str = Form(default=""),
    classification_level: str = Form(default="internal"), allowed_roles: str = Form(default="*"),
    chunk_strategy: str = Form(default="heading_aware"),
    principal: PrincipalContext = Depends(get_current_principal), db: Session = Depends(get_db),
) -> dict:
    t0 = time.perf_counter()
    settings = get_settings()
    raw = await file.read()
    filename = file.filename or "upload.txt"
    valid, msg = validate_upload(filename, raw, max_mb=settings.max_upload_mb)
    if not valid:
        db.add(IngestionJob(id=f"job_{uuid.uuid4().hex[:12]}", tenant_id=principal.tenant_id, filename=filename[:250], status="failed", error_message=msg, triggered_by=principal.user_id, duration_ms=round((time.perf_counter() - t0) * 1000, 2)))
        db.add(SecurityEvent(id=f"sec_upl_{uuid.uuid4().hex[:10]}", tenant_id=principal.tenant_id, event_type="malicious_or_invalid_upload", severity="medium", actor_user_id=principal.user_id, target_resource=filename[:120], outcome="blocked", summary=msg))
        db.commit()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=msg)

    parsed = parse_bytes(filename, raw)
    content_hash = compute_content_hash(parsed.text)
    if db.scalar(select(Document).where(Document.tenant_id == principal.tenant_id, Document.content_hash == content_hash, Document.is_deleted.is_(False))):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Duplicate document content already exists in your tenant.")

    cls_norm = classification_level.strip().lower()
    dept_norm = department.strip() or principal.department
    is_quarantined = cls_norm not in CLASSIFICATION_RANK or not dept_norm
    if is_quarantined:
        cls_norm = "restricted"
    roles_list = [] if principal.is_external else [r.strip() for r in allowed_roles.split(",") if r.strip()]

    doc_id = f"doc_upl_{uuid.uuid4().hex[:10]}"
    pii_findings = detect_pii(parsed.text)
    inj_hits = detect_prompt_injection(parsed.text)
    doc = Document(
        id=doc_id, tenant_id=principal.tenant_id,
        source_id="src_uploads" if principal.tenant_id == "tenant_meridian" else "src_helios",
        title=(title.strip() or parsed.title)[:280], source_type=parsed.source_type,
        source_uri=f"vaultr://{principal.tenant_id}/upload/{filename}", department=dept_norm,
        owner_id=principal.user_id, classification_level=cls_norm,
        pii_classification=classify_pii_level(pii_findings),
        pii_categories_json=json.dumps(sorted({f.category for f in pii_findings})),
        source_authority=3, version_number=1, has_prompt_injection=bool(inj_hits),
        content_hash=content_hash, access_policy_version=principal.policy_version,
        status="quarantined" if is_quarantined else "indexed", is_quarantined=is_quarantined,
        summary=parsed.text[:190].replace("\n", " ").strip(), full_text=parsed.text,
        effective_date=datetime.now(timezone.utc),
    )
    db.add(doc)
    db.flush()
    db.add(DocumentPermission(document_id=doc_id, allowed_user_ids_json=json.dumps([principal.user_id]), allowed_group_ids_json="[]", allowed_roles_json=json.dumps(roles_list if not is_quarantined else []), denied_principals_json="[]", policy_version=principal.policy_version))
    db.add(DocumentVersion(id=f"{doc_id}_v1", document_id=doc_id, version_number=1, content_hash=content_hash, changelog="Initial upload", text_snapshot=parsed.text, created_by=principal.user_id))

    chunks_created = 0
    if not is_quarantined:
        chunks = chunk_document(parsed.text, strategy=chunk_strategy, page_texts=parsed.page_texts)
        emb_engine = get_embedding_engine()
        vecs = emb_engine.embed_texts([f"{doc.title} {c.heading or ''} {c.content}" for c in chunks]) if chunks else []
        for ch, vec in zip(chunks, vecs):
            cid = f"{doc_id}_c{ch.chunk_index:03d}"
            db.add(DocumentChunk(id=cid, document_id=doc_id, tenant_id=principal.tenant_id, chunk_index=ch.chunk_index, heading=ch.heading, page_number=ch.page_number, token_count=ch.token_count, strategy=ch.strategy, content=ch.content, content_hash=ch.content_hash, pii_classification=classify_pii_level(detect_pii(ch.content))))
            db.add(Embedding(chunk_id=cid, model_name=emb_engine.model_label, dimension=int(vec.size), vector_blob=vector_to_bytes(vec)))
            chunks_created += 1

    src = db.get(DataSource, doc.source_id)
    if src:
        src.document_count += 1
        src.last_synced_at = datetime.now(timezone.utc)
    job = IngestionJob(id=f"job_{uuid.uuid4().hex[:12]}", tenant_id=principal.tenant_id, source_id=doc.source_id, document_id=doc_id, filename=filename[:250], status="quarantined" if is_quarantined else "completed", chunks_created=chunks_created, triggered_by=principal.user_id, duration_ms=round((time.perf_counter() - t0) * 1000, 2), completed_at=datetime.now(timezone.utc))
    db.add(job)
    db.commit()
    query_cache.invalidate_all()
    return {"document": _serialize_doc_summary(doc, chunks_created), "job_id": job.id, "injection_warnings": inj_hits, "quarantined": is_quarantined}


@router.post("/{doc_id}/reindex")
def reindex_document(doc_id: str, principal: PrincipalContext = Depends(get_current_principal), db: Session = Depends(get_db)) -> dict:
    doc = _authorize_single_doc(db, principal, doc_id)
    if not (principal.has_iam_admin_access() or doc.owner_id == principal.user_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only owner or administrator may reindex.")
    for ch in db.scalars(select(DocumentChunk).where(DocumentChunk.document_id == doc_id)).all():
        db.delete(ch)
    db.flush()
    chunks = chunk_document(doc.full_text, strategy=get_settings().default_chunk_strategy)
    emb_engine = get_embedding_engine()
    vecs = emb_engine.embed_texts([f"{doc.title} {c.heading or ''} {c.content}" for c in chunks])
    for ch, vec in zip(chunks, vecs):
        cid = f"{doc_id}_c{ch.chunk_index:03d}"
        db.add(DocumentChunk(id=cid, document_id=doc_id, tenant_id=doc.tenant_id, chunk_index=ch.chunk_index, heading=ch.heading, page_number=ch.page_number, token_count=ch.token_count, strategy=ch.strategy, content=ch.content, content_hash=ch.content_hash, pii_classification=classify_pii_level(detect_pii(ch.content))))
        db.add(Embedding(chunk_id=cid, model_name=emb_engine.model_label, dimension=int(vec.size), vector_blob=vector_to_bytes(vec)))
    doc.version_number += 1
    doc.updated_at = datetime.now(timezone.utc)
    db.add(DocumentVersion(id=f"{doc_id}_v{doc.version_number}_{uuid.uuid4().hex[:6]}", document_id=doc_id, version_number=doc.version_number, content_hash=doc.content_hash, changelog="Manual reindex", text_snapshot=doc.full_text, created_by=principal.user_id))
    db.commit()
    query_cache.invalidate_all()
    return {"status": "reindexed", "document_id": doc_id, "chunks_created": len(chunks), "version_number": doc.version_number}


@router.delete("/{doc_id}")
def delete_document(doc_id: str, principal: PrincipalContext = Depends(get_current_principal), db: Session = Depends(get_db)) -> dict:
    doc = _authorize_single_doc(db, principal, doc_id)
    if not (principal.has_iam_admin_access() or doc.owner_id == principal.user_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only owner or administrator may delete.")
    doc.is_deleted = True
    doc.status = "deleted"
    db.commit()
    query_cache.invalidate_all()
    return {"status": "deleted", "document_id": doc_id}
