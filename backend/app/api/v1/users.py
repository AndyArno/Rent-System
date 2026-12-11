from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_client_ip, hash_password, require_admin
from app.models.auth import User
from app.schemas.auth import UserCreateRequest, UserOut, UserPatchRequest
from app.services.audit_service import record_audit

router = APIRouter(prefix="/users", tags=["users"])


@router.get("", response_model=list[UserOut])
def list_users(
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[UserOut]:
    users = db.scalars(select(User).order_by(User.id.asc())).all()
    return [UserOut.model_validate(u) for u in users]


@router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreateRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> UserOut:
    username = payload.username.strip()
    display_name = payload.display_name.strip()
    existing = db.scalar(select(User).where(User.username == username))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "USERNAME_EXISTS", "detail": f"用户名 '{username}' 已存在"},
        )

    user = User(
        username=username,
        display_name=display_name,
        role=payload.role,
        password_hash=hash_password(payload.password),
        token_version=1,
        is_active=True,
    )
    db.add(user)
    db.flush()

    record_audit(
        db,
        user=admin,
        action="create_user",
        entity_type="user",
        entity_id=user.id,
        summary=f"新建家庭账号 {display_name} ({username})，角色：{payload.role}",
        changes={"username": username, "display_name": display_name, "role": payload.role},
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(user)
    return UserOut.model_validate(user)


@router.patch("/{user_id}", response_model=UserOut)
def update_user(
    user_id: int,
    payload: UserPatchRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> UserOut:
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "USER_NOT_FOUND", "detail": "账号不存在"},
        )

    changes: dict = {}
    summary_parts: list[str] = []

    if payload.display_name is not None:
        new_name = payload.display_name.strip()
        if new_name != target.display_name:
            changes["display_name"] = {"old": target.display_name, "new": new_name}
            summary_parts.append(f"显示名 {target.display_name} -> {new_name}")
            target.display_name = new_name

    if payload.role is not None and payload.role != target.role:
        if target.role == "admin" and payload.role != "admin":
            active_admins = db.scalar(
                select(func.count(User.id)).where(User.role == "admin", User.is_active.is_(True))
            )
            if (active_admins or 0) <= 1:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={"code": "LAST_ADMIN", "detail": "系统至少需要保留一名启用中的管理员"},
                )
        changes["role"] = {"old": target.role, "new": payload.role}
        summary_parts.append(f"角色 {target.role} -> {payload.role}")
        target.role = payload.role

    if payload.is_active is not None and payload.is_active != target.is_active:
        if target.id == admin.id and not payload.is_active:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "CANNOT_DISABLE_SELF", "detail": "不能停用当前正在使用的管理员账号"},
            )
        if target.role == "admin" and not payload.is_active:
            active_admins = db.scalar(
                select(func.count(User.id)).where(User.role == "admin", User.is_active.is_(True))
            )
            if (active_admins or 0) <= 1:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={"code": "LAST_ADMIN", "detail": "不能停用最后一名系统管理员"},
                )
        changes["is_active"] = {"old": target.is_active, "new": payload.is_active}
        summary_parts.append("启用账号" if payload.is_active else "停用账号")
        target.is_active = payload.is_active
        if not payload.is_active:
            target.token_version = int(target.token_version) + 1

    if payload.reset_password is not None:
        target.password_hash = hash_password(payload.reset_password)
        target.token_version = int(target.token_version) + 1
        changes["password_reset"] = True
        summary_parts.append("重置密码并踢出旧设备")

    if summary_parts:
        db.add(target)
        record_audit(
            db,
            user=admin,
            action="update_user",
            entity_type="user",
            entity_id=target.id,
            summary=f"更新账号 {target.display_name} ({target.username})：" + "，".join(summary_parts),
            changes=changes,
            ip_address=get_client_ip(request),
        )
        db.commit()
        db.refresh(target)

    return UserOut.model_validate(target)
