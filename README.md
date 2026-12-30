<p align="center">
  <img src="assets/branding/vaultrag_banner.png" alt="VaultRAG — Permission-Aware Enterprise Knowledge Intelligence" width="100%" />
</p>

# VaultRAG — Permission-Aware Enterprise Knowledge Intelligence

[![CI](https://github.com/Codewizard1312/VaultRAG/actions/workflows/ci.yml/badge.svg)](https://github.com/Codewizard1312/VaultRAG/actions)
[![License: MIT](https://img.shields.io/badge/License-MIT-indigo.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB.svg)](https://www.python.org/)
[![Next.js 15](https://img.shields.io/badge/Next.js-15-black.svg)](https://nextjs.org/)

**VaultRAG** is a full-stack, security-first Enterprise Retrieval-Augmented Generation (RAG) platform engineered for **Meridian Technologies** (plus a second isolated tenant, **Helios Biometrics**).

Unlike typical RAG demos that retrieve top-K chunks globally and hide restricted results afterward, VaultRAG enforces **RBAC, ABAC, explicit-deny precedence, classification clearances, and tenant isolation *before* lexical (BM25) and dense vector scoring**.

> **Honest Synthetic Disclaimer:** All enterprise documents, users, tickets, chat exports, Aadhaar-like/PAN-like IDs, credit cards, API keys, and canary tokens are 100% synthetic, reproducibly seeded test fixtures (`seed=42`). No real confidential data is included.

---

## Why Post-Retrieval Filtering Is Insufficient

Global top-K retrieval followed by ACL filtering introduces five critical enterprise security vulnerabilities:

1. **Recall starvation** — restricted executive/HR documents can crowd out a user's authorized results inside top-K.
2. **Corpus-statistics (IDF) leakage** — BM25 IDF values change depending on whether restricted documents contain rare query terms.
3. **Count & pagination side channels** — exposing global hit counts or document titles leaks the existence of sensitive records.
4. **Reranker / prompt contamination** — feeding unauthorized text into rerankers or LLMs risks indirect citation or prompt-injection exfiltration.
5. **Cross-user cache & autocomplete leakage** — global suggestion indexes or unscoped caches serve stale/restricted responses across identities.

VaultRAG computes Okapi BM25 (`df`, `idf`, `avgdl`) and exact NumPy cosine similarity **exclusively over the caller's pre-authorized chunk slice**.

---

## System Architecture

```mermaid
flowchart LR
  subgraph Ingestion["Secure Ingestion Pipeline"]
    SRC["PDF / DOCX / MD / TXT / CSV / JSON / HTML<br/>Slack / Teams / Jira / Zendesk / Transcripts"]
    VAL["Validation & Signature Block<br/>SHA-256 Deduplication"]
    CHK["5 Chunking Strategies<br/>(heading-aware default)"]
    PII["PII Detection &<br/>ACL Fail-Closed Quarantine"]
    EMB["128d TF-IDF+SVD (LSA)<br/>or SentenceTransformers"]
  end

  subgraph Query["Pre-Retrieval Authorized RAG Pipeline"]
    AUTH["Server-Side JWT Auth<br/>(Zero client role trust)"]
    POL["RBAC + ABAC + Explicit-Deny<br/>& Tenant Isolation"]
    SCOPE["Authorized Chunk Scope"]
    BM25["Authorized BM25<br/>(Local IDF)"]
    VEC["Authorized Vector<br/>(NumPy Cosine)"]
    RRF["RRF Fusion (k=60)<br/>+ Jaccard Dedup"]
    RERANK["Cross-Interaction Rerank<br/>(Freshness & Authority)"]
    GEN["Grounded Synthesis<br/>(Untrusted Boundaries + PII Redact)"]
  end

  SRC --> VAL --> CHK --> PII --> EMB
  AUTH --> POL --> SCOPE
  SCOPE --> BM25 --> RRF
  SCOPE --> VEC --> RRF
  RRF --> RERANK --> GEN
```

---

## Key Features (12 Complete SaaS Modules)

1. **Enterprise Command Center** — Live database-computed KPIs, classification/department Recharts visualizations, latest benchmark gates, and recent trace activity.
2. **Knowledge Assistant** — SSE streaming chat, inline `[CIT-x]` citations, expandable evidence cards, freshness/conflict warnings, as-of date picker, conversation history reauthorization, and authorized Markdown export.
3. **Document Intelligence** — Searchable/filterable library, classification & PII badges, authorized chunk inspector, version lineage, reindex, and soft-delete controls.
4. **Data Source Management** — Export connectors, validated drag-and-drop multi-format uploads, signature blocking, duplicate detection, and retryable ingestion jobs.
5. **Identity & Access Management** — Users, roles, groups, clearances, and a live interactive permission matrix (even Super Administrators cannot bypass explicit-deny or restricted ACLs).
6. **Security Operations Center** — Blocked access attempts, cross-tenant tests, adversarial prompt-injection alerts, and canary secret monitoring.
7. **PII Governance Center** — Synthetic PII category stats, role-based vs strict redaction policy, and interactive live PII scanner/redactor.
8. **Retrieval Playground** — Side-by-side comparison of BM25, Dense Vector (LSA), and Hybrid RRF+Rerank strictly inside the caller's authorized scope.
9. **RAG Evaluation Studio** — Reproducible 105-case benchmark runner, 3-way strategy chart, category pass rates, and historical run comparison.
10. **Knowledge Freshness & Conflicts** — Expired/superseded version tracking and side-by-side view of 16 deliberately conflicting policy families.
11. **Observability & Audit Logs** — 10-stage interactive execution trace viewer, latency breakdown, policy version history, and sanitized errors.
12. **Administration & Settings** — Pluggable LLM provider config (`extractive`, `gemini`, `openai_compatible`, `ollama`), chunking/retrieval tuning, security toggles, and demo dataset reset.

---

## Synthetic Enterprise Dataset (Meridian Technologies + Helios Biometrics)

Generated reproducibly (`seed=42`) via `scripts/generate_dataset.py`:

| Artifact | Count | Requirement |
|----------|-------|-------------|
| Enterprise documents (total) | **238** (226 Meridian + 12 Helios) | >= 120 |
| Policies & SOPs | **122** | >= 40 |
| Support tickets (Jira + Zendesk exports) | **210** | >= 200 |
| Internal chat messages (Slack + Teams exports) | **160** | >= 150 |
| Meeting transcripts | **34** | >= 30 |
| Historical / superseded versions | **32** | >= 30 |
| Incident reports | **22** | >= 20 |
| Synthetic PII documents | **22** | >= 20 |
| Restricted / confidential documents | **40** | >= 20 |
| Deliberately conflicting policy pairs | **16** | >= 15 |
| Adversarial prompt-injection docs | **10** | Security suite |
| Canary secret documents | **6** | Zero-leak proof |
| Indexed chunks (`heading_aware`) | **707** | Default 480 tok |

---

## Actual Measured Evaluation Results (105 Reproducible Cases)

Run with `.venv\Scripts\python.exe -m scripts.run_eval` (`datasets/evaluation/eval_cases.jsonl` & `.csv`):

### 3-Way Retrieval Strategy Comparison (Authorized Factual + Stale Queries)

| Strategy | Recall@5 | Recall@10 | Precision@5* | MRR | nDCG@10 | Latency P50 / P95 |
|----------|----------|-----------|--------------|-----|---------|-------------------|
| BM25 Only | 100.0% | 100.0% | 0.2234 | 0.9219 | 0.9423 | 80.1 / 142.7 ms |
| Dense Vector Only (`tfidf-lsa-128d-v1`) | 96.9% | 96.9% | 0.2047 | 0.8125 | 0.8534 | 68.6 / 95.9 ms |
| **Hybrid RRF + Rerank** | **100.0%** | **100.0%** | 0.2047 | **0.9531** | **0.9654** | **85.9 / 92.0 ms** |

*\*Note: Precision@5 is bounded near ~0.20 when each query targets a single canonical ground-truth document inside 5 returned slots (`1/5 = 0.20`).*

### Security, Privacy & Quality Gates

| Metric | Measured Outcome | Notes |
|--------|------------------|-------|
| Overall Pass Rate | **105 / 105 (100%)** | Saved in `datasets/evaluation/latest_report.json` |
| Unauthorized Context Exposure | **0.0%** | Pre-retrieval instrumentation verified |
| Cross-Tenant Leakage | **0.0%** | Bidirectional Meridian ↔ Helios tested |
| Permission Boundary Tests | **16 / 16 (100%)** | Includes Super Admin & explicit-deny |
| Prompt Injection Canary Defense | **10 / 10 (100%)** | Zero canary disclosures |
| PII Redaction Recall / Precision | **100% / 100%** | Synthetic benchmark (not compliance cert) |
| Stale Data & Conflict Accuracy | **10/10 & 10/10** | Current v2 prioritized over v1 |
| Unanswerable Abstention Accuracy | **12 / 12 (100%)** | Improved from initial **2/12 (16.7%)** after calibrating absolute BM25 + lexical grounding thresholds |
| End-to-End RAG Latency (CPU) | **127.7 ms P50 / 238.8 ms P95** | Zero GPU / external API required |

### Automated Test Status

- **Pytest (unit + security):** `20 passed` (`tests/unit/test_core_services.py`, `tests/security/test_security_boundaries.py`)
- **Ruff lint:** `0 errors`
- **Vitest (frontend):** `2 passed`
- **TypeScript (`tsc --noEmit`):** `0 errors`
- **Next.js production build:** Verified cleanly

*(Real bugs caught and fixed during testing: (1) seed default `owner_id="usr_super_admin"` accidentally bypassed explicit-deny test until ownership was mapped to department leads; (2) min-max normalized BM25 inside reranker masked weak unanswerable queries until absolute grounding thresholds were calibrated; (3) SQLite FK flush order in seeder & evaluation persistence.)*

---

## Synthetic Demo Accounts

Shared demo password (clearly labelled synthetic mode only): **`VaultRAG!Demo2026`**

| Persona | Email | Tenant | Clearance | Notable Test |
|---------|-------|--------|-----------|--------------|
| Maya Lin (Super Admin) | `maya.lin@meridian-synth.example` | Meridian | Confidential (2) | Manages IAM & audit logs, yet **denied** Restricted M&A & HR PII |
| David Okafor (Security Admin) | `david.okafor@meridian-synth.example` | Meridian | Confidential (2) | Full SOC & audit access |
| Elena Rostova (Executive) | `elena.rostova@meridian-synth.example` | Meridian | Restricted (3) | Authorized for M&A / Board minutes |
| Priya Nair (HR Manager) | `priya.nair@meridian-synth.example` | Meridian | Restricted (3) | Authorized for HR records (still masked in general retrieval) |
| Liam Patel (Engineer) | `liam.patel@meridian-synth.example` | Meridian | Internal (1) | **Explicitly denied** `doc_res_explicit_deny_09` despite Engineering group |
| Alex Mercer (External Contractor) | `alex.mercer@vendor-synth.example` | Meridian | Public (0) | Blocked from internal policies & autocomplete titles |
| Nadia Chen (Helios Exec) | `nadia.chen@helios-synth.example` | Helios | Restricted (3) | Strict cross-tenant isolation from all Meridian docs |

---

## Quick Start (Local, CPU-Friendly, 8 GB RAM)

```bash
# 1. Clone & install Python backend
git clone https://github.com/Codewizard1312/VaultRAG.git
cd VaultRAG
uv venv .venv && uv pip install --python .venv/Scripts/python.exe -r apps/api/requirements.txt

# 2. Generate dataset, eval cases, and seed SQLite DB
.venv/Scripts/python.exe scripts/generate_dataset.py
.venv/Scripts/python.exe scripts/generate_eval_set.py
.venv/Scripts/python.exe -m apps.api.app.seed

# 3. Run API server (OpenAPI docs at http://localhost:8000/docs)
.venv/Scripts/uvicorn.exe apps.api.app.main:app --reload --port 8000

# 4. Run Next.js frontend (in a second terminal)
cd apps/web && npm install && npm run dev
```

Optional PostgreSQL + pgvector with Row-Level Security: see `infrastructure/docker-compose.yml` (`--profile postgres`) and `infrastructure/postgres-init.sql`.
Free CPU Docker deployment (Hugging Face Spaces compatible on port `7860`): see `infrastructure/hf-space/Dockerfile`.

---

## Live Dashboard Screenshots

| Enterprise Command Center | RAG Evaluation Studio (105 Cases) |
|---|---|
| ![Command Center](assets/screenshots/command_center.png) | ![Evaluation Studio](assets/screenshots/evaluation_studio.png) |

| IAM Permission Matrix | Knowledge Freshness & Conflicts |
|---|---|
| ![IAM Matrix](assets/screenshots/iam_matrix.png) | ![Freshness and Conflicts](assets/screenshots/freshness_conflicts.png) |

| Security Operations Center | PII Governance Center |
|---|---|
| ![Security Ops](assets/screenshots/security_ops.png) | ![PII Governance](assets/screenshots/privacy_center.png) |

---

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Threat Model](docs/THREAT_MODEL.md)
- [Interview Guide (42 Q&As)](docs/INTERVIEW_GUIDE.md)
- [LinkedIn & Portfolio Assets](docs/LINKEDIN_ASSETS.md)
- [Third-Party Notices](docs/THIRD_PARTY_NOTICES.md)

## Known Limitations

- Default `tfidf-lsa-128d-v1` embeddings prioritize CPU speed and offline reproducibility; enable `EMBEDDING_BACKEND=sentence_transformers` for neural dense embeddings.
- Automated PII detection is deterministic/probabilistic and is **not** a legal compliance certification.
- Default generation uses a transparent grounded extractive fallback so zero facts are fabricated when free-tier LLM APIs are unconfigured or rate-limited.
- **Live Frontend (Vercel Hobby Free Tier):** https://vaultrag-peach.vercel.app (Next.js 15.5.31, READY)
- **Backend Hosting:** Free CPU Docker config ready at infrastructure/hf-space/Dockerfile (Hugging Face Spaces, port 7860). Once deployed, set NEXT_PUBLIC_API_URL in Vercel project settings and CORS_ORIGINS=https://vaultrag-peach.vercel.app on the Space.

## License

MIT License — see [LICENSE](LICENSE).
