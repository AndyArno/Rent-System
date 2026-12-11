from __future__ import annotations

import base64
import hashlib
import io
import ipaddress
import socket
import time
import zipfile
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from threading import Lock
from typing import Any
from urllib.parse import urlparse

import jwt
from cryptography.fernet import Fernet, InvalidToken
from fastapi import Depends, HTTPException, Request, UploadFile, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.models.auth import User

# OWASP lightweight Argon2 parameters tuned for 2 GiB VPS / MemoryMax=256M
ARGON2_MEMORY_COST = 19456  # 19 MiB
ARGON2_TIME_COST = 2
ARGON2_PARALLELISM = 1

_password_hasher = PasswordHash(
    (
        Argon2Hasher(
            memory_cost=ARGON2_MEMORY_COST,
            time_cost=ARGON2_TIME_COST,
            parallelism=ARGON2_PARALLELISM,
        ),
    )
)

REFRESH_COOKIE_NAME = "rent_refresh_token"
REFRESH_COOKIE_PATH = "/api/v1/auth"
JWT_ALGORITHM = "HS256"

bearer_scheme = HTTPBearer(auto_error=False)


def hash_password(plain_password: str) -> str:
    return _password_hasher.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    try:
        return _password_hasher.verify(plain_password, password_hash)
    except Exception:
        return False


# Precomputed dummy Argon2id hash to equalize login timing when username does not exist
_DUMMY_PASSWORD_HASH = _password_hasher.hash("__rent_constant_time_dummy_pad__")


def verify_dummy_password(plain_password: str) -> None:
    """Run constant-time Argon2id verification against a dummy hash to prevent user enumeration."""
    verify_password(plain_password, _DUMMY_PASSWORD_HASH)


def _derive_fernet_key(secret_key: str) -> bytes:
    digest = hashlib.sha256(secret_key.encode("utf-8")).digest()
    return base64.urlsafe_b64encode(digest)


def encrypt_secret(plaintext: str, settings: Settings | None = None) -> str:
    cfg = settings or get_settings()
    fernet = Fernet(_derive_fernet_key(cfg.secret_key))
    return fernet.encrypt(plaintext.encode("utf-8")).decode("ascii")


def decrypt_secret(ciphertext: str, settings: Settings | None = None) -> str:
    cfg = settings or get_settings()
    fernet = Fernet(_derive_fernet_key(cfg.secret_key))
    try:
        return fernet.decrypt(ciphertext.encode("ascii")).decode("utf-8")
    except InvalidToken as exc:
        raise ValueError("Failed to decrypt secret with current secret_key") from exc


def create_access_token(user: User, settings: Settings | None = None) -> str:
    cfg = settings or get_settings()
    now = datetime.now(timezone.utc)
    exp = now + timedelta(minutes=cfg.access_token_expire_minutes)
    payload = {
        "sub": str(user.id),
        "tv": int(user.token_version),
        "role": user.role,
        "typ": "access",
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    return jwt.encode(payload, cfg.secret_key, algorithm=JWT_ALGORITHM)


def create_refresh_token(user: User, settings: Settings | None = None) -> str:
    cfg = settings or get_settings()
    now = datetime.now(timezone.utc)
    exp = now + timedelta(days=cfg.refresh_token_expire_days)
    payload = {
        "sub": str(user.id),
        "tv": int(user.token_version),
        "typ": "refresh",
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    return jwt.encode(payload, cfg.secret_key, algorithm=JWT_ALGORITHM)


def decode_token(
    token: str,
    *,
    expected_type: str,
    settings: Settings | None = None,
) -> dict[str, Any]:
    cfg = settings or get_settings()
    try:
        payload = jwt.decode(token, cfg.secret_key, algorithms=[JWT_ALGORITHM])
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "TOKEN_EXPIRED", "detail": "登录已过期，请重新登录"},
        ) from exc
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "TOKEN_INVALID", "detail": "无效的登录凭证"},
        ) from exc

    if payload.get("typ") != expected_type:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "TOKEN_TYPE_INVALID", "detail": "凭证类型不匹配"},
        )
    return payload


