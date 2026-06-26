"""Pydantic схеми (вход/изход на API)."""
from app.schemas.detection import (
    DetectionAcceptedResponse,
    DetectionListResponse,
    DetectionMetadata,
    DetectionResultResponse,
    DevicePayload,
    PlatePayload,
    VehiclePayload,
)

__all__ = [
    "DetectionAcceptedResponse",
    "DetectionListResponse",
    "DetectionMetadata",
    "DetectionResultResponse",
    "DevicePayload",
    "PlatePayload",
    "VehiclePayload",
]
