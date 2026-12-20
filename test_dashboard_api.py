"""Tests for the dashboard additions: rep history, pause, camera retry, page assets."""

import json
import re
import time
import unittest
from unittest import mock

from app import CameraWorker, create_app
from pipeline import ANGLE_TARGETS, EXERCISES, FormFitPipeline
from test_other_form_checkers import pushup_landmarks, rep_angles
from test_pipeline import (
    REPS,
    blank_frame,
    feed,
    make_landmarks,
    original_thresholds,
    squat_angles,
)


def wait_until(condition, timeout=3.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if condition():
            return True
        time.sleep(0.01)
    return False


class RepHistoryTests(unittest.TestCase):

    def test_state_has_target_and_history_before_any_frame(self):
        for exercise in EXERCISES:
            state = FormFitPipeline(exercise=exercise).get_state()
            self.assertEqual(state["rep_history"], [])
            self.assertEqual(state["angle_target"], ANGLE_TARGETS[exercise])
            self.assertIs(state["paused"], False)
            json.dumps(state)

    def test_squat_bottom_is_reported(self):
        states = feed(FormFitPipeline("squat"), make_landmarks, squat_angles())
        self.assertTrue(any(s["bottom_reached"] for s in states))
        self.assertFalse(states[-1]["bottom_reached"])

    def test_late_verdict_updates_history_and_log(self):
        with original_thresholds():  # late because 165 is never reached
            pipeline = FormFitPipeline(exercise="pushup")
        states = feed(pipeline, pushup_landmarks, rep_angles(80, top=162))
        counted = next(s for s in states if s["rep_count"] == 1)
        self.assertIsNone(counted["rep_history"][0]["good"])
        self.assertIs(states[-1]["rep_history"][0]["good"], False)
        self.assertEqual(pipeline.get_summary()["rep_log"], states[-1]["rep_history"])

    def test_sets_are_numbered_and_survive_an_exercise_switch(self):
        pipeline = FormFitPipeline()
        for exercise in ("squat", "squat", "lunge"):
            pipeline.set_exercise(exercise)
            pipeline.set_exercise(exercise)  # an empty set takes no number
            make, bottom = REPS[exercise]
            feed(pipeline, make, rep_angles(bottom) * 2)
        log = pipeline.get_summary()["rep_log"]
        self.assertEqual([r["set"] for r in log], [1, 1, 2, 2, 3, 3])
        self.assertEqual([r["rep"] for r in log], [1, 2] * 3)
        self.assertEqual(len(pipeline.get_state()["rep_history"]), 2)

        pipeline.reset()
        self.assertEqual(pipeline.get_summary()["rep_log"], [])
        self.assertEqual(pipeline.get_state()["rep_history"], [])


class PauseTests(unittest.TestCase):

    def test_reps_do_not_count_while_paused(self):
        pipeline = FormFitPipeline("squat")
        feed(pipeline, make_landmarks, squat_angles())
        self.assertTrue(pipeline.set_paused(True))
        state = feed(pipeline, make_landmarks, squat_angles())[-1]
        self.assertTrue(state["paused"])
        self.assertTrue(state["landmarks_visible"])
        self.assertEqual(state["rep_count"], 1)
        self.assertEqual(len(state["rep_history"]), 1)

        self.assertFalse(pipeline.set_paused(False))
        state = feed(pipeline, make_landmarks, squat_angles())[-1]
        self.assertEqual(state["rep_count"], 2)
        self.assertEqual(pipeline.get_summary()["total_reps"], 2)

    def test_active_seconds_excludes_pauses(self):
        with mock.patch("pipeline.time.time") as clock:
            clock.return_value = 100.0
            pipeline = FormFitPipeline()
            clock.return_value = 110.0
            pipeline.set_paused(True)
            clock.return_value = 150.0
            self.assertEqual(pipeline.get_summary()["active_seconds"], 10.0)
            pipeline.set_paused(False)
            clock.return_value = 155.0
            summary = pipeline.get_summary()
        self.assertEqual(summary["active_seconds"], 15.0)
        self.assertEqual(summary["duration_seconds"], 55.0)

    def test_reset_and_new_set_resume(self):
        pipeline = FormFitPipeline()
        for action in (pipeline.reset, lambda: pipeline.set_exercise("lunge")):
            pipeline.set_paused(True)
            action()
            self.assertFalse(pipeline.get_state()["paused"])

    def test_visibility_is_still_checked_while_paused(self):
        pipeline = FormFitPipeline("squat")
        pipeline.set_paused(True)
        hidden = make_landmarks()
        hidden["left_knee"]["visibility"] = 0.1
        for landmarks, visible in ((make_landmarks(), True), (hidden, False), (None, False)):
            _, state = pipeline.process_landmarks(blank_frame(), landmarks)
            self.assertIs(state["landmarks_visible"], visible)

    def test_exercise_can_be_chosen_without_counting(self):
        pipeline = FormFitPipeline()
        client = create_app(pipeline, None).test_client()
        client.post("/api/exercise", json={"exercise": "lunge", "paused": True})
        make, bottom = REPS["lunge"]
        feed(pipeline, make, rep_angles(bottom))
        self.assertEqual(pipeline.get_summary()["total_reps"], 0)
        client.post("/api/exercise", json={"exercise": "lunge"})
        feed(pipeline, make, rep_angles(bottom))
        self.assertEqual(pipeline.get_summary()["total_reps"], 1)

    def test_route(self):
        client = create_app(FormFitPipeline(), None).test_client()
        self.assertTrue(client.post("/api/pause", json={"paused": True}).get_json()["paused"])
        self.assertTrue(client.get("/api/state").get_json()["paused"])
        self.assertEqual(client.post("/api/pause", json={"paused": "yes"}).status_code, 400)
        self.assertEqual(client.post("/api/pause").status_code, 400)


class FakeCapture:
    def __init__(self):
        self.released = False

    def read(self):
        time.sleep(0.005)
        return True, blank_frame()

    def release(self):
        self.released = True


class CameraRetryTests(unittest.TestCase):

    def test_retry_reopens_a_failed_camera(self):
        pipeline = mock.Mock()
        pipeline.process_frame.side_effect = lambda frame: (frame, {})
        worker = CameraWorker(pipeline)
        capture = FakeCapture()
        client = create_app(FormFitPipeline(), worker).test_client()

        with mock.patch.object(worker, "_open_camera", side_effect=[None, capture]):
            worker.start()
            self.assertTrue(wait_until(lambda: worker.error))
            self.assertFalse(worker.running)

            body = client.post("/api/camera/retry").get_json()
            self.assertEqual(body, {"ok": True, "retrying": True})
            self.assertTrue(wait_until(lambda: worker.wait_for_frame(0)[1]))
            self.assertIsNone(worker.error)
            self.assertFalse(worker.retry())  # healthy camera: nothing to do

            worker.shutdown()
        self.assertFalse(worker.is_alive())
        self.assertTrue(capture.released)

    def test_shutdown_while_waiting_for_retry(self):
        worker = CameraWorker(mock.Mock())
        with mock.patch.object(worker, "_open_camera", return_value=None):
            worker.start()
            self.assertTrue(wait_until(lambda: worker.error))
            worker.shutdown()
        self.assertFalse(worker.is_alive())

    def test_retry_without_a_worker(self):
        client = create_app(FormFitPipeline(), None).test_client()
        self.assertEqual(client.post("/api/camera/retry").status_code, 503)


class PageTests(unittest.TestCase):

    def test_page_assets_exist_and_are_local(self):
        client = create_app(FormFitPipeline(), None).test_client()
        html = client.get("/").get_data(as_text=True)
        assets = re.findall(r'(?:src|href)="([^"#]+)"', html)
        self.assertIn("/static/app.js", assets)
        for path in assets:
            with self.subTest(path=path):
                self.assertTrue(path.startswith("/"), "page must work offline")
                response = client.get(path)
                self.assertEqual(response.status_code, 200)
                response.close()


if __name__ == "__main__":
    unittest.main()
