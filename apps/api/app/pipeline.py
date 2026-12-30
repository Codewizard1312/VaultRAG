"""Central VaultRAG execution pipeline coordinating auth -> pre-filtered retrieval -> RAG -> audit."""
from __future__ import annotations

import json
import time
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from apps.api.app.config import get_settings
from apps.api.app.models import (
    AuditLog,
    Document,
    DocumentChunk,
    DocumentPermission,
    Embedding,
    SecurityEvent,
    SystemSetting,
)
from services.authorization import (
    AuthorizationAwareCache,
    DocumentAccessRecord,
    PrincipalContext,
    compute_authorized_doc_ids,
    compute_scope_fingerprint,
    evaluate_document_access,
)
from services.generation import GenerationResult, answer_with_evidence
from services.reranking import RerankerEngine
from services.retrieval import (
    AuthorizedChunkCandidate,
    EmbeddingEngine,
    RetrievalConfig,
    RetrievalHit,
    RetrievalStageTelemetry,
    bm25_search_authorized,
    bytes_to_vector,
    deduplicate_hits,
    expand_query,
    normalize_query,
    reciprocal_rank_fusion,
    vector_search_authorized,
)

# Shared singleton runtime components (lazy-loaded & reused across requests).
_embedding_engine: EmbeddingEngine | None = None
_reranker_engine: RerankerEngine | None = None
query_cache = AuthorizationAwareCache(max_entries=256, ttl_seconds=120)


def get_embedding_engine() -> EmbeddingEngine:
    global _embedding_engine
    if _embedding_engine is None:
        settings = get_settings()
        _embedding_engine = EmbeddingEngine(
            backend=settings.embedding_backend,
            model_name=settings.embedding_model_name,
            dim=settings.embedding_dim,
            state_path=settings.embedding_state_path,
        )
        _embedding_engine.load(settings.embedding_state_path)
    return _embedding_engine


def get_reranker_engine() -> RerankerEngine:
    global _reranker_engine
    if _reranker_engine is None:
        settings = get_settings()
        _reranker_engine = RerankerEngine(
            backend=settings.reranker_backend,
            model_name=settings.reranker_model_name,
        )
    return _reranker_engine


def reset_runtime_engines() -> None:
    global _embedding_engine, _reranker_engine
    _embedding_engine = None
    _reranker_engine = None
    query_cache.invalidate_all()


def get_runtime_setting(db: Session, key: str, default: Any) -> Any:
    row = db.get(SystemSetting, key)
    if not row:
        return default
    try:
        return json.loads(row.value_json)
    except Exception:
        return default


def _parse_json_set(raw: str | None) -> frozenset[str]:
    if not raw:
        return frozenset()
    try:
        data = json.loads(raw)
        if isinstance(data, list):
            return frozenset(str(x) for x in data if x)
    except Exception:
        pass
    return frozenset()


def build_access_record(doc: Document, perm: DocumentPermission | None) -> DocumentAccessRecord:
    return DocumentAccessRecord(
        document_id=doc.id,
        tenant_id=doc.tenant_id,
        department=doc.department,
        owner_id=doc.owner_id,
        classification_level=doc.classification_level,
        allowed_user_ids=_parse_json_set(perm.allowed_user_ids_json) if perm else frozenset(),
        allowed_group_ids=_parse_json_set(perm.allowed_group_ids_json) if perm else frozenset(),
        allowed_roles=_parse_json_set(perm.allowed_roles_json) if perm else frozenset(),
        denied_principals=_parse_json_set(perm.denied_principals_json) if perm else frozenset(),
        effective_date=doc.effective_date,
        expiry_date=doc.expiry_date,
        is_deleted=doc.is_deleted,
        is_quarantined=doc.is_quarantined,
        is_superseded=doc.is_superseded,
        status=doc.status,
        access_policy_version=perm.policy_version if perm else doc.access_policy_version,
        version_number=doc.version_number,
        pii_classification=doc.pii_classification,
    )