def get_client_ip(request: Request) -> str:
    """Trust Uvicorn --proxy-headers resolved client.host directly."""
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


class LoginRateLimiter:
    """Bounded in-memory login failure rate limiter supporting per-IP & per-account limits."""

    def __init__(
        self,
        max_failures: int = 5,
        window_seconds: int = 300,
        lockout_seconds: int = 900,
        max_tracked_keys: int = 4096,
    ) -> None:
        self.max_failures = max_failures
        self.window_seconds = window_seconds
        self.lockout_seconds = lockout_seconds
        self.max_tracked_keys = max_tracked_keys
        self._failures: dict[str, deque[float]] = defaultdict(deque)
        self._locked_until: dict[str, float] = {}
        self._lock = Lock()

    def _prune_locked(self, ts: float) -> None:
        expired_locks = [k for k, until in self._locked_until.items() if until <= ts]
        for k in expired_locks:
            del self._locked_until[k]

        cutoff = ts - self.window_seconds
        empty_keys: list[str] = []
        for k, q in self._failures.items():
            while q and q[0] < cutoff:
                q.popleft()
            if not q:
                empty_keys.append(k)
        for k in empty_keys:
            del self._failures[k]

        # Hard cap total tracked keys to prevent memory exhaustion on low-RAM VPS
        while len(self._failures) > self.max_tracked_keys:
            oldest_key = next(iter(self._failures))
            del self._failures[oldest_key]
        while len(self._locked_until) > self.max_tracked_keys:
            oldest_key = next(iter(self._locked_until))
            del self._locked_until[oldest_key]

    def check_allowed(self, key: str, now: float | None = None) -> tuple[bool, int]:
        ts = now if now is not None else time.monotonic()
        with self._lock:
            until = self._locked_until.get(key, 0.0)
            if until > ts:
                return False, max(1, int(until - ts))
            if key in self._locked_until:
                del self._locked_until[key]
            return True, 0

    def record_failure(
        self,
        key: str,
        now: float | None = None,
        *,
        max_failures: int | None = None,
    ) -> None:
        ts = now if now is not None else time.monotonic()
        limit = max_failures if max_failures is not None else self.max_failures
        with self._lock:
            if len(self._failures) >= self.max_tracked_keys or len(self._locked_until) >= self.max_tracked_keys:
                self._prune_locked(ts)
            q = self._failures[key]
            cutoff = ts - self.window_seconds
            while q and q[0] < cutoff:
                q.popleft()
            q.append(ts)
            if len(q) >= limit:
                self._locked_until[key] = ts + self.lockout_seconds
                q.clear()

    def record_success(self, key: str) -> None:
        with self._lock:
            self._failures.pop(key, None)
            self._locked_until.pop(key, None)

    def reset(self) -> None:
        with self._lock:
            self._failures.clear()
            self._locked_until.clear()


