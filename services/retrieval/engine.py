"""Strict authorized-scope-only BM25, NumPy exact vector retrieval, RRF, and deduplication."""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone

import numpy as np

_TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9_\-]{1,}")

_STOPWORDS = frozenset(
    {
        "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
        "in", "on", "at", "to", "for", "of", "with", "by", "from", "as", "into",
        "about", "that", "this", "these", "those", "it", "its", "or", "and", "but",
        "if", "then", "than", "so", "do", "does", "did", "what", "which", "who",
        "whom", "how", "when", "where", "why", "can", "could", "should", "would",
        "will", "may", "might", "my", "our", "your", "their", "me", "us", "you",
        "please", "tell", "show", "give", "find",
    }
)

_SYNONYMS: dict[str, list[str]] = {
    "wfh": ["remote", "hybrid", "telecommute", "home"],
    "remote": ["wfh", "hybrid", "work-from-home"],
    "pto": ["vacation", "leave", "paid", "time-off"],
    "leave": ["pto", "absence", "vacation"],
    "sla": ["response", "uptime", "service-level"],
    "nda": ["non-disclosure", "confidentiality"],
    "mfa": ["2fa", "multi-factor", "authentication"],
    "sso": ["single-sign-on", "saml", "oidc"],
    "soc2": ["compliance", "audit", "security"],
    "pii": ["personal", "sensitive", "privacy", "redaction"],
    "onboarding": ["new-hire", "orientation", "provisioning"],
    "salary": ["compensation", "pay", "bonus"],
}


@dataclass(frozen=True)
class AuthorizedChunkCandidate:
    """Chunk record guaranteed to have already passed pre-retrieval authorization."""

    chunk_id: str
    document_id: str
    title: str
    content: str
    heading: str | None
    source_type: str
    department: str
    classification_level: str
    pii_classification: str
    version_number: int
    source_authority: int  # 1 (low: chat) .. 5 (highest: approved policy/executive directive)
    effective_date: datetime | None
    expiry_date: datetime | None
    updated_at: datetime | None
    is_superseded: bool
    page_number: int
    embedding: np.ndarray | None
    parent_chunk_id: str | None = None
    doc_uri: str | None = None
    metadata_tags: tuple[str, ...] = ()


@dataclass
class RetrievalHit:
    candidate: AuthorizedChunkCandidate
    bm25_score: float = 0.0
    vector_score: float = 0.0
    rrf_score: float = 0.0
    rerank_score: float = 0.0
    freshness_score: float = 1.0
    bm25_rank: int | None = None
    vector_rank: int | None = None


@dataclass
class RetrievalConfig:
    top_k: int = 10
    rerank_depth: int = 15
    mode: str = "hybrid"  # bm25 | vector | hybrid | hybrid_rerank
    use_query_expansion: bool = True
    rrf_k: int = 60
    bm25_k1: float = 1.5
    bm25_b: float = 0.75
    dedup_threshold: float = 0.88
    min_relevance_score: float = 0.08
    as_of: datetime | None = None


@dataclass
class RetrievalStageTelemetry:
    """Internal trace proof verifying zero unauthorized chunks entered any stage."""

    authorized_chunk_count: int = 0
    bm25_scored_ids: list[str] = field(default_factory=list)
    vector_scored_ids: list[str] = field(default_factory=list)
    fused_ids: list[str] = field(default_factory=list)
    reranked_ids: list[str] = field(default_factory=list)


def tokenize(text: str) -> list[str]:
    return [t for t in _TOKEN_RE.findall((text or "").lower()) if t not in _STOPWORDS]


def normalize_query(query: str) -> str:
    return " ".join((query or "").strip().split())


def expand_query(query: str) -> str:
    tokens = tokenize(query)
    extras: list[str] = []
    for t in tokens:
        if t in _SYNONYMS:
            for syn in _SYNONYMS[t][:2]:
                if syn not in tokens and syn not in extras:
                    extras.append(syn)
    if not extras:
        return query
    return f"{query} {' '.join(extras)}"


def compute_freshness_score(
    candidate: AuthorizedChunkCandidate,
    as_of: datetime | None = None,
) -> float:
    """Score temporal freshness & policy authority in [0.25, 1.15]."""
    ref = as_of or datetime.now(timezone.utc)
    if ref.tzinfo is None:
        ref = ref.replace(tzinfo=timezone.utc)

    score = 1.0
    if candidate.is_superseded:
        score *= 0.60
    if candidate.expiry_date is not None:
        exp = candidate.expiry_date
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        if exp < ref:
            score *= 0.45
    if candidate.effective_date is not None:
        eff = candidate.effective_date
        if eff.tzinfo is None:
            eff = eff.replace(tzinfo=timezone.utc)
        if eff > ref:
            score *= 0.55

    # Authority boost (policies/SOPs rank above informal chats when semantically close).
    authority_boost = 0.88 + (min(max(candidate.source_authority, 1), 5) * 0.045)
    return round(score * authority_boost, 4)


def bm25_search_authorized(
    query: str,
    authorized_candidates: list[AuthorizedChunkCandidate],
    *,
    top_k: int = 20,
    k1: float = 1.5,
    b: float = 0.75,
    telemetry: RetrievalStageTelemetry | None = None,
) -> list[RetrievalHit]:
    """Okapi BM25 computed STRICTLY over authorized candidates.

    Computing df, idf, and avgdl exclusively over authorized_candidates ensures
    zero statistical/IDF leakage from unauthorized documents.
    """
    n_docs = len(authorized_candidates)
    if n_docs == 0:
        return []

    q_tokens = tokenize(query)
    if not q_tokens:
        return []

    doc_tokens: list[list[str]] = []
    doc_tf: list[Counter[str]] = []
    df: Counter[str] = Counter()
    total_len = 0

    for c in authorized_candidates:
        if telemetry is not None:
            telemetry.bm25_scored_ids.append(c.chunk_id)
        combined = f"{c.title} {c.heading or ''} {c.content}"
        toks = tokenize(combined)
        doc_tokens.append(toks)
        tf = Counter(toks)
        doc_tf.append(tf)
        total_len += len(toks)
        for term in set(q_tokens):
            if term in tf:
                df[term] += 1

    avgdl = max(1.0, total_len / n_docs)
    q_counts = Counter(q_tokens)
    scored: list[RetrievalHit] = []

    for idx, c in enumerate(authorized_candidates):
        dl = len(doc_tokens[idx])
        tf = doc_tf[idx]
        score = 0.0
        for term, q_freq in q_counts.items():
            f = tf.get(term, 0)
            if f == 0:
                continue
            n_q = df.get(term, 0)
            idf = math.log(((n_docs - n_q + 0.5) / (n_q + 0.5)) + 1.0)
            denom = f + k1 * (1.0 - b + b * (dl / avgdl))
            score += idf * ((f * (k1 + 1.0)) / denom) * (1.0 + 0.1 * (q_freq - 1))
        if score > 0.0:
            scored.append(
                RetrievalHit(
                    candidate=c,
                    bm25_score=round(score, 6),
                    freshness_score=compute_freshness_score(c),
                )
            )

    scored.sort(key=lambda h: h.bm25_score, reverse=True)
    for rank, hit in enumerate(scored[:top_k], start=1):
        hit.bm25_rank = rank
    return scored[:top_k]


def vector_search_authorized(
    query_vector: np.ndarray,
    authorized_candidates: list[AuthorizedChunkCandidate],
    *,
    top_k: int = 20,
    telemetry: RetrievalStageTelemetry | None = None,
) -> list[RetrievalHit]:
    """Exact NumPy cosine similarity strictly over authorized chunk embeddings."""
    if not authorized_candidates or query_vector.size == 0:
        return []

    valid_cands: list[AuthorizedChunkCandidate] = []
    vecs: list[np.ndarray] = []
    q_dim = query_vector.size

    for c in authorized_candidates:
        if c.embedding is not None and c.embedding.size == q_dim:
            valid_cands.append(c)
            vecs.append(c.embedding)
            if telemetry is not None:
                telemetry.vector_scored_ids.append(c.chunk_id)

    if not valid_cands:
        return []

    matrix = np.vstack(vecs).astype(np.float32)
    q = query_vector.astype(np.float32)
    q_norm = np.linalg.norm(q)
    if q_norm > 0:
        q = q / q_norm
    m_norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    m_norms[m_norms == 0] = 1.0
    matrix = matrix / m_norms

    sims = matrix @ q
    order = np.argsort(-sims)[:top_k]
    hits: list[RetrievalHit] = []
    for rank, idx in enumerate(order, start=1):
        sim = float(sims[idx])
        c = valid_cands[int(idx)]
        hits.append(
            RetrievalHit(
                candidate=c,
                vector_score=round(max(-1.0, min(1.0, sim)), 6),
                vector_rank=rank,
                freshness_score=compute_freshness_score(c),
            )
        )
    return hits


def reciprocal_rank_fusion(
    bm25_hits: list[RetrievalHit],
    vector_hits: list[RetrievalHit],
    *,
    rrf_k: int = 60,
    top_k: int = 20,
) -> list[RetrievalHit]:
    """Fuse authorized BM25 and dense vector rankings via Reciprocal Rank Fusion."""
    merged: dict[str, RetrievalHit] = {}
    for rank, hit in enumerate(bm25_hits, start=1):
        cid = hit.candidate.chunk_id
        entry = merged.get(cid)
        if entry is None:
            entry = RetrievalHit(
                candidate=hit.candidate,
                freshness_score=hit.freshness_score,
            )
            merged[cid] = entry
        entry.bm25_score = hit.bm25_score
        entry.bm25_rank = rank
        entry.rrf_score += 1.0 / (rrf_k + rank)

    for rank, hit in enumerate(vector_hits, start=1):
        cid = hit.candidate.chunk_id
        entry = merged.get(cid)
        if entry is None:
            entry = RetrievalHit(
                candidate=hit.candidate,
                freshness_score=hit.freshness_score,
            )
            merged[cid] = entry
        entry.vector_score = hit.vector_score
        entry.vector_rank = rank
        entry.rrf_score += 1.0 / (rrf_k + rank)

    fused = list(merged.values())
    for h in fused:
        h.rrf_score = round(h.rrf_score, 6)
    fused.sort(key=lambda h: (h.rrf_score, h.bm25_score, h.vector_score), reverse=True)
    return fused[:top_k]


def deduplicate_hits(hits: list[RetrievalHit], threshold: float = 0.88) -> list[RetrievalHit]:
    """Suppress near-duplicate chunks within the authorized candidate list."""
    if not hits:
        return []
    kept: list[RetrievalHit] = []
    kept_token_sets: list[set[str]] = []
    for hit in hits:
        toks = set(tokenize(hit.candidate.content))
        if not toks:
            continue
        is_dup = False
        for prev in kept_token_sets:
            union = len(toks | prev)
            if union > 0 and (len(toks & prev) / union) >= threshold:
                is_dup = True
                break
        if not is_dup:
            kept.append(hit)
            kept_token_sets.append(toks)
    return kept
