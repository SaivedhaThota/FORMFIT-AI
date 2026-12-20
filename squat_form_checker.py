"""
Squat form assessment (Tejaswini's module).

Inputs
------
landmarks : dict   - output of pose_detection.landmark_extractor.extract_landmarks
analysis  : dict   - output of SquatAnalyzer.analyze (knee angles + movement phase)

Output
------
dict with:
    status         "good" | "warning" | "unavailable"
    messages       list[str]  live corrective messages for the current frame
    checks         dict[str, bool]  True = check passed, False = problem found
    metrics        dict  raw numbers used (useful for debugging / tuning)
    rep_feedback   list[str]  summary of the last completed rep (empty until a rep finishes)
"""

import math


class SquatFormChecker:

    # ---- Tunable thresholds (degrees / ratios) ----
    DEPTH_TARGET_ANGLE = 110      # knee angle at the bottom should reach this or lower
    MAX_TORSO_LEAN = 45           # torso lean from vertical, degrees
    MIN_KNEE_ANKLE_RATIO = 0.80   # knee gap / ankle gap; lower => knees caving in
    MAX_SIDE_DIFFERENCE = 30      # left vs right knee angle gap (smoothed), degrees
    SIDE_SMOOTH_FRAMES = 5        # frames averaged for the left/right gap
    SIDE_SUSTAIN_FRAMES = 8       # gap must persist this many frames before it is flagged
    SIDE_MIN_DEPTH_ANGLE = 120    # only judge balance once the knees are clearly bent
    MIN_VISIBILITY = 0.5

    # Messages
    MSG_GOOD = "Good form!"
    MSG_DEPTH = "Go lower - aim for thighs parallel to the floor"
    MSG_KNEES_IN = "Push your knees outward"
    MSG_LEAN = "Keep your chest up and back straight"
    MSG_UNEVEN = "Keep both legs balanced"
    MSG_VISIBLE = "Keep your full body visible"

    def __init__(self):
        self._rep_min_angle = None
        self._rep_issues = set()
        self._was_active = False
        self._side_history = []
        self._uneven_frames = 0
        self.last_rep_feedback = []
        self.last_rep_good = None

    # ------------------------------------------------------------------ helpers
    def _visible(self, landmarks, names):
        for name in names:
            point = landmarks.get(name)
            if point is None or point.get("visibility", 0) < self.MIN_VISIBILITY:
                return False
        return True

    @staticmethod
    def _torso_lean(landmarks):
        """Angle of the shoulder-hip line from vertical (0 = upright)."""
        sx = (landmarks["left_shoulder"]["x"] + landmarks["right_shoulder"]["x"]) / 2
        sy = (landmarks["left_shoulder"]["y"] + landmarks["right_shoulder"]["y"]) / 2
        hx = (landmarks["left_hip"]["x"] + landmarks["right_hip"]["x"]) / 2
        hy = (landmarks["left_hip"]["y"] + landmarks["right_hip"]["y"]) / 2

        dx = sx - hx
        dy = hy - sy          # image y grows downward, so hip - shoulder is "up"

        if dx == 0 and dy == 0:
            return None

        return round(abs(math.degrees(math.atan2(dx, dy))), 2)

    @staticmethod
    def _knee_ankle_ratio(landmarks):
        knee_gap = abs(landmarks["left_knee"]["x"] - landmarks["right_knee"]["x"])
        ankle_gap = abs(landmarks["left_ankle"]["x"] - landmarks["right_ankle"]["x"])

        if ankle_gap < 0.02:       # feet nearly overlapping (side view) - ratio meaningless
            return None

        return round(knee_gap / ankle_gap, 2)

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

        needed = [
            "left_shoulder", "right_shoulder",
            "left_hip", "right_hip",
            "left_knee", "right_knee",
            "left_ankle", "right_ankle"
        ]

        if not self._visible(landmarks, needed):
            result["messages"] = [self.MSG_VISIBLE]
            return result

        phase = str(analysis.get("movement_phase", "")).lower()
        knee_angle = analysis.get("average_knee_angle")
        left_angle = analysis.get("left_knee_angle")
        right_angle = analysis.get("right_knee_angle")

        if knee_angle is None:
            result["messages"] = [self.MSG_VISIBLE]
            return result

        active = phase in ("lowering", "returning") and knee_angle < 150

        # ---- Rep bookkeeping: a rep ends when the user is back to standing ----
        if active:
            if self._rep_min_angle is None or knee_angle < self._rep_min_angle:
                self._rep_min_angle = knee_angle
            self._was_active = True

        elif phase == "standing" and self._was_active:
            self._finish_rep()

        # ---- Per-frame checks (only while actually squatting) ----
        checks = {}
        messages = []

        torso_lean = self._torso_lean(landmarks)
        ratio = self._knee_ankle_ratio(landmarks)
        side_difference = None
        if left_angle is not None and right_angle is not None:
            side_difference = round(abs(left_angle - right_angle), 2)

        result["metrics"] = {
            "knee_angle": knee_angle,
            "torso_lean": torso_lean,
            "knee_ankle_ratio": ratio,
            "side_difference": side_difference,
            "rep_min_knee_angle": self._rep_min_angle
        }

        if active:

            # 1. Torso lean
            if torso_lean is not None:
                checks["torso_upright"] = torso_lean <= self.MAX_TORSO_LEAN
                if not checks["torso_upright"]:
                    messages.append(self.MSG_LEAN)
                    self._rep_issues.add(self.MSG_LEAN)

            # 2. Knees caving in (mainly meaningful from the front)
            if ratio is not None and knee_angle < 140:
                checks["knees_tracking"] = ratio >= self.MIN_KNEE_ANKLE_RATIO
                if not checks["knees_tracking"]:
                    messages.append(self.MSG_KNEES_IN)
                    self._rep_issues.add(self.MSG_KNEES_IN)

            # 3. Left/right balance - smoothed over a few frames and must persist,
            #    because a single noisy frame or camera perspective can fake a gap
            if side_difference is not None:
                self._side_history.append(side_difference)
                if len(self._side_history) > self.SIDE_SMOOTH_FRAMES:
                    self._side_history.pop(0)

            if self._side_history and knee_angle < self.SIDE_MIN_DEPTH_ANGLE:
                smooth_gap = sum(self._side_history) / len(self._side_history)
                result["metrics"]["side_difference"] = round(smooth_gap, 2)

                if smooth_gap > self.MAX_SIDE_DIFFERENCE:
                    self._uneven_frames += 1
                else:
                    self._uneven_frames = 0

                checks["legs_balanced"] = self._uneven_frames < self.SIDE_SUSTAIN_FRAMES
                if not checks["legs_balanced"]:
                    messages.append(self.MSG_UNEVEN)
                    self._rep_issues.add(self.MSG_UNEVEN)
            else:
                self._uneven_frames = 0

            # 4. Depth - only judged on the way back up (bottom already reached)
            if phase == "returning" and self._rep_min_angle is not None:
                checks["depth"] = self._rep_min_angle <= self.DEPTH_TARGET_ANGLE
                if not checks["depth"]:
                    messages.append(self.MSG_DEPTH)

        result["checks"] = checks

        if not active:
            self._side_history = []
            self._uneven_frames = 0
            # Standing / idle: show the verdict from the last rep if we have one
            result["status"] = "good"
            if self.last_rep_feedback:
                result["messages"] = list(self.last_rep_feedback)
            return result

        if messages:
            result["status"] = "warning"
            result["messages"] = messages
        else:
            result["status"] = "good"
            result["messages"] = [self.MSG_GOOD]

        return result

    # ------------------------------------------------------------- rep summary
    def _finish_rep(self):
        issues = list(self._rep_issues)

        if self._rep_min_angle is not None and self._rep_min_angle > self.DEPTH_TARGET_ANGLE:
            issues.append(self.MSG_DEPTH)

        if issues:
            self.last_rep_feedback = issues
            self.last_rep_good = False
        else:
            self.last_rep_feedback = ["Last rep: " + self.MSG_GOOD]
            self.last_rep_good = True

        self._rep_min_angle = None
        self._rep_issues = set()
        self._was_active = False

    def reset(self):
        self.__init__()
