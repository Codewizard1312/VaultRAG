"""Permission-aware RAG Chat, SSE streaming, conversation history, and authorized exports."""
from __future__ import annotations

import asyncio
import json
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import PlainTextResponse, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from apps.api.app.database import get_db
from apps.api.app.deps import get_current_principal
from apps.api.app.models import Citation, Conversation, Document, DocumentPermission, Message
from apps.api.app.pipeline import build_access_record, execute_rag_query
from apps.api.app.security import rate_limiter
from services.authorization import PrincipalContext, evaluate_document_access
from services.privacy import redact_text

router = APIRouter(prefix="/api/v1", tags=["Knowledge Assistant"])


class ChatRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=1000)
    conversation_id: str | None = None
    mode: str = Field(default="hybrid_rerank", pattern="^(bm25|vector|hybrid|hybrid_rerank)$")
    top_k: int = Field(default=8, ge=1, le=20)
    include_expired: bool = False
    as_of_date: str | None = None


def _parse_as_of(val: str | None) -> datetime | None:
    if not val:
        return None
    try:
        return datetime.fromisoformat(val.replace("Z", "+00:00"))
    except ValueError:
        return None


def _serialize_generation(gen, stages, trace_id, meta, conv_id: str) -> dict:  # type: ignore[no-untyped-def]
    return {
        "conversation_id": conv_id, "trace_id": trace_id, "answer": gen.answer,
        "citations": [{
            "citation_id": c.citation_id, "chunk_id": c.chunk_id, "document_id": c.document_id,
            "title": c.title, "version_number": c.version_number, "source_type": c.source_type,
            "department": c.department, "classification_level": c.classification_level,
            "pii_classification": c.pii_classification, "source_authority": c.source_authority,
            "updated_at": c.updated_at, "effective_date": c.effective_date, "expiry_date": c.expiry_date,
            "is_superseded": c.is_superseded, "is_expired": c.is_expired, "page_number": c.page_number,
            "excerpt": c.excerpt, "score": c.score, "prompt_injection_flagged": c.prompt_injection_flagged,
        } for c in gen.citations],
        "valid_citation_ids": gen.valid_citation_ids, "evidence_sufficiency": gen.evidence_sufficiency,
        "evidence_score": gen.evidence_score, "abstained": gen.abstained,
        "conflict": {"has_conflict": gen.conflict_report.has_conflict, "status": gen.conflict_report.status, "summary": gen.conflict_report.summary, "pairs": gen.conflict_report.pairs},
        "freshness_status": gen.freshness_status, "provider_used": gen.provider_used,
        "model_used": gen.model_used, "redaction_events": len(gen.redaction_events),
        "injection_flags": gen.injection_flags, "blocked_external_llm": gen.blocked_external_llm,
        "token_usage_estimate": gen.token_usage_estimate, "trace": stages, "meta": meta,
    }


def _persist_turn(db: Session, principal: PrincipalContext, conv_id: str | None, query: str, gen, trace_id: str) -> str:  # type: ignore[no-untyped-def]
    if conv_id:
        conv = db.get(Conversation, conv_id)
        if conv is None or conv.user_id != principal.user_id or conv.tenant_id != principal.tenant_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
    else:
        conv = Conversation(id=f"conv_{uuid.uuid4().hex[:12]}", tenant_id=principal.tenant_id, user_id=principal.user_id, title=query[:72])
        db.add(conv)
        db.flush()
    db.add(Message(id=f"msg_{uuid.uuid4().hex[:12]}", conversation_id=conv.id, role="user", content=query))
    a_msg_id = f"msg_{uuid.uuid4().hex[:12]}"
    db.add(Message(id=a_msg_id, conversation_id=conv.id, role="assistant", content=gen.answer, evidence_sufficiency=gen.evidence_sufficiency, conflict_status=gen.conflict_report.status, freshness_status=gen.freshness_status, trace_id=trace_id, metadata_json=json.dumps({"provider": gen.provider_used, "model": gen.model_used, "abstained": gen.abstained, "evidence_score": gen.evidence_score, "injection_flags": gen.injection_flags, "redactions": len(gen.redaction_events)})))
    db.flush()
    for c in gen.citations:
        db.add(Citation(id=f"cit_{uuid.uuid4().hex[:12]}", message_id=a_msg_id, citation_tag=c.citation_id, document_id=c.document_id, chunk_id=c.chunk_id, excerpt_redacted=c.excerpt[:600], score=c.score))
    conv.updated_at = datetime.now(timezone.utc)
    db.commit()
    return conv.id


