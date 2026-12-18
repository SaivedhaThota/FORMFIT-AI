from movement_analysis.squat_analyzer import SquatAnalyzer
from movement_analysis.pushup_analyzer import PushupAnalyzer
from movement_analysis.bicep_curl_analyzer import BicepCurlAnalyzer
from movement_analysis.lunge_analyzer import LungeAnalyzer


class ExerciseSelector:

    def __init__(self):

        self.analyzers = {
            "squat": SquatAnalyzer(),
            "pushup": PushupAnalyzer(),
            "bicep_curl": BicepCurlAnalyzer(),
            "lunge": LungeAnalyzer()
        }

        self.current_exercise = "squat"

        print("Exercise Selector Initialized Successfully!")

    def select_exercise(self, exercise_name):

        exercise_name = exercise_name.lower().replace("-", "_").replace(" ", "_")

        if exercise_name not in self.analyzers:
            print("Invalid Exercise Selected!")
            return False

        self.current_exercise = exercise_name

        print(f"Selected Exercise: {exercise_name}")

        return True

    def analyze(self, landmarks):

        analyzer = self.analyzers[self.current_exercise]

        result = analyzer.analyze(landmarks)

        if result is not None:
            result["exercise"] = self.current_exercise

        return result