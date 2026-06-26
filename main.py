"""
Удобен alias за uvicorn.

Препоръчителен старт:
    uvicorn app.main:app --reload

Този файл позволява и краткия вариант:
    uvicorn main:app --reload
"""
from app.main import app  # noqa: F401
