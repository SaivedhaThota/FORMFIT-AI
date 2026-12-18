from movement_analysis.angle_calculator import AngleCalculator


class PushupAnalyzer:

    def __init__(self):

        self.phase = "Up"
        self.previous_angle = None
        self.angle_history = []
        self.bottom_reached = False

        print("Push-up Analyzer Initialized Successfully!")

    def analyze(self, landmarks):

        calculator = AngleCalculator()

        required_left = [
            "left_shoulder",
            "left_elbow",
            "left_wrist"
        ]

        required_right = [
            "right_shoulder",
            "right_elbow",
            "right_wrist"
        ]

        angles = []

        # Calculate left elbow angle
        if calculator.check_visibility(landmarks, required_left):

            left_angle = calculator.calculate_angle(
                landmarks["left_shoulder"],
                landmarks["left_elbow"],
                landmarks["left_wrist"]
            )

            if left_angle is not None:
                angles.append(left_angle)

        else:
            left_angle = None

        # Calculate right elbow angle
        if calculator.check_visibility(landmarks, required_right):

            right_angle = calculator.calculate_angle(
                landmarks["right_shoulder"],
                landmarks["right_elbow"],
                landmarks["right_wrist"]
            )

            if right_angle is not None:
                angles.append(right_angle)

        else:
            right_angle = None

        # At least one elbow must be visible
        if not angles:
            return None

        # Calculate average elbow angle
        average_angle = round(sum(angles) / len(angles), 2)

        # Smooth angle using the last five frames
        self.angle_history.append(average_angle)

        if len(self.angle_history) > 5:
            self.angle_history.pop(0)

        smooth_angle = round(
            sum(self.angle_history) / len(self.angle_history), 2
        )

        # Detect movement direction
        if self.previous_angle is None:
            difference = 0
        else:
            difference = smooth_angle - self.previous_angle

        # PUSH-UP PHASE DETECTION

        # Fully extended arms
        if smooth_angle >= 160:

            self.phase = "Up"
            self.bottom_reached = False

        # Arms bent at the bottom
        elif smooth_angle <= 100:

            self.phase = "Bottom"
            self.bottom_reached = True

        else:

            # After reaching the bottom,
            # detect upward movement
            if self.bottom_reached:

                if difference > 1.5:
                    self.phase = "Returning"

                elif self.phase == "Returning":
                    self.phase = "Returning"

                else:
                    self.phase = "Bottom"

            # Before reaching the bottom,
            # detect downward movement
            else:

                if difference < -1.5:
                    self.phase = "Lowering"

                elif self.phase == "Lowering":
                    self.phase = "Lowering"

                else:
                    self.phase = "Up"

        self.previous_angle = smooth_angle

        return {
            "exercise": "Push-up",
            "left_elbow_angle": left_angle,
            "right_elbow_angle": right_angle,
            "average_elbow_angle": smooth_angle,
            "movement_phase": self.phase,
            "bottom_reached": self.bottom_reached
        }