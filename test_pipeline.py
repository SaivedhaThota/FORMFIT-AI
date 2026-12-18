"""Pipeline tests with synthetic landmarks — no webcam or MediaPipe model needed."""

import json
import math
import threading
import unittest
from types import SimpleNamespace

import numpy as np

from pipeline import (
    FormFitPipeline,
    MSG_FORM_UNAVAILABLE,
    MSG_NOT_VISIBLE,
)
from pose_detection.landmark_extractor import LANDMARK_NAMES
from squat_form_checker import SquatFormChecker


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

    def test_non_squat_exercise_reports_form_unavailable(self):
        pipeline = FormFitPipeline(exercise="pushup")
        _, state = pipeline.process_landmarks(blank_frame(), make_landmarks())

        self.assertTrue(state["landmarks_visible"])
        self.assertEqual(state["form_status"], "unavailable")
        self.assertEqual(state["feedback_messages"], [MSG_FORM_UNAVAILABLE])
        self.assertEqual(state["angle_label"], "Elbow")
        self.assertIsNotNone(state["primary_angle"])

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


if __name__ == "__main__":
    unittest.main()
