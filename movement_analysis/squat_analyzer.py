import numpy as np


class SquatAnalyzer:

    def __init__(self):
        self.phase = "Standing"
        self.previous_angle = None
        self.angle_history = []
        self.bottom_reached = False

        print("Squat Analyzer Initialized Successfully!")

    # Calculate angle between three joints
    def calculate_angle(self, a, b, c):

        a = np.array([a["x"], a["y"]])
        b = np.array([b["x"], b["y"]])
        c = np.array([c["x"], c["y"]])

        ba = a - b
        bc = c - b

        denominator = np.linalg.norm(ba) * np.linalg.norm(bc)

        if denominator == 0:
            return None

        cosine_angle = np.dot(ba, bc) / denominator
        cosine_angle = np.clip(cosine_angle, -1.0, 1.0)

        angle = np.degrees(np.arccos(cosine_angle))

        return round(float(angle), 2)

    # Analyze squat movement
    def analyze(self, landmarks):

        required = [
            "left_hip", "left_knee", "left_ankle",
            "right_hip", "right_knee", "right_ankle"
        ]

        # Check whether all required landmarks exist
        for name in required:
            if name not in landmarks:
                return None

            if landmarks[name]["visibility"] < 0.5:
                return None

        # Calculate left and right knee angles
        left_angle = self.calculate_angle(
            landmarks["left_hip"],
            landmarks["left_knee"],
            landmarks["left_ankle"]
        )

        right_angle = self.calculate_angle(
            landmarks["right_hip"],
            landmarks["right_knee"],
            landmarks["right_ankle"]
        )

        if left_angle is None or right_angle is None:
            return None

        average_angle = round((left_angle + right_angle) / 2, 2)

        # Smooth the angle using the last five frames
        self.angle_history.append(average_angle)

        if len(self.angle_history) > 5:
            self.angle_history.pop(0)

        smooth_angle = round(
            sum(self.angle_history) / len(self.angle_history), 2
        )

        # Detect squat phase
        if smooth_angle >= 160:

            self.phase = "Standing"
            self.bottom_reached = False

        elif smooth_angle <= 100:

            self.phase = "Lowering"
            self.bottom_reached = True

        elif self.previous_angle is not None:

            difference = smooth_angle - self.previous_angle

            if self.bottom_reached and difference > 0.5:
                self.phase = "Returning"

            elif difference < -0.5:
                self.phase = "Lowering"

        self.previous_angle = smooth_angle

        return {
            "left_knee_angle": left_angle,
            "right_knee_angle": right_angle,
            "average_knee_angle": smooth_angle,
            "movement_phase": self.phase,
            "bottom_reached": self.bottom_reached
        }
