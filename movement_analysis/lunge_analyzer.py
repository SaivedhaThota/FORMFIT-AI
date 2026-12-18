from movement_analysis.angle_calculator import AngleCalculator


class LungeAnalyzer:

    def __init__(self):

        self.phase = "Standing"
        self.previous_angle = None
        self.angle_history = []
        self.bottom_reached = False

        print("Lunge Analyzer Initialized Successfully!")

    def analyze(self, landmarks):

        calculator = AngleCalculator()

        required_left = [
            "left_hip",
            "left_knee",
            "left_ankle"
        ]

        required_right = [
            "right_hip",
            "right_knee",
            "right_ankle"
        ]

        angles = []

        # Calculate left knee angle
        if calculator.check_visibility(landmarks, required_left):

            left_angle = calculator.calculate_angle(
                landmarks["left_hip"],
                landmarks["left_knee"],
                landmarks["left_ankle"]
            )

            if left_angle is not None:
                angles.append(left_angle)

        else:
            left_angle = None

        # Calculate right knee angle
        if calculator.check_visibility(landmarks, required_right):

            right_angle = calculator.calculate_angle(
                landmarks["right_hip"],
                landmarks["right_knee"],
                landmarks["right_ankle"]
            )

            if right_angle is not None:
                angles.append(right_angle)

        else:
            right_angle = None

        if not angles:
            return None

        # Calculate average knee angle
        average_angle = round(sum(angles) / len(angles), 2)

        # Smooth angle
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

        # LUNGE PHASE DETECTION

        # Standing position
        if smooth_angle >= 155:

            self.phase = "Standing"
            self.bottom_reached = False

        # Bottom position
        elif smooth_angle <= 100:

            self.phase = "Bottom"
            self.bottom_reached = True

        else:

            if self.bottom_reached:

                if difference > 1.5:
                    self.phase = "Returning"

                elif self.phase == "Returning":
                    self.phase = "Returning"

                else:
                    self.phase = "Bottom"

            else:

                if difference < -1.5:
                    self.phase = "Lowering"

                elif self.phase == "Lowering":
                    self.phase = "Lowering"

                else:
                    self.phase = "Standing"

        self.previous_angle = smooth_angle

        return {
            "exercise": "Lunge",
            "left_knee_angle": left_angle,
            "right_knee_angle": right_angle,
            "average_knee_angle": smooth_angle,
            "movement_phase": self.phase,
            "bottom_reached": self.bottom_reached
        }