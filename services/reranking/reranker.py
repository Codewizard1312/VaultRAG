"""Reranking engine supporting ms-marco CrossEncoder (optional) and hybrid cross-interaction scorer."""
from __future__ import annotations

import logging
import math
from datetime import datetime

from services.retrieval.engine import (
    RetrievalHit,
    RetrievalStageTelemetry,
    compute_freshness_score,
    tokenize,
)

logger = logging.getLogger(__name__)


class RerankerEngine:
    """Reranks ONLY pre-authorized fused hits.

    Backends:
    - `hybrid_cross`: Deterministic CPU-fast cross-interaction scorer combining query-term
      coverage, bigram phrase match, title/heading match, normalized BM25, dense vector
      cosine similarity, and temporal/authority freshness factor.
    - `cross_encoder`: Uses Hugging Face `cross-encoder/ms-marco-MiniLM-L-6-v2` when installed
      and explicitly enabled.
    """

    def __init__(
        self,
        backend: str = "hybrid_cross",
        model_name: str = "cross-encoder/ms-marco-MiniLM-L-6-v2",
    ) -> None:
        self.backend = backend
        self.model_name = model_name
        self._ce_model = None
        self._active_label = "vaultr-cross-v1"

        if backend == "cross_encoder":
            try:
                from sentence_transformers import CrossEncoder  # type: ignore

                self._ce_model = CrossEncoder(model_name)
                self._active_label = model_name
            except Exception as exc:
                logger.warning("CrossEncoder unavailable (%s); falling back to hybrid_cross.", exc)
                self.backend = "hybrid_cross"

    @property
    def model_label(self) -> str:
        return self._active_label

    def rerank(
        self,
        query: str,
        hits: list[RetrievalHit],
        *,
        top_k: int = 8,
        as_of: datetime | None = None,
        telemetry: RetrievalStageTelemetry | None = None,
    ) -> list[RetrievalHit]:
        if not hits:
            return []

        if telemetry is not None:
            telemetry.reranked_ids.extend(h.candidate.chunk_id for h in hits)

        if self.backend == "cross_encoder" and self._ce_model is not None:
            pairs = [(query, f"{h.candidate.title}. {h.candidate.content}") for h in hits]
            raw_scores = self._ce_model.predict(pairs)
            for h, s in zip(hits, raw_scores):
                fresh = compute_freshness_score(h.candidate, as_of=as_of)
                h.freshness_score = fresh
                # Logistic squash + gentle freshness weighting.
                prob = 1.0 / (1.0 + math.exp(-float(s)))
                h.rerank_score = round(prob * (0.75 + 0.25 * min(1.15, fresh)), 5)
            hits.sort(key=lambda h: h.rerank_score, reverse=True)
            return hits[:top_k]

        # Deterministic hybrid cross-interaction reranker.
        q_toks = tokenize(query)
        q_set = set(q_toks)
        q_lower = query.lower().strip()
        q_bigrams = {f"{q_toks[i]} {q_toks[i + 1]}" for i in range(len(q_toks) - 1)}

        max_bm25 = max((h.bm25_score for h in hits), default=1.0) or 1.0
        max_rrf = max((h.rrf_score for h in hits), default=1.0) or 1.0

        for h in hits:
            c = h.candidate
            title_toks = set(tokenize(f"{c.title} {c.heading or ''}"))
            body_toks = tokenize(c.content)
            body_set = set(body_toks)
            body_lower = f"{c.title} {c.heading or ''} {c.content}".lower()

            coverage = len(q_set & body_set) / max(1, len(q_set))
            title_overlap = len(q_set & title_toks) / max(1, len(q_set))
            body_bigrams = {f"{body_toks[i]} {body_toks[i + 1]}" for i in range(len(body_toks) - 1)}
            bigram_match = (len(q_bigrams & body_bigrams) / max(1, len(q_bigrams))) if q_bigrams else 0.0
            exact_phrase = 1.0 if (len(q_lower) >= 6 and q_lower in body_lower) else 0.0

            bm25_norm = h.bm25_score / max_bm25 if h.bm25_score > 0 else 0.0
            vec_norm = max(0.0, h.vector_score)
            rrf_norm = h.rrf_score / max_rrf if h.rrf_score > 0 else 0.0

            fresh = compute_freshness_score(c, as_of=as_of)
            h.freshness_score = fresh

            # Blend semantic + lexical + interaction signals.
            semantic_lex_score = (
                0.28 * coverage
                + 0.16 * title_overlap
                + 0.12 * bigram_match
                + 0.06 * exact_phrase
                + 0.18 * bm25_norm
                + 0.12 * vec_norm
                + 0.08 * rrf_norm
            )
            # Apply temporal freshness and source authority multiplicatively (bounded).
            fresh_factor = 0.65 + 0.35 * min(1.15, fresh)
            h.rerank_score = round(min(1.0, semantic_lex_score * fresh_factor), 5)

        hits.sort(key=lambda h: (h.rerank_score, h.freshness_score, h.bm25_score), reverse=True)
        return hits[:top_k]
