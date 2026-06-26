"""
Централизирана конфигурация на приложението.

Стойностите се четат от environment променливи / .env файл чрез
pydantic-settings, така че деплойът е 12-factor съвместим.
"""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- Приложение ---
    app_name: str = "Vehicle Recognition Server"
    environment: str = "development"
    log_level: str = "INFO"
    api_v1_prefix: str = "/api/v1"

    # --- База данни ---
    database_url: str = "postgresql+psycopg2://anpr:anpr@localhost:5432/anpr"

    # --- Съхранение на кадри ---
    storage_dir: Path = Path("./storage/frames")

    # --- Валидация на входа ---
    min_frames: int = 3
    max_frames: int = 5
    max_frame_bytes: int = 5 * 1024 * 1024  # 5 MB

    # --- ML модели ---
    vehicle_model_path: Path = Path("./models/yolov8m.pt")
    plate_model_path: Path = Path("./models/yolov8_plate.pt")
    ml_device: str = "cpu"
    detection_conf_threshold: float = 0.35

    # --- ANPR / OCR ---
    ocr_lang: str = "en"
    ocr_min_confidence: float = 0.40

    # --- Tracking / геометрия за оценка на скорост и посока ---
    track_iou_threshold: float = 0.3
    # Времеви интервал между последователните burst кадри (сек.).
    # Контрактът праща един timestamp; приемаме равномерен интервал.
    frame_interval_s: float = 0.1
    # Реална широчина на българска табела (m) — за оценка на разстояние.
    assumed_plate_width_m: float = 0.52
    # Фокусно разстояние на камерата в пиксели. Ако е 0 -> оценява се
    # евристично от широчината на кадъра (≈ 1.2 * image_width).
    camera_focal_px: float = 0.0


@lru_cache
def get_settings() -> Settings:
    """Кеширан достъп до настройките (един инстанс за целия процес)."""
    return Settings()


settings = get_settings()