_FORBIDDEN_NETWORKS = (
    ipaddress.ip_network("0.0.0.0/8"),
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("100.64.0.0/10"),
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("169.254.0.0/16"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("224.0.0.0/4"),
    ipaddress.ip_network("::/128"),
    ipaddress.ip_network("::1/128"),
    ipaddress.ip_network("fc00::/7"),
    ipaddress.ip_network("fe80::/10"),
    ipaddress.ip_network("ff00::/8"),
)


def _is_forbidden_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if isinstance(ip_obj, ipaddress.IPv6Address) and ip_obj.ipv4_mapped is not None:
        ip_obj = ip_obj.ipv4_mapped
    return any(ip_obj in net for net in _FORBIDDEN_NETWORKS)


def validate_external_http_url(raw_url: str, *, require_https: bool = False) -> str:
    """Validate external LLM Base URL against SSRF (loopback, private, link-local, metadata)."""
    cleaned = (raw_url or "").strip().rstrip("/")
    parsed = urlparse(cleaned)
    allowed_schemes = ("https",) if require_https else ("https", "http")
    if parsed.scheme.lower() not in allowed_schemes:
        scheme_hint = "仅允许 https:// 协议" if require_https else "仅允许 http:// 或 https:// 协议"
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_EXTERNAL_URL", "detail": f"外部 API 地址无效（{scheme_hint}）"},
        )
    if not parsed.hostname or parsed.username or parsed.password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_EXTERNAL_URL", "detail": "外部 API 地址格式无效或包含不允许的凭据信息"},
        )

    host = parsed.hostname.strip().lower().rstrip(".")
    if host in ("localhost",) or host.endswith((".localhost", ".local", ".internal")):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "SSRF_BLOCKED", "detail": "安全策略禁止外部 API 指向本机或内网域名"},
        )

    # 1. Check literal IP addresses immediately
    try:
        literal_ip = ipaddress.ip_address(host)
    except ValueError:
        literal_ip = None

    if literal_ip is not None:
        if _is_forbidden_ip(literal_ip):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "SSRF_BLOCKED", "detail": "安全策略禁止外部 API 指向本机、内网或云元数据 IP"},
            )
        return cleaned

    # 2. Best-effort DNS resolution check (if resolvable, all resolved IPs must be public)
    try:
        infos = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80), type=socket.SOCK_STREAM)
    except OSError:
        infos = []

    for info in infos:
        sockaddr = info[4]
        if not sockaddr:
            continue
        try:
            resolved_ip = ipaddress.ip_address(sockaddr[0])
        except ValueError:
            continue
        if _is_forbidden_ip(resolved_ip):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "SSRF_BLOCKED", "detail": "外部 API 域名解析到内网或本机地址，已被安全策略拦截"},
            )

    return cleaned


async def read_upload_bounded(upload: UploadFile, max_bytes: int, label: str = "文件") -> bytes:
    """Read an uploaded file with a hard byte ceiling so oversized bodies cannot OOM the process."""
    data = await upload.read(max_bytes + 1)
    if not data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "EMPTY_FILE", "detail": f"上传的{label}为空"},
        )
    if len(data) > max_bytes:
        mb = max(1, max_bytes // (1024 * 1024))
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail={"code": "FILE_TOO_LARGE", "detail": f"上传的{label}超过 {mb} MB 大小限制"},
        )
    return data


def verify_safe_xlsx_zip(
    content: bytes,
    *,
    max_uncompressed_bytes: int = 80 * 1024 * 1024,
    max_entries: int = 500,
) -> None:
    """Inspect .xlsx zip metadata before openpyxl parses it to block zip-bomb OOM attacks."""
    try:
        with zipfile.ZipFile(io.BytesIO(content), "r") as zf:
            infos = zf.infolist()
            if len(infos) > max_entries:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={"code": "INVALID_FILE", "detail": "表格文件内部条目过多，疑似异常压缩包"},
                )
            total_uncompressed = 0
            for info in infos:
                total_uncompressed += max(0, int(info.file_size))
                if total_uncompressed > max_uncompressed_bytes:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail={"code": "INVALID_FILE", "detail": "表格文件解压后体积过大，已被安全策略拦截"},
                    )
    except HTTPException:
        raise
    except zipfile.BadZipFile as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_FILE", "detail": "上传的文件不是有效的 .xlsx 表格文件"},
        ) from exc


login_rate_limiter = LoginRateLimiter()


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "UNAUTHORIZED", "detail": "请先登录"},
        )

    payload = decode_token(credentials.credentials, expected_type="access")
    try:
        user_id = int(payload["sub"])
        token_version = int(payload["tv"])
    except (KeyError, ValueError, TypeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "TOKEN_INVALID", "detail": "无效的登录凭证"},
        ) from exc

    user = db.get(User, user_id)
    # 0-second revocation: verify is_active & token_version against DB on every request
    if user is None or not user.is_active or int(user.token_version) != token_version:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "TOKEN_REVOKED", "detail": "登录状态已失效，请重新登录"},
        )
    return user


def require_admin(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "ADMIN_REQUIRED", "detail": "仅系统管理员可执行此操作"},
        )
    return current_user
