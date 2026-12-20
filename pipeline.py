"""
FormFit integration pipeline.

Wraps the existing team modules without changing their logic:

    frame -> PoseDetector -> extract_landmarks -> ExerciseSelector (analyzer)
          -> RepetitionCounter -> form checker for the exercise -> state + overlay

Use process_frame(frame) with a real camera frame, or process_landmarks(frame,
landmarks) to feed landmark dicts directly (used by the tests).
"""

import threading
import time

import cv2

from pose_detection.landmark_extractor import extract_landmarks, LANDMARK_NAMES
from movement_analysis.bicep_curl_form_checker import BicepCurlFormChecker
from movement_analysis.exercise_selector import ExerciseSelector
from movement_analysis.lunge_form_checker import LungeFormChecker
from movement_analysis.pushup_form_checker import PushupFormChecker
from repetition_counter import RepetitionCounter
from squat_form_checker import SquatFormChecker


# key -> (display label, joint label, primary angle key)
EXERCISES = {
    "squat": ("Squat", "Knee", "average_knee_angle"),
    "pushup": ("Push-up", "Elbow", "average_elbow_angle"),
    "bicep_curl": ("Bicep Curl", "Elbow", "average_elbow_angle"),
    "lunge": ("Lunge", "Knee", "average_knee_angle"),
}

FORM_CHECKERS = {
    "squat": SquatFormChecker,
    "pushup": PushupFormChecker,
    "bicep_curl": BicepCurlFormChecker,
    "lunge": LungeFormChecker,
}

# Overrides for the checkers' documented tunable thresholds, until the team settles
# on shared values (see docs/form_threshold_review.md). The checker files are not
# changed. The analyzers count a rep once the smoothed elbow passes 160 (push-up) or
# 150 degrees (curl); the checkers' own 165 and 160 failed reps that were counted.
# With these values every counted rep passes the two straight-arm checks. The longer
# judging window (frames) gives slow lock-outs time if the angles are raised again.
CHECKER_SETTINGS = {
    "pushup": {"LOCKOUT_ANGLE": 160, "TOP_FRAMES": 20},
    "bicep_curl": {"EXTENSION_TARGET_ANGLE": 150, "BOTTOM_FRAMES": 20},
}


def make_checker(exercise):
    """Create the form checker for an exercise with the pipeline's settings applied."""
    checker = FORM_CHECKERS[exercise]()
    for name, value in CHECKER_SETTINGS.get(exercise, {}).items():
        if not hasattr(checker, name):
            raise AttributeError(f"{type(checker).__name__} has no setting {name}")
        setattr(checker, name, value)  # on the instance, so reset() keeps it
    return checker


# Phase between reps, as reported by each analyzer (lower case)
REST_PHASES = {
    "squat": "standing",
    "pushup": "up",
    "bicep_curl": "extended",
    "lunge": "standing",
}

# Joint-angle goals shown by the dashboard: (bend setting, straighten setting), read
# from the configured checkers so the display always matches the rule that is applied.
# target: bend the joint to this angle or lower; lockout: straighten to at least this
_TARGET_SETTINGS = {
    "squat": ("DEPTH_TARGET_ANGLE", None),
    "pushup": ("DEPTH_TARGET_ANGLE", "LOCKOUT_ANGLE"),
    "bicep_curl": ("CURL_TARGET_ANGLE", "EXTENSION_TARGET_ANGLE"),
    "lunge": ("DEPTH_TARGET_ANGLE", None),
}


def angle_target(exercise, checker):
    bend, straighten = _TARGET_SETTINGS[exercise]
    return {
        "target": getattr(checker, bend),
        "lockout": getattr(checker, straighten) if straighten else None,
    }


ANGLE_TARGETS = {key: angle_target(key, make_checker(key)) for key in EXERCISES}

MSG_GOOD = "Good form!"
MSG_NOT_VISIBLE = "Keep your full body visible"
MSG_REP_NOT_ASSESSED = "Form not assessed for this rep"
MSG_PAUSED = "Paused"

# Same skeleton connections as main.py
POSE_CONNECTIONS = [
    (11, 12),
    (11, 13), (13, 15),
    (12, 14), (14, 16),
    (11, 23), (12, 24),
    (23, 24),
    (23, 25), (25, 27),
    (24, 26), (26, 28),
    (27, 29), (29, 31),
    (28, 30), (30, 32)
]

# BGR colours
COLOR_GOOD = (80, 200, 60)
COLOR_WARNING = (0, 165, 255)
COLOR_GREY = (150, 150, 150)


def normalize_exercise(name):
    """Return the canonical exercise key, or None if it isn't supported."""
    if not isinstance(name, str):
        return None
    key = name.strip().lower().replace("-", "_").replace(" ", "_")
    if key == "push_up":
        key = "pushup"
    return key if key in EXERCISES else None


