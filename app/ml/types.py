"""Споделени dataclass-ове за резултатите от ML слоя."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class BBox:
    """Bounding box в пиксели (горен ляв / долен десен ъгъл)."""

    x1: float
    y1: float
    x2: float
    y2: float
    confidence: float = 0.0
    label: str = ""

    @property
    def center(self) -> tuple[float, float]:
        return ((self.x1 + self.x2) / 2.0, (self.y1 + self.y2) / 2.0)

    @property
    def width(self) -> float:
        return max(0.0, self.x2 - self.x1)

    @property
    def height(self) -> float:
        return max(0.0, self.y2 - self.y1)

    @property
    def area(self) -> float:
        return self.width * self.height

    def iou(self, other: "BBox") -> float:
        """Intersection-over-Union с друг bbox (за асоцииране между кадри)."""
        ix1, iy1 = max(self.x1, other.x1), max(self.y1, other.y1)
        ix2, iy2 = min(self.x2, other.x2), min(self.y2, other.y2)
        iw, ih = max(0.0, ix2 - ix1), max(0.0, iy2 - iy1)
        inter = iw * ih
        union = self.area + other.area - inter
        return inter / union if union > 0 else 0.0

    def to_dict(self) -> dict:
        return {
            "x1": round(self.x1, 2),
            "y1": round(self.y1, 2),
            "x2": round(self.x2, 2),
            "y2": round(self.y2, 2),
        }


@dataclass
class FrameDetection:
    """Детекции в рамките на един кадър."""

    frame_index: int
    vehicles: list[BBox] = field(default_factory=list)
    plates: list[BBox] = field(default_factory=list)


@dataclass
class PlateResult:
    """Резултат от ANPR за една табела."""

    text: str
    confidence: float
    bbox: BBox | None = None


@dataclass
class VehicleMotion:
    """Изчислено относително движение на засечения автомобил."""

    speed_kmh: float | None = None
    bearing_deg: float | None = None
