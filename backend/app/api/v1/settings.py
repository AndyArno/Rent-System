from __future__ import annotations

import os
import sqlite3
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.background import BackgroundTask

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import (
    decrypt_secret,
    encrypt_secret,
    get_client_ip,
    require_admin,
    validate_external_http_url,
)
from app.models.auth import SystemSetting, User, utcnow
from app.schemas.auth import (
    BackupFileInfo,
    LlmProbeRequest,
    SystemSettingsOut,
    SystemSettingsUpdateRequest,
)
from app.services.audit_service import record_audit
from app.services.settings_service import (
    DEFAULT_ELEC_WARN_X10,
    DEFAULT_VISION_PROMPT_TEMPLATE,
    DEFAULT_WATER_WARN_X10,
    get_setting_map,
    set_setting_value,
)

router = APIRouter(tags=["settings"])


def mask_api_key(plain: str) -> str:
    if not plain:
        return ""
    if len(plain) <= 8:
        return "*" * len(plain)
    return f"{plain[:4]}****{plain[-4:]}"


def _list_recent_backups() -> list[BackupFileInfo]:
    backup_dir = get_settings().resolved_backup_dir
    if not backup_dir.exists() or not backup_dir.is_dir():
        return []
    files: list[BackupFileInfo] = []
    for p in backup_dir.iterdir():
        if p.is_file() and p.suffix.lower() in (".db", ".sqlite", ".sqlite3"):
            st = p.stat()
            files.append(
                BackupFileInfo(
                    filename=p.name,
                    size_bytes=st.st_size,
                    modified_at=datetime.fromtimestamp(st.st_mtime, tz=timezone.utc).replace(tzinfo=None),
                )
            )
    files.sort(key=lambda item: (item.modified_at, item.filename), reverse=True)
    return files[:120]


