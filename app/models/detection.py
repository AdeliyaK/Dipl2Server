"""
ORM модели за схемата от заданието.

Връзки:
    Detection 1 --- N DetectionFrame   (получените кадри)
    Detection 1 --- N VehiclePlate     (разпознати табели; обикновено 1)
"""
import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class DetectionStatus(str, enum.Enum):
    """Жизнен цикъл на обработката на една заявка."""

    PENDING = "pending"
    PROCESSED = "processed"
    FAILED = "failed"


def _new_uuid() -> str:
    return str(uuid.uuid4())


class Detection(Base):
    __tablename__ = "detections"

    # Стрингов UUID PK — връща се директно на клиента като `detection_id`.
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)

    tracker_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)

    # Момент на постъпване на сървъра.
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )
    # Времеви маркер, докладван от клиента (от metadata).
    client_timestamp: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # --- Телеметрия на устройството (от клиента) ---
    device_lat: Mapped[float] = mapped_column(Float, nullable=False)
    device_lon: Mapped[float] = mapped_column(Float, nullable=False)
    device_speed_kmh: Mapped[float] = mapped_column(Float, nullable=False)
    device_bearing_deg: Mapped[float] = mapped_column(Float, nullable=False)

    # --- Изчислени от сървъра стойности (nullable до приключване на обработката) ---
    vehicle_speed_kmh: Mapped[float | None] = mapped_column(Float, nullable=True)
    vehicle_bearing_deg: Mapped[float | None] = mapped_column(Float, nullable=True)

    status: Mapped[DetectionStatus] = mapped_column(
        Enum(DetectionStatus, name="detection_status"),
        default=DetectionStatus.PENDING,
        nullable=False,
        index=True,
    )
    # Кратко описание на грешка при status=failed.
    error: Mapped[str | None] = mapped_column(Text, nullable=True)

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    # --- Релации ---
    frames: Mapped[list["DetectionFrame"]] = relationship(
        back_populates="detection",
        cascade="all, delete-orphan",
        order_by="DetectionFrame.frame_order",
    )
    plates: Mapped[list["VehiclePlate"]] = relationship(
        back_populates="detection",
        cascade="all, delete-orphan",
        order_by="VehiclePlate.ocr_confidence.desc()",
    )


class VehiclePlate(Base):
    __tablename__ = "vehicle_plates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    detection_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("detections.id", ondelete="CASCADE"), index=True, nullable=False
    )

    plate_text: Mapped[str] = mapped_column(String(32), nullable=False)
    ocr_confidence: Mapped[float] = mapped_column(Float, nullable=False)
    # bbox като JSON: {"x1":..,"y1":..,"x2":..,"y2":..}
    plate_bbox: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    detection: Mapped["Detection"] = relationship(back_populates="plates")


class DetectionFrame(Base):
    __tablename__ = "detection_frames"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    detection_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("detections.id", ondelete="CASCADE"), index=True, nullable=False
    )

    # Съхраняваме път до файла (frame_blob е алтернатива, но е тежко за DB).
    frame_path: Mapped[str] = mapped_column(String(512), nullable=False)
    frame_order: Mapped[int] = mapped_column(Integer, nullable=False)

    detection: Mapped["Detection"] = relationship(back_populates="frames")