def get_authorized_doc_records(
    db: Session,
    principal: PrincipalContext,
    *,
    as_of: datetime | None = None,
    include_expired: bool = False,
    include_superseded: bool = True,
) -> tuple[set[str], dict[str, Document], dict[str, DocumentAccessRecord], dict[str, int]]:
    """Compute strictly authorized documents scoped by tenant at the DB query level first."""
    docs = db.scalars(
        select(Document).where(
            Document.tenant_id == principal.tenant_id,
            Document.is_deleted.is_(False),
            Document.status != "deleted",
        )
    ).all()
    doc_ids = [d.id for d in docs]
    perms_rows = (
        db.scalars(select(DocumentPermission).where(DocumentPermission.document_id.in_(doc_ids))).all()
        if doc_ids
        else []
    )
    perms_map = {p.document_id: p for p in perms_rows}
    doc_map = {d.id: d for d in docs}
    rec_map = {d.id: build_access_record(d, perms_map.get(d.id)) for d in docs}
    auth_ids, denial_reasons = compute_authorized_doc_ids(
        principal,
        rec_map.values(),
        as_of=as_of,
        include_expired=include_expired,
        include_superseded=include_superseded,
    )
    return auth_ids, doc_map, rec_map, denial_reasons


def load_authorized_chunk_candidates(
    db: Session,
    authorized_doc_ids: set[str],
    doc_map: dict[str, Document],
    *,
    department_filter: str | None = None,
    source_type_filter: str | None = None,
) -> list[AuthorizedChunkCandidate]:
    """Load ONLY chunks belonging to pre-authorized document IDs (never loads unauthorized rows)."""
    if not authorized_doc_ids:
        return []
    filtered_ids = []
    for did in authorized_doc_ids:
        doc = doc_map[did]
        if department_filter and doc.department != department_filter:
            continue
        if source_type_filter and doc.source_type != source_type_filter:
            continue
        filtered_ids.append(did)
    if not filtered_ids:
        return []

    chunks = db.scalars(
        select(DocumentChunk).where(DocumentChunk.document_id.in_(filtered_ids))
    ).all()
    chunk_ids = [c.id for c in chunks]
    emb_rows = (
        db.scalars(select(Embedding).where(Embedding.chunk_id.in_(chunk_ids))).all()
        if chunk_ids
        else []
    )
    emb_map = {e.chunk_id: bytes_to_vector(e.vector_blob, e.dimension) for e in emb_rows}

    candidates: list[AuthorizedChunkCandidate] = []
    for ch in chunks:
        doc = doc_map[ch.document_id]
        candidates.append(
            AuthorizedChunkCandidate(
                chunk_id=ch.id,
                document_id=doc.id,
                title=doc.title,
                content=ch.content,
                heading=ch.heading,
                source_type=doc.source_type,
                department=doc.department,
                classification_level=doc.classification_level,
                pii_classification=ch.pii_classification or doc.pii_classification,
                version_number=doc.version_number,
                source_authority=doc.source_authority,
                effective_date=doc.effective_date,
                expiry_date=doc.expiry_date,
                updated_at=doc.updated_at,
                is_superseded=doc.is_superseded,
                page_number=ch.page_number,
                embedding=emb_map.get(ch.id),
                parent_chunk_id=ch.parent_chunk_id,
                doc_uri=doc.source_uri,
            )
        )
    return candidates


