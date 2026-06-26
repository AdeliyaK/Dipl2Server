"""
Pydantic схеми. Изходните модели съответстват ТОЧНО на API контракта,
дефиниран в заданието (виж README), за да съвпадат с Android клиента.
"""
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.detection import DetectionStatus


# ----------------------------------------------------------------------
#  Вход: metadata частта на multipart заявката
# ----------------------------------------------------------------------
class DetectionMetadata(BaseModel):
    """JSON `metadata` обектът, изпратен от клиента заедно с кадрите."""

    tracker_id: str = Field(..., min_length=1, max_length=128)
    timestamp: datetime  # ISO 8601
    device_lat: float = Field(..., ge=-90, le=90)
    device_lon: float = Field(..., ge=-180, le=180)
    device_speed_kmh: float = Field(..., ge=0)
    device_bearing_deg: float = Field(..., ge=0, le=360)


# ----------------------------------------------------------------------
#  Изход: незабавен отговор при POST
# ----------------------------------------------------------------------
class DetectionAcceptedResponse(BaseModel):
    """Връща се веднага след приемане; обработката продължава асинхронно."""

    status: str = "received"
    detection_id: str


# ----------------------------------------------------------------------
#  Изход: GET резултат
# ----------------------------------------------------------------------
class DevicePayload(BaseModel):
    lat: float
    lon: float
    speed_kmh: float
    bearing_deg: float


class VehiclePayload(BaseModel):
    speed_kmh: float | None = None
    bearing_deg: float | None = None


class PlatePayload(BaseModel):
    text: str | None = None
    confidence: float | None = None


class DetectionResultResponse(BaseModel):
    """Пълен резултат за една детекция (точно по контракта)."""

    detection_id: str
    status: DetectionStatus
    tracker_id: str
    received_at: datetime
    device: DevicePayload
    vehicle: VehiclePayload
    plate: PlatePayload

    model_config = ConfigDict(use_enum_values=True)


class DetectionListResponse(BaseModel):
    """Отговор за `GET /detections?from=&to=` (списък + общ брой)."""

    total: int
    items: list[DetectionResultResponse]