@router.post("/chat")
def rag_chat(payload: ChatRequest, principal: PrincipalContext = Depends(get_current_principal), db: Session = Depends(get_db)) -> dict:
    rate_limiter.check(f"chat:{principal.user_id}", max_requests=80, window_seconds=60)
    gen, stages, trace_id, meta = execute_rag_query(db, principal, payload.query, as_of=_parse_as_of(payload.as_of_date), include_expired=payload.include_expired, mode=payload.mode, top_k=payload.top_k)
    conv_id = _persist_turn(db, principal, payload.conversation_id, payload.query, gen, trace_id)
    return _serialize_generation(gen, stages, trace_id, meta, conv_id)


@router.post("/chat/stream")
async def rag_chat_stream(payload: ChatRequest, principal: PrincipalContext = Depends(get_current_principal), db: Session = Depends(get_db)) -> StreamingResponse:
    rate_limiter.check(f"chat:{principal.user_id}", max_requests=80, window_seconds=60)
    gen, stages, trace_id, meta = execute_rag_query(db, principal, payload.query, as_of=_parse_as_of(payload.as_of_date), include_expired=payload.include_expired, mode=payload.mode, top_k=payload.top_k)
    conv_id = _persist_turn(db, principal, payload.conversation_id, payload.query, gen, trace_id)
    full_payload = _serialize_generation(gen, stages, trace_id, meta, conv_id)

    async def event_generator():
        yield f"event: meta\ndata: {json.dumps({'trace_id': trace_id, 'conversation_id': conv_id, 'trace': stages})}\n\n"
        words = gen.answer.split(" ")
        for i in range(0, len(words), 5):
            piece = " ".join(words[i : i + 5]) + (" " if i + 5 < len(words) else "")
            yield f"event: delta\ndata: {json.dumps({'text': piece})}\n\n"
            await asyncio.sleep(0.015)
        yield f"event: done\ndata: {json.dumps(full_payload)}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/conversations")
def list_conversations(principal: PrincipalContext = Depends(get_current_principal), db: Session = Depends(get_db)) -> dict:
    rows = db.scalars(select(Conversation).where(Conversation.user_id == principal.user_id, Conversation.tenant_id == principal.tenant_id).order_by(desc(Conversation.updated_at)).limit(40)).all()
    return {"items": [{"id": c.id, "title": c.title, "created_at": c.created_at.isoformat(), "updated_at": c.updated_at.isoformat()} for c in rows]}


@router.get("/conversations/{conv_id}")
def get_conversation(conv_id: str, principal: PrincipalContext = Depends(get_current_principal), db: Session = Depends(get_db)) -> dict:
    conv = db.get(Conversation, conv_id)
    if conv is None or conv.user_id != principal.user_id or conv.tenant_id != principal.tenant_id:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    msgs = db.scalars(select(Message).where(Message.conversation_id == conv_id).order_by(Message.created_at)).all()
    out_msgs = []
    for m in msgs:
        cits_raw = db.scalars(select(Citation).where(Citation.message_id == m.id)).all()
        valid_cits = []
        for cit in cits_raw:
            doc = db.get(Document, cit.document_id)
            perm = db.get(DocumentPermission, cit.document_id)
            if doc and evaluate_document_access(principal, build_access_record(doc, perm), include_expired=True).allowed:
                valid_cits.append({"citation_id": cit.citation_tag, "document_id": cit.document_id, "title": doc.title, "chunk_id": cit.chunk_id, "excerpt": redact_text(cit.excerpt_redacted, roles=principal.roles, mode="role_based")[0], "score": cit.score})
        content_out = "[Historical answer hidden because underlying source permissions were revoked.]" if (m.role == "assistant" and cits_raw and not valid_cits) else m.content
        out_msgs.append({"id": m.id, "role": m.role, "content": content_out, "evidence_sufficiency": m.evidence_sufficiency, "conflict_status": m.conflict_status, "freshness_status": m.freshness_status, "trace_id": m.trace_id, "citations": valid_cits, "created_at": m.created_at.isoformat()})
    return {"id": conv.id, "title": conv.title, "messages": out_msgs}


@router.get("/conversations/{conv_id}/export")
def export_conversation(conv_id: str, fmt: str = Query(default="md", pattern="^(md|json)$"), principal: PrincipalContext = Depends(get_current_principal), db: Session = Depends(get_db)):
    data = get_conversation(conv_id, principal, db)
    if fmt == "json":
        return data
    lines = [f"# VaultRAG Authorized Export: {data['title']}", ""]
    for m in data["messages"]:
        lines.extend([f"## {m['role'].title()}", m["content"]])
        if m["citations"]:
            lines.append("\n**Authorized Citations:**")
            for c in m["citations"]:
                lines.append(f"- [{c['citation_id']}] {c['title']} (`{c['document_id']}`)")
        lines.append("")
    return PlainTextResponse("\n".join(lines), media_type="text/markdown")
