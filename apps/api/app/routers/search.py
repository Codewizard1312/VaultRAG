"""Secure search, Retrieval Playground comparison, and leak-free autocomplete."""
from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from apps.api.app.database import get_db
from apps.api.app.deps import get_current_principal
from apps.api.app.pipeline import execute_secure_retrieval, get_authorized_doc_records
from apps.api.app.security import rate_limiter
from services.authorization import PrincipalContext
from services.privacy import redact_text
from services.retrieval import RetrievalConfig

router = APIRouter(prefix="/api/v1/search", tags=["Search & Retrieval"])


class SearchRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=600)
    mode: str = Field(default="hybrid_rerank", pattern="^(bm25|vector|hybrid|hybrid_rerank)$")
    top_k: int = Field(default=8, ge=1, le=25)
    rerank_depth: int = Field(default=15, ge=5, le=40)
    department: str | None = None
    source_type: str | None = None
    include_expired: bool = False
    use_query_expansion: bool = True
    as_of_date: str | None = None


def _parse_as_of(val: str | None) -> datetime | None:
    if not val:
        return None
    try:
        return datetime.fromisoformat(val.replace("Z", "+00:00"))
    except ValueError:
        return None


def _serialize_hits(hits, principal: PrincipalContext) -> list[dict]:  # type: ignore[no-untyped-def]
    out = []
    for h in hits:
        c = h.candidate
        excerpt, _ = redact_text(c.content[:460], roles=principal.roles, mode="role_based")
        out.append({
            "chunk_id": c.chunk_id, "document_id": c.document_id, "title": c.title,
            "heading": c.heading, "source_type": c.source_type, "department": c.department,
            "classification_level": c.classification_level, "pii_classification": c.pii_classification,
            "version_number": c.version_number, "source_authority": c.source_authority,
            "is_superseded": c.is_superseded, "page_number": c.page_number,
            "bm25_score": h.bm25_score, "vector_score": h.vector_score,
            "rrf_score": h.rrf_score, "rerank_score": h.rerank_score,
            "freshness_score": h.freshness_score, "excerpt": excerpt,
        })
    return out


@router.post("")
def secure_search(payload: SearchRequest, principal: PrincipalContext = Depends(get_current_principal), db: Session = Depends(get_db)) -> dict:
    rate_limiter.check(f"search:{principal.user_id}", max_requests=120, window_seconds=60)
    cfg = RetrievalConfig(top_k=payload.top_k, rerank_depth=payload.rerank_depth, mode=payload.mode, use_query_expansion=payload.use_query_expansion, as_of=_parse_as_of(payload.as_of_date))
    hits, stages, trace_id, meta = execute_secure_retrieval(db, principal, payload.query, config=cfg, department_filter=payload.department, source_type_filter=payload.source_type, include_expired=payload.include_expired, record_audit=True)
    return {"trace_id": trace_id, "mode": payload.mode, "query": payload.query, "results": _serialize_hits(hits, principal), "trace": stages, "meta": meta}


@router.post("/compare")
def compare_strategies(payload: SearchRequest, principal: PrincipalContext = Depends(get_current_principal), db: Session = Depends(get_db)) -> dict:
    rate_limiter.check(f"cmp:{principal.user_id}", max_requests=60, window_seconds=60)
    as_of = _parse_as_of(payload.as_of_date)
    strategies = {}
    for m in ("bm25", "vector", "hybrid_rerank"):
        cfg = RetrievalConfig(top_k=payload.top_k, rerank_depth=payload.rerank_depth, mode=m, use_query_expansion=payload.use_query_expansion, as_of=as_of)
        hits, stages, trace_id, meta = execute_secure_retrieval(db, principal, payload.query, config=cfg, include_expired=payload.include_expired, record_audit=False)
        strategies[m] = {"trace_id": trace_id, "latency_ms": meta["latency_ms"], "results": _serialize_hits(hits, principal), "trace": stages}
    return {"query": payload.query, "note": "All strategies execute strictly inside your pre-authorized chunk scope.", "strategies": strategies}


@router.get("/autocomplete")
def autocomplete(q: str = Query(..., min_length=1, max_length=80), principal: PrincipalContext = Depends(get_current_principal), db: Session = Depends(get_db)) -> dict:
    auth_ids, doc_map, _, _ = get_authorized_doc_records(db, principal, include_expired=False, include_superseded=False)
    ql = q.lower().strip()
    matches = [{"document_id": did, "title": doc_map[did].title, "department": doc_map[did].department} for did in sorted(auth_ids) if ql in doc_map[did].title.lower()][:8]
    return {"suggestions": matches}
