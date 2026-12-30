# VaultRAG System Architecture

## Overview

VaultRAG implements a **security-first, pre-retrieval permission-aware Retrieval-Augmented Generation (RAG)** pipeline for Meridian Technologies (with a second isolated tenant, Helios Biometrics).

## Secure Processing Flow

```
Ingestion Pipeline:
  Data Sources (PDF/DOCX/MD/TXT/CSV/JSON/HTML/Slack/Teams/Jira/Zendesk/Transcripts)
    -> File Validation & Binary Signature Blocking
    -> SHA-256 Hashing & Duplicate Detection
    -> Untrusted Input Classification & Prompt-Injection Flagging
    -> Heading-Aware / Recursive / Sentence / Fixed / Parent-Child Chunking
    -> Access Metadata Validation (Missing ACL -> Fail-Closed Quarantine)
    -> PII Detection & Severity Classification
    -> Dense Vector Embedding (TF-IDF+SVD 128d LSA or optional SentenceTransformers)
    -> Normalized Relational Storage (SQLite demo / PostgreSQL + pgvector optional)

Query Pipeline:
  User Query
    -> Server-Side JWT/Session Authentication (zero trust in client headers/roles)
    -> Identity Resolution (tenant, dept, roles, groups, clearance, policy_version)
    -> Centralized RBAC + ABAC + Explicit-Deny Policy Evaluation
    -> Authorized Chunk Scope Materialization
    -> Authorized-Only Okapi BM25 (IDF/avgdl computed strictly over authorized slice)
    -> Authorized-Only Exact NumPy Vector Cosine Search
    -> Reciprocal Rank Fusion (k=60) + Jaccard Deduplication
    -> Cross-Interaction Reranking (vaultr-cross-v1 or optional ms-marco CrossEncoder)
    -> Defense-in-Depth ACL Revalidation
    -> Untrusted-Data Boundary Wrapping + Role-Based PII Redaction
    -> Grounded Synthesis (Extractive fallback / Gemini / OpenAI-compat / Ollama)
    -> Citation ID Verification + Output PII Redaction + Abstention Gate
    -> Sanitized Execution Trace & Audit Logging
```

## Why Post-Retrieval Filtering Is Insufficient

Global top-K retrieval followed by ACL filtering introduces five critical enterprise security flaws:
1. **Recall starvation & silent denial**: if top-K globally is dominated by unauthorized HR/Executive documents, authorized results are pushed out of K and hidden.
2. **Corpus-statistics / IDF leakage**: global BM25 IDF values change based on whether secret documents contain rare terms, creating a statistical existence oracle.
3. **Timing & count side channels**: search result counts, pagination totals, and reranker latencies expose metadata about unauthorized docs.
4. **Reranker / context contamination**: passing unauthorized chunks into rerankers or LLM prompts risks accidental citation or prompt-injection exfiltration.
5. **Autocomplete & cache leakage**: global title indexes or query caches lacking scope fingerprints serve restricted answers across users.

VaultRAG enforces authorization **before** loading chunk rows into BM25, vector matrices, fusion, reranking, or generation.
