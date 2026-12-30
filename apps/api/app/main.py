"""VaultRAG FastAPI application entrypoint."""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, select, text

from apps.api.app.config import get_settings
from apps.api.app.database import SessionLocal, init_db
from apps.api.app.models import Document
from apps.api.app.routers import (
    auth,
    chat,
    dashboard,
    documents,
    evaluation,
    iam,
    ops_admin,
    search,
    security_privacy,
    sources,
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    with SessionLocal() as db:
        count = db.scalar(select(func.count(Document.id))) or 0
        if count == 0:
            from apps.api.app.seed import seed_database

            seed_database(db, force_reset=False)
    yield


settings = get_settings()
app = FastAPI(
    title="VaultRAG API",
    version="1.0.0",
    description="Permission-Aware Enterprise Knowledge Intelligence Platform (Pre-retrieval ACL/ABAC + Hybrid BM25/Dense Retrieval + RRF + Guardrails).",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(dashboard.router)
app.include_router(documents.router)
app.include_router(sources.router)
app.include_router(search.router)
app.include_router(chat.router)
app.include_router(iam.router)
app.include_router(security_privacy.security_router)
app.include_router(security_privacy.privacy_router)
app.include_router(evaluation.router)
app.include_router(ops_admin.freshness_router)
app.include_router(ops_admin.audit_router)
app.include_router(ops_admin.admin_router)


@app.get("/health", tags=["System"])
def health() -> dict:
    return {"status": "ok", "service": "vaultrag-api", "version": "1.0.0"}


@app.get("/ready", tags=["System"])
def ready() -> dict:
    with SessionLocal() as db:
        db.execute(text("SELECT 1"))
        docs = int(db.scalar(select(func.count(Document.id))) or 0)
    return {"status": "ready", "database": "connected", "documents": docs, "demo_mode": settings.demo_mode}
