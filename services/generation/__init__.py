"""Grounded RAG answer generation, conflict detection, and abstention."""
from services.generation.conflicts import ConflictReport, detect_conflicts_in_hits
from services.generation.generator import (
    ABSTENTION_MESSAGE,
    CitationEvidence,
    GenerationResult,
    answer_with_evidence,
    validate_citation_ids,
)

__all__ = [
    "ABSTENTION_MESSAGE",
    "CitationEvidence",
    "ConflictReport",
    "GenerationResult",
    "answer_with_evidence",
    "detect_conflicts_in_hits",
    "validate_citation_ids",
]
