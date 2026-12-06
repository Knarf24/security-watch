"""Offline tests for watch.py: the alarm rules, with made-up frames and a stand-in detector.
Run: python tests/test_watch.py  (or python -m pytest tests)"""
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import watch  # noqa: E402

NIGHT = 23 * 60  # 23:00, shop closed with the default hours
DAY = 12 * 60    # 12:00, shop open


class FakeDetector:
    """Returns whatever the test puts in .found: a list of (class id, score, box)."""

    def __init__(self):
        self.found = []
        self.calls = 0

    def detect(self, bgr, min_score=0.4, classes=None):
        self.calls += 1
        return [d for d in self.found if classes is None or d[0] in classes]


def make_watch(**settings):
    w = watch.Watch()
    fake = FakeDetector()
    w.detectors["nanodet"] = fake
    if settings:
        w.configure(json.dumps(settings))
    return w, fake


def empty_frame():
    return np.full((240, 320, 3), 90, np.uint8)


def warm_up(w, t=0.0, minutes=NIGHT):
    """The first 15 frames only learn the empty scene. Returns a time when the next person check is due."""
    for i in range(15):
        r = w.process(empty_frame(), now=t + i * 0.1, minutes=minutes)
        assert r["status"] == "Learning the empty scene…" and r["alerts"] == []
    return t + 1.4 + w.settings["recheck"]


PERSON = (watch.PERSON, 0.9, [10, 10, 50, 120])


def test_opening_hours():
    w, _ = make_watch()
    assert w.is_armed(NIGHT) and w.is_armed(7 * 60 + 59)
    assert not w.is_armed(8 * 60) and not w.is_armed(DAY) and w.is_armed(18 * 60)
    w.configure(json.dumps({"open_from": "22:00", "open_until": "06:00"}))  # night shift
    assert not w.is_armed(23 * 60) and not w.is_armed(5 * 60) and w.is_armed(DAY)
    w.configure(json.dumps({"armed": "always"}))
    assert w.is_armed(DAY)
    w.configure(json.dumps({"armed": "off"}))
    assert not w.is_armed(NIGHT)


def test_person_at_night_raises_one_alarm_then_waits_for_cooldown():
    w, fake = make_watch()
    t = warm_up(w)
    fake.found = [PERSON]
    r = w.process(empty_frame(), now=t, minutes=NIGHT)
    assert r["people"] == 1 and r["armed"]
    assert [a["kind"] for a in r["alerts"]] == ["person"]
    assert "1 person in view while the shop is closed" in r["alerts"][0]["text"]
    # Same visitor a few seconds later: no repeat alarm inside the 60 s cooldown.
    r = w.process(empty_frame(), now=t + 2, minutes=NIGHT)
    assert r["alerts"] == []
    # Still there after the cooldown: alarm again.
    for s in range(3, 61, 2):
        w.process(empty_frame(), now=t + s, minutes=NIGHT)
    r = w.process(empty_frame(), now=t + 62, minutes=NIGHT)
    assert [a["kind"] for a in r["alerts"]] == ["person"]


def test_new_visit_gets_its_own_alarm():
    w, fake = make_watch()
    t = warm_up(w)
    fake.found = [PERSON]
    assert w.process(empty_frame(), now=t, minutes=NIGHT)["alerts"]
    fake.found = []
    for s in range(1, 10):
        w.process(empty_frame(), now=t + s, minutes=NIGHT)
    fake.found = [PERSON]  # someone again after more than 5 s away
    r = w.process(empty_frame(), now=t + 12, minutes=NIGHT)
    assert [a["kind"] for a in r["alerts"]] == ["person"]


def test_no_person_alarm_while_open_but_still_counted():
    w, fake = make_watch()
    t = warm_up(w, minutes=DAY)
    fake.found = [PERSON]
    r = w.process(empty_frame(), now=t, minutes=DAY)
    assert not r["armed"] and r["alerts"] == []
    # With alarms switched off people are still shown.
    w, fake = make_watch(armed="off")
    t = warm_up(w, minutes=DAY)
    fake.found = [PERSON]
    r = w.process(empty_frame(), now=t, minutes=DAY)
    assert r["people"] == 1 and r["alerts"] == [] and r["status"].endswith("(alarm off)")


def test_weapon_alarm_at_any_time():
    knife = next(iter(watch.WEAPONS))
    w, fake = make_watch()
    t = warm_up(w, minutes=DAY)
    fake.found = [(knife, 0.8, [0, 0, 20, 20])]
    r = w.process(empty_frame(), now=t, minutes=DAY)
    assert r["weapons"] == 1 and r["status"] == "Possible weapon in view"
    assert [a["kind"] for a in r["alerts"]] == ["weapon"]
    w, fake = make_watch(weapons=False)
    t = warm_up(w, minutes=DAY)
    fake.found = [(knife, 0.8, [0, 0, 20, 20])]
    assert w.process(empty_frame(), now=t, minutes=DAY)["alerts"] == []


def test_motion_and_quiet_scene():
    w, fake = make_watch()
    t = warm_up(w)
    for i in range(20):  # let the background settle
        w.process(empty_frame(), now=t + i, minutes=NIGHT)
    r = w.process(empty_frame(), now=t + 21, minutes=NIGHT)
    assert not r["moving"] and r["status"] == "All quiet"
    frame = empty_frame()
    frame[60:180, 100:200] = 250  # a big bright shape appears
    r = w.process(frame, now=t + 22, minutes=NIGHT)
    assert r["moving"] and r["motion_boxes"] and r["status"] == "Movement"


def test_detector_skipped_when_nothing_moves():
    w, fake = make_watch()
    t = warm_up(w)
    calls = fake.calls
    w.process(empty_frame(), now=t, minutes=NIGHT)        # recheck due
    w.process(empty_frame(), now=t + 1, minutes=NIGHT)    # quiet, recheck not due
    assert fake.calls == calls + 1
    w.process(empty_frame(), now=t + 4, minutes=NIGHT)    # recheck due again after 4 s
    assert fake.calls == calls + 2


def test_process_rgba_matches_process():
    w, fake = make_watch()
    t = warm_up(w)
    rgba = np.zeros((240, 320, 4), np.uint8)
    rgba[..., :3] = 90
    rgba[..., 3] = 255
    r = json.loads(w.process_rgba(rgba.tobytes(), 320, 240, t, NIGHT))
    assert r["status"] in ("All quiet", "Movement") and "alerts" in r


def test_real_model_loads_and_finds_nobody_in_an_empty_room():
    model = os.path.join(os.path.dirname(__file__), "..", "models", "object_detection_nanodet_2022nov.onnx")
    found = watch.NanoDet(model).detect(empty_frame(), 0.45, {watch.PERSON})
    assert found == []


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
