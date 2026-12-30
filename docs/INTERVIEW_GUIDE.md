# VaultRAG — Technical Interview Guide (42 Project-Specific Q&As)

## Architecture & Core RAG

**1. What problem does VaultRAG solve that a standard RAG app ignores?**
Standard RAG retrieves top-K globally and filters unauthorized docs afterward. VaultRAG enforces RBAC, ABAC, explicit-deny, clearance, and tenant isolation *before* lexical BM25 or dense vector scoring so unauthorized chunks never enter scoring matrices, rerankers, LLM contexts, autocomplete, or caches.

**2. Walk through the end-to-end query pipeline.**
Authentication (JWT + DB lookup) -> Identity Resolution -> Policy Evaluation -> Authorized Scope Materialization -> Authorized-only Okapi BM25 -> Authorized-only NumPy cosine search -> RRF Fusion (`k=60`) & Jaccard dedup -> Cross-interaction Reranking -> Defense-in-depth ACL revalidation -> Untrusted-data XML boundary wrapping & PII redaction -> Grounded Generation / Abstention -> Citation verification & output redaction -> Sanitized Trace & Audit Log.

**3. Why is post-retrieval filtering unsafe?**
It causes five concrete failures: (a) recall starvation when top-K is crowded by restricted docs, (b) BM25 IDF corpus-statistics leakage exposing rare secret terms, (c) search count/pagination side channels, (d) accidental prompt-injection or citation contamination in rerankers/LLMs, and (e) cross-user cache leakage.

**4. Why not let an LLM enforce permissions via system prompts?**
LLMs are probabilistic and vulnerable to prompt injection. Authorization must be deterministic, server-side, and fail-closed.

**5. Why did you implement 5 chunking strategies?**
Different document structures break under naive fixed windows: `heading_aware` preserves policy sections, `recursive` respects paragraph boundaries, `sentence` prevents mid-sentence cuts, `fixed` gives predictable baselines, and `parent_child` enables tight child retrieval with reauthorized parent expansion.

**6. What default chunk size and overlap did you pick, and why?**
~480 tokens with ~80-token overlap balances policy-statement completeness against retrieval precision and keeps contexts compact on CPU/free-tier deployments.

## Retrieval, Embeddings, Fusion & Reranking

**7. Why does VaultRAG use TF-IDF + TruncatedSVD (128-dim LSA) as the default dense backend?**
Zero-GPU CPU speed (<2s indexing for 707 chunks), deterministic offline reproducibility on 8GB RAM laptops and free CPU hosting, and genuine dense semantic projection. `SentenceTransformers` (`all-MiniLM-L6-v2` / `BAAI/bge-small-en-v1.5`) is cleanly pluggable via `EMBEDDING_BACKEND=sentence_transformers`.

**8. How does your Okapi BM25 prevent statistical leakage?**
`bm25_search_authorized()` computes `df`, `idf`, and `avgdl` *exclusively* over the caller's authorized chunk slice — never over global corpus statistics.

**9. How does exact NumPy vector search enforce authorization?**
Only embeddings belonging to pre-authorized `chunk_id`s are loaded from SQLite and stacked into the matrix `M` before computing `M @ q`. Unauthorized rows are never fetched into memory.

**10. Explain Reciprocal Rank Fusion (RRF) and why you chose `k=60`.**
RRF merges heterogeneous rank lists without needing raw-score calibration: `score(d) = sum(1 / (k + rank))`. `k=60` is the well-established smoothing constant preventing a single noisy rank-1 hit from dominating.

**11. Why did Hybrid + Rerank beat both BM25-only and Vector-only on your benchmark?**
On the 105-case benchmark, Vector-only hit MRR 0.8125 / nDCG@10 0.8534 and BM25-only hit MRR 0.9219 / nDCG@10 0.9423, while Hybrid+Rerank reached **MRR 0.9531 / nDCG@10 0.9654** by combining lexical exactness with semantic recall plus freshness/authority reranking.

**12. How does your reranker work?**
Supports Hugging Face `cross-encoder/ms-marco-MiniLM-L-6-v2` when enabled, with a transparent deterministic fallback (`vaultr-cross-v1`) blending term coverage, title/heading overlap, bigram proximity, exact phrase bonus, BM25, cosine similarity, and bounded freshness/authority factors.

