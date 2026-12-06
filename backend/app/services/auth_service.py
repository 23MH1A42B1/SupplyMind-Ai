from datetime import datetime, timedelta, timezone
import hashlib
import secrets
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import create_access_token, hash_password, verify_password
from app.models.auth import Role, User
from app.schemas.auth import (
    ROLE_PERMISSIONS,
    AuthTokenResponse,
    ForgotPasswordRequest,
    ResetPasswordRequest,
    UserLoginRequest,
    UserOut,
    UserRegisterRequest,
)
from app.services.audit_service import record_audit_log


def ensure_roles_seeded(db: Session) -> dict[str, Role]:
    existing = {r.name: r for r in db.query(Role).all()}
    created = False
    for role_name, perms in ROLE_PERMISSIONS.items():
        if role_name not in existing:
            role = Role(
                name=role_name,
                description=f"{role_name} role",
                permissions=perms,
            )
            db.add(role)
            existing[role_name] = role
            created = True
    if created:
        db.commit()
        for r in existing.values():
            db.refresh(r)
    return existing


def to_user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role.name,
        permissions=user.role.permissions,
        department=user.department,
        is_active=user.is_active,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
    )


def register_user(db: Session, payload: UserRegisterRequest, ip: Optional[str] = None) -> AuthTokenResponse:
    roles = ensure_roles_seeded(db)
    existing = db.query(User).filter(User.email == payload.email.lower()).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    # Self-registration prevents arbitrary Admin escalation unless first user
    user_count = db.query(User).count()
    requested_role = payload.role_name
    if requested_role not in roles:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid role '{requested_role}'. Valid roles: {', '.join(roles.keys())}",
        )
    if requested_role == "Admin" and user_count > 0:
        requested_role = "Supply Chain Manager"

    role = roles[requested_role]
    user = User(
        email=payload.email.lower(),
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role_id=role.id,
        department=payload.department,
        is_active=True,
        last_login_at=datetime.now(timezone.utc),
    )
    db.add(user)
    db.flush()
    record_audit_log(
        db,
        action="user.register",
        entity_type="user",
        entity_id=str(user.id),
        user_id=user.id,
        details={"role": role.name},
        ip_address=ip,
    )
    db.commit()
    db.refresh(user)

    settings = get_settings()
    token = create_access_token(subject=str(user.id), role=role.name)
    return AuthTokenResponse(
        access_token=token,
        expires_in_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        user=to_user_out(user),
    )


def login_user(db: Session, payload: UserLoginRequest, ip: Optional[str] = None) -> AuthTokenResponse:
    ensure_roles_seeded(db)
    user = db.query(User).filter(User.email == payload.email.lower()).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account has been deactivated.",
        )

    user.last_login_at = datetime.now(timezone.utc)
    record_audit_log(
        db,
        action="user.login",
        entity_type="user",
        entity_id=str(user.id),
        user_id=user.id,
        ip_address=ip,
    )
    db.commit()
    db.refresh(user)

    settings = get_settings()
    token = create_access_token(subject=str(user.id), role=user.role.name)
    return AuthTokenResponse(
        access_token=token,
        expires_in_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        user=to_user_out(user),
    )


def initiate_password_reset(db: Session, payload: ForgotPasswordRequest) -> dict:
    user = db.query(User).filter(User.email == payload.email.lower()).first()
    if not user:
        return {
            "message": "If an account exists for that email, password reset instructions have been generated.",
            "dev_reset_token": None,
        }
    raw_token = secrets.token_urlsafe(18)
    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    user.reset_token_hash = token_hash
    user.reset_token_expires_at = datetime.now(timezone.utc) + timedelta(minutes=30)
    record_audit_log(
        db,
        action="user.forgot_password",
        entity_type="user",
        entity_id=str(user.id),
        user_id=user.id,
    )
    db.commit()
    settings = get_settings()
    return {
        "message": "Password reset token generated (valid for 30 minutes).",
        "dev_reset_token": raw_token if settings.APP_ENV == "development" else None,
    }


def complete_password_reset(db: Session, payload: ResetPasswordRequest) -> dict:
    user = db.query(User).filter(User.email == payload.email.lower()).first()
    if not user or not user.reset_token_hash or not user.reset_token_expires_at:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired password reset request.",
        )
    expires_at = user.reset_token_expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if datetime.now(timezone.utc) > expires_at:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password reset token has expired.",
        )
    provided_hash = hashlib.sha256(payload.reset_token.encode("utf-8")).hexdigest()
    if not secrets.compare_digest(provided_hash, user.reset_token_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid password reset token.",
        )

    user.password_hash = hash_password(payload.new_password)
    user.reset_token_hash = None
    user.reset_token_expires_at = None
    record_audit_log(
        db,
        action="user.reset_password",
        entity_type="user",
        entity_id=str(user.id),
        user_id=user.id,
    )
    db.commit()
    return {"message": "Password updated successfully."}
