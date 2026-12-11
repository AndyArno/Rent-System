from __future__ import annotations

from fastapi import APIRouter

from app.api.v1 import ai_vision, audit, auth, billing, excel_io, lease, property, settings, users

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(audit.router)
api_router.include_router(settings.router)
api_router.include_router(property.router)
api_router.include_router(lease.router)
api_router.include_router(billing.router)
api_router.include_router(excel_io.router)
api_router.include_router(ai_vision.router)
