"""Squat form checker tests with synthetic landmarks.

Stand-in for Tejaswini's test_squat_form_checker.py, which was never pushed:
test_other_form_checkers.py imports make_landmarks and SquatAnalyzer from here.
Replace this file with hers once it is available.
"""

import math

from movement_analysis.squat_analyzer import SquatAnalyzer
from squat_form_checker import SquatFormChecker


def make_landmarks(knee_angle, asym=0):
    """Front-view squat. `asym` is the left/right knee-angle gap in degrees."""
    landmarks = {}
    for side, x, angle in (("left", 0.42, knee_angle + asym / 2),
                           ("right", 0.58, knee_angle - asym / 2)):
        theta = math.radians(180 - min(angle, 180))
        hip = (x + 0.2 * math.sin(theta), 0.7 - 0.2 * math.cos(theta))
        for part, (px, py) in (("ankle", (x, 0.9)), ("knee", (x, 0.7)), ("hip", hip),
                               ("shoulder", (hip[0], hip[1] - 0.3))):
            landmarks[f"{side}_{part}"] = {"x": px, "y": py, "z": 0.0, "visibility": 0.99}
    return landmarks


def squat_messages(asym):
    analyzer, checker = SquatAnalyzer(), SquatFormChecker()
    messages = []
    angles = [175] * 8 + list(range(170, 85, -5)) + [85] * 12 + list(range(90, 180, 5)) + [175] * 8
    for angle in angles:
        landmarks = make_landmarks(angle, asym=asym)
        messages += checker.analyze(landmarks, analyzer.analyze(landmarks))["messages"]
    return messages, checker


def test_balanced_squat_is_good():
    messages, checker = squat_messages(asym=0)
    assert SquatFormChecker.MSG_UNEVEN not in messages
    assert checker.last_rep_good is True


def test_sustained_large_gap_is_flagged():
    messages, checker = squat_messages(asym=50)
    assert SquatFormChecker.MSG_UNEVEN in messages
    assert checker.last_rep_good is False