@router.get("/settings", response_model=SystemSettingsOut)
def read_settings(
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> SystemSettingsOut:
    kv = get_setting_map(db)
    water_warn = int(kv.get("water_usage_warn_threshold_x10") or DEFAULT_WATER_WARN_X10)
    elec_warn = int(kv.get("elec_usage_warn_threshold_x10") or DEFAULT_ELEC_WARN_X10)
    llm_base_url = kv.get("llm_base_url", "")
    llm_vision_model = kv.get("llm_vision_model", "")
    llm_vision_prompt = kv.get("llm_vision_prompt", "").strip() or DEFAULT_VISION_PROMPT_TEMPLATE

    enc_key = kv.get("llm_api_key_enc", "")
    configured = False
    masked = ""
    if enc_key:
        try:
            plain = decrypt_secret(enc_key)
            configured = bool(plain)
            masked = mask_api_key(plain)
        except ValueError:
            configured = False
            masked = "密钥无法解密（请重新填写）"

    return SystemSettingsOut(
        water_usage_warn_threshold_x10=water_warn,
        elec_usage_warn_threshold_x10=elec_warn,
        llm_base_url=llm_base_url,
        llm_vision_model=llm_vision_model,
        llm_vision_prompt=llm_vision_prompt,
        default_llm_vision_prompt=DEFAULT_VISION_PROMPT_TEMPLATE,
        llm_api_key_configured=configured,
        llm_api_key_masked=masked,
        recent_backups=_list_recent_backups(),
    )


@router.put("/settings", response_model=SystemSettingsOut)
def update_settings(
    payload: SystemSettingsUpdateRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> SystemSettingsOut:
    changed_keys: list[str] = []

    if payload.water_usage_warn_threshold_x10 is not None:
        set_setting_value(
            db, "water_usage_warn_threshold_x10", str(payload.water_usage_warn_threshold_x10)
        )
        changed_keys.append("water_usage_warn_threshold_x10")

    if payload.elec_usage_warn_threshold_x10 is not None:
        set_setting_value(
            db, "elec_usage_warn_threshold_x10", str(payload.elec_usage_warn_threshold_x10)
        )
        changed_keys.append("elec_usage_warn_threshold_x10")

    if payload.llm_base_url is not None:
        cleaned_url = payload.llm_base_url.strip().rstrip("/")
        if cleaned_url:
            cleaned_url = validate_external_http_url(cleaned_url, require_https=get_settings().https_enabled)
        set_setting_value(db, "llm_base_url", cleaned_url)
        changed_keys.append("llm_base_url")

    if payload.llm_vision_model is not None:
        set_setting_value(db, "llm_vision_model", payload.llm_vision_model.strip())
        changed_keys.append("llm_vision_model")

    if payload.llm_vision_prompt is not None:
        cleaned_prompt = payload.llm_vision_prompt.strip()
        stored_prompt = "" if (not cleaned_prompt or cleaned_prompt == DEFAULT_VISION_PROMPT_TEMPLATE) else cleaned_prompt
        set_setting_value(db, "llm_vision_prompt", stored_prompt)
        changed_keys.append("llm_vision_prompt")

    if payload.clear_llm_api_key:
        set_setting_value(db, "llm_api_key_enc", "")
        changed_keys.append("llm_api_key_cleared")
    elif payload.llm_api_key is not None and payload.llm_api_key.strip():
        enc = encrypt_secret(payload.llm_api_key.strip())
        set_setting_value(db, "llm_api_key_enc", enc)
        changed_keys.append("llm_api_key_updated")

    if changed_keys:
        record_audit(
            db,
            user=admin,
            action="update_settings",
            entity_type="setting",
            summary=f"更新系统设置：{', '.join(changed_keys)}",
            changes={"keys": changed_keys},
            ip_address=get_client_ip(request),
        )
        db.commit()

    return read_settings(_admin=admin, db=db)


def _resolve_llm_credentials(
    db: Session,
    payload: LlmProbeRequest | None,
    *,
    require_model: bool = False,
) -> tuple[str, str, str]:
    kv = get_setting_map(db)
    saved_base_url = kv.get("llm_base_url", "").strip().rstrip("/")
    override_url = (
        payload.llm_base_url.strip().rstrip("/")
        if (payload and payload.llm_base_url and payload.llm_base_url.strip())
        else ""
    )
    base_url = override_url or saved_base_url
    model = (
        payload.llm_vision_model.strip()
        if (payload and payload.llm_vision_model and payload.llm_vision_model.strip())
        else kv.get("llm_vision_model", "").strip()
    )

    api_key = ""
    if payload and payload.llm_api_key and payload.llm_api_key.strip():
        api_key = payload.llm_api_key.strip()
    else:
        # Prevent exfiltrating the stored API key to an arbitrary unsaved URL
        if override_url and saved_base_url and override_url != saved_base_url:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "LLM_KEY_REQUIRED_FOR_NEW_URL",
                    "detail": "更换 Base URL 测试时请重新输入对应的 API Key（防止已保存密钥泄露到其他地址）",
                },
            )
        enc_key = kv.get("llm_api_key_enc", "")
        if enc_key:
            try:
                api_key = decrypt_secret(enc_key)
            except ValueError as exc:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={"code": "LLM_KEY_INVALID", "detail": "已保存的 API Key 无法解密，请重新输入"},
                ) from exc

    if not base_url or not api_key:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "LLM_NOT_CONFIGURED", "detail": "请先填写 Base URL 和 API Key"},
        )
    base_url = validate_external_http_url(base_url, require_https=get_settings().https_enabled)
    if require_model and not model:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "LLM_MODEL_MISSING", "detail": "请先选择或填写视觉模型名称"},
        )
    return base_url, api_key, model


