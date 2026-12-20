"""Pipeline tests with synthetic landmarks — no webcam or MediaPipe model needed."""

import json
import math
import threading
import unittest
from types import SimpleNamespace
from unittest import mock

import numpy as np

from app import create_app
from movement_analysis.bicep_curl_form_checker import BicepCurlFormChecker
from movement_analysis.lunge_form_checker import LungeFormChecker
from movement_analysis.pushup_form_checker import PushupFormChecker
from pipeline import (
    ANGLE_TARGETS,
    CHECKER_SETTINGS,
    EXERCISES,
    FORM_CHECKERS,
    FormFitPipeline,
    MSG_NOT_VISIBLE,
)
from pose_detection.landmark_extractor import LANDMARK_NAMES
from squat_form_checker import SquatFormChecker
from test_other_form_checkers import (
    curl_landmarks,
    lunge_landmarks,
    pushup_landmarks,
    rep_angles,
)


STATE_KEYS = {
    "exercise", "movement_phase", "rep_count", "primary_angle", "form_status",
    "feedback_messages", "last_rep_summary", "landmarks_visible", "fps",
}


def make_landmarks(knee_angle=175.0, elbow_angle=175.0, torso_offset=0.0,
                   visibility=1.0):
    """Front-view body with the given knee/elbow angles (normalised coords)."""
    landmarks = {
        name: {"x": 0.5, "y": 0.1, "z": 0.0, "visibility": visibility}
        for name in LANDMARK_NAMES
    }

    knee_theta = math.radians(180 - knee_angle)
    elbow_theta = math.radians(180 - elbow_angle)

    for side, x in (("left", 0.42), ("right", 0.58)):
        ankle = (x, 0.9)
        knee = (x, 0.7)
        # thigh = (0, -0.2) rotated so the hip-knee-ankle angle equals knee_angle
        hip = (x + 0.2 * math.sin(knee_theta), 0.7 - 0.2 * math.cos(knee_theta))
        shoulder = (hip[0] + torso_offset, hip[1] - 0.3)
        elbow = (shoulder[0], shoulder[1] + 0.15)
        wrist = (elbow[0] + 0.15 * math.sin(elbow_theta),
                 elbow[1] + 0.15 * math.cos(elbow_theta))

        for part, (px, py) in (("ankle", ankle), ("knee", knee), ("hip", hip),
                               ("shoulder", shoulder), ("elbow", elbow),
                               ("wrist", wrist)):
            landmarks[f"{side}_{part}"]["x"] = px
            landmarks[f"{side}_{part}"]["y"] = py

    return landmarks


def blank_frame():
    return np.zeros((480, 640, 3), dtype=np.uint8)


def squat_angles():
    """A full squat cycle: stand, lower, hold the bottom, rise, stand."""
    return (
        [175] * 8
        + list(range(170, 85, -5))
        + [85] * 8
        + list(range(90, 180, 5))
        + [175] * 8
    )


class FakeDetector:
    """Mimics PoseDetector.detect, returning MediaPipe-like landmark objects."""

    def __init__(self, landmarks):
        self.landmarks = landmarks
        self.timestamps = []
        self.closed = False

    def detect(self, frame, timestamp_ms):
        self.timestamps.append(timestamp_ms)
        points = [
            SimpleNamespace(**self.landmarks[name]) for name in LANDMARK_NAMES
        ]
        return SimpleNamespace(pose_landmarks=[points])

    def close(self):
        self.closed = True


