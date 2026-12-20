"""
Push-up form assessment (Tejaswini's module).

Same interface as SquatFormChecker:
    checker = PushupFormChecker()
    feedback = checker.analyze(landmarks, analysis)   # every frame
    checker.reset()                                   # when switching exercise

Inputs
------
landmarks : dict   - output of pose_detection.landmark_extractor.extract_landmarks
analysis  : dict   - output of PushupAnalyzer.analyze (elbow angles + movement phase)

Output
------
dict with: status ("good" | "warning" | "unavailable"), messages, checks,
           metrics, rep_feedback.

Checks
------
1. Body in a straight line (shoulder-hip-ankle)   - needs a side-on camera view
2. Depth: elbows bend to about 90 degrees
3. Lock-out: arms fully extended at the top

A check is skipped (never flagged) when the landmarks it needs are not visible.
"""

import math


class PushupFormChecker:

    # ---- Tunable thresholds (degrees) ----
    DEPTH_TARGET_ANGLE = 95        # elbow angle at the bottom should reach this or lower
    LOCKOUT_ANGLE = 165            # elbow angle at the top should reach this or higher
    MIN_BODY_LINE_ANGLE = 150      # shoulder-hip-ankle angle; lower => hips sagging / piking
    MIN_SIDE_SPAN = 0.15           # shoulder-to-ankle horizontal span needed (side-on view)
    SUSTAIN_FRAMES = 5             # a problem must persist this many frames to be flagged
    TOP_FRAMES = 10                # frames at the top used to judge the lock-out
    MIN_VISIBILITY = 0.5

    ACTIVE_PHASES = ("lowering", "bottom", "returning")

    # Messages
    MSG_GOOD = "Good form!"
    MSG_SAG = "Lift your hips - keep your body in a straight line"
    MSG_PIKE = "Lower your hips - keep your body in a straight line"
    MSG_DEPTH = "Go lower - bend your elbows to about 90 degrees"
    MSG_LOCKOUT = "Fully extend your arms at the top"
    MSG_VISIBLE = "Keep your upper body visible"

    def __init__(self):
        self._bad_frames = {}
        self._reset_rep()
        self.last_rep_feedback = []
        self.last_rep_good = None

    def _reset_rep(self):
        self._in_rep = False
        self._min_angle = None
        self._top_max = None
        self._top_frames = 0
        self._rep_issues = []

    # ------------------------------------------------------------------ helpers
    def _visible(self, landmarks, names):
        for name in names:
            point = landmarks.get(name)
            if point is None or point.get("visibility", 0) < self.MIN_VISIBILITY:
                return False
        return True

    @staticmethod
    def _angle(a, b, c):
        """Angle at point b (degrees) formed by a-b-c."""
        v1 = (a["x"] - b["x"], a["y"] - b["y"])
        v2 = (c["x"] - b["x"], c["y"] - b["y"])
        n1, n2 = math.hypot(*v1), math.hypot(*v2)
        if n1 == 0 or n2 == 0:
            return None
        cosine = max(-1.0, min(1.0, (v1[0] * v2[0] + v1[1] * v2[1]) / (n1 * n2)))
        return round(math.degrees(math.acos(cosine)), 2)

    def _body_line(self, landmarks):
        """Returns {"angle", "sagging"} for the best-visible side, or None to skip."""
        best = None
        for side in ("left", "right"):
            names = [side + "_shoulder", side + "_hip", side + "_ankle"]
            if self._visible(landmarks, names):
                score = sum(landmarks[n]["visibility"] for n in names)
                if best is None or score > best[0]:
                    best = (score, side)

        if best is None:
            return None

        side = best[1]
        shoulder = landmarks[side + "_shoulder"]
        hip = landmarks[side + "_hip"]
        ankle = landmarks[side + "_ankle"]

        span = ankle["x"] - shoulder["x"]
        if abs(span) < self.MIN_SIDE_SPAN:      # camera is not side-on: skip
            return None

        angle = self._angle(shoulder, hip, ankle)
        if angle is None:
            return None

        # Compare the hip with the straight shoulder-ankle line (image y grows downward)
        line_y = shoulder["y"] + (ankle["y"] - shoulder["y"]) * (hip["x"] - shoulder["x"]) / span
        return {"angle": angle, "sagging": hip["y"] > line_y}

    def _sustained(self, key, bad):
        """True once `bad` has been True for SUSTAIN_FRAMES frames in a row."""
        self._bad_frames[key] = self._bad_frames.get(key, 0) + 1 if bad else 0
        return self._bad_frames[key] >= self.SUSTAIN_FRAMES

    def _add_issue(self, message):
        if message not in self._rep_issues:
            self._rep_issues.append(message)

    # --------------------------------------------------------------------- main
    def analyze(self, landmarks, analysis):

        result = {
            "status": "unavailable",
            "messages": [],
            "checks": {},
            "metrics": {},
            "rep_feedback": self.last_rep_feedback
        }

        if not landmarks or not analysis:
            result["messages"] = [self.MSG_VISIBLE]
            return result

        phase = str(analysis.get("movement_phase", "")).lower()
        elbow_angle = analysis.get("average_elbow_angle")

        if elbow_angle is None:
            result["messages"] = [self.MSG_VISIBLE]
            return result

        self._update_rep(phase, elbow_angle)

        active = phase in self.ACTIVE_PHASES
        checks = {}
        messages = []

        body = self._body_line(landmarks)

        result["metrics"] = {
            "elbow_angle": elbow_angle,
            "body_line_angle": body["angle"] if body else None,
            "rep_min_elbow_angle": self._min_angle
        }

        if active:

            # 1. Body line (skipped when not visible / not side-on)
            if body is not None:
                bad = body["angle"] < self.MIN_BODY_LINE_ANGLE
                flagged = self._sustained("body", bad)
                checks["body_straight"] = not flagged
                if flagged:
                    message = self.MSG_SAG if body["sagging"] else self.MSG_PIKE
                    messages.append(message)
                    self._add_issue(message)
            else:
                self._bad_frames["body"] = 0

            # 2. Depth - judged on the way back up
            if phase == "returning" and self._min_angle is not None:
                checks["depth"] = self._min_angle <= self.DEPTH_TARGET_ANGLE
                if not checks["depth"]:
                    messages.append(self.MSG_DEPTH)

        result["checks"] = checks
        result["status"] = "good"

        if not active:
            self._bad_frames["body"] = 0
            if self.last_rep_feedback:
                result["messages"] = list(self.last_rep_feedback)
            return result

        if messages:
            result["status"] = "warning"
            result["messages"] = messages
        else:
            result["messages"] = [self.MSG_GOOD]

        return result

    # ------------------------------------------------------------- rep tracking
    def _update_rep(self, phase, angle):

        if phase in self.ACTIVE_PHASES:
            # A new rep started before the last one was judged: judge the last one now
            if self._in_rep and self._top_frames > 0:
                self._finish_rep()

            self._in_rep = True
            if self._min_angle is None or angle < self._min_angle:
                self._min_angle = angle

        elif phase == "up" and self._in_rep:
            self._top_frames += 1
            if self._top_max is None or angle > self._top_max:
                self._top_max = angle

            if self._top_max >= self.LOCKOUT_ANGLE or self._top_frames >= self.TOP_FRAMES:
                self._finish_rep()

    def _finish_rep(self):
        issues = list(self._rep_issues)

        if self._min_angle is not None and self._min_angle > self.DEPTH_TARGET_ANGLE:
            if self.MSG_DEPTH not in issues:
                issues.append(self.MSG_DEPTH)

        if self._top_max is not None and self._top_max < self.LOCKOUT_ANGLE:
            issues.append(self.MSG_LOCKOUT)

        if issues:
            self.last_rep_feedback = issues
            self.last_rep_good = False
        else:
            self.last_rep_feedback = ["Last rep: " + self.MSG_GOOD]
            self.last_rep_good = True

        self._reset_rep()

    def reset(self):
        self.__init__()
