"""Authentication & controlled synthetic demo identity switching."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from apps.api.app.config import get_settings
from apps.api.app.database import get_db
from apps.api.app.deps import build_principal_from_user, get_current_principal
from apps.api.app.models import GroupMembership, Role, SecurityEvent, Tenant, User, UserRole
from apps.api.app.security import create_access_token, rate_limiter, verify_password
from services.authorization import PrincipalContext

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=180)
    password: str = Field(..., min_length=1, max_length=128)


class DemoSwitchRequest(BaseModel):
    user_id: str = Field(..., min_length=3, max_length=64)


def _serialize_principal(db: Session, user: User, principal: PrincipalContext) -> dict:
    tenant = db.get(Tenant, user.tenant_id)
    return {
        "user_id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "tenant_id": user.tenant_id,
        "tenant_name": tenant.name if tenant else user.tenant_id,
        "department": user.department,
        "job_title": user.job_title,
        "roles": sorted(principal.roles),
        "groups": sorted(principal.groups),
        "clearance_level": user.clearance_level,
        "is_external": user.is_external,
        "is_demo_account": user.is_demo_account,
        "can_manage_iam": principal.has_iam_admin_access(),
        "can_view_audit": principal.has_audit_admin_access(),
        "policy_version": principal.policy_version,
    }


@router.get("/demo-accounts")
def list_demo_accounts(db: Session = Depends(get_db)) -> dict:
    settings = get_settings()
    if not settings.demo_mode:
        return {"demo_mode": False, "accounts": []}
    users = db.scalars(select(User).where(User.is_demo_account.is_(True), User.is_active.is_(True)).order_by(User.tenant_id, User.clearance_level.desc())).all()
    tenants = {t.id: t.name for t in db.scalars(select(Tenant)).all()}
    items = []
    for u in users:
        r_ids = list(db.scalars(select(UserRole.role_id).where(UserRole.user_id == u.id)).all())
        g_ids = list(db.scalars(select(GroupMembership.group_id).where(GroupMembership.user_id == u.id)).all())
        items.append({
            "user_id": u.id,
            "email": u.email,
            "full_name": u.full_name,
            "tenant_id": u.tenant_id,
            "tenant_name": tenants.get(u.tenant_id, u.tenant_id),
            "department": u.department,
            "job_title": u.job_title,
            "roles": r_ids,
            "groups": g_ids,
            "clearance_level": u.clearance_level,
            "is_external": u.is_external,
        })
    return {"demo_mode": True, "demo_password_hint": "VaultRAG!Demo2026", "accounts": items}


@router.post("/login")
def login(payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)) -> dict:
    client_ip = request.client.host if request.client else "unknown"
    rate_limiter.check(f"login:{client_ip}", max_requests=25, window_seconds=60)

    user = db.scalar(select(User).where(User.email == payload.email.strip().lower()))
    if user is None or not user.is_active or not verify_password(payload.password, user.password_hash):
        db.add(SecurityEvent(
            id=f"sec_login_{int(datetime.now(timezone.utc).timestamp() * 1000)}",
            tenant_id=user.tenant_id if user else "unknown",
            event_type="login_failed", severity="medium",
            actor_user_id=user.id if user else None,
            target_resource="auth/login", outcome="blocked",
            summary=f"Failed login attempt for email '{payload.email[:80]}'.",
        ))
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")

    user.last_login_at = datetime.now(timezone.utc)
    db.commit()
    token, expires_in = create_access_token(user.id, user.tenant_id)
    principal = build_principal_from_user(db, user)
    response.set_cookie(
        key="vaultrag_session", value=token, httponly=True, samesite="lax",
        secure=get_settings().app_env == "production", max_age=expires_in,
    )
    return {"access_token": token, "token_type": "bearer", "expires_in": expires_in, "user": _serialize_principal(db, user, principal)}


@router.post("/demo-switch")
def demo_switch(payload: DemoSwitchRequest, response: Response, db: Session = Depends(get_db)) -> dict:
    """Controlled identity switcher available strictly when DEMO_MODE=true."""
    if not get_settings().demo_mode:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Demo identity switcher is disabled outside demo mode.")
    user = db.get(User, payload.user_id)
    if user is None or not user.is_active or not user.is_demo_account:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Demo account not found.")
    user.last_login_at = datetime.now(timezone.utc)
    db.commit()
    token, expires_in = create_access_token(user.id, user.tenant_id)
    principal = build_principal_from_user(db, user)
    response.set_cookie(
        key="vaultrag_session", value=token, httponly=True, samesite="lax",
        secure=get_settings().app_env == "production", max_age=expires_in,
    )
    return {"access_token": token, "token_type": "bearer", "expires_in": expires_in, "user": _serialize_principal(db, user, principal)}


@router.post("/logout")
def logout(response: Response) -> dict:
    response.delete_cookie("vaultrag_session")
    return {"status": "signed_out"}


@router.get("/me")
def get_me(principal: PrincipalContext = Depends(get_current_principal), db: Session = Depends(get_db)) -> dict:
    user = db.get(User, principal.user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found.")
    roles = {r.id: r.name for r in db.scalars(select(Role)).all()}
    info = _serialize_principal(db, user, principal)
    info["role_labels"] = [roles.get(rid, rid) for rid in info["roles"]]
    return info