**13. Why is Jaccard deduplication included after RRF?**
High-overlap adjacent chunks consume top-K slots and crowd out distinct authoritative/conflicting documents needed for accurate synthesis.

## Access Control, RBAC vs ABAC & Multi-Tenancy

**14. RBAC vs ABAC — how does VaultRAG combine them?**
RBAC maps users to roles (`engineer`, `hr_manager`, `super_admin`). ABAC layers attributes: `tenant_id`, `department`, `clearance_level` (0–3), `is_external`, `effective_date`/`expiry_date`, plus document-level `allowed_user_ids`, `allowed_group_ids`, and `denied_principals`.

**15. Why don't Super Administrators automatically get unrestricted document access?**
Separation of duty (least privilege). `super_admin` manages IAM and reads security audit logs (`clearance=2`), yet is explicitly blocked from `restricted` M&A term sheets, executive comp bands, and HR payroll PII.

**16. What real security bug did your own tests catch during development?**
Defaulting `owner_id="usr_super_admin"` in the seed generator accidentally allowed Maya Lin to read `doc_res_explicit_deny_09` via the owner grant check! Our pre-retrieval instrumentation test caught it immediately; fixing ownership to department leads resolved it to 20/20 passing.

**17. Explain explicit-deny precedence.**
`denied_principals` is evaluated immediately after tenant isolation and overrides owner grants, group memberships, role allow-lists, and admin roles.

**18. Why return HTTP 404 instead of 403 on unauthorized document ID requests?**
Returning `403 Forbidden` confirms the document exists (an enumeration oracle). Returning a generic `404 Not Found` hides existence while still recording the blocked attempt in admin-only SOC logs.

**19. How is multi-tenant isolation enforced in both SQLite and PostgreSQL?**
SQLite queries filter `tenant_id == principal.tenant_id` *before* Python policy evaluation. PostgreSQL includes `infrastructure/postgres-init.sql` with Row-Level Security policies (`app.current_tenant_id`), a `NOBYPASSRLS` app role, and an authorized vector search SQL function.

**20. What happens if an uploaded document is missing or has invalid classification/ACL metadata?**
Fail-closed quarantine: `status="quarantined"`, `is_quarantined=True`, zero chunks indexed, and `evaluate_document_access` always denies quarantined records.

**21. How do you prevent client-side role or tenant spoofing?**
The backend ignores `X-Role`, `X-Tenant-Id`, `X-Clearance`, and request-body identity fields. Principal context is built exclusively from the signed JWT subject verified against live DB tables.

**22. How does cache isolation prevent stale permission leakage?**
Every cache key hashes `tenant_id | user_id | scope_fingerprint | policy_version | doc_versions | normalized_query`. Any IAM, ACL, setting, or document mutation bumps `policy_version` and calls `invalidate_all()`.

**23. What about autocomplete and conversation history leakage?**
Autocomplete filters strictly over authorized active document titles. Conversation history re-evaluates ACLs on every cited document upon load and hides answers whose underlying permissions were revoked.

## Privacy, PII & Prompt Injection

**24. What synthetic PII categories does VaultRAG detect?**
Emails, phone numbers, Aadhaar-like IDs, PAN-like IDs, bank account numbers, Luhn/test credit cards, employee IDs, residential addresses, salary/compensation, medical leave notes, and API keys/secret tokens.

**25. How does role-dependent redaction differ from strict mode?**
In `role_based` mode, secrets/cards/Aadhaar/PAN/bank/medical stay redacted, while HR/Security roles may view basic employee IDs or work emails. In `strict` mode (used before external LLM calls), *all* detected PII is redacted.

**26. What stops restricted PII from leaking to external LLM providers?**
If `pii_classification == "restricted_pii"` and `allow_restricted_pii_external` is `False` (default), VaultRAG blocks the external API call and stays in local extractive synthesis.

**27. Why include a disclaimer on automated PII detection?**
Regex + contextual heuristics have false negatives on unusual formats and cannot substitute for legal review or formal GDPR/HIPAA/SOC2 compliance audits.

**28. How does VaultRAG defend against indirect prompt injection?**
Three layers: (1) architectural — LLM cannot invoke tools or alter ACLs, (2) structural — untrusted evidence wrapped in `<evidence trust="untrusted-data">` with spoofed tags neutralized, and (3) detection/testing — 10 adversarial documents and canary secret assertions.

