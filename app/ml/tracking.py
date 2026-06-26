"""
Tracking + кинематика.

Две отговорности:
  1. Асоцииране на детекциите на превозни средства между 3-5 кадъра
     (опростен IOU-базиран tracker — концептуално подобен на ByteTrack,
     но без Kalman филтър, понеже разполагаме с малко на брой кадри).
  2. Оценка на приблизителна скорост и посока на засечения автомобил спрямо
     устройството, използвайки:
        - последователност от bounding box позиции/размери,
        - GPS/скорост/посока на устройството,
        - времеви интервал между кадрите.

ВАЖНО (за дипломната работа): оценките са приближени. Контрактът праща един
timestamp за цялата серия, затова приемаме равномерен интервал между кадрите
(`frame_interval_s`). Разстоянието до обекта се оценява по апаратната широчина
на табелата (pinhole модел): distance ≈ (real_width * focal_px) / pixel_width.
"""
from __future__ import annotations

import logging
import math

from app.config import settings
from app.ml.types import BBox, FrameDetection, VehicleMotion

logger = logging.getLogger(__name__)


class IOUTracker:
    """
    Минимален IOU tracker за кратка серия кадри.

    Връща списък от "track-ове": всеки track е поредица от BBox-ове на едно и
    също превозно средство през последователните кадри.
    """

    def __init__(self, iou_threshold: float) -> None:
        self.iou_threshold = iou_threshold

    def track(self, frames: list[FrameDetection]) -> list[list[BBox]]:
        tracks: list[list[BBox]] = []
        # Инициализация с детекциите от първия кадър.
        for det in frames[0].vehicles if frames else []:
            tracks.append([det])

        # Greedy асоцииране кадър по кадър.
        for frame in frames[1:]:
            unmatched = list(frame.vehicles)
            for track in tracks:
                last = track[-1]
                best, best_iou = None, self.iou_threshold
                for cand in unmatched:
                    score = last.iou(cand)
                    if score >= best_iou:
                        best, best_iou = cand, score
                if best is not None:
                    track.append(best)
                    unmatched.remove(best)
            # Нови обекти, появили се в по-късен кадър -> нови track-ове.
            for cand in unmatched:
                tracks.append([cand])
        return tracks

    @staticmethod
    def primary_track(tracks: list[list[BBox]]) -> list[BBox] | None:
        """
        Избира "главния" track — този с най-много кадри, а при равенство —
        с най-голяма средна площ (най-близкото/доминиращо превозно средство).
        """
        if not tracks:
            return None
        return max(
            tracks,
            key=lambda t: (len(t), sum(b.area for b in t) / len(t)),
        )


def _focal_px(image_width: float) -> float:
    """Фокусно разстояние в пиксели — от конфигурацията или евристика."""
    if settings.camera_focal_px > 0:
        return settings.camera_focal_px
    # Типична оценка за телефонна камера: ≈ 1.2 * широчината на кадъра.
    return 1.2 * image_width


def _estimate_distance_m(plate_or_vehicle: BBox, image_width: float) -> float | None:
    """
    Оценка на разстоянието по pinhole модел от апаратната широчина.

    Работи най-добре върху табела (известна реална широчина). За цяло ПС е
    по-груба оценка, затова я ползваме само при липса на табела.
    """
    px_width = plate_or_vehicle.width
    if px_width <= 1.0:
        return None
    return (settings.assumed_plate_width_m * _focal_px(image_width)) / px_width


def estimate_motion(
    vehicle_track: list[BBox],
    plate_track: list[BBox] | None,
    device_speed_kmh: float,
    device_bearing_deg: float,
    image_width: float,
) -> VehicleMotion:
    """
    Оценява скорост (km/h) и посока (deg, 0=север) на засечения автомобил.

    Метод:
      * Разстояние на всеки кадър се оценява от табелата (ако има), иначе от ПС.
      * range-rate = Δdistance / Δt  ->  радиална (по линията на видимост) скорост.
      * Радиалната скорост се сумира с компонентата на собствената скорост на
        устройството -> приблизителна скорост на автомобила спрямо терена.
      * Посоката се оценява от посоката на устройството + страничното изместване
        на обекта в кадъра (ляво/дясно спрямо центъра).
    """
    n = len(vehicle_track)
    if n < 2:
        # Един кадър -> няма как да оценим движение.
        return VehicleMotion(speed_kmh=None, bearing_deg=None)

    dt = settings.frame_interval_s
    total_dt = dt * (n - 1)
    if total_dt <= 0:
        return VehicleMotion(speed_kmh=None, bearing_deg=None)

    # --- Разстояние в първи и последен кадър ---
    boxes_for_dist = plate_track if plate_track and len(plate_track) == n else vehicle_track
    d_first = _estimate_distance_m(boxes_for_dist[0], image_width)
    d_last = _estimate_distance_m(boxes_for_dist[-1], image_width)

    speed_kmh: float | None = None
    if d_first is not None and d_last is not None:
        range_rate_ms = (d_last - d_first) / total_dt  # >0 = отдалечава се
        device_ms = device_speed_kmh / 3.6
        # Радиален модел: ако обектът се отдалечава докато ние се движим напред,
        # неговата скорост спрямо терена ≈ собствената ни скорост + range-rate.
        vehicle_ms = device_ms + range_rate_ms
        speed_kmh = round(abs(vehicle_ms) * 3.6, 1)

    # --- Посока: device bearing + ъглово отместване в кадъра ---
    cx_first, _ = vehicle_track[0].center
    cx_last, _ = vehicle_track[-1].center
    # Хоризонтално поле на видимост ≈ 60°; картографираме изместването в кадъра.
    horizontal_fov_deg = 60.0
    lateral_shift = (cx_last - cx_first) / max(image_width, 1.0)  # [-1, 1]
    bearing_offset = lateral_shift * (horizontal_fov_deg / 2.0)
    bearing_deg = round((device_bearing_deg + bearing_offset) % 360.0, 1)

    return VehicleMotion(speed_kmh=speed_kmh, bearing_deg=bearing_deg)
