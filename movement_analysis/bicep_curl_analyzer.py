from movement_analysis.angle_calculator import AngleCalculator


class BicepCurlAnalyzer:

    def __init__(self):

        self.phase = "Extended"
        self.previous_angle = None
        self.angle_history = []
        self.bottom_reached = False

        print("Bicep Curl Analyzer Initialized Successfully!")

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

        # Left elbow angle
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

        # Right elbow angle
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

        if not angles:
            return None

        average_angle = round(sum(angles) / len(angles), 2)

        # Smooth angle
        self.angle_history.append(average_angle)

        if len(self.angle_history) > 5:
            self.angle_history.pop(0)

        smooth_angle = round(
            sum(self.angle_history) / len(self.angle_history), 2
        )

        # Movement direction
        if self.previous_angle is None:
            difference = 0
        else:
            difference = smooth_angle - self.previous_angle

        # BICEP CURL PHASE DETECTION

        # Arm fully extended
        if smooth_angle >= 150:

            self.phase = "Extended"
            self.bottom_reached = False

        # Arm curled
        elif smooth_angle <= 60:

            self.phase = "Contracted"
            self.bottom_reached = True

        else:

            if self.bottom_reached:

                if difference > 1.5:
                    self.phase = "Returning"

                elif self.phase == "Returning":
                    self.phase = "Returning"

                else:
                    self.phase = "Contracted"

            else:

                if difference < -1.5:
                    self.phase = "Curling"

                elif self.phase == "Curling":
                    self.phase = "Curling"

                else:
                    self.phase = "Extended"

        self.previous_angle = smooth_angle

        return {
            "exercise": "Bicep Curl",
            "left_elbow_angle": left_angle,
            "right_elbow_angle": right_angle,
            "average_elbow_angle": smooth_angle,
            "movement_phase": self.phase,
            "bottom_reached": self.bottom_reached
        }