"""
FastAPI приложение — входна точка.

Стартиране за разработка:
    uvicorn app.main:app --reload
"""
import logging

from fastapi import FastAPI

from app.api.v1 import detections
from app.config import settings

logging.basicConfig(
    level=settings.log_level,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description="Сървърна част за разпознаване и проследяване на автомобили "
    "(детекция, ANPR, тракинг).",
)

# Регистриране на v1 рутерите.
app.include_router(detections.router, prefix=settings.api_v1_prefix)


@app.get("/health", tags=["health"], summary="Проверка на живот.")
def health() -> dict:
    """Лек endpoint за health-check (напр. от Docker/оркестратор)."""
    return {"status": "ok", "app": settings.app_name, "env": settings.environment}


@app.on_event("startup")
def _ensure_storage() -> None:
    """Гарантира съществуването на storage директорията при старт."""
    settings.storage_dir.mkdir(parents=True, exist_ok=True)