def execute_secure_retrieval(
    db: Session,
    principal: PrincipalContext,
    query: str,
    *,
    config: RetrievalConfig | None = None,
    department_filter: str | None = None,
    source_type_filter: str | None = None,
    include_expired: bool = False,
    telemetry: RetrievalStageTelemetry | None = None,
    record_audit: bool = False,
) -> tuple[list[RetrievalHit], list[dict[str, Any]], str, dict[str, Any]]:
    """Run strictly pre-authorized hybrid retrieval and return hits + sanitized trace stages."""
    t_start = time.perf_counter()
    trace_id = f"trc_{uuid.uuid4().hex[:12]}"
    cfg = config or RetrievalConfig()
    stages: list[dict[str, Any]] = []
    norm_q = normalize_query(query)

    # 1. Authentication verification stage (already validated server-side).
    stages.append({"stage": "Authentication", "status": "ok", "duration_ms": 0.2, "detail": "Session identity verified server-side"})

    # 2. Policy evaluation & authorized scope resolution (BEFORE any lexical/vector scoring).
    t0 = time.perf_counter()
    auth_ids, doc_map, rec_map, _denials = get_authorized_doc_records(
        db,
        principal,
        as_of=cfg.as_of,
        include_expired=include_expired,
        include_superseded=True,
    )
    candidates = load_authorized_chunk_candidates(
        db, auth_ids, doc_map, department_filter=department_filter, source_type_filter=source_type_filter
    )
    policy_ms = round((time.perf_counter() - t0) * 1000, 2)
    is_admin = principal.has_audit_admin_access()
    if telemetry is not None:
        telemetry.authorized_chunk_count = len(candidates)

    stages.append(
        {
            "stage": "Policy Evaluation",
            "status": "ok",
            "duration_ms": policy_ms,
            "detail": f"Policy v{principal.policy_version} enforced (tenant & explicit-deny checked)",
        }
    )
    stages.append(
        {
            "stage": "Authorized Scope",
            "status": "ok",
            "duration_ms": 0.1,
            # Ordinary users never see global/denied document counts!
            "detail": (
                f"{len(auth_ids)} authorized docs / {len(candidates)} chunks"
                if is_admin
                else "Scoped exclusively to your authorized documents"
            ),
        }
    )

    search_q = expand_query(norm_q) if cfg.use_query_expansion else norm_q
    emb_engine = get_embedding_engine()
    reranker = get_reranker_engine()

    # 3. Lexical BM25 over authorized chunks ONLY.
    bm25_hits: list[RetrievalHit] = []
    if cfg.mode in {"bm25", "hybrid", "hybrid_rerank"}:
        t0 = time.perf_counter()
        bm25_hits = bm25_search_authorized(
            search_q,
            candidates,
            top_k=max(cfg.rerank_depth, cfg.top_k * 2),
            k1=cfg.bm25_k1,
            b=cfg.bm25_b,
            telemetry=telemetry,
        )
        stages.append(
            {
                "stage": "BM25 Retrieval",
                "status": "ok",
                "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
                "detail": f"{len(bm25_hits)} authorized lexical matches",
            }
        )

    # 4. Dense Vector retrieval over authorized chunks ONLY.
    vec_hits: list[RetrievalHit] = []
    if cfg.mode in {"vector", "hybrid", "hybrid_rerank"}:
        t0 = time.perf_counter()
        q_vec = emb_engine.embed_query(search_q) if candidates else emb_engine.embed_query("empty")
        vec_hits = vector_search_authorized(
            q_vec,
            candidates,
            top_k=max(cfg.rerank_depth, cfg.top_k * 2),
            telemetry=telemetry,
        )
        stages.append(
            {
                "stage": "Vector Retrieval",
                "status": "ok",
                "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
                "detail": f"{len(vec_hits)} authorized dense matches ({emb_engine.model_label})",
            }
        )

    # 5. Fusion + deduplication.
    t0 = time.perf_counter()
    if cfg.mode == "bm25":
        fused = bm25_hits
    elif cfg.mode == "vector":
        fused = vec_hits
    else:
        fused = reciprocal_rank_fusion(bm25_hits, vec_hits, rrf_k=cfg.rrf_k, top_k=cfg.rerank_depth * 2)
    fused = deduplicate_hits(fused, threshold=cfg.dedup_threshold)
    if telemetry is not None:
        telemetry.fused_ids.extend(h.candidate.chunk_id for h in fused)
    stages.append(
        {
            "stage": "RRF Fusion & Dedup",
            "status": "ok",
            "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
            "detail": f"{len(fused)} unique candidates (k={cfg.rrf_k})",
        }
    )

    # 6. Reranking.
    t0 = time.perf_counter()
    if cfg.mode == "hybrid_rerank":
        final_hits = reranker.rerank(norm_q, fused[: cfg.rerank_depth], top_k=cfg.top_k, as_of=cfg.as_of, telemetry=telemetry)
        stages.append(
            {
                "stage": "Reranking",
                "status": "ok",
                "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
                "detail": f"Top {len(final_hits)} via {reranker.model_label}",
            }
        )
    else:
        final_hits = fused[: cfg.top_k]

    # 7. Pre-context ACL revalidation (defense-in-depth).
    revalidated: list[RetrievalHit] = []
    for hit in final_hits:
        rec = rec_map.get(hit.candidate.document_id)
        decision = evaluate_document_access(principal, rec, as_of=cfg.as_of, include_expired=include_expired)
        if decision.allowed:
            revalidated.append(hit)

    total_ms = round((time.perf_counter() - t_start) * 1000, 2)
    meta = {
        "trace_id": trace_id,
        "latency_ms": total_ms,
        "embedding_model": emb_engine.model_label,
        "reranker_model": reranker.model_label,
        "scope_fingerprint": compute_scope_fingerprint(
            principal, auth_ids, {did: doc_map[did].version_number for did in auth_ids}
        ),
        "authorized_doc_count": len(auth_ids) if is_admin else None,
        "authorized_chunk_count": len(candidates) if is_admin else None,
        "mode": cfg.mode,
    }
    if record_audit:
        db.add(
            AuditLog(
                id=f"aud_{uuid.uuid4().hex[:14]}",
                trace_id=trace_id,
                tenant_id=principal.tenant_id,
                user_id=principal.user_id,
                action="secure_search",
                status="ok",
                model_version=f"{emb_engine.model_label}+{reranker.model_label}",
                policy_version=principal.policy_version,
                latency_ms=total_ms,
                stages_json=json.dumps(stages),
            )
        )
        db.commit()
    return revalidated, stages, trace_id, meta


