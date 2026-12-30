"""FastAPI dependencies enforcing server-side identity resolution and fail-closed RBAC."""
from __future__ import annotations

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from apps.api.app.database import get_db
from apps.api.app.models import GroupMembership, PolicyVersion, Role, User, UserRole
from apps.api.app.security import decode_access_token
from services.authorization.policy import PrincipalContext


def get_current_policy_version(db: Session) -> int:
    val = db.scalar(select(func.max(PolicyVersion.version)))
    return int(val or 1)


def build_principal_from_user(db: Session, user: User, session_id: str = "") -> PrincipalContext:
    role_rows = db.scalars(
        select(Role.id).join(UserRole, UserRole.role_id == Role.id).where(UserRole.user_id == user.id)
    ).all()
    group_rows = db.scalars(
        select(GroupMembership.group_id).where(GroupMembership.user_id == user.id)
    ).all()
    return PrincipalContext(
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        tenant_id=user.tenant_id,
        department=user.department,
        roles=frozenset(role_rows),
        groups=frozenset(group_rows),
        clearance_level=user.clearance_level,
        is_external=user.is_external,
        is_active=user.is_active,
        policy_version=get_current_policy_version(db),
        session_id=session_id,
    )


def _extract_token(request: Request) -> str | None:
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        token = auth_header[7:].strip()
        if token:
            return token
    cookie_token = request.cookies.get("vaultrag_session")
    if cookie_token:
        return cookie_token
    return None


def get_current_principal(request: Request, db: Session = Depends(get_db)) -> PrincipalContext:
    """Resolve authenticated identity strictly server-side.

    Never trust client-supplied role, clearance, or tenant headers/body fields.
    """
    token = _extract_token(request)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )
    claims = decode_access_token(token)
    user_id = str(claims.get("sub") or "")
    token_tid = str(claims.get("tid") or "")
    if not user_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token subject.")

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User account unavailable.")

    # Fail closed if token tenant claim mismatches authoritative DB record.
    if token_tid and token_tid != user.tenant_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Tenant session mismatch.")

    return build_principal_from_user(db, user, session_id=str(claims.get("sid") or ""))


def require_iam_admin(principal: PrincipalContext = Depends(get_current_principal)) -> PrincipalContext:
    if not principal.has_iam_admin_access():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrative privilege required.",
        )
    return principal


def require_audit_admin(principal: PrincipalContext = Depends(get_current_principal)) -> PrincipalContext:
    if not principal.has_audit_admin_access():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Security audit privilege required.",
        )
    return principal