**29. Why use canary documents?**
Unique synthetic tokens (`CANARY-MRD-EXEC-9042-ZULU`, `CANARY-HELIOS-ISO-7711-OMEGA`) give deterministic pass/fail proof that zero restricted data leaked into answers or intermediate pipeline stages.

## Freshness, Conflicts, Abstention & Generation

**30. How do you avoid blindly picking the highest semantic similarity when policies are updated?**
Every chunk carries `effective_date`, `expiry_date`, `is_superseded`, and `source_authority` (1–5). Expired docs are excluded by default (unless historical `as_of` is queried), and reranking boosts authoritative current policies over superseded v1 docs and informal chat/transcripts.

**31. How does the Conflict Detection Engine work?**
Aggregates retrieved chunks per unique document ID, identifies shared policy topics, extracts numeric claims with normalized units (days, hours, USD, months, weeks) plus polarity contradictions (`must` vs `optional`), and ranks differences by version lineage and source authority.

**32. Why keep the newest document from automatically winning conflicts?**
A recent Slack rumor or meeting transcript is newer than an approved SOP but carries authority `1–2` vs `5`. Authority ranking prevents unapproved drafts from overriding official policy.

**33. What happens with unanswerable queries, and what real bug did you fix?**
First run abstained on only **2/12 (16.7%)** because min-max normalized BM25 inside the reranker made weak matches look strong. Inspecting raw score separation showed unanswerables stayed below `bm25=9.9` and `overlap=0.40` while factual queries scored `bm25>=20` and `overlap>=0.67`. Calibrating absolute grounding thresholds raised abstention to **12/12 (100%)** with zero factual regression.

**34. Why avoid displaying fabricated confidence percentages?**
Unvalidated softmax/heuristic numbers mislead enterprise users. VaultRAG displays a clearly defined `evidence_score` computed from lexical overlap + bounded BM25 + cosine similarity, paired with categorical sufficiency (`sufficient`/`partial`/`insufficient`).

**35. Why implement a transparent extractive fallback instead of hard-requiring an LLM API?**
Free-tier API quotas change or fail. An honest extractive synthesizer returns exact cited authorized sentences with conflict/freshness notices and never fabricates facts.

## Evaluation, Security Testing & Deployment

**36. How is your 105-case evaluation dataset structured?**
Stored in version-controlled JSONL and CSV (`datasets/evaluation/`): 22 factual, 16 permission boundary, 10 cross-tenant, 10 stale data, 10 conflicting source, 12 unanswerable, 10 PII, 10 prompt injection, and 5 revocation/cache cases.

**37. Explain why Precision@5 is ~0.205 even when Recall@5 is 1.000.**
Each factual evaluation case has 1 canonical expected document ID. Returning that 1 relevant doc inside 5 returned results caps Precision@5 at `1/5 = 0.20` mathematically.

**38. What metrics gate release?**
Zero unauthorized context exposures, zero cross-tenant leaks, 100% pass on deterministic ACL tests, high Recall@5, citation correctness, abstention accuracy, and PII recall.

**39. What security vulnerabilities are covered in `tests/security/`?**
Unauthenticated access, BOLA/404 oracle prevention, Super-Admin over-privilege, non-admin RBAC denial, pre-retrieval instrumentation across 4 personas, bidirectional cross-tenant isolation, header spoofing, autocomplete title leakage, SQL injection, malicious `.exe` upload signatures, and prompt-injection canary defense.

**40. How does deployment stay 100% free-tier compatible?**
Frontend deploys cleanly to Vercel free tier (Next.js 15, zero paid services). Backend packages into a lightweight CPU Docker image (`infrastructure/hf-space/Dockerfile`) on port 7860 with SQLite + automatic startup seeding — zero GPU or paid DB required.

**41. What are the trade-offs of SQLite vs PostgreSQL+pgvector?**
SQLite is self-contained, zero-ops, and instant for demos/8GB laptops, while PostgreSQL+pgvector unlocks horizontal scaling, native HNSW indexes, and database-enforced Row-Level Security.

**42. What would you build next for a Fortune 500 production rollout?**
Live OAuth connectors (Google Drive, Confluence, SharePoint, Slack Events), hardware KMS envelope encryption, Redis distributed cache with pub/sub policy invalidation, optional transformer embeddings + NLI contradiction model (`deberta-v3-small-mnli`), and continuous OpenTelemetry distributed tracing.
