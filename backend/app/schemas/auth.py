from datetime import datetime
from typing import Optional
from pydantic import BaseModel, EmailStr, Field


ROLE_PERMISSIONS = {
    "Admin": {
        "modules": ["*"],
        "can_write": True,
        "can_manage_users": True,
        "can_train_models": True,
        "can_reset_demo": True,
    },
    "Supply Chain Manager": {
        "modules": [
            "dashboard", "inventory", "demand", "stockout", "shipments", "eta",
            "weather", "suppliers", "supplier_risk", "anomalies", "assistant",
            "reports", "scenarios", "documents",
        ],
        "can_write": True,
        "can_manage_users": False,
        "can_train_models": True,
        "can_reset_demo": False,
    },
    "Inventory Manager": {
        "modules": ["dashboard", "inventory", "demand", "stockout", "assistant", "reports", "scenarios"],
        "can_write": True,
        "can_manage_users": False,
        "can_train_models": True,
        "can_reset_demo": False,
    },
    "Logistics Manager": {
        "modules": ["dashboard", "shipments", "eta", "weather", "assistant", "reports", "scenarios"],
        "can_write": True,
        "can_manage_users": False,
        "can_train_models": True,
        "can_reset_demo": False,
    },
    "Viewer": {
        "modules": [
            "dashboard", "inventory", "demand", "stockout", "shipments", "eta",
            "weather", "suppliers", "supplier_risk", "anomalies", "assistant",
            "reports", "scenarios",
        ],
        "can_write": False,
        "can_manage_users": False,
        "can_train_models": False,
        "can_reset_demo": False,
    },
}


class UserRegisterRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=150)
    password: str = Field(min_length=8, max_length=128)
    role_name: str = Field(default="Supply Chain Manager")
    department: Optional[str] = Field(default=None, max_length=100)


class UserLoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1)


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    email: EmailStr
    reset_token: str = Field(min_length=6)
    new_password: str = Field(min_length=8, max_length=128)


class UserProfileUpdate(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=150)
    department: Optional[str] = Field(default=None, max_length=100)


class UserOut(BaseModel):
    id: int
    email: str
    full_name: str
    role: str
    permissions: dict
    department: Optional[str] = None
    is_active: bool
    last_login_at: Optional[datetime] = None
    created_at: datetime


class AuthTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in_minutes: int
    user: UserOut


class RoleUpdateRequest(BaseModel):
    role_name: str
    is_active: Optional[bool] = None
