"""Tests for the push-up, bicep curl and lunge form checkers (simulated reps, no webcam)."""
import math

from movement_analysis.pushup_analyzer import PushupAnalyzer
from movement_analysis.bicep_curl_analyzer import BicepCurlAnalyzer
from movement_analysis.lunge_analyzer import LungeAnalyzer
from movement_analysis.pushup_form_checker import PushupFormChecker
from movement_analysis.bicep_curl_form_checker import BicepCurlFormChecker
from movement_analysis.lunge_form_checker import LungeFormChecker


def pt(x, y, v=0.99):
    return {"x": x, "y": y, "z": 0.0, "visibility": v}


def rep_angles(bottom, top=172, rest=8, hold=6, step=5):
    """rest -> down to `bottom` -> hold -> back up to `top` -> rest."""
    start = 172
    down = list(range(start, int(bottom) - 1, -step))
    up = list(range(int(bottom), int(top) + 1, step))
    return [start] * rest + down + [bottom] * hold + up + [top] * 14


def run(analyzer, checker, make, angles, **kw):
    seen = []
    for a in angles:
        lm = make(a, **kw)
        analysis = analyzer.analyze(lm)
        seen.append(checker.analyze(lm, analysis) if analysis else None)
    return [s for s in seen if s]


def all_messages(seen):
    return [m for s in seen for m in s["messages"]]


# ---------------------------------------------------------------- push-up
def pushup_landmarks(elbow_angle, sag=0.0):
    """Side-on push-up: body line fixed, elbow angle set by the arm."""
    shoulder, ankle = (0.25, 0.50), (0.80, 0.62)
    hip_x = 0.52
    hip_y = shoulder[1] + (ankle[1] - shoulder[1]) * (hip_x - shoulder[0]) / (ankle[0] - shoulder[0]) + sag
    t = math.radians(elbow_angle)
    elbow = (shoulder[0], shoulder[1] + 0.15)
    wrist = (elbow[0] + 0.15 * math.sin(t), elbow[1] - 0.15 * math.cos(t))
    lm = {"left_shoulder": pt(*shoulder), "left_elbow": pt(*elbow), "left_wrist": pt(*wrist),
          "left_hip": pt(hip_x, hip_y), "left_ankle": pt(*ankle)}
    return lm


def test_pushup_good():
    seen = run(PushupAnalyzer(), PushupFormChecker(), pushup_landmarks, rep_angles(80))
    assert seen[-1]["messages"] == ["Last rep: Good form!"], seen[-1]["messages"]


def test_pushup_sagging_hips():
    seen = run(PushupAnalyzer(), PushupFormChecker(), pushup_landmarks, rep_angles(80), sag=0.12)
    assert PushupFormChecker.MSG_SAG in all_messages(seen)


def test_pushup_shallow():
    seen = run(PushupAnalyzer(), PushupFormChecker(), pushup_landmarks, rep_angles(98))
    assert PushupFormChecker.MSG_DEPTH in seen[-1]["messages"]


def test_pushup_no_lockout():
    seen = run(PushupAnalyzer(), PushupFormChecker(), pushup_landmarks, rep_angles(80, top=162))
    assert PushupFormChecker.MSG_LOCKOUT in seen[-1]["messages"], seen[-1]["messages"]


def test_pushup_skips_when_hips_hidden():
    def hidden(a):
        lm = pushup_landmarks(a, sag=0.12)
        lm["left_hip"]["visibility"] = 0.1
        return lm
    seen = run(PushupAnalyzer(), PushupFormChecker(), hidden, rep_angles(80))
    assert PushupFormChecker.MSG_SAG not in all_messages(seen)
    assert seen[-1]["messages"] == ["Last rep: Good form!"]


# ------------------------------------------------------------- bicep curl
def curl_landmarks(elbow_angle, drift=0.0, lean=0.0):
    shoulder = (0.5, 0.30)
    hip = (0.5, 0.60)
    elbow = (shoulder[0] + drift, shoulder[1] + 0.15)
    t = math.radians(elbow_angle)
    # angle at elbow between shoulder and wrist
    up = math.atan2(shoulder[1] - elbow[1], shoulder[0] - elbow[0])
    a = up + math.pi - t  # rotate wrist so the angle equals elbow_angle
    wrist = (elbow[0] + 0.15 * math.cos(up + t), elbow[1] + 0.15 * math.sin(up + t))
    shift = math.tan(math.radians(lean)) * 0.3
    return {"left_shoulder": pt(shoulder[0] + shift, shoulder[1]),
            "left_elbow": pt(*elbow), "left_wrist": pt(*wrist),
            "left_hip": pt(*hip),
            "right_shoulder": pt(shoulder[0] + 0.1 + shift, shoulder[1]),
            "right_hip": pt(hip[0] + 0.1, hip[1])}


def test_curl_good():
    seen = run(BicepCurlAnalyzer(), BicepCurlFormChecker(), curl_landmarks, rep_angles(35, top=172))
    assert seen[-1]["messages"] == ["Last rep: Good form!"], seen[-1]["messages"]


def test_curl_not_high_enough():
    seen = run(BicepCurlAnalyzer(), BicepCurlFormChecker(), curl_landmarks, rep_angles(58))
    assert BicepCurlFormChecker.MSG_CURL in seen[-1]["messages"]


def test_curl_not_extended():
    seen = run(BicepCurlAnalyzer(), BicepCurlFormChecker(), curl_landmarks, rep_angles(35, top=152))
    assert BicepCurlFormChecker.MSG_EXTEND in seen[-1]["messages"], seen[-1]["messages"]


def test_curl_elbow_drift():
    seen = run(BicepCurlAnalyzer(), BicepCurlFormChecker(), curl_landmarks, rep_angles(35), drift=0.15)
    assert BicepCurlFormChecker.MSG_ELBOW in all_messages(seen)


def test_curl_body_swing():
    seen = run(BicepCurlAnalyzer(), BicepCurlFormChecker(), curl_landmarks, rep_angles(35), lean=30)
    assert BicepCurlFormChecker.MSG_SWING in all_messages(seen)


def test_curl_skips_when_hips_hidden():
    def hidden(a):
        lm = curl_landmarks(a, drift=0.15, lean=30)
        lm["left_hip"]["visibility"] = 0.1
        lm["right_hip"]["visibility"] = 0.1
        return lm
    seen = run(BicepCurlAnalyzer(), BicepCurlFormChecker(), hidden, rep_angles(35))
    msgs = all_messages(seen)
    assert BicepCurlFormChecker.MSG_ELBOW not in msgs and BicepCurlFormChecker.MSG_SWING not in msgs


# ------------------------------------------------------------------ lunge
def lunge_landmarks(knee_angle, lean=0.0, knee_over=0.0):
    """Side-on lunge facing right. Left leg is in front (knee higher on screen)."""
    thigh = 0.25
    t = math.radians(knee_angle)
    lm = {}
    for side, ky, kx in (("left", 0.62, 0.60), ("right", 0.75, 0.40)):
        hip = (kx - thigh * math.sin(t), ky + thigh * math.cos(t))
        ankle = (kx, ky + 0.25)
        lm[side + "_hip"] = pt(*hip)
        lm[side + "_knee"] = pt(kx, ky)
        lm[side + "_ankle"] = pt(*ankle)
        lm[side + "_foot_index"] = pt(ankle[0] + 0.08, ankle[1] + 0.01)
    if knee_over:
        lm["left_knee"]["x"] = lm["left_foot_index"]["x"] + knee_over
    hip_x = (lm["left_hip"]["x"] + lm["right_hip"]["x"]) / 2
    hip_y = (lm["left_hip"]["y"] + lm["right_hip"]["y"]) / 2
    shift = math.tan(math.radians(lean)) * 0.3
    lm["left_shoulder"] = pt(hip_x + shift, hip_y - 0.3)
    lm["right_shoulder"] = pt(hip_x + shift + 0.02, hip_y - 0.3)
    return lm


def test_lunge_good():
    seen = run(LungeAnalyzer(), LungeFormChecker(), lunge_landmarks, rep_angles(85))
    assert seen[-1]["messages"] == ["Last rep: Good form!"], (seen[-1]["messages"], all_messages(seen))


def test_lunge_shallow():
    """Front knee only reaches 125 degrees (back knee deeper): depth must be flagged."""
    checker = LungeFormChecker()
    lm = lunge_landmarks(125)
    phases = ["standing"] * 3 + ["lowering"] * 3 + ["bottom"] * 3 + ["returning"] * 3 + ["standing"] * 3
    seen = []
    for ph in phases:
        analysis = {"left_knee_angle": 125, "right_knee_angle": 95, "average_knee_angle": 110,
                    "movement_phase": ph, "bottom_reached": ph in ("bottom", "returning")}
        seen.append(checker.analyze(lm, analysis))
    assert LungeFormChecker.MSG_DEPTH in seen[-1]["messages"], seen[-1]["messages"]


def test_lunge_chest_down():
    seen = run(LungeAnalyzer(), LungeFormChecker(), lunge_landmarks, rep_angles(85), lean=45)
    assert LungeFormChecker.MSG_LEAN in all_messages(seen)


def test_lunge_knee_past_toes():
    seen = run(LungeAnalyzer(), LungeFormChecker(), lunge_landmarks, rep_angles(85), knee_over=0.10)
    assert LungeFormChecker.MSG_KNEE in all_messages(seen)


def test_lunge_skips_toe_check_without_toes():
    def hidden(a):
        lm = lunge_landmarks(a, knee_over=0.10)
        lm["left_foot_index"]["visibility"] = 0.1
        return lm
    seen = run(LungeAnalyzer(), LungeFormChecker(), hidden, rep_angles(85))
    assert LungeFormChecker.MSG_KNEE not in all_messages(seen)


# ------------------------------------------------- squat balance false alarms
def test_squat_balance_not_flagged_for_small_gap_or_single_spike():
    from movement_analysis.squat_form_checker import SquatFormChecker
    from test_squat_form_checker import make_landmarks, SquatAnalyzer
    # 20 degree gap on every frame (used to be flagged) must now pass
    analyzer, checker = SquatAnalyzer(), SquatFormChecker()
    seen = []
    for a in rep_angles(90):
        lm = make_landmarks(a, asym=20)
        seen.append(checker.analyze(lm, analyzer.analyze(lm)))
    assert SquatFormChecker.MSG_UNEVEN not in all_messages(seen)

    # one noisy frame must not be flagged either
    analyzer, checker = SquatAnalyzer(), SquatFormChecker()
    seen = []
    for i, a in enumerate(rep_angles(90)):
        lm = make_landmarks(a, asym=60 if i == 20 else 0)
        seen.append(checker.analyze(lm, analyzer.analyze(lm)))
    assert SquatFormChecker.MSG_UNEVEN not in all_messages(seen)


if __name__ == "__main__":
    failed = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            try:
                fn()
                print("PASS", name)
            except AssertionError as e:
                failed += 1
                print("FAIL", name, e)
    raise SystemExit(failed)
