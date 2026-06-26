"""
REST endpoints за детекции (API v1).

  POST /api/v1/detections           — приема кадри + metadata, връща detection_id
  GET  /api/v1/detections/{id}      — резултат за конкретна детекция
  GET  /api/v1/detections           — списък с филтър по период
"""
from __future__ import annotations

import json
import logging
from datetime import datetime

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    UploadFile,
    status,
)
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.schemas.detection import (
    DetectionAcceptedResponse,
    DetectionListResponse,
    DetectionMetadata,
    DetectionResultResponse,
)
from app.services import detection_service, storage
from app.services.pipeline import process_detection

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/detections", tags=["detections"])

# Допустими content type-ове за кадрите.
_ALLOWED_CONTENT_TYPES = {"image/jpeg", "image/jpg"}


def _parse_metadata(raw: str) -> DetectionMetadata:
    """Парсва и валидира JSON `metadata` частта."""
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="metadata не е валиден JSON.",
        )
    try:
        return DetectionMetadata.model_validate(payload)
    except ValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=json.loads(exc.json()),
        )


@router.post(
    "",
    response_model=DetectionAcceptedResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Приема кадри и метаданни; стартира асинхронна обработка.",
)
async def create_detection(
    background_tasks: BackgroundTasks,
    frames: list[UploadFile] = File(..., description="3-5 JPEG кадъра"),
    metadata: str = Form(..., description="JSON metadata обект"),
    db: Session = Depends(get_db),
) -> DetectionAcceptedResponse:
    # --- Валидация: брой кадри ---
    if not (settings.min_frames <= len(frames) <= settings.max_frames):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Очаквани {settings.min_frames}-{settings.max_frames} кадъра, "
            f"получени {len(frames)}.",
        )

    meta = _parse_metadata(metadata)

    # --- Валидация: формат + размер; четене на байтовете ---
    frame_blobs: list[bytes] = []
    for f in frames:
        if f.content_type not in _ALLOWED_CONTENT_TYPES:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Кадър '{f.filename}' не е JPEG (content_type={f.content_type}).",
            )
        data = await f.read()
        if not data:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Кадър '{f.filename}' е празен.",
            )
        if len(data) > settings.max_frame_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"Кадър '{f.filename}' надвишава {settings.max_frame_bytes} байта.",
            )
        frame_blobs.append(data)

    # --- Създаване на запис (pending) + запис на кадрите ---
    detection = detection_service.create_detection(db, meta)
    saved_paths = [
        str(storage.save_frame(detection.id, order, blob))
        for order, blob in enumerate(frame_blobs)
    ]
    detection_service.attach_frames(db, detection, saved_paths)

    # --- Асинхронна обработка извън request-response цикъла ---
    background_tasks.add_task(process_detection, detection.id)

    logger.info("Приета детекция %s (tracker=%s).", detection.id, meta.tracker_id)
    return DetectionAcceptedResponse(status="received", detection_id=detection.id)


@router.get(
    "/{detection_id}",
    response_model=DetectionResultResponse,
    summary="Връща резултата за конкретна детекция.",
)
def get_detection(
    detection_id: str,
    db: Session = Depends(get_db),
) -> DetectionResultResponse:
    detection = detection_service.get_detection(db, detection_id)
    if detection is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Детекция '{detection_id}' не съществува.",
        )
    return detection_service.to_result_schema(detection)


@router.get(
    "",
    response_model=DetectionListResponse,
    summary="Списък с детекции, филтриран по период на получаване.",
)
def list_detections(
    db: Session = Depends(get_db),
    date_from: datetime | None = Query(None, alias="from"),
    date_to: datetime | None = Query(None, alias="to"),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
) -> DetectionListResponse:
    total, items = detection_service.list_detections(
        db, date_from=date_from, date_to=date_to, limit=limit, offset=offset
    )
    return DetectionListResponse(
        total=total,
        items=[detection_service.to_result_schema(d) for d in items],
    )
