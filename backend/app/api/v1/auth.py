from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_admin
from app.core.database import get_db
from app.models.auth import Role, User
from app.schemas.auth import (
    AuthTokenResponse,
    ForgotPasswordRequest,
    ResetPasswordRequest,
    RoleUpdateRequest,
    UserLoginRequest,
    UserOut,
    UserProfileUpdate,
    UserRegisterRequest,
)
from app.services.audit_service import record_audit_log
from app.services.auth_service import (
    complete_password_reset,
    initiate_password_reset,
    login_user,
    register_user,
    to_user_out,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/register", response_model=AuthTokenResponse, status_code=201)
def register(payload: UserRegisterRequest, request: Request, db: Session = Depends(get_db)):
    ip = request.client.host if request.client else None
    return register_user(db, payload, ip=ip)


@router.post("/login", response_model=AuthTokenResponse)
def login(payload: UserLoginRequest, request: Request, db: Session = Depends(get_db)):
    ip = request.client.host if request.client else None
    return login_user(db, payload, ip=ip)


@router.post("/logout")
def logout(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    record_audit_log(
        db,
        action="user.logout",
        entity_type="user",
        entity_id=str(current_user.id),
        user_id=current_user.id,
    )
    db.commit()
    return {"message": "Logged out successfully."}


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)):
    return to_user_out(current_user)


@router.put("/me", response_model=UserOut)
def update_me(
    payload: UserProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.full_name is not None:
        current_user.full_name = payload.full_name.strip()
    if payload.department is not None:
        current_user.department = payload.department.strip()
    record_audit_log(
        db,
        action="user.profile_update",
        entity_type="user",
        entity_id=str(current_user.id),
        user_id=current_user.id,
    )
    db.commit()
    db.refresh(current_user)
    return to_user_out(current_user)


@router.post("/forgot-password")
def forgot_password(payload: ForgotPasswordRequest, db: Session = Depends(get_db)):
    return initiate_password_reset(db, payload)


@router.post("/reset-password")
def reset_password(payload: ResetPasswordRequest, db: Session = Depends(get_db)):
    return complete_password_reset(db, payload)


@router.get("/users", response_model=list[UserOut])
def list_users(
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    users = db.query(User).order_by(User.created_at.desc()).all()
    return [to_user_out(u) for u in users]


@router.patch("/users/{user_id}/role", response_model=UserOut)
def update_user_role(
    user_id: int,
    payload: RoleUpdateRequest,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.id == user_id).first()
    role = db.query(Role).filter(Role.name == payload.role_name).first()
    if not user or not role:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="User or role not found.")
    user.role_id = role.id
    if payload.is_active is not None:
        user.is_active = payload.is_active
    record_audit_log(
        db,
        action="user.role_update",
        entity_type="user",
        entity_id=str(user.id),
        user_id=admin_user.id,
        details={"role": role.name, "is_active": user.is_active},
    )
    db.commit()
    db.refresh(user)
    return to_user_out(user)