def execute_rag_query(
    db: Session,
    principal: PrincipalContext,
    query: str,
    *,
    as_of: datetime | None = None,
    include_expired: bool = False,
    mode: str = "hybrid_rerank",
    top_k: int = 8,
    use_cache: bool = True,
    telemetry: RetrievalStageTelemetry | None = None,
) -> tuple[GenerationResult, list[dict[str, Any]], str, dict[str, Any]]:
    """Full end-to-end permission-aware RAG pipeline with scope-isolated caching and audit logging."""
    t_all = time.perf_counter()
    settings = get_settings()

    # Load dynamic admin settings if configured.
    llm_provider = str(get_runtime_setting(db, "llm_provider", settings.llm_provider))
    configured_top_k = int(get_runtime_setting(db, "top_k", top_k))
    configured_rerank_depth = int(get_runtime_setting(db, "rerank_depth", 15))
    allow_restricted_ext = bool(
        get_runtime_setting(db, "allow_restricted_pii_external", settings.allow_restricted_pii_to_external_llm)
    )

    auth_ids, doc_map, _, _ = get_authorized_doc_records(
        db, principal, as_of=as_of, include_expired=include_expired, include_superseded=True
    )
    scope_fp = compute_scope_fingerprint(
        principal, auth_ids, {did: doc_map[did].version_number for did in auth_ids}
    )
    cache_key = query_cache.build_key(
        tenant_id=principal.tenant_id,
        user_id=principal.user_id,
        scope_fingerprint=scope_fp,
        policy_version=principal.policy_version,
        query=query,
        params={"mode": mode, "k": configured_top_k, "as_of": as_of.isoformat() if as_of else "", "exp": include_expired},
    )

    if use_cache:
        cached = query_cache.get(cache_key)
        if cached is not None:
            gen, stages, trace_id, meta = cached
            meta_copy = {**meta, "cache_hit": True, "latency_ms": round((time.perf_counter() - t_all) * 1000, 2)}
            return gen, stages, trace_id, meta_copy

    rcfg = RetrievalConfig(
        top_k=configured_top_k,
        rerank_depth=configured_rerank_depth,
        mode=mode,
        as_of=as_of,
    )
    hits, stages, trace_id, meta = execute_secure_retrieval(
        db,
        principal,
        query,
        config=rcfg,
        include_expired=include_expired,
        telemetry=telemetry,
        record_audit=False,
    )

    # Re-verify citation docs right before LLM context assembly.
    t0 = time.perf_counter()
    stages.append(
        {
            "stage": "Context Assembly",
            "status": "ok",
            "duration_ms": 0.2,
            "detail": f"{len(hits[:6])} revalidated chunks wrapped in untrusted-data boundaries",
        }
    )

    llm_cfg = {
        "model": settings.gemini_model
        if llm_provider == "gemini"
        else settings.openai_compat_model
        if llm_provider == "openai_compatible"
        else settings.ollama_model,
        "gemini_api_key": settings.gemini_api_key,
        "openai_base_url": settings.openai_compat_base_url,
        "openai_api_key": settings.openai_compat_api_key,
        "ollama_base_url": settings.ollama_base_url,
    }
    gen = answer_with_evidence(
        query,
        hits,
        roles=principal.roles,
        as_of=as_of,
        llm_provider=llm_provider,
        llm_config=llm_cfg,
        allow_restricted_pii_external=allow_restricted_ext,
    )
    gen_ms = round((time.perf_counter() - t0) * 1000, 2)
    stages.append(
        {
            "stage": "Generation",
            "status": "abstained" if gen.abstained else "ok",
            "duration_ms": gen_ms,
            "detail": f"{gen.provider_used} ({gen.model_used})",
        }
    )
    stages.append(
        {
            "stage": "Output Validation",
            "status": "warning" if (gen.injection_flags or gen.redaction_events) else "ok",
            "duration_ms": 0.2,
            "detail": (
                f"{len(gen.valid_citation_ids)} citations verified, "
                f"{len(gen.redaction_events)} PII redactions"
                + (f", {len(gen.injection_flags)} injection phrase(s) neutralized" if gen.injection_flags else "")
            ),
        }
    )

    total_ms = round((time.perf_counter() - t_all) * 1000, 2)
    meta["latency_ms"] = total_ms
    meta["cache_hit"] = False
    meta["provider_used"] = gen.provider_used
    meta["model_used"] = gen.model_used

    # Persist security events if prompt injection phrases were encountered.
    if gen.injection_flags:
        db.add(
            SecurityEvent(
                id=f"sec_{uuid.uuid4().hex[:12]}",
                tenant_id=principal.tenant_id,
                event_type="prompt_injection_neutralized",
                severity="high",
                actor_user_id=principal.user_id,
                target_resource=trace_id,
                outcome="blocked",
                summary=f"Neutralized prompt injection markers inside retrieved evidence: {', '.join(gen.injection_flags)}",
                trace_id=trace_id,
            )
        )

    db.add(
        AuditLog(
            id=f"aud_{uuid.uuid4().hex[:14]}",
            trace_id=trace_id,
            tenant_id=principal.tenant_id,
            user_id=principal.user_id,
            action="rag_query",
            status="abstained" if gen.abstained else "ok",
            model_version=f"{gen.model_used}|{meta['embedding_model']}",
            prompt_version=gen.prompt_version,
            policy_version=principal.policy_version,
            latency_ms=total_ms,
            prompt_tokens=gen.token_usage_estimate.get("prompt_tokens", 0),
            completion_tokens=gen.token_usage_estimate.get("completion_tokens", 0),
            pii_redactions=len(gen.redaction_events),
            abstained=gen.abstained,
            stages_json=json.dumps(stages),
        )
    )
    db.commit()

    if use_cache:
        query_cache.set(cache_key, (gen, stages, trace_id, meta))
    return gen, stages, trace_id, meta
