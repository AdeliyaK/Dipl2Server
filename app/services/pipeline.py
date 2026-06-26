"""
Асинхронен ML pipeline, изпълняван като FastAPI BackgroundTask.

Стъпки:
  1. Зарежда кадрите на детекцията от диска.
  2. Детекция на ПС и табели във всеки кадър (YOLOv8).
  3. Тракинг между кадрите (IOU) -> избор на главния обект.
  4. ANPR върху табелата на най-четливия кадър (PaddleOCR + постпроцесинг).
  5. Оценка на скорост/посока на автомобила (геометрия).
  6. Запис на резултатите и обновяване на статуса (processed/failed).

Pipeline-ът работи и в DEGRADED режим (липсващи модели) — тогава просто не
открива обект/табела и маркира детекцията като processed без резултат.
"""
from __future__ import annotations

import logging
from pathlib import Path

from app.database import SessionLocal
from app.ml.anpr import get_anpr
from app.ml.detector import get_detector
from app.ml.tracking import IOUTracker, estimate_motion
from app.ml.types import BBox, FrameDetection
from app.models.detection import Detection, DetectionStatus, VehiclePlate
from app.services import storage
from app.config import settings

logger = logging.getLogger(__name__)


def process_detection(detection_id: str) -> None:
    """
    Входна точка за background task-а. Държи собствена DB сесия, понеже се
    изпълнява извън request-response цикъла.
    """
    db = SessionLocal()
    try:
        detection = db.get(Detection, detection_id)
        if detection is None:
            logger.error("Detection %s липсва — прекратяване.", detection_id)
            return

        frame_paths = [Path(f.frame_path) for f in sorted(detection.frames, key=lambda x: x.frame_order)]
        _run_pipeline(db, detection, frame_paths)

    except Exception as exc:  # pragma: no cover - защитен капан
        logger.exception("Pipeline грешка за %s", detection_id)
        _mark_failed(db, detection_id, str(exc))
    finally:
        db.close()


def _run_pipeline(db, detection: Detection, frame_paths: list[Path]) -> None:
    detector = get_detector()
    anpr = get_anpr()

    # --- 1-2. Детекция по кадри ---
    frame_dets: list[FrameDetection] = [
        detector.detect_frame(path, idx) for idx, path in enumerate(frame_paths)
    ]
    image_width = storage.image_size(frame_paths[0])[0] if frame_paths else 0

    # --- 3. Тракинг -> главен обект ---
    tracker = IOUTracker(iou_threshold=settings.track_iou_threshold)
    tracks = tracker.track(frame_dets)
    primary = IOUTracker.primary_track(tracks)

    # Подреден списък от табели, паралелен на кадрите (за оценка на разстояние).
    plate_track = _plate_track_for(frame_dets)

    # --- 4. ANPR върху най-добрия кадър за табела ---
    plate_result = _run_anpr(anpr, frame_dets, frame_paths)
    if plate_result is not None:
        detection.plates.append(
            VehiclePlate(
                plate_text=plate_result.text,
                ocr_confidence=plate_result.confidence,
                plate_bbox=plate_result.bbox.to_dict() if plate_result.bbox else None,
            )
        )

    # --- 5. Кинематика (скорост/посока) ---
    if primary and len(primary) >= 2 and image_width > 0:
        motion = estimate_motion(
            vehicle_track=primary,
            plate_track=plate_track,
            device_speed_kmh=detection.device_speed_kmh,
            device_bearing_deg=detection.device_bearing_deg,
            image_width=image_width,
        )
        detection.vehicle_speed_kmh = motion.speed_kmh
        detection.vehicle_bearing_deg = motion.bearing_deg

    # --- 6. Финализиране ---
    detection.status = DetectionStatus.PROCESSED
    detection.error = None
    db.commit()
    logger.info(
        "Detection %s обработена (plate=%s, speed=%s).",
        detection.id,
        plate_result.text if plate_result else None,
        detection.vehicle_speed_kmh,
    )


def _plate_track_for(frame_dets: list[FrameDetection]) -> list[BBox] | None:
    """Взима по една (най-уверена) табела на кадър, ако има във всеки кадър."""
    track: list[BBox] = []
    for fd in frame_dets:
        if not fd.plates:
            return None
        track.append(max(fd.plates, key=lambda b: b.confidence))
    return track or None


def _run_anpr(anpr, frame_dets: list[FrameDetection], frame_paths: list[Path]):
    """
    Намира кадъра с най-уверена табела, изрязва я и стартира OCR.
    Връща PlateResult или None.
    """
    best_frame_idx, best_plate = -1, None
    for fd in frame_dets:
        for plate in fd.plates:
            if best_plate is None or plate.confidence > best_plate.confidence:
                best_plate, best_frame_idx = plate, fd.frame_index

    if best_plate is None or best_frame_idx < 0:
        return None

    frame_path = frame_paths[best_frame_idx]
    crop_path = storage.crop_plate(frame_path, best_plate)
    target = crop_path if crop_path is not None else frame_path
    return anpr.read_plate(target, bbox=best_plate)


def _mark_failed(db, detection_id: str, error: str) -> None:
    """Маркира детекцията като failed (нова сесия, ако предишната е счупена)."""
    try:
        db.rollback()
        detection = db.get(Detection, detection_id)
        if detection is not None:
            detection.status = DetectionStatus.FAILED
            detection.error = error[:500]
            db.commit()
    except Exception:  # pragma: no cover
        logger.exception("Неуспешно маркиране на %s като failed", detection_id)
