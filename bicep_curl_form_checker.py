"""
Bicep curl form assessment (Tejaswini's module).

Same interface as SquatFormChecker:
    checker = BicepCurlFormChecker()
    feedback = checker.analyze(landmarks, analysis)   # every frame
    checker.reset()                                   # when switching exercise

Inputs
------
landmarks : dict   - output of pose_detection.landmark_extractor.extract_landmarks
analysis  : dict   - output of BicepCurlAnalyzer.analyze (elbow angles + movement phase)

Output
------
dict with: status ("good" | "warning" | "unavailable"), messages, checks,
           metrics, rep_feedback.

Checks
------
1. Curl all the way up (elbow angle gets small enough)
2. Full extension at the bottom (arm straightens)
3. Elbow stays by your side (upper arm stays close to the torso)
4. No body swinging (torso stays upright)

Checks 3 and 4 need shoulders and hips in view and work best from the side.
A check is skipped (never flagged) when the landmarks it needs are not visible.
"""

import math


class BicepCurlFormChecker:

    # ---- Tunable thresholds (degrees) ----
    CURL_TARGET_ANGLE = 50         # elbow angle at the top of the curl should reach this or lower
    EXTENSION_TARGET_ANGLE = 160   # elbow angle at the bottom should reach this or higher
    MAX_ELBOW_DRIFT = 35           # upper-arm angle away from the torso
    MAX_TORSO_LEAN = 15            # torso lean from vertical (body swinging)
    SUSTAIN_FRAMES = 5             # a problem must persist this many frames to be flagged
    BOTTOM_FRAMES = 10             # frames at the bottom used to judge full extension
    MIN_VISIBILITY = 0.5

    ACTIVE_PHASES = ("curling", "contracted", "returning")

    # Messages
    MSG_GOOD = "Good form!"
    MSG_CURL = "Curl all the way up"
    MSG_EXTEND = "Fully straighten your arm at the bottom"
    MSG_ELBOW = "Keep your elbow close to your side"
    MSG_SWING = "Keep your body still - don't swing"
    MSG_VISIBLE = "Keep your arms in view"

    def __init__(self):
        self._bad_frames = {}
        self._reset_rep()
        self.last_rep_feedback = []
        self.last_rep_good = None

    def _reset_rep(self):
        self._in_rep = False
        self._min_angle = None
        self._bottom_max = None
        self._bottom_frames = 0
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

    def _elbow_drift(self, landmarks):
        """Largest upper-arm angle away from the torso over the visible arms, or None."""
        drifts = []
        for side in ("left", "right"):
            if self._visible(landmarks, [side + "_hip", side + "_shoulder", side + "_elbow"]):
                angle = self._angle(landmarks[side + "_hip"],
                                    landmarks[side + "_shoulder"],
                                    landmarks[side + "_elbow"])
                if angle is not None:
                    drifts.append(angle)
        return max(drifts) if drifts else None

    def _torso_lean(self, landmarks):
        """Angle of the shoulder-hip line from vertical (0 = upright), or None."""
        names = ["left_shoulder", "right_shoulder", "left_hip", "right_hip"]
        if not self._visible(landmarks, names):
            return None

        sx = (landmarks["left_shoulder"]["x"] + landmarks["right_shoulder"]["x"]) / 2
        sy = (landmarks["left_shoulder"]["y"] + landmarks["right_shoulder"]["y"]) / 2
        hx = (landmarks["left_hip"]["x"] + landmarks["right_hip"]["x"]) / 2
        hy = (landmarks["left_hip"]["y"] + landmarks["right_hip"]["y"]) / 2

        dx, dy = sx - hx, hy - sy
        if dx == 0 and dy == 0:
            return None
        return round(abs(math.degrees(math.atan2(dx, dy))), 2)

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

        drift = self._elbow_drift(landmarks)
        lean = self._torso_lean(landmarks)

        result["metrics"] = {
            "elbow_angle": elbow_angle,
            "elbow_drift": drift,
            "torso_lean": lean,
            "rep_min_elbow_angle": self._min_angle
        }

        if active:

            # 1. Elbow stays by the side (skipped when hips/shoulders not visible)
            if drift is not None:
                flagged = self._sustained("elbow", drift > self.MAX_ELBOW_DRIFT)
                checks["elbow_stable"] = not flagged
                if flagged:
                    messages.append(self.MSG_ELBOW)
                    self._add_issue(self.MSG_ELBOW)
            else:
                self._bad_frames["elbow"] = 0

            # 2. No body swinging (skipped when not visible)
            if lean is not None:
                flagged = self._sustained("swing", lean > self.MAX_TORSO_LEAN)
                checks["body_still"] = not flagged
                if flagged:
                    messages.append(self.MSG_SWING)
                    self._add_issue(self.MSG_SWING)
            else:
                self._bad_frames["swing"] = 0

            # 3. Curl height - judged on the way back down
            if phase == "returning" and self._min_angle is not None:
                checks["full_curl"] = self._min_angle <= self.CURL_TARGET_ANGLE
                if not checks["full_curl"]:
                    messages.append(self.MSG_CURL)

        result["checks"] = checks
        result["status"] = "good"

        if not active:
            self._bad_frames["elbow"] = 0
            self._bad_frames["swing"] = 0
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
            if self._in_rep and self._bottom_frames > 0:
                self._finish_rep()

            self._in_rep = True
            if self._min_angle is None or angle < self._min_angle:
                self._min_angle = angle

        elif phase == "extended" and self._in_rep:
            self._bottom_frames += 1
            if self._bottom_max is None or angle > self._bottom_max:
                self._bottom_max = angle

            if (self._bottom_max >= self.EXTENSION_TARGET_ANGLE
                    or self._bottom_frames >= self.BOTTOM_FRAMES):
                self._finish_rep()

    def _finish_rep(self):
        issues = list(self._rep_issues)

        if self._min_angle is not None and self._min_angle > self.CURL_TARGET_ANGLE:
            if self.MSG_CURL not in issues:
                issues.append(self.MSG_CURL)

        if self._bottom_max is not None and self._bottom_max < self.EXTENSION_TARGET_ANGLE:
            issues.append(self.MSG_EXTEND)

        if issues:
            self.last_rep_feedback = issues
            self.last_rep_good = False
        else:
            self.last_rep_feedback = ["Last rep: " + self.MSG_GOOD]
            self.last_rep_good = True

        self._reset_rep()

    def reset(self):
        self.__init__()
