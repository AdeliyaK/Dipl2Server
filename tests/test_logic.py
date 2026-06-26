"""
Unit тестове за чистата логика (без нужда от база данни/ML тегла).

Стартиране:  pytest -q
"""
from app.ml.anpr import is_valid_bg_plate, normalize_plate_text
from app.ml.tracking import IOUTracker, estimate_motion
from app.ml.types import BBox, FrameDetection


# ----------------------------------------------------------------------
#  ANPR постпроцесинг
# ----------------------------------------------------------------------
def test_normalize_strips_noise_and_uppercases():
    assert normalize_plate_text(" cа 1234 вн ") == "CA1234BH"


def test_valid_bg_plate_format():
    assert is_valid_bg_plate("CA1234BH")
    assert is_valid_bg_plate("PB5678KT")
    assert not is_valid_bg_plate("123ABC")
    assert not is_valid_bg_plate("CA12BH")


# ----------------------------------------------------------------------
#  BBox геометрия
# ----------------------------------------------------------------------
def test_bbox_iou_identical_is_one():
    b = BBox(0, 0, 10, 10)
    assert b.iou(BBox(0, 0, 10, 10)) == 1.0


def test_bbox_iou_disjoint_is_zero():
    assert BBox(0, 0, 10, 10).iou(BBox(20, 20, 30, 30)) == 0.0


# ----------------------------------------------------------------------
#  IOU tracker
# ----------------------------------------------------------------------
def test_tracker_links_same_object_across_frames():
    frames = [
        FrameDetection(0, vehicles=[BBox(0, 0, 10, 10, label="car")]),
        FrameDetection(1, vehicles=[BBox(1, 1, 11, 11, label="car")]),
        FrameDetection(2, vehicles=[BBox(2, 2, 12, 12, label="car")]),
    ]
    tracker = IOUTracker(iou_threshold=0.3)
    tracks = tracker.track(frames)
    primary = IOUTracker.primary_track(tracks)
    assert primary is not None
    assert len(primary) == 3  # един обект, проследен през трите кадъра


# ----------------------------------------------------------------------
#  Кинематика
# ----------------------------------------------------------------------
def test_estimate_motion_returns_none_for_single_frame():
    motion = estimate_motion(
        vehicle_track=[BBox(0, 0, 10, 10)],
        plate_track=None,
        device_speed_kmh=50,
        device_bearing_deg=90,
        image_width=1920,
    )
    assert motion.speed_kmh is None
    assert motion.bearing_deg is None


def test_estimate_motion_produces_values_for_multi_frame():
    # Превозно средство, чиято табела намалява -> отдалечава се.
    track = [BBox(900, 500, 1000, 560), BBox(905, 502, 995, 558)]
    motion = estimate_motion(
        vehicle_track=track,
        plate_track=None,
        device_speed_kmh=50,
        device_bearing_deg=90,
        image_width=1920,
    )
    assert motion.speed_kmh is not None
    assert 0 <= motion.bearing_deg <= 360
