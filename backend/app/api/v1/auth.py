from __future__ import annotations

from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import (
    REFRESH_COOKIE_NAME,
    REFRESH_COOKIE_PATH,
    create_access_token,
    create_refresh_token,
    decode_token,
    get_client_ip,
    get_current_user,
    hash_password,
    login_rate_limiter,
    verify_dummy_password,
    verify_password,
)
from app.models.auth import User
from app.schemas.auth import ChangePasswordRequest, LoginRequest, LoginResponse, UserOut
from app.services.audit_service import record_audit

router = APIRouter(prefix="/auth", tags=["auth"])


def _set_refresh_cookie(response: Response, refresh_token: str) -> None:
    cfg = get_settings()
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=refresh_token,
        max_age=cfg.refresh_token_expire_days * 24 * 3600,
        httponly=True,
        secure=cfg.https_enabled,
        samesite="lax",
        path=REFRESH_COOKIE_PATH,
    )


def _clear_refresh_cookie(response: Response) -> None:
    cfg = get_settings()
    response.delete_cookie(
        key=REFRESH_COOKIE_NAME,
        httponly=True,
        secure=cfg.https_enabled,
        samesite="lax",
        path=REFRESH_COOKIE_PATH,
    )


def _verify_cookie_csrf(request: Request) -> None:
    """Defense-in-depth CSRF check for cookie-authenticated endpoints (/refresh, /logout)."""
    if not request.headers.get("X-Requested-With"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "CSRF_HEADER_MISSING", "detail": "缺少安全校验请求头"},
        )
    sec_fetch_site = (request.headers.get("Sec-Fetch-Site") or "").strip().lower()
    if sec_fetch_site == "cross-site":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "CSRF_CROSS_SITE", "detail": "拒绝跨站请求"},
        )
    origin = (request.headers.get("Origin") or "").strip()
    host = (request.headers.get("Host") or "").strip().lower()
    if origin and host:
        origin_host = (urlparse(origin).netloc or "").strip().lower()
        if origin_host and origin_host != host:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"code": "CSRF_ORIGIN_MISMATCH", "detail": "请求来源域名不匹配"},
            )


@router.post("/login", response_model=LoginResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> LoginResponse:
    client_ip = get_client_ip(request)
    username = payload.username.strip()
    ip_key = f"ip:{client_ip}"
    acct_key = f"acct:{username.lower()}"

    allowed_ip, retry_ip = login_rate_limiter.check_allowed(ip_key)
    allowed_acct, retry_acct = login_rate_limiter.check_allowed(acct_key)
    if not allowed_ip or not allowed_acct:
        retry_after = max(retry_ip, retry_acct)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={
                "code": "LOGIN_RATE_LIMITED",
                "detail": f"登录失败次数过多，请 {retry_after} 秒后再试",
            },
            headers={"Retry-After": str(retry_after)},
        )

    user = db.scalar(select(User).where(User.username == username))
    if user is None:
        # Equalize Argon2id timing so attackers cannot enumerate valid usernames
        verify_dummy_password(payload.password)
        login_rate_limiter.record_failure(ip_key)
        login_rate_limiter.record_failure(acct_key, max_failures=8)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_CREDENTIALS", "detail": "用户名或密码错误"},
        )

    if not verify_password(payload.password, user.password_hash):
        login_rate_limiter.record_failure(ip_key)
        login_rate_limiter.record_failure(acct_key, max_failures=8)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_CREDENTIALS", "detail": "用户名或密码错误"},
        )

    if not user.is_active:
        login_rate_limiter.record_failure(ip_key)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "USER_DISABLED", "detail": "该账号已被停用，请联系管理员"},
        )

    login_rate_limiter.record_success(ip_key)
    login_rate_limiter.record_success(acct_key)
    access_token = create_access_token(user)
    refresh_token = create_refresh_token(user)
    _set_refresh_cookie(response, refresh_token)

    record_audit(
        db,
        user=user,
        action="login",
        entity_type="user",
        entity_id=user.id,
        summary=f"{user.display_name} 登录系统",
        ip_address=client_ip,
    )
    db.commit()

    return LoginResponse(access_token=access_token, user=UserOut.model_validate(user))


@router.post("/refresh", response_model=LoginResponse)
def refresh_token(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> LoginResponse:
    _verify_cookie_csrf(request)

    raw_cookie = request.cookies.get(REFRESH_COOKIE_NAME)
    if not raw_cookie:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "REFRESH_TOKEN_MISSING", "detail": "登录已过期，请重新登录"},
        )

    payload = decode_token(raw_cookie, expected_type="refresh")
    try:
        user_id = int(payload["sub"])
        token_version = int(payload["tv"])
    except (KeyError, ValueError, TypeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "TOKEN_INVALID", "detail": "刷新凭证无效"},
        ) from exc

    user = db.get(User, user_id)
    if user is None or not user.is_active or int(user.token_version) != token_version:
        _clear_refresh_cookie(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "TOKEN_REVOKED", "detail": "登录状态已失效，请重新登录"},
        )

    new_access = create_access_token(user)
    new_refresh = create_refresh_token(user)
    _set_refresh_cookie(response, new_refresh)
    return LoginResponse(access_token=new_access, user=UserOut.model_validate(user))


@router.post("/logout")
def logout(request: Request, response: Response) -> dict:
    _verify_cookie_csrf(request)
    _clear_refresh_cookie(response)
    return {"status": "ok"}


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)) -> UserOut:
    return UserOut.model_validate(current_user)


@router.put("/password", response_model=LoginResponse)
def change_own_password(
    payload: ChangePasswordRequest,
    request: Request,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> LoginResponse:
    if not verify_password(payload.old_password, current_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "OLD_PASSWORD_WRONG", "detail": "原密码不正确"},
        )

    current_user.password_hash = hash_password(payload.new_password)
    current_user.token_version = int(current_user.token_version) + 1
    db.add(current_user)

    record_audit(
        db,
        user=current_user,
        action="change_password",
        entity_type="user",
        entity_id=current_user.id,
        summary=f"{current_user.display_name} 修改了本人登录密码（旧设备已自动下线）",
        changes={"token_version": {"old": current_user.token_version - 1, "new": current_user.token_version}},
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(current_user)

    new_access = create_access_token(current_user)
    new_refresh = create_refresh_token(current_user)
    _set_refresh_cookie(response, new_refresh)
    return LoginResponse(access_token=new_access, user=UserOut.model_validate(current_user))
