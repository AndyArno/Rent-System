from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user, read_upload_bounded
from app.models.auth import User
from app.services.ai_vision_service import (
    MAX_RAW_IMAGE_BYTES,
    parse_handwritten_notebook_images,
    rematch_parsed_items,
)

MAX_VISION_FILES_PER_REQUEST = 12
MAX_VISION_TOTAL_BYTES = 24 * 1024 * 1024

router = APIRouter(prefix="/ai-vision", tags=["ai-vision"])


class RematchRequest(BaseModel):
    building_id: int
    year: int
    month: int
    notebook_date: str | None = None
    raw_items: list[dict[str, Any]] = Field(default_factory=list)


@router.post("/parse")
async def parse_notebook_photos(
    building_id: int | None = Form(default=None),
    year: int = Form(...),
    month: int = Form(...),
    files: list[UploadFile] = File(...),
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    if len(files) > MAX_VISION_FILES_PER_REQUEST:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "TOO_MANY_IMAGES",
                "detail": f"单次最多上传 {MAX_VISION_FILES_PER_REQUEST} 张照片，请分批识别",
            },
        )
    images_bytes: list[bytes] = []
    total_bytes = 0
    for f in files:
        chunk = await read_upload_bounded(f, MAX_RAW_IMAGE_BYTES, label="图片")
        total_bytes += len(chunk)
        if total_bytes > MAX_VISION_TOTAL_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail={"code": "IMAGES_TOTAL_TOO_LARGE", "detail": "单次上传照片总大小超过 24 MB 限制"},
            )
        images_bytes.append(chunk)
    return await parse_handwritten_notebook_images(
        db,
        building_id=building_id,
        year=year,
        month=month,
        images_bytes=images_bytes,
    )


@router.post("/rematch")
def rematch_notebook_items(
    payload: RematchRequest,
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return rematch_parsed_items(
        db,
        building_id=payload.building_id,
        year=payload.year,
        month=payload.month,
        raw_items=payload.raw_items,
        notebook_date=payload.notebook_date,
    )
