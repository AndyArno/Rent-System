from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field

# Project root directory
BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_DIR.parent

INSECURE_DEV_SECRET_KEY = "DEV_ONLY_INSECURE_SECRET_KEY_CHANGE_IN_CONFIG_YAML_32B"


class Settings(BaseModel):
    secret_key: str = Field(default=INSECURE_DEV_SECRET_KEY)
    database_path: str = Field(default="data/data.db")
    backup_dir: str = Field(default="data/backups")
    https_enabled: bool = Field(default=False)
    host: str = Field(default="127.0.0.1")
    port: int = Field(default=8080)
    access_token_expire_minutes: int = Field(default=30)
    refresh_token_expire_days: int = Field(default=180)
    log_level: str = Field(default="INFO")

    @property
    def resolved_database_path(self) -> Path:
        p = Path(self.database_path)
        if not p.is_absolute():
            p = PROJECT_ROOT / p
        return p

    @property
    def resolved_backup_dir(self) -> Path:
        p = Path(self.backup_dir)
        if not p.is_absolute():
            p = PROJECT_ROOT / p
        return p

    @property
    def sqlalchemy_database_url(self) -> str:
        if self.database_path == ":memory:":
            return "sqlite:///:memory:"
        db_path = self.resolved_database_path
        return f"sqlite:///{db_path.as_posix()}"


def _load_yaml_config(config_path: Path) -> dict[str, Any]:
    if not config_path.exists():
        return {}
    with config_path.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    if not isinstance(data, dict):
        return {}
    return data


def load_settings(config_file: str | Path | None = None) -> Settings:
    cfg_env = os.environ.get("RENT_CONFIG_FILE")
    cfg_path = (
        Path(config_file)
        if config_file
        else Path(cfg_env)
        if cfg_env
        else PROJECT_ROOT / "config.yaml"
    )
    raw = _load_yaml_config(cfg_path)

    # Environment overrides (useful for tests & systemd)
    env_map = {
        "RENT_SECRET_KEY": "secret_key",
        "RENT_DATABASE_PATH": "database_path",
        "RENT_BACKUP_DIR": "backup_dir",
        "RENT_HTTPS_ENABLED": "https_enabled",
        "RENT_HOST": "host",
        "RENT_PORT": "port",
        "RENT_ACCESS_TOKEN_EXPIRE_MINUTES": "access_token_expire_minutes",
        "RENT_REFRESH_TOKEN_EXPIRE_DAYS": "refresh_token_expire_days",
        "RENT_LOG_LEVEL": "log_level",
    }
    for env_key, field_name in env_map.items():
        val = os.environ.get(env_key)
        if val is not None:
            raw[field_name] = val

    return Settings(**raw)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return load_settings()


def reset_settings_cache() -> None:
    get_settings.cache_clear()


def validate_production_settings(settings: Settings) -> None:
    """Fail fast in HTTPS/production mode if secret_key is missing, default, or too short."""
    if not settings.https_enabled:
        return
    key = (settings.secret_key or "").strip()
    if key == INSECURE_DEV_SECRET_KEY or len(key) < 32:
        raise RuntimeError(
            "Refusing to start in HTTPS/production mode with default or <32-byte secret_key. "
            "Configure a strong random secret_key in config.yaml or RENT_SECRET_KEY."
        )
