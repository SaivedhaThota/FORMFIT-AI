"""
Lunge form assessment (Tejaswini's module).

Same interface as SquatFormChecker:
    checker = LungeFormChecker()
    feedback = checker.analyze(landmarks, analysis)   # every frame
    checker.reset()                                   # when switching exercise

Inputs
------
landmarks : dict   - output of pose_detection.landmark_extractor.extract_landmarks
analysis  : dict   - output of LungeAnalyzer.analyze (knee angles + movement phase)

Output
------
dict with: status ("good" | "warning" | "unavailable"), messages, checks,
           metrics, rep_feedback.

Checks
------
1. Front knee bends to about 90 degrees at the bottom
2. Chest up (torso stays upright)
3. Front knee does not travel too far past the toes (needs a side-on view)

The front leg is taken to be the leg whose knee is higher on screen (the back
knee drops towards the floor). A check is skipped (never flagged) when the
landmarks it needs are not visible.
"""

import math


class LungeFormChecker:

    # ---- Tunable thresholds ----
    DEPTH_TARGET_ANGLE = 110       # front-knee angle at the bottom should reach this or lower
    MAX_TORSO_LEAN = 30            # torso lean from vertical, degrees
    MAX_KNEE_PAST_TOES = 0.04      # how far the knee may pass the toes (normalised x distance)
    MIN_TOE_DIRECTION = 0.02       # toe-ankle x distance needed to tell which way the foot points
    SUSTAIN_FRAMES = 5             # a problem must persist this many frames to be flagged
    MIN_VISIBILITY = 0.5

    ACTIVE_PHASES = ("lowering", "bottom", "returning")

    # Messages
    MSG_GOOD = "Good form!"
    MSG_DEPTH = "Go lower - bend your front knee to about 90 degrees"
    MSG_LEAN = "Keep your chest up and back straight"
    MSG_KNEE = "Keep your front knee behind your toes"
    MSG_VISIBLE = "Keep your full body visible"

    def __init__(self):
        self._bad_frames = {}
        self._in_rep = False
        self._min_front_angle = None
        self._rep_issues = []
        self.last_rep_feedback = []
        self.last_rep_good = None

    # ------------------------------------------------------------------ helpers
    def _visible(self, landmarks, names):
        for name in names:
            point = landmarks.get(name)
            if point is None or point.get("visibility", 0) < self.MIN_VISIBILITY:
                return False
        return True

    def _front_side(self, landmarks, analysis):
        """Return "left" / "right" for the front leg, or None if it cannot be told."""
        candidates = []
        for side in ("left", "right"):
            angle = analysis.get(side + "_knee_angle")
            if angle is not None and self._visible(landmarks, [side + "_knee"]):
                candidates.append((landmarks[side + "_knee"]["y"], side))

        if not candidates:
            return None

        # Higher on screen (smaller y) = front knee
        return min(candidates)[1]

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

    def _knee_past_toes(self, landmarks, side):
        """How far the front knee is past the toes (<= 0 means behind), or None to skip."""
        if side is None:
            return None

        names = [side + "_knee", side + "_ankle", side + "_foot_index"]
        if not self._visible(landmarks, names):
            return None

        knee = landmarks[side + "_knee"]["x"]
        ankle = landmarks[side + "_ankle"]["x"]
        toe = landmarks[side + "_foot_index"]["x"]

        if abs(toe - ankle) < self.MIN_TOE_DIRECTION:    # not side-on: direction unknown
            return None

        direction = 1 if toe > ankle else -1
        return round((knee - toe) * direction, 3)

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
        knee_angle = analysis.get("average_knee_angle")

        if knee_angle is None:
            result["messages"] = [self.MSG_VISIBLE]
            return result

        active = phase in self.ACTIVE_PHASES

        front = self._front_side(landmarks, analysis)
        front_angle = analysis.get(front + "_knee_angle") if front else None

        # ---- Rep bookkeeping: a rep ends when the user is standing again ----
        if active:
            self._in_rep = True
            if front_angle is not None and (
                    self._min_front_angle is None or front_angle < self._min_front_angle):
                self._min_front_angle = front_angle
        elif phase == "standing" and self._in_rep:
            self._finish_rep()

        lean = self._torso_lean(landmarks)
        past_toes = self._knee_past_toes(landmarks, front)

        result["metrics"] = {
            "front_leg": front,
            "front_knee_angle": front_angle,
            "torso_lean": lean,
            "knee_past_toes": past_toes,
            "rep_min_front_knee_angle": self._min_front_angle
        }

        checks = {}
        messages = []

        if active:

            # 1. Chest up (skipped when not visible)
            if lean is not None:
                flagged = self._sustained("lean", lean > self.MAX_TORSO_LEAN)
                checks["torso_upright"] = not flagged
                if flagged:
                    messages.append(self.MSG_LEAN)
                    self._add_issue(self.MSG_LEAN)
            else:
                self._bad_frames["lean"] = 0

            # 2. Knee not too far past the toes (skipped when not side-on / not visible)
            if past_toes is not None:
                flagged = self._sustained("knee", past_toes > self.MAX_KNEE_PAST_TOES)
                checks["knee_behind_toes"] = not flagged
                if flagged:
                    messages.append(self.MSG_KNEE)
                    self._add_issue(self.MSG_KNEE)
            else:
                self._bad_frames["knee"] = 0

            # 3. Depth - judged on the way back up
            if phase == "returning" and self._min_front_angle is not None:
                checks["depth"] = self._min_front_angle <= self.DEPTH_TARGET_ANGLE
                if not checks["depth"]:
                    messages.append(self.MSG_DEPTH)

        result["checks"] = checks
        result["status"] = "good"

        if not active:
            self._bad_frames["lean"] = 0
            self._bad_frames["knee"] = 0
            if self.last_rep_feedback:
                result["messages"] = list(self.last_rep_feedback)
            return result

        if messages:
            result["status"] = "warning"
            result["messages"] = messages
        else:
            result["messages"] = [self.MSG_GOOD]

        return result

    # ------------------------------------------------------------- rep summary
    def _finish_rep(self):
        issues = list(self._rep_issues)

        if self._min_front_angle is not None and self._min_front_angle > self.DEPTH_TARGET_ANGLE:
            if self.MSG_DEPTH not in issues:
                issues.append(self.MSG_DEPTH)

        if issues:
            self.last_rep_feedback = issues
            self.last_rep_good = False
        else:
            self.last_rep_feedback = ["Last rep: " + self.MSG_GOOD]
            self.last_rep_good = True

        self._in_rep = False
        self._min_front_angle = None
        self._rep_issues = []

    def reset(self):
        self.__init__()