class PipelineTests(unittest.TestCase):

    def run_angles(self, pipeline, angles, **kwargs):
        state = None
        for angle in angles:
            _, state = pipeline.process_landmarks(
                blank_frame(), make_landmarks(knee_angle=angle, **kwargs)
            )
        return state

    def test_full_squat_cycle_counts_one_good_rep(self):
        pipeline = FormFitPipeline(exercise="squat")
        state = self.run_angles(pipeline, squat_angles())

        self.assertEqual(state["rep_count"], 1)
        self.assertTrue(state["landmarks_visible"])
        self.assertEqual(state["movement_phase"], "Standing")
        self.assertTrue(STATE_KEYS.issubset(state))
        json.dumps(state)  # must be JSON-serialisable for /api/state

        self.assertTrue(state["last_rep_summary"]["good"])

        summary = pipeline.get_summary()
        self.assertEqual(summary["total_reps"], 1)
        self.assertEqual(summary["good_form_reps"], 1)
        json.dumps(summary)

        # A second cycle counts again
        state = self.run_angles(pipeline, squat_angles())
        self.assertEqual(state["rep_count"], 2)

    def test_missing_landmarks_freeze_reps_and_show_message(self):
        pipeline = FormFitPipeline(exercise="squat")
        self.run_angles(pipeline, squat_angles())

        hidden = make_landmarks(knee_angle=120)
        hidden["left_knee"]["visibility"] = 0.1
        _, state = pipeline.process_landmarks(blank_frame(), hidden)

        self.assertFalse(state["landmarks_visible"])
        self.assertEqual(state["feedback_messages"], [MSG_NOT_VISIBLE])
        self.assertEqual(state["form_status"], "unavailable")
        self.assertEqual(state["rep_count"], 1)

        _, state = pipeline.process_landmarks(blank_frame(), None)
        self.assertFalse(state["landmarks_visible"])
        self.assertEqual(state["rep_count"], 1)

    def test_visible_body_with_unassessable_form_stays_visible(self):
        # Squat reps need the legs only; the form checker also needs shoulders
        landmarks = make_landmarks()
        landmarks["left_shoulder"]["visibility"] = 0.1
        pipeline = FormFitPipeline(exercise="squat")
        _, state = pipeline.process_landmarks(blank_frame(), landmarks)

        self.assertTrue(state["landmarks_visible"])
        self.assertEqual(state["form_status"], "unavailable")

    def test_single_noisy_frame_does_not_flash_warning(self):
        pipeline = FormFitPipeline(exercise="squat")
        # Stand, then lower to 130 degrees and hold (phase stays "Lowering")
        self.run_angles(pipeline, [175] * 6 + list(range(170, 125, -5)) + [130] * 6)

        # One noisy frame with a big torso lean
        state = self.run_angles(pipeline, [130], torso_offset=0.4)
        self.assertEqual(state["form_status"], "good")
        state = self.run_angles(pipeline, [130] * 2)
        self.assertEqual(state["form_status"], "good")

        # A persistent lean (5 frames) does raise the warning
        state = self.run_angles(pipeline, [130] * 4, torso_offset=0.4)
        self.assertEqual(state["form_status"], "good")
        state = self.run_angles(pipeline, [130], torso_offset=0.4)
        self.assertEqual(state["form_status"], "warning")
        self.assertIn(SquatFormChecker.MSG_LEAN, state["feedback_messages"])

    def test_set_exercise_and_reset(self):
        pipeline = FormFitPipeline(exercise="squat")
        self.run_angles(pipeline, squat_angles())
        self.assertEqual(pipeline.get_state()["rep_count"], 1)

        self.assertTrue(pipeline.set_exercise("Bicep Curl"))
        state = pipeline.get_state()
        self.assertEqual(state["exercise"], "bicep_curl")
        self.assertEqual(state["rep_count"], 0)
        self.assertIsNone(state["last_rep_summary"])
        # Session totals survive an exercise switch
        self.assertEqual(pipeline.get_summary()["per_exercise"], {"squat": 1})

        self.assertFalse(pipeline.set_exercise("burpee"))
        self.assertEqual(pipeline.exercise, "bicep_curl")

        pipeline.reset()
        summary = pipeline.get_summary()
        self.assertEqual(summary["total_reps"], 0)
        self.assertEqual(summary["feedback_counts"], {})
        self.assertEqual(summary["exercise"], "bicep_curl")

    def test_process_frame_with_fake_detector(self):
        detector = FakeDetector(make_landmarks())
        pipeline = FormFitPipeline(exercise="squat", detector=detector)
        frame = blank_frame()

        for _ in range(3):
            annotated, state = pipeline.process_frame(frame)

        self.assertEqual(annotated.shape, (480, 640, 3))
        self.assertGreater(annotated.sum(), 0)  # skeleton was drawn
        self.assertTrue(state["landmarks_visible"])
        self.assertEqual(
            detector.timestamps, sorted(set(detector.timestamps))
        )  # strictly increasing for MediaPipe VIDEO mode

        pipeline.close()
        self.assertFalse(detector.closed)  # injected detectors are not closed

    def test_concurrent_access_is_safe(self):
        pipeline = FormFitPipeline(exercise="squat")
        errors = []

        def worker():
            try:
                for angle in squat_angles() * 3:
                    pipeline.process_landmarks(blank_frame(), make_landmarks(angle))
            except Exception as error:  # pragma: no cover - reported below
                errors.append(error)

        thread = threading.Thread(target=worker)
        thread.start()
        for name in ["pushup", "squat", "lunge", "squat"] * 10:
            pipeline.set_exercise(name)
            pipeline.get_state()
            pipeline.get_summary()
        thread.join()

        self.assertEqual(errors, [])


