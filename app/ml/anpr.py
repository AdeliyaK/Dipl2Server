"""
ANPR модул — разпознаване на регистрационен номер.

Поток:
  1. Локализация на табелата се прави от plate detector-а (виж detector.py);
     тук получаваме вече изрязаната област на табелата.
  2. OCR на символите чрез PaddleOCR.
  3. Постпроцесинг: нормализация + валидация спрямо формата на българските табели.

При липса на PaddleOCR/тегла модулът минава в DEGRADED режим (връща None).
"""
from __future__ import annotations

import logging
import re
from pathlib import Path

from app.config import settings
from app.ml.types import BBox, PlateResult

logger = logging.getLogger(__name__)

# Български формат: 1-2 букви (област) + 4 цифри + 2 букви.
# Използват се само латински еквиваленти на кирилските букви върху табелите.
_BG_PLATE_RE = re.compile(r"^[A-Z]{1,2}\d{4}[A-Z]{2}$")

# Карта за нормализация кирилица -> латиница (буквите визуално съвпадат).
_CYRILLIC_TO_LATIN = str.maketrans({
    "А": "A", "В": "B", "Е": "E", "К": "K", "М": "M", "Н": "H",
    "О": "O", "Р": "P", "С": "C", "Т": "T", "У": "Y", "Х": "X",
})


def normalize_plate_text(raw: str) -> str:
    """Премахва шум, привежда към главни латински букви/цифри."""
    text = raw.upper().translate(_CYRILLIC_TO_LATIN)
    # Оставяме само букви и цифри (маха интервали, тирета, рамки и т.н.).
    return re.sub(r"[^A-Z0-9]", "", text)


def is_valid_bg_plate(text: str) -> bool:
    """Проверка спрямо стандартния формат на българска регистрационна табела."""
    return bool(_BG_PLATE_RE.match(text))


class ANPR:
    """Обвивка над PaddleOCR с lazy loading и постпроцесинг."""

    def __init__(self, lang: str, min_confidence: float) -> None:
        self.lang = lang
        self.min_confidence = min_confidence
        self._ocr = None
        self._load()

    def _load(self) -> None:
        try:
            from paddleocr import PaddleOCR  # тежък import
        except ImportError:
            logger.warning("paddleocr не е инсталиран — ANPR в DEGRADED режим.")
            return
        try:
            self._ocr = PaddleOCR(use_angle_cls=True, lang=self.lang, show_log=False)
            logger.info("PaddleOCR зареден (lang=%s).", self.lang)
        except Exception:  # pragma: no cover
            logger.exception("Грешка при инициализация на PaddleOCR — degraded режим.")
            self._ocr = None

    @property
    def available(self) -> bool:
        return self._ocr is not None

    def read_plate(self, plate_crop_path: Path, bbox: BBox | None = None) -> PlateResult | None:
        """
        OCR върху изрязаната табела + постпроцесинг.

        Връща None, ако OCR е недостъпен или резултатът е под прага на доверие.
        """
        if self._ocr is None:
            return None

        try:
            raw_results = self._ocr.ocr(str(plate_crop_path), cls=True)
        except Exception:  # pragma: no cover
            logger.exception("OCR грешка за %s", plate_crop_path)
            return None

        candidate = self._best_line(raw_results)
        if candidate is None:
            return None

        text, confidence = candidate
        normalized = normalize_plate_text(text)
        if not normalized or confidence < self.min_confidence:
            return None

        # Леко "награждаване" на доверието, ако форматът е валиден BG номер.
        if is_valid_bg_plate(normalized):
            confidence = min(1.0, confidence + 0.05)

        return PlateResult(text=normalized, confidence=round(confidence, 4), bbox=bbox)

    @staticmethod
    def _best_line(raw_results) -> tuple[str, float] | None:
        """Избира реда с най-висока увереност от PaddleOCR изхода."""
        best: tuple[str, float] | None = None
        if not raw_results:
            return None
        for page in raw_results:
            if not page:
                continue
            for line in page:
                # PaddleOCR формат: [bbox, (text, confidence)]
                text, conf = line[1][0], float(line[1][1])
                if best is None or conf > best[1]:
                    best = (text, conf)
        return best


# --- Singleton достъп ---------------------------------------------------
_anpr: ANPR | None = None


def get_anpr() -> ANPR:
    global _anpr
    if _anpr is None:
        _anpr = ANPR(lang=settings.ocr_lang, min_confidence=settings.ocr_min_confidence)
    return _anpr