@router.post("/settings/fetch-llm-models")
async def fetch_llm_models(
    payload: LlmProbeRequest | None = None,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    base_url, api_key, _ = _resolve_llm_credentials(db, payload, require_model=False)
    endpoint = f"{base_url}/models"
    headers = {"Authorization": f"Bearer {api_key}"}

    try:
        async with httpx.AsyncClient(timeout=20.0, follow_redirects=False) as client:
            resp = await client.get(endpoint, headers=headers)
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={"code": "LLM_CONNECT_FAILED", "detail": f"无法拉取模型列表：{exc}"},
        ) from exc

    if resp.status_code >= 400:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={
                "code": "LLM_API_ERROR",
                "detail": f"拉取模型列表失败 ({resp.status_code})：{resp.text[:200]}",
            },
        )

    try:
        raw = resp.json()
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={"code": "LLM_BAD_RESPONSE", "detail": f"模型列表响应不是有效 JSON：{exc}"},
        ) from exc

    entries = raw.get("data") if isinstance(raw, dict) else raw
    if not isinstance(entries, list) and isinstance(raw, dict):
        entries = raw.get("models") or []

    model_ids: list[str] = []
    seen: set[str] = set()
    for item in entries if isinstance(entries, list) else []:
        mid = item.get("id") or item.get("name") if isinstance(item, dict) else (str(item) if item else "")
        mid = str(mid or "").strip()
        if mid and mid not in seen:
            seen.add(mid)
            model_ids.append(mid)
    model_ids.sort()
    return {"models": model_ids, "count": len(model_ids)}


@router.post("/settings/test-llm")
async def test_llm_connection(
    payload: LlmProbeRequest | None = None,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    base_url, api_key, model = _resolve_llm_credentials(db, payload, require_model=True)

    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    endpoint = f"{base_url}/chat/completions"
    body = {
        "model": model,
        "messages": [{"role": "user", "content": "Reply with OK"}],
        "max_tokens": 8,
    }
    try:
        async with httpx.AsyncClient(timeout=20.0, follow_redirects=False) as client:
            resp = await client.post(endpoint, headers=headers, json=body)
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={"code": "LLM_CONNECT_FAILED", "detail": f"无法连接到外部视觉 API：{exc}"},
        ) from exc

    if resp.status_code >= 400:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={
                "code": "LLM_API_ERROR",
                "detail": f"外部视觉 API 返回错误 ({resp.status_code})：{resp.text[:200]}",
            },
        )

    return {"status": "ok", "message": f"外部视觉大模型 API ({model}) 连接正常"}


def _cleanup_file(path: str) -> None:
    try:
        if os.path.exists(path):
            os.remove(path)
    except OSError:
        pass


@router.get("/backups/download-db")
def download_database_backup(
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> FileResponse:
    cfg = get_settings()
    if cfg.database_path == ":memory:":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "MEMORY_DB", "detail": "内存数据库不支持备份下载"},
        )

    src_path: Path = cfg.resolved_database_path
    if not src_path.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "DB_NOT_FOUND", "detail": "数据库文件不存在"},
        )

    record_audit(
        db,
        user=admin,
        action="download_db_backup",
        entity_type="setting",
        summary=f"{admin.display_name} 下载了 SQLite 在线一致性热备快照",
        ip_address=get_client_ip(request),
    )
    db.commit()

    fd, tmp_name = tempfile.mkstemp(prefix="rent-backup-", suffix=".db")
    os.close(fd)

    try:
        src_conn = sqlite3.connect(str(src_path), timeout=5.0)
        dst_conn = sqlite3.connect(tmp_name)
        try:
            src_conn.backup(dst_conn)
        finally:
            dst_conn.close()
            src_conn.close()
    except Exception as exc:
        _cleanup_file(tmp_name)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"code": "BACKUP_FAILED", "detail": f"数据库在线备份失败：{exc}"},
        ) from exc

    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    download_name = f"rent-data-{ts}.db"
    return FileResponse(
        path=tmp_name,
        media_type="application/x-sqlite3",
        filename=download_name,
        background=BackgroundTask(_cleanup_file, tmp_name),
    )
