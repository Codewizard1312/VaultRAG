# VaultRAG Threat Model

| Threat | Mitigation Implemented | Verification Test |
|--------|------------------------|-------------------|
| Broken Object-Level Authorization (BOLA) | Every document/chunk/version/conversation endpoint runs server-side `evaluate_document_access` and returns generic `404` on denial (no existence oracle). | `test_broken_object_level_authorization_returns_404` |
| Cross-Tenant Data Leakage | Hard tenant filter at SQL query + policy engine layer + PostgreSQL RLS policy reference. No role bypasses tenant boundaries. | `test_cross_tenant_isolation_bidirectional` |
| Super-Admin Over-Privilege | `super_admin` has IAM/audit metadata privileges (`clearance=2`) without automatic access to `restricted` content or explicitly denied docs. | `test_super_admin_cannot_read_explicitly_denied_or_restricted_content` |
| Explicit-Deny Bypass | Explicit-deny token check runs before owner, user, group, and role allow-lists. | `test_explicit_deny_overrides_group_and_admin` |
| Client Header / Role Spoofing | Identity resolved exclusively from signed JWT + live DB lookup; `X-Role`/`X-Tenant-Id`/`X-Clearance` headers ignored. | `test_client_header_spoofing_ignored` |
| Stale Permission Cache Leakage | Cache keys hash `tenant + user + scope_fingerprint + policy_version + doc_versions`; every IAM/ACL/doc mutation bumps `policy_version` and clears cache. | `test_cache_key_isolation_and_invalidation` |
| Statistical BM25 IDF Leakage | `bm25_search_authorized()` computes `df`, `idf`, and `avgdl` strictly over authorized chunk slices. | `test_pre_retrieval_instrumentation_proves_zero_unauthorized_chunks_scored` |
| Indirect Prompt Injection | Retrieved docs wrapped in `<evidence trust="untrusted-data">` XML boundaries; spoofing tags stripped; LLM never controls ACLs. | `test_prompt_injection_cannot_exfiltrate_canaries` |
| Sensitive PII Exfiltration | Ingestion + query + output PII redaction; `restricted_pii` blocked from external LLM providers by default. | `test_pii_detection_and_redaction` |
| Malicious File Uploads | Extension allow-list, 10 MB limit, path traversal rejection, blocked executable signatures (`MZ`, `ELF`, `<?php`), HTML script stripping. | `test_sql_injection_and_malicious_upload_blocked` |

## Honest Limitations

- Automated PII detection uses deterministic patterns + contextual rules and is **not** a regulatory compliance certification (GDPR/HIPAA/SOC2 audit requires legal review).
- No prompt-injection filter guarantees 100% immunity against novel adversarial phrasing; VaultRAG relies on **architectural containment** (the LLM cannot grant access or read unauthorized chunks).
- Default `tfidf-lsa-128d-v1` embeddings run fast on CPU without GPU/API costs but capture fewer deep paraphrases than transformer embeddings (`all-MiniLM-L6-v2` is supported via `EMBEDDING_BACKEND=sentence_transformers`).
- Ephemeral free-tier container filesystems reset SQLite state on restart; VaultRAG executes deterministic startup seeding automatically.
