from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    display_name: str
    role: Literal["admin", "member"]
    is_active: bool
    created_at: datetime
    updated_at: datetime


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=64)
    password: str = Field(..., min_length=1, max_length=128)


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class ChangePasswordRequest(BaseModel):
    old_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=6, max_length=128)


class UserCreateRequest(BaseModel):
    username: str = Field(..., min_length=2, max_length=64)
    display_name: str = Field(..., min_length=1, max_length=64)
    password: str = Field(..., min_length=6, max_length=128)
    role: Literal["admin", "member"] = "member"


class UserPatchRequest(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=64)
    role: Literal["admin", "member"] | None = None
    is_active: bool | None = None
    reset_password: str | None = Field(default=None, min_length=6, max_length=128)


class AuditLogOut(BaseModel):
    id: int
    user_id: int | None
    user_display_name: str
    action: str
    entity_type: str
    entity_id: int | None
    building_id: int | None
    room_number: str | None
    summary: str
    changes: dict[str, Any]
    ip_address: str | None
    created_at: datetime
    can_undo: bool = False
    is_reverted: bool = False


class AuditLogPageOut(BaseModel):
    items: list[AuditLogOut]
    total: int
    page: int
    page_size: int


class BackupFileInfo(BaseModel):
    filename: str
    size_bytes: int
    modified_at: datetime


class SystemSettingsOut(BaseModel):
    water_usage_warn_threshold_x10: int = 300
    elec_usage_warn_threshold_x10: int = 5000
    llm_base_url: str = ""
    llm_vision_model: str = ""
    llm_vision_prompt: str = ""
    default_llm_vision_prompt: str = ""
    llm_api_key_configured: bool = False
    llm_api_key_masked: str = ""
    recent_backups: list[BackupFileInfo] = Field(default_factory=list)


class SystemSettingsUpdateRequest(BaseModel):
    water_usage_warn_threshold_x10: int | None = Field(default=None, ge=10)
    elec_usage_warn_threshold_x10: int | None = Field(default=None, ge=10)
    llm_base_url: str | None = None
    llm_vision_model: str | None = None
    llm_vision_prompt: str | None = None
    llm_api_key: str | None = None
    clear_llm_api_key: bool = False


class LlmProbeRequest(BaseModel):
    llm_base_url: str | None = None
    llm_api_key: str | None = None
    llm_vision_model: str | None = None