class FormFitPipeline:

    def __init__(self, exercise="squat", detector=None, warning_persist_frames=5):
        self._lock = threading.RLock()

        self._detector = detector
        self._owns_detector = detector is None
        self._last_timestamp_ms = 0

        self.selector = ExerciseSelector()
        self.counter = RepetitionCounter()
        self.form_checkers = {key: make_checker(key) for key in FORM_CHECKERS}
        self.warning_persist_frames = warning_persist_frames

        key = normalize_exercise(exercise)
        if key is None:
            raise ValueError(f"Unsupported exercise: {exercise}")

        self._exercise = key
        self.selector.select_exercise(key)
        self.counter.reset(key)

        self._fps = 0.0
        self._last_frame_time = None

        self._reset_form_state()
        self._reset_session()
        self._state = self._initial_state()

    # ------------------------------------------------------------ properties
    @property
    def exercise(self):
        with self._lock:
            return self._exercise

    # ---------------------------------------------------------------- public
    def set_exercise(self, name):
        """Switch exercise; resets the rep counter and form state. Returns bool."""
        key = normalize_exercise(name)
        if key is None:
            return False

        with self._lock:
            self.selector.select_exercise(key)
            # Fresh analyzer so stale angle history / phase don't carry over
            old = self.selector.analyzers[key]
            self.selector.analyzers[key] = type(old)()
            self._exercise = key
            self.counter.reset(key)
            self.form_checkers[key].reset()
            self._reset_form_state()
            self._set_paused(False)
            self._state = self._initial_state()
        return True

    def set_paused(self, paused):
        """Freeze or resume rep counting and form checks. The video keeps running."""
        with self._lock:
            if self._set_paused(paused) and not paused:
                # Fresh analyzer: the angle history is from before the pause
                old = self.selector.analyzers[self._exercise]
                self.selector.analyzers[self._exercise] = type(old)()
            self._state["paused"] = self._paused_at is not None
            return self._state["paused"]

    def reset(self):
        """Clear the whole session (reps, form state, summary)."""
        with self._lock:
            self.set_exercise(self._exercise)
            self._reset_session()

    def get_state(self):
        with self._lock:
            return self._copy_state(self._state)

    def get_summary(self):
        with self._lock:
            form = {
                key: {**stats, "feedback_counts": dict(stats["feedback_counts"])}
                for key, stats in self._per_exercise.items()
            }
            per_exercise = {key: stats["reps"] for key, stats in form.items()}
            feedback_counts = {}
            for stats in form.values():
                for message, count in stats["feedback_counts"].items():
                    feedback_counts[message] = feedback_counts.get(message, 0) + count
            return {
                "exercise": self._exercise,
                "exercise_label": EXERCISES[self._exercise][0],
                "total_reps": sum(per_exercise.values()),
                "current_exercise_reps": self.counter.repetition_count,
                "per_exercise": per_exercise,
                "per_exercise_form": form,
                "good_form_reps": sum(s["good_form_reps"] for s in form.values()),
                "assessed_reps": sum(s["assessed_reps"] for s in form.values()),
                "feedback_counts": feedback_counts,
                "duration_seconds": round(time.time() - self._session_start, 1),
                "active_seconds": round(self._active_seconds(), 1),
                "rep_log": [self._copy_rep_summary(rep) for rep in self._rep_log],
            }

    def process_frame(self, frame):
        """Run the full pipeline on a BGR frame. Returns (annotated_frame, state)."""
        detector = self._get_detector()

        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

        # MediaPipe VIDEO mode requires strictly increasing timestamps
        timestamp_ms = int(time.time() * 1000)
        if timestamp_ms <= self._last_timestamp_ms:
            timestamp_ms = self._last_timestamp_ms + 1
        self._last_timestamp_ms = timestamp_ms

        results = detector.detect(rgb, timestamp_ms)
        landmarks = extract_landmarks(results)

        return self.process_landmarks(frame, landmarks)

    def process_landmarks(self, frame, landmarks):
        """Core logic: analyse a landmark dict (or None) and annotate frame in place."""
        with self._lock:
            self._update_fps()

            exercise = self._exercise
            label, joint_label, angle_key = EXERCISES[exercise]

            analysis = self.selector.analyze(landmarks) if landmarks else None

            if self._paused_at is not None:
                if landmarks:
                    self._draw_skeleton(frame, landmarks, COLOR_GREY)
                self._state = {
                    **self._initial_state(),
                    "feedback_messages": [MSG_PAUSED],
                    "last_rep_summary": self._copy_rep_summary(self._last_rep_summary),
                    "landmarks_visible": analysis is not None,
                }
                return frame, self._copy_state(self._state)

            state = {
                "exercise": exercise,
                "exercise_label": label,
                "angle_label": joint_label,
                "rep_count": self.counter.repetition_count,
                "last_rep_summary": self._copy_rep_summary(self._last_rep_summary),
                "fps": round(self._fps, 1),
                "bottom_reached": False,
                "paused": False,
                "rep_history": self._set_history,
                "angle_target": ANGLE_TARGETS[exercise],
            }

            if analysis is None:
                # Required landmarks missing / low visibility: freeze reps and form
                self._warning_streaks = {}
                state.update({
                    "movement_phase": None,
                    "primary_angle": None,
                    "form_status": "unavailable",
                    "feedback_messages": [MSG_NOT_VISIBLE],
                    "landmarks_visible": False,
                })
                skeleton_color = COLOR_GREY

            else:
                previous_reps = self.counter.repetition_count
                checker = self.form_checkers[exercise]
                previous_feedback = checker.last_rep_feedback

                rep_count = self.counter.update(exercise, analysis)

                form = checker.analyze(landmarks, analysis)
                form_status, messages = self._smooth_form(form)

                if rep_count > previous_reps:
                    self._record_rep(exercise, rep_count)

                # Checkers assign a new list each time they finish judging a rep
                if checker.last_rep_feedback is not previous_feedback:
                    self._record_verdict(exercise, checker)

                phase = str(analysis.get("movement_phase", "")).lower()
                if phase != REST_PHASES[exercise]:
                    # Next rep under way: a later verdict belongs to that rep
                    self._verdict_pending = False

                state["last_rep_summary"] = self._copy_rep_summary(
                    self._last_rep_summary
                )

                angle = analysis.get(angle_key)

                state.update({
                    "movement_phase": analysis.get("movement_phase"),
                    "bottom_reached": analysis.get("bottom_reached") is True,
                    "primary_angle": float(angle) if angle is not None else None,
                    "rep_count": rep_count,
                    "form_status": form_status,
                    "feedback_messages": messages,
                    "landmarks_visible": True,
                })

                if form_status == "warning":
                    skeleton_color = COLOR_WARNING
                elif form_status == "unavailable":
                    skeleton_color = COLOR_GREY
                else:
                    skeleton_color = COLOR_GOOD

            if landmarks:
                self._draw_skeleton(frame, landmarks, skeleton_color)

            if not state["landmarks_visible"]:
                self._draw_banner(frame, MSG_NOT_VISIBLE)

            self._state = state
            return frame, self._copy_state(state)

    def close(self):
        with self._lock:
            if self._detector is not None and self._owns_detector:
                try:
                    self._detector.close()
                finally:
                    self._detector = None

    # --------------------------------------------------------------- helpers
    def _get_detector(self):
        if self._detector is None:
            # Imported lazily so tests don't need the MediaPipe model
            from pose_detection.pose_detector import PoseDetector
            self._detector = PoseDetector()
            self._owns_detector = True
        return self._detector

    def _initial_state(self):
        label, joint_label, _ = EXERCISES[self._exercise]
        return {
            "exercise": self._exercise,
            "exercise_label": label,
            "angle_label": joint_label,
            "movement_phase": None,
            "rep_count": self.counter.repetition_count,
            "primary_angle": None,
            "form_status": "unavailable",
            "feedback_messages": [MSG_NOT_VISIBLE],
            "last_rep_summary": None,
            "landmarks_visible": False,
            "fps": round(self._fps, 1),
            "bottom_reached": False,
            "paused": self._paused_at is not None,
            "rep_history": self._set_history,
            "angle_target": ANGLE_TARGETS[self._exercise],
        }

    def _reset_form_state(self):
        self._warning_streaks = {}
        self._last_good_messages = [MSG_GOOD]
        self._last_rep_summary = None
        self._verdict_pending = False
        self._set_history = []  # reps of the current set, shared with _rep_log

    def _reset_session(self):
        self._session_start = time.time()
        self._paused_at = None
        self._paused_seconds = 0.0
        self._per_exercise = {}
        self._rep_log = []

    def _set_paused(self, paused):
        """Update the pause clock. Returns True if the state changed."""
        if paused == (self._paused_at is not None):
            return False
        if paused:
            self._paused_at = time.time()
        else:
            self._paused_seconds += time.time() - self._paused_at
            self._paused_at = None
        return True

    def _active_seconds(self):
        end = self._paused_at if self._paused_at is not None else time.time()
        return max(0.0, end - self._session_start - self._paused_seconds)

    def _update_fps(self):
        now = time.perf_counter()
        if self._last_frame_time is not None:
            elapsed = now - self._last_frame_time
            if elapsed > 0:
                instant = 1.0 / elapsed
                self._fps = instant if self._fps == 0 else 0.9 * self._fps + 0.1 * instant
        self._last_frame_time = now

    def _smooth_form(self, form):
        """Only surface a warning once it has persisted for N consecutive frames."""
        status = form.get("status", "unavailable")
        messages = list(form.get("messages") or [])

        if status == "warning":
            self._warning_streaks = {
                message: self._warning_streaks.get(message, 0) + 1
                for message in messages
            }
            persistent = [
                message for message in messages
                if self._warning_streaks[message] >= self.warning_persist_frames
            ]
            if persistent:
                return "warning", persistent
            # Not persistent yet: keep showing the last stable good feedback
            return "good", list(self._last_good_messages)

        self._warning_streaks = {}

        if status == "good":
            self._last_good_messages = messages or [MSG_GOOD]
            return "good", list(self._last_good_messages)

        return "unavailable", messages or [MSG_NOT_VISIBLE]

    def _record_rep(self, exercise, rep_count):
        """Count a rep. Its form verdict may arrive now or a few frames later."""
        stats = self._per_exercise.setdefault(exercise, {
            "reps": 0, "good_form_reps": 0, "assessed_reps": 0, "feedback_counts": {},
        })
        stats["reps"] += 1
        self._last_rep_summary = {
            "exercise": exercise,
            "rep": rep_count,
            "good": None,
            "messages": [MSG_REP_NOT_ASSESSED],
        }
        self._verdict_pending = True

        if self._set_history:
            set_number = self._set_history[-1]["set"]
        else:
            set_number = self._rep_log[-1]["set"] + 1 if self._rep_log else 1
        entry = {
            **self._copy_rep_summary(self._last_rep_summary),
            "set": set_number,
            "seconds": round(self._active_seconds(), 1),
        }
        self._set_history.append(entry)
        self._rep_log.append(entry)

    def _record_verdict(self, exercise, checker):
        """Attach the checker's verdict to the rep that is waiting for one."""
        if not self._verdict_pending:
            return  # partial movement that the counter did not count as a rep
        self._verdict_pending = False

        good = bool(checker.last_rep_good)
        feedback = list(checker.last_rep_feedback)
        self._last_rep_summary["good"] = good
        self._last_rep_summary["messages"] = feedback
        self._set_history[-1].update(good=good, messages=list(feedback))

        stats = self._per_exercise[exercise]
        stats["assessed_reps"] += 1
        if good:
            stats["good_form_reps"] += 1
        else:
            counts = stats["feedback_counts"]
            for message in feedback:
                counts[message] = counts.get(message, 0) + 1

    @staticmethod
    def _copy_rep_summary(summary):
        if summary is None:
            return None
        copied = dict(summary)
        copied["messages"] = list(summary.get("messages", []))
        return copied

    @classmethod
    def _copy_state(cls, state):
        copied = dict(state)
        copied["feedback_messages"] = list(state.get("feedback_messages") or [])
        copied["last_rep_summary"] = cls._copy_rep_summary(state.get("last_rep_summary"))
        copied["rep_history"] = [cls._copy_rep_summary(r) for r in state["rep_history"]]
        copied["angle_target"] = dict(state["angle_target"])
        return copied

    @staticmethod
    def _draw_skeleton(frame, landmarks, color):
        height, width = frame.shape[:2]
        points = []

        for name in LANDMARK_NAMES:
            point = landmarks.get(name)
            if point is None:
                points.append(None)
                continue
            points.append((
                int(point["x"] * width),
                int(point["y"] * height),
                point.get("visibility", 0.0),
            ))

        for start, end in POSE_CONNECTIONS:
            a, b = points[start], points[end]
            if a is None or b is None or a[2] < 0.3 or b[2] < 0.3:
                continue
            cv2.line(frame, a[:2], b[:2], color, 4, cv2.LINE_AA)

        for index, point in enumerate(points):
            if index < 11 or point is None or point[2] < 0.5:
                continue
            cv2.circle(frame, point[:2], 6, color, -1, cv2.LINE_AA)
            cv2.circle(frame, point[:2], 6, (255, 255, 255), 1, cv2.LINE_AA)

    @staticmethod
    def _draw_banner(frame, text):
        height, width = frame.shape[:2]
        font = cv2.FONT_HERSHEY_SIMPLEX
        scale = 0.8
        (text_w, text_h), _ = cv2.getTextSize(text, font, scale, 2)
        x = max(10, (width - text_w) // 2)
        y = height - 30
        cv2.rectangle(frame, (x - 12, y - text_h - 12), (x + text_w + 12, y + 12),
                      (40, 40, 40), -1)
        cv2.putText(frame, text, (x, y), font, scale, (255, 255, 255), 2, cv2.LINE_AA)
