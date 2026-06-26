"""
Сервиз за работа с детекции: създаване, четене и мапване ORM -> схема.

Слой между routers и базата — routers не докосват ORM директно.
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.detection import Detection, DetectionFrame, DetectionStatus
from app.schemas.detection import (
    DetectionMetadata,
    DetectionResultResponse,
    DevicePayload,
    PlatePayload,
    VehiclePayload,
)


def create_detection(db: Session, metadata: DetectionMetadata) -> Detection:
    """Създава запис със status=pending (кадрите се закачат след запис на диска)."""
    detection = Detection(
        tracker_id=metadata.tracker_id,
        client_timestamp=metadata.timestamp,
        device_lat=metadata.device_lat,
        device_lon=metadata.device_lon,
        device_speed_kmh=metadata.device_speed_kmh,
        device_bearing_deg=metadata.device_bearing_deg,
        status=DetectionStatus.PENDING,
    )
    db.add(detection)
    db.commit()
    db.refresh(detection)
    return detection


def attach_frames(db: Session, detection: Detection, frame_paths: list[str]) -> None:
    """Закача пътищата на записаните кадри към съществуваща детекция."""
    for order, path in enumerate(frame_paths):
        detection.frames.append(DetectionFrame(frame_path=path, frame_order=order))
    db.commit()


def get_detection(db: Session, detection_id: str) -> Detection | None:
    """Зарежда детекция заедно с табели и кадри (eager)."""
    stmt = (
        select(Detection)
        .where(Detection.id == detection_id)
        .options(selectinload(Detection.plates), selectinload(Detection.frames))
    )
    return db.scalars(stmt).first()


def list_detections(
    db: Session,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    limit: int = 100,
    offset: int = 0,
) -> tuple[int, list[Detection]]:
    """Списък от детекции с филтър по интервал на `received_at`."""
    stmt = select(Detection).options(selectinload(Detection.plates))
    if date_from is not None:
        stmt = stmt.where(Detection.received_at >= date_from)
    if date_to is not None:
        stmt = stmt.where(Detection.received_at <= date_to)

    total = len(db.scalars(stmt).all())
    stmt = stmt.order_by(Detection.received_at.desc()).limit(limit).offset(offset)
    items = list(db.scalars(stmt).all())
    return total, items


def to_result_schema(detection: Detection) -> DetectionResultResponse:
    """Мапва ORM модела към изходната схема по контракта."""
    best_plate = detection.plates[0] if detection.plates else None
    return DetectionResultResponse(
        detection_id=detection.id,
        status=detection.status,
        tracker_id=detection.tracker_id,
        received_at=detection.received_at,
        device=DevicePayload(
            lat=detection.device_lat,
            lon=detection.device_lon,
            speed_kmh=detection.device_speed_kmh,
            bearing_deg=detection.device_bearing_deg,
        ),
        vehicle=VehiclePayload(
            speed_kmh=detection.vehicle_speed_kmh,
            bearing_deg=detection.vehicle_bearing_deg,
        ),
        plate=PlatePayload(
            text=best_plate.plate_text if best_plate else None,
            confidence=best_plate.ocr_confidence if best_plate else None,
        ),
    )
