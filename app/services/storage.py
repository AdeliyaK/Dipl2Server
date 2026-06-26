"""
Помощни функции за съхранение на кадри на диск и изрязване на табели.

Кадрите се пазят под STORAGE_DIR/<detection_id>/frame_<order>.jpg.
"""
from __future__ import annotations

import logging
from pathlib import Path

from app.config import settings
from app.ml.types import BBox

logger = logging.getLogger(__name__)


def detection_dir(detection_id: str) -> Path:
    """Директория за кадрите на дадена детекция (създава се при нужда)."""
    path = settings.storage_dir / detection_id
    path.mkdir(parents=True, exist_ok=True)
    return path


def save_frame(detection_id: str, order: int, data: bytes) -> Path:
    """Записва един JPEG кадър и връща пътя му."""
    path = detection_dir(detection_id) / f"frame_{order}.jpg"
    path.write_bytes(data)
    return path


def image_size(frame_path: Path) -> tuple[int, int]:
    """Връща (width, height) на кадър; (0, 0) ако Pillow липсва/файлът е лош."""
    try:
        from PIL import Image

        with Image.open(frame_path) as img:
            return img.size
    except Exception:  # pragma: no cover
        logger.warning("Не може да се прочете размерът на %s", frame_path)
        return (0, 0)


def crop_plate(frame_path: Path, bbox: BBox) -> Path | None:
    """
    Изрязва областта на табелата от кадъра и я записва до временен файл,
    готов за подаване към OCR. Връща None при липса на Pillow.
    """
    try:
        from PIL import Image
    except ImportError:  # pragma: no cover
        return None

    try:
        with Image.open(frame_path) as img:
            crop = img.crop((int(bbox.x1), int(bbox.y1), int(bbox.x2), int(bbox.y2)))
            out = frame_path.with_name(f"{frame_path.stem}_plate.jpg")
            crop.save(out)
            return out
    except Exception:  # pragma: no cover
        logger.exception("Грешка при изрязване на табела от %s", frame_path)
        return None
