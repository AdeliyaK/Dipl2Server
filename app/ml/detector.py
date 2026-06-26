"""
Зареждане и inference на YOLOv8 модели:
  * vehicle detector — локализира превозни средства (car/truck/bus/motorcycle)
  * plate detector   — локализира регистрационни табели (клас "license plate")

Дизайн: placeholder зареждане от конфигурируем път. Ако `ultralytics`/теглата
липсват, детекторът минава в DEGRADED режим и връща празни детекции, без да
събаря приложението — удобно за разработка и за деплой без GPU.
"""
from __future__ import annotations

import logging
from pathlib import Path

from app.config import settings
from app.ml.types import BBox, FrameDetection

logger = logging.getLogger(__name__)

# COCO класове, които третираме като "превозно средство".
_VEHICLE_COCO_CLASSES = {"car", "motorcycle", "bus", "truck"}


class Detector:
    """Обвивка над два YOLOv8 модела (ПС + табели) с lazy loading."""

    def __init__(
        self,
        vehicle_model_path: Path,
        plate_model_path: Path,
        device: str,
        conf_threshold: float,
    ) -> None:
        self.vehicle_model_path = vehicle_model_path
        self.plate_model_path = plate_model_path
        self.device = device
        self.conf_threshold = conf_threshold

        self._vehicle_model = None
        self._plate_model = None
        self._available = False
        self._load()

    # ------------------------------------------------------------------
    def _load(self) -> None:
        """Опит за зареждане на моделите; при неуспех -> degraded режим."""
        try:
            from ultralytics import YOLO  # тежък import, само при наличие
        except ImportError:
            logger.warning(
                "ultralytics не е инсталиран — детекторът работи в DEGRADED режим."
            )
            return

        try:
            if self.vehicle_model_path.exists():
                self._vehicle_model = YOLO(str(self.vehicle_model_path))
                self._vehicle_model.to(self.device)
                logger.info("Зареден vehicle модел: %s", self.vehicle_model_path)
            else:
                logger.warning(
                    "Vehicle модел липсва (%s) — degraded режим.",
                    self.vehicle_model_path,
                )

            if self.plate_model_path.exists():
                self._plate_model = YOLO(str(self.plate_model_path))
                self._plate_model.to(self.device)
                logger.info("Зареден plate модел: %s", self.plate_model_path)
            else:
                logger.warning(
                    "Plate модел липсва (%s) — degraded режим.",
                    self.plate_model_path,
                )

            self._available = self._vehicle_model is not None
        except Exception:  # pragma: no cover - защита при повредени тегла
            logger.exception("Грешка при зареждане на YOLOv8 модели — degraded режим.")
            self._vehicle_model = None
            self._plate_model = None
            self._available = False

    @property
    def available(self) -> bool:
        """True ако поне vehicle моделът е зареден успешно."""
        return self._available

    # ------------------------------------------------------------------
    def detect_frame(self, frame_path: Path, frame_index: int) -> FrameDetection:
        """Връща детекциите (ПС + табели) за един кадър."""
        result = FrameDetection(frame_index=frame_index)
        if self._vehicle_model is not None:
            result.vehicles = self._run(self._vehicle_model, frame_path, _VEHICLE_COCO_CLASSES)
        if self._plate_model is not None:
            # plate моделът има единствен клас -> не филтрираме по име
            result.plates = self._run(self._plate_model, frame_path, allowed=None)
        return result

    def _run(self, model, frame_path: Path, allowed: set[str] | None) -> list[BBox]:
        """Изпълнява inference и конвертира към списък от BBox."""
        boxes: list[BBox] = []
        try:
            predictions = model.predict(
                source=str(frame_path),
                conf=self.conf_threshold,
                device=self.device,
                verbose=False,
            )
        except Exception:  # pragma: no cover
            logger.exception("Inference грешка за %s", frame_path)
            return boxes

        for pred in predictions:
            names = pred.names
            for box in pred.boxes:
                cls_name = names.get(int(box.cls[0]), "")
                if allowed is not None and cls_name not in allowed:
                    continue
                x1, y1, x2, y2 = (float(v) for v in box.xyxy[0])
                boxes.append(
                    BBox(
                        x1=x1, y1=y1, x2=x2, y2=y2,
                        confidence=float(box.conf[0]),
                        label=cls_name,
                    )
                )
        return boxes


# --- Singleton достъп (един зареден модел за процеса) -------------------
_detector: Detector | None = None


def get_detector() -> Detector:
    """Lazy singleton — моделите се зареждат при първа употреба."""
    global _detector
    if _detector is None:
        _detector = Detector(
            vehicle_model_path=settings.vehicle_model_path,
            plate_model_path=settings.plate_model_path,
            device=settings.ml_device,
            conf_threshold=settings.detection_conf_threshold,
        )
    return _detector