# exercise -> (landmark builder, angle at the bottom of a good rep)
REPS = {
    "squat": (make_landmarks, 85),
    "pushup": (pushup_landmarks, 80),
    "bicep_curl": (curl_landmarks, 35),
    "lunge": (lunge_landmarks, 85),
}


def original_thresholds():
    """Use the checkers' own angles, as if the pipeline did not override them."""
    return mock.patch.dict(CHECKER_SETTINGS, clear=True)


def feed(pipeline, make, angles, **kwargs):
    """Run every angle through the pipeline and return all states."""
    return [
        pipeline.process_landmarks(blank_frame(), make(angle, **kwargs))[1]
        for angle in angles
    ]


class FormCheckerWiringTests(unittest.TestCase):

    def assert_bad_rep(self, exercise, message, angles, **kwargs):
        pipeline = FormFitPipeline(exercise=exercise)
        states = feed(pipeline, REPS[exercise][0], angles, **kwargs)

        self.assertEqual(states[-1]["rep_count"], 1)
        self.assertIs(states[-1]["last_rep_summary"]["good"], False)
        self.assertIn(message, states[-1]["last_rep_summary"]["messages"])

        stats = pipeline.get_summary()["per_exercise_form"][exercise]
        self.assertEqual(stats["reps"], 1)
        self.assertEqual(stats["assessed_reps"], 1)
        self.assertEqual(stats["good_form_reps"], 0)
        self.assertEqual(stats["feedback_counts"][message], 1)
        return states

    def test_each_exercise_has_its_own_checker(self):
        pipeline = FormFitPipeline()
        self.assertEqual(set(FORM_CHECKERS), set(EXERCISES))
        for key, checker_class in FORM_CHECKERS.items():
            self.assertIsInstance(pipeline.form_checkers[key], checker_class)

    def test_good_reps_are_counted_for_every_exercise(self):
        for exercise, (make, bottom) in REPS.items():
            with self.subTest(exercise=exercise):
                pipeline = FormFitPipeline(exercise=exercise)
                states = feed(pipeline, make, rep_angles(bottom) * 2)

                self.assertEqual(states[-1]["rep_count"], 2)
                self.assertEqual(states[-1]["form_status"], "good")
                self.assertIs(states[-1]["last_rep_summary"]["good"], True)
                self.assertEqual(states[-1]["last_rep_summary"]["rep"], 2)
                summary = pipeline.get_summary()
                self.assertEqual(summary["per_exercise_form"][exercise], {
                    "reps": 2, "good_form_reps": 2, "assessed_reps": 2,
                    "feedback_counts": {},
                })
                json.dumps(summary)

    def test_late_pushup_verdict_is_attached_to_the_counted_rep(self):
        with original_thresholds():
            states = self.assert_bad_rep(
                "pushup", PushupFormChecker.MSG_LOCKOUT, rep_angles(80, top=162))
        counted = next(s for s in states if s["rep_count"] == 1)
        # Not judged yet on the frame where the counter goes up
        self.assertIsNone(counted["last_rep_summary"]["good"])

    def test_curl_not_extended_is_recorded(self):
        with original_thresholds():
            self.assert_bad_rep(
                "bicep_curl", BicepCurlFormChecker.MSG_EXTEND, rep_angles(35, top=152))

    def test_lunge_chest_down_is_recorded(self):
        self.assert_bad_rep(
            "lunge", LungeFormChecker.MSG_LEAN, rep_angles(85), lean=45)

    def test_partial_reps_are_not_recorded(self):
        for exercise, (make, _) in REPS.items():
            with self.subTest(exercise=exercise):
                pipeline = FormFitPipeline(exercise=exercise)
                states = feed(pipeline, make, rep_angles(125))

                self.assertIsNotNone(pipeline.form_checkers[exercise].last_rep_good)
                self.assertEqual(states[-1]["rep_count"], 0)
                self.assertIsNone(states[-1]["last_rep_summary"])
                self.assertEqual(pipeline.get_summary()["per_exercise_form"], {})

    def test_partial_rep_does_not_change_the_previous_verdict(self):
        pipeline = FormFitPipeline(exercise="pushup")
        states = feed(pipeline, pushup_landmarks, rep_angles(80) + rep_angles(125))

        self.assertIs(pipeline.form_checkers["pushup"].last_rep_good, False)
        self.assertIs(states[-1]["last_rep_summary"]["good"], True)
        stats = pipeline.get_summary()["per_exercise_form"]["pushup"]
        self.assertEqual((stats["assessed_reps"], stats["good_form_reps"]), (1, 1))

    def test_unjudged_rep_does_not_take_the_next_verdict(self):
        def hidden_shoulders(angle):
            landmarks = make_landmarks(angle)
            landmarks["left_shoulder"]["visibility"] = 0.1
            return landmarks

        pipeline = FormFitPipeline(exercise="squat")
        states = feed(pipeline, hidden_shoulders, squat_angles())
        self.assertEqual(states[-1]["rep_count"], 1)
        states = feed(pipeline, make_landmarks, rep_angles(125))  # partial, judged

        self.assertIsNotNone(pipeline.form_checkers["squat"].last_rep_good)
        self.assertIsNone(states[-1]["last_rep_summary"]["good"])
        stats = pipeline.get_summary()["per_exercise_form"]["squat"]
        self.assertEqual((stats["reps"], stats["assessed_reps"]), (1, 0))

    def test_warning_smoothing_applies_to_lunges(self):
        pipeline = FormFitPipeline(exercise="lunge")
        raw = []
        checker = pipeline.form_checkers["lunge"]
        analyze = checker.analyze
        checker.analyze = lambda *args: raw.append(analyze(*args)) or raw[-1]
        states = feed(pipeline, lunge_landmarks, rep_angles(85), lean=45)

        first_raw = next(i for i, r in enumerate(raw) if r["status"] == "warning")
        first_shown = next(
            i for i, s in enumerate(states) if s["form_status"] == "warning")
        self.assertEqual(first_shown - first_raw, 4)  # shown on the 5th frame
        self.assertIn(LungeFormChecker.MSG_LEAN, states[first_shown]["feedback_messages"])

    def test_switching_keeps_per_exercise_totals_and_resets_checker(self):
        pipeline = FormFitPipeline()
        for exercise, (make, bottom) in REPS.items():
            pipeline.set_exercise(exercise)
            self.assertEqual(pipeline.get_state()["rep_count"], 0)
            feed(pipeline, make, rep_angles(bottom))

        summary = pipeline.get_summary()
        self.assertEqual(summary["per_exercise"], {key: 1 for key in EXERCISES})
        self.assertEqual((summary["good_form_reps"], summary["assessed_reps"]), (4, 4))

        pipeline.set_exercise("squat")
        self.assertIsNone(pipeline.form_checkers["squat"].last_rep_good)


