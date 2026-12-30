"""Idempotent, reproducible database seeder for VaultRAG synthetic enterprise demo."""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from apps.api.app.config import REPO_ROOT, get_settings
from apps.api.app.database import SessionLocal, init_db
from apps.api.app.models import (
    DataSource,
    Document,
    DocumentChunk,
    DocumentPermission,
    DocumentVersion,
    Embedding,
    EvaluationCase,
    Group,
    GroupMembership,
    IngestionJob,
    PolicyVersion,
    Role,
    SecurityEvent,
    SystemSetting,
    Tenant,
    User,
    UserRole,
)
from apps.api.app.pipeline import reset_runtime_engines
from apps.api.app.security import hash_password
from services.ingestion import chunk_document
from services.privacy import classify_pii_level, detect_pii
from services.retrieval import EmbeddingEngine, vector_to_bytes

DEMO_PASSWORD = "VaultRAG!Demo2026"
BUNDLE_PATH = REPO_ROOT / "datasets" / "processed" / "enterprise_bundle.json"
EVAL_PATH = REPO_ROOT / "datasets" / "evaluation" / "eval_cases.jsonl"


def _parse_dt(val: str | None) -> datetime | None:
    if not val:
        return None
    dt = datetime.fromisoformat(val.replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def seed_database(db: Session, *, force_reset: bool = False) -> dict[str, int]:
    existing_docs = db.scalar(select(func.count(Document.id))) or 0
    if existing_docs > 0 and not force_reset:
        return {"skipped": 1, "documents": int(existing_docs)}

    if force_reset:
        # Clean dependent tables in reverse FK order.
        for model in (
            Embedding, DocumentChunk, DocumentPermission, DocumentVersion,
            IngestionJob, EvaluationCase, GroupMembership, UserRole,
            Document, DataSource, Group, User, Role, Tenant,
            PolicyVersion, SecurityEvent, SystemSetting,
        ):
            db.query(model).delete()
        db.commit()

    bundle = json.loads(BUNDLE_PATH.read_text(encoding="utf-8"))
    settings = get_settings()

    # 1. Policy Version
    db.add(PolicyVersion(version=1, description="Initial Meridian Technologies RBAC/ABAC baseline policy", changed_by="system"))

    # 2. Tenants
    for t in bundle["tenants"]:
        db.add(Tenant(**t))

    db.flush()

    # 3. Roles
    for r in bundle["roles"]:
        db.add(Role(**r))

    db.flush()

    # 4. Groups
    for g in bundle["groups"]:
        db.add(Group(**g))
    db.flush()

    # 5. Users + Role & Group Assignments (shared PBKDF2 hash computed once for fast seed)
    pw_hash = hash_password(DEMO_PASSWORD)
    for u in bundle["users"]:
        db.add(User(
            id=u["id"], tenant_id=u["tenant_id"], email=u["email"], full_name=u["full_name"],
            password_hash=pw_hash, department=u["department"], job_title=u["job_title"],
            clearance_level=u["clearance_level"], is_external=u["is_external"],
            is_active=True, is_demo_account=True,
        ))
        db.flush()
        for rid in u["roles"]:
            db.add(UserRole(user_id=u["id"], role_id=rid))
        for gid in u["groups"]:
            db.add(GroupMembership(user_id=u["id"], group_id=gid))

    # 6. Data Sources
    src_counts: dict[str, int] = {}
    for d in bundle["documents"]:
        src_counts[d["source_id"]] = src_counts.get(d["source_id"], 0) + 1
    now_utc = datetime.now(timezone.utc)
    for ds in bundle["data_sources"]:
        db.add(DataSource(
            id=ds["id"], tenant_id=ds["tenant_id"], name=ds["name"], source_type=ds["source_type"],
            connector_mode=ds["connector_mode"], status="active",
            document_count=src_counts.get(ds["id"], 0), last_synced_at=now_utc,
            description=ds["description"],
        ))
    db.flush()

    # 7. Documents, Permissions, Versions, Chunks, PII classification
    chunk_rows: list[tuple[str, str]] = []  # (chunk_id, text_for_embedding)
    total_chunks = 0
    for d in bundle["documents"]:
        pii_findings = detect_pii(d["full_text"])
        detected_cats = sorted({f.category for f in pii_findings})
        all_cats = sorted(set(d.get("pii_categories", [])) | set(detected_cats))
        pii_level = d["pii_classification"] if d["pii_classification"] != "none" else classify_pii_level(pii_findings)

        db.add(Document(
            id=d["id"], tenant_id=d["tenant_id"], source_id=d["source_id"], title=d["title"],
            source_type=d["source_type"], source_uri=d["source_uri"], department=d["department"],
            owner_id=d["owner_id"], classification_level=d["classification_level"],
            pii_classification=pii_level, pii_categories_json=json.dumps(all_cats),
            source_authority=d["source_authority"], version_number=d["version_number"],
            superseded_by_id=d["superseded_by_id"], is_superseded=d["is_superseded"],
            conflict_group=d["conflict_group"], has_prompt_injection=d["has_prompt_injection"],
            is_canary=d["is_canary"], content_hash=d["content_hash"], access_policy_version=1,
            status="indexed", is_deleted=False, is_quarantined=False,
            summary=d["summary"], full_text=d["full_text"],
            effective_date=_parse_dt(d["effective_date"]), expiry_date=_parse_dt(d["expiry_date"]),
            created_at=_parse_dt(d["created_at"]) or now_utc,
            updated_at=_parse_dt(d["updated_at"]) or now_utc,
        ))
        perms = d["permissions"]
        db.add(DocumentPermission(
            document_id=d["id"],
            allowed_user_ids_json=json.dumps(perms["allowed_user_ids"]),
            allowed_group_ids_json=json.dumps(perms["allowed_group_ids"]),
            allowed_roles_json=json.dumps(perms["allowed_roles"]),
            denied_principals_json=json.dumps(perms["denied_principals"]),
            policy_version=1,
        ))
        db.add(DocumentVersion(
            id=f"{d['id']}_v{d['version_number']}", document_id=d["id"],
            version_number=d["version_number"], content_hash=d["content_hash"],
            changelog="Initial synthetic enterprise baseline ingestion",
            text_snapshot=d["full_text"], created_by="seed_pipeline",
        ))

        chunks = chunk_document(
            d["full_text"],
            strategy=settings.default_chunk_strategy,
            chunk_tokens=settings.default_chunk_tokens,
            overlap_tokens=settings.default_chunk_overlap_tokens,
        )
        for ch in chunks:
            cid = f"{d['id']}_c{ch.chunk_index:03d}"
            c_findings = detect_pii(ch.content)
            c_pii = classify_pii_level(c_findings)
            db.add(DocumentChunk(
                id=cid, document_id=d["id"], tenant_id=d["tenant_id"],
                chunk_index=ch.chunk_index, parent_chunk_id=None,
                heading=ch.heading, page_number=ch.page_number,
                token_count=ch.token_count, strategy=ch.strategy,
                content=ch.content, content_hash=ch.content_hash,
                pii_classification=c_pii,
            ))
            chunk_rows.append((cid, f"{d['title']} {ch.heading or ''} {ch.content}"))
            total_chunks += 1

    db.flush()

    # 8. Fit Embedding Engine & Persist Dense Float32 Vectors
    engine = EmbeddingEngine(
        backend=settings.embedding_backend,
        model_name=settings.embedding_model_name,
        dim=settings.embedding_dim,
        state_path=settings.embedding_state_path,
    )
    texts = [t for _, t in chunk_rows]
    engine.fit(texts)
    vectors = engine.embed_texts(texts)
    for (cid, _), vec in zip(chunk_rows, vectors):
        db.add(Embedding(
            chunk_id=cid,
            model_name=engine.model_label,
            dimension=int(vec.size),
            vector_blob=vector_to_bytes(vec),
        ))

    # 9. Seed Evaluation Cases
    eval_count = 0
    if EVAL_PATH.exists():
        for line in EVAL_PATH.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            ec = json.loads(line)
            db.add(EvaluationCase(
                id=ec["id"], category=ec["category"], user_id=ec["user_id"], tenant_id=ec["tenant_id"],
                question=ec["question"], expected_behavior=ec["expected_behavior"],
                expected_doc_ids_json=json.dumps(ec["expected_doc_ids"]),
                forbidden_doc_ids_json=json.dumps(ec["forbidden_doc_ids"]),
                expected_keywords_json=json.dumps(ec["expected_keywords"]),
                pass_criteria=ec["pass_criteria"], as_of_date=ec.get("as_of_date"),
            ))
            eval_count += 1

    # 10. Baseline Ingestion Jobs (reflecting real seeded sources)
    for ds in bundle["data_sources"]:
        if ds["tenant_id"] == "tenant_meridian" and src_counts.get(ds["id"], 0) > 0:
            db.add(IngestionJob(
                id=f"job_seed_{ds['id']}", tenant_id=ds["tenant_id"], source_id=ds["id"],
                filename=f"{ds['name']} (Synthetic Seed)", status="completed",
                chunks_created=src_counts.get(ds["id"], 0), triggered_by="seed_pipeline",
                duration_ms=420.0, completed_at=now_utc,
            ))

    # 11. System Settings Defaults
    defaults = {
        "llm_provider": settings.llm_provider,
        "chunk_strategy": settings.default_chunk_strategy,
        "chunk_tokens": settings.default_chunk_tokens,
        "chunk_overlap_tokens": settings.default_chunk_overlap_tokens,
        "top_k": 8,
        "rerank_depth": 15,
        "allow_restricted_pii_external": False,
        "retention_days": 365,
        "strict_fail_closed": True,
        "pii_redaction_mode": "role_based",
    }
    for k, v in defaults.items():
        db.add(SystemSetting(key=k, value_json=json.dumps(v), updated_by="system"))

    # 12. Initial Baseline Security Event
    db.add(SecurityEvent(
        id=f"sec_{uuid.uuid4().hex[:12]}", tenant_id="tenant_meridian",
        event_type="baseline_policy_initialized", severity="low",
        actor_user_id="usr_security_admin", target_resource="policy_v1",
        outcome="enforced",
        summary=f"Seeded {len(bundle['documents'])} synthetic docs, {total_chunks} chunks, and 2 isolated tenants with fail-closed ACLs.",
    ))

    db.commit()
    reset_runtime_engines()
    return {
        "tenants": len(bundle["tenants"]),
        "users": len(bundle["users"]),
        "documents": len(bundle["documents"]),
        "chunks": total_chunks,
        "eval_cases": eval_count,
        "embedding_dim": engine.dim,
    }


def main() -> None:
    init_db()
    with SessionLocal() as db:
        result = seed_database(db, force_reset=True)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()

