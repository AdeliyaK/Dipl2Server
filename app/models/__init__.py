"""SQLAlchemy ORM модели."""
from app.models.detection import (
    Detection,
    DetectionFrame,
    DetectionStatus,
    VehiclePlate,
)

__all__ = [
    "Detection",
    "DetectionFrame",
    "DetectionStatus",
    "VehiclePlate",
]