class CheckerSettingsTests(unittest.TestCase):
    """See docs/form_threshold_review.md."""

    def test_real_camera_straight_arm_angles_pass(self):
        # 2D angles of straight arms peak here; these reps used to be flagged
        for exercise, bottom, top in (("pushup", 80, 162), ("bicep_curl", 35, 152)):
            with self.subTest(exercise=exercise):
                pipeline = FormFitPipeline(exercise=exercise)
                feed(pipeline, REPS[exercise][0], rep_angles(bottom, top=top) * 5)
                stats = pipeline.get_summary()["per_exercise_form"][exercise]
                self.assertEqual((stats["reps"], stats["good_form_reps"]), (5, 5))
                self.assertEqual(stats["feedback_counts"], {})

    def test_other_rules_still_apply(self):
        for exercise, bottom, message in (
                ("pushup", 98, PushupFormChecker.MSG_DEPTH),
                ("bicep_curl", 57, BicepCurlFormChecker.MSG_CURL)):
            pipeline = FormFitPipeline(exercise=exercise)
            state = feed(pipeline, REPS[exercise][0], rep_angles(bottom))[-1]
            self.assertEqual(state["last_rep_summary"]["messages"], [message])

    def test_slow_lockout_is_judged_after_the_arm_is_straight(self):
        # Passes 160 at once but needs over ten more frames to reach 165
        slow = [172] * 8 + list(range(170, 80, -5)) + [80] * 6 + list(range(85, 160, 5))
        slow += [161] * 16 + [168] * 8
        results = []
        for settings in ({}, {"TOP_FRAMES": CHECKER_SETTINGS["pushup"]["TOP_FRAMES"]}):
            with mock.patch.dict(CHECKER_SETTINGS, {"pushup": settings}):
                pipeline = FormFitPipeline(exercise="pushup")
            state = feed(pipeline, pushup_landmarks, slow)[-1]
            self.assertEqual(state["rep_count"], 1)
            results.append(state["last_rep_summary"]["good"])
        self.assertEqual(results, [False, True])

    def test_settings_survive_reset_and_match_the_gauge(self):
        pipeline = FormFitPipeline()
        for exercise, settings in CHECKER_SETTINGS.items():
            pipeline.set_exercise(exercise)
            pipeline.reset()
            for name, value in settings.items():
                self.assertEqual(getattr(pipeline.form_checkers[exercise], name), value)
        self.assertEqual(ANGLE_TARGETS["pushup"], {"target": 95, "lockout": 160})
        self.assertEqual(ANGLE_TARGETS["bicep_curl"], {"target": 50, "lockout": 150})

    def test_team_module_defaults_are_not_modified(self):
        FormFitPipeline()
        self.assertEqual(PushupFormChecker.LOCKOUT_ANGLE, 165)
        self.assertEqual(BicepCurlFormChecker.EXTENSION_TARGET_ANGLE, 160)

    def test_unknown_setting_is_rejected(self):
        with mock.patch.dict(CHECKER_SETTINGS, {"squat": {"RENAMED": 1}}):
            with self.assertRaises(AttributeError):
                FormFitPipeline()


class RouteTests(unittest.TestCase):

    def setUp(self):
        self.client = create_app(FormFitPipeline(), None).test_client()

    def test_every_route_responds(self):
        for path in ("/", "/video_feed", "/api/state", "/api/summary", "/static/app.js"):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)
                response.close()
        self.assertEqual(self.client.post("/api/reset").status_code, 200)
        self.assertIn("per_exercise_form", self.client.get("/api/summary").get_json())

    def test_switching_between_all_exercises(self):
        for key in EXERCISES:
            response = self.client.post("/api/exercise", json={"exercise": key})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(self.client.get("/api/state").get_json()["exercise"], key)
        response = self.client.post("/api/exercise", json={"exercise": "burpee"})
        self.assertEqual(response.status_code, 400)


if __name__ == "__main__":
    unittest.main()
