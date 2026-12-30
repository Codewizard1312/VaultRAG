"""Permission-aware hybrid retrieval engine (BM25 + dense vector + RRF + temporal)."""
from services.retrieval.embeddings import EmbeddingEngine, bytes_to_vector, vector_to_bytes
from services.retrieval.engine import (
    AuthorizedChunkCandidate,
    RetrievalConfig,
    RetrievalHit,
    RetrievalStageTelemetry,
    bm25_search_authorized,
    deduplicate_hits,
    expand_query,
    normalize_query,
    reciprocal_rank_fusion,
    vector_search_authorized,
)

__all__ = [
    "AuthorizedChunkCandidate",
    "EmbeddingEngine",
    "RetrievalConfig",
    "RetrievalHit",
    "RetrievalStageTelemetry",
    "bm25_search_authorized",
    "bytes_to_vector",
    "deduplicate_hits",
    "expand_query",
    "normalize_query",
    "reciprocal_rank_fusion",
    "vector_search_authorized",
    "vector_to_bytes",
]
