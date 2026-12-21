
import numpy as np


class SquatAnalyzer:

    def __init__(self):

        self.phase = "Standing"

        self.previous_angle = None
        self.angle_history = []

        self.bottom_reached = False

        # Counters for stable phase detection
        self.rising_count = 0
        self.falling_count = 0
        self.bottom_count = 0
        self.standing_count = 0

        # Updated angle thresholds
        self.STANDING_THRESHOLD = 150
        self.BOTTOM_THRESHOLD = 110

        # Movement detection sensitivity
        self.MOVEMENT_THRESHOLD = 1.5

        print("Improved Squat Analyzer Initialized Successfully!")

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

        if landmarks is None:
            return None

        required = [
            "left_hip", "left_knee", "left_ankle",
            "right_hip", "right_knee", "right_ankle"
        ]

        # Check landmark visibility
        for name in required:

            if name not in landmarks:
                return None

            if landmarks[name]["visibility"] < 0.5:
                return None

        # Calculate left knee angle
        left_angle = self.calculate_angle(
            landmarks["left_hip"],
            landmarks["left_knee"],
            landmarks["left_ankle"]
        )

        # Calculate right knee angle
        right_angle = self.calculate_angle(
            landmarks["right_hip"],
            landmarks["right_knee"],
            landmarks["right_ankle"]
        )

        if left_angle is None or right_angle is None:
            return None

        # Calculate average knee angle
        average_angle = round(
            (left_angle + right_angle) / 2, 2
        )

        # Smooth angle using recent frames
        self.angle_history.append(average_angle)

        if len(self.angle_history) > 5:
            self.angle_history.pop(0)

        smooth_angle = round(
            sum(self.angle_history) / len(self.angle_history), 2
        )

        # Print live knee angles for testing
        print(
            f"Left: {left_angle:.2f}° | "
            f"Right: {right_angle:.2f}° | "
            f"Average: {smooth_angle:.2f}°"
        )

        # Detect movement direction
        if self.previous_angle is not None:

            difference = smooth_angle - self.previous_angle

            if difference > self.MOVEMENT_THRESHOLD:

                self.rising_count += 1
                self.falling_count = 0

            elif difference < -self.MOVEMENT_THRESHOLD:

                self.falling_count += 1
                self.rising_count = 0

            else:

                self.rising_count = 0
                self.falling_count = 0

        # Detect bottom position
        if smooth_angle <= self.BOTTOM_THRESHOLD:

            self.bottom_count += 1

        else:

            self.bottom_count = 0

        # Detect standing position
        if smooth_angle >= self.STANDING_THRESHOLD:

            self.standing_count += 1

        else:

            self.standing_count = 0

        # PHASE 1: STANDING
        if self.standing_count >= 3:

            self.phase = "Standing"
            self.bottom_reached = False

            self.rising_count = 0
            self.falling_count = 0
            self.bottom_count = 0

        # PHASE 2: BOTTOM / LOWERING
        elif self.bottom_count >= 2:

            self.phase = "Lowering"
            self.bottom_reached = True

            self.rising_count = 0
            self.falling_count = 0

        # PHASE 3: LOWERING
        elif (
            self.phase == "Standing"
            and self.falling_count >= 3
        ):

            self.phase = "Lowering"

        # PHASE 4: RETURNING
        elif (
            self.bottom_reached
            and self.rising_count >= 3
        ):

            self.phase = "Returning"

        # PHASE 5: START ANOTHER DESCENT
        elif (
            self.phase == "Returning"
            and self.falling_count >= 4
            and smooth_angle < self.STANDING_THRESHOLD
        ):

            self.phase = "Lowering"

        self.previous_angle = smooth_angle

        return {

            "left_knee_angle": left_angle,
            "right_knee_angle": right_angle,
            "average_knee_angle": smooth_angle,
            "movement_phase": self.phase,
            "bottom_reached": self.bottom_reached
        }
