# VaultRAG LinkedIn & Portfolio Assets

## LinkedIn Project Description

VaultRAG is a full-stack, permission-aware Enterprise Knowledge Intelligence platform designed to solve the hardest security problem in enterprise RAG: ensuring unauthorized documents never enter retrieval scoring, reranking, LLM context, citations, autocomplete, or caches.

Built with Next.js, TypeScript, Tailwind CSS, FastAPI, SQLAlchemy, Okapi BM25, dense LSA vector retrieval (NumPy), Reciprocal Rank Fusion, PII redaction guardrails, temporal freshness ranking, and automated conflict detection across 238 synthetic enterprise documents (Meridian Technologies + tenant-isolated Helios Biometrics).

Verified with a 105-case reproducible benchmark suite achieving 100% Recall@5, 0.953 MRR, 0.965 nDCG@10, and 0.0% unauthorized/cross-tenant leakage in tested execution paths.

## LinkedIn Announcement Post

Why "filter after top-K" breaks enterprise RAG security (and what I built to fix it).

Most RAG demos retrieve the top-K chunks globally, then hide restricted results before rendering. That leaves gaping leaks: BM25 IDF statistics reveal hidden terms, result counts leak document existence, and unauthorized chunks risk slipping into rerankers or LLM prompts.

So I built VaultRAG — a permission-aware Enterprise Knowledge Intelligence platform engineered from scratch:

- Pre-retrieval RBAC + ABAC + explicit-deny policy engine (even Super Admins cannot bypass tenant isolation or explicit denies)
- Authorized-only Okapi BM25 (IDF computed strictly over the caller's authorized slice) + exact NumPy dense cosine search + Reciprocal Rank Fusion + cross-interaction reranking
- Interactive 10-stage execution trace visualizer & 3-way Retrieval Playground
- Synthetic PII detection & role-based redaction (Aadhaar-like, PAN-like, cards, bank accounts, API keys, medical & salary records)
- Temporal freshness selection, conflict detection across 16 policy pairs, and prompt-injection defense with canary secrets
- 12-module SaaS dashboard in Next.js 15 + FastAPI + SQLite (with optional PostgreSQL/pgvector RLS schema)

Honest engineering moment: my initial 105-case benchmark caught a real calibration flaw — unanswerable abstention was only 16.7% (2/12) because relative BM25 normalization disguised weak matches. After inspecting the score separation and calibrating absolute grounding thresholds, abstention reached 100% (12/12) while maintaining 100% Recall@5 and 0.0% unauthorized leakage across all tested cases.

GitHub: https://github.com/Codewizard1312/VaultRAG

#AI #RAG #Cybersecurity #MachineLearning #FastAPI #NextJS #EnterpriseAI #InformationRetrieval

## Three Resume Bullet Points (Grounded in Actual Implementation)

- Engineered **VaultRAG**, a zero-leakage permission-aware enterprise RAG platform (FastAPI, Next.js 15, TypeScript, SQLAlchemy) enforcing RBAC/ABAC, explicit-deny precedence, and tenant isolation **prior to** BM25 and dense vector scoring — achieving **0.0% unauthorized context exposure and 0.0% cross-tenant leakage** across 105 reproducible evaluation cases and instrumented security tests.
- Built a hybrid retrieval engine combining authorized-slice Okapi BM25, 128-dim TF-IDF+SVD dense embeddings (NumPy exact cosine search), Reciprocal Rank Fusion (k=60), and cross-interaction reranking — lifting **MRR from 0.813 (vector) and 0.922 (BM25) to 0.953** and **nDCG@10 to 0.965** at **86 ms P50 / 92 ms P95** retrieval latency on CPU.
- Implemented multi-source ingestion (PDF, DOCX, HTML, JSON/Slack/Teams/Jira/Zendesk, CSV, MD), 5 chunking strategies, synthetic PII redaction, temporal conflict detection across 16 policy pairs, and calibrated evidence-sufficiency abstention — improving unanswerable query abstention accuracy from **16.7% to 100%** (12/12) on the benchmark suite.
