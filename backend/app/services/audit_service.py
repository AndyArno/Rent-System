from __future__ import annotations

import json
from typing import Any

from sqlalchemy.orm import Session

from app.models.auth import AuditLog, User


def record_audit(
    db: Session,
    *,
    user: User | None,
    action: str,
    entity_type: str,
    summary: str,
    entity_id: int | None = None,
    building_id: int | None = None,
    room_number: str | None = None,
    changes: dict[str, Any] | None = None,
    ip_address: str | None = None,
    actor_name_override: str | None = None,
) -> AuditLog:
    display_name = (
        actor_name_override
        if actor_name_override is not None
        else (user.display_name if user is not None else "系统")
    )
    entry = AuditLog(
        user_id=user.id if user is not None else None,
        user_display_name=display_name,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        building_id=building_id,
        room_number=room_number,
        summary=summary,
        changes_json=json.dumps(changes or {}, ensure_ascii=False),
        ip_address=ip_address,
    )
    db.add(entry)
    return entry
