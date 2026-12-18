import math
import numbers


class RepetitionCounter:

    _EXERCISES = {
        "squat": ("standing", "lowering", "bottom", "returning", "average_knee_angle"),
        "pushup": ("up", "lowering", "bottom", "returning", "average_elbow_angle"),
        "bicep_curl": ("extended", "curling", "contracted", "returning", "average_elbow_angle"),
        "lunge": ("standing", "lowering", "bottom", "returning", "average_knee_angle")
    }

    def __init__(self):
        self.exercise = None
        self.repetition_count = 0
        self._stage = 0

    @staticmethod
    def _normalize_exercise(exercise):
        normalized = exercise.lower().replace("-", "_").replace(" ", "_")

        if normalized == "push_up":
            normalized = "pushup"

        if normalized not in RepetitionCounter._EXERCISES:
            raise ValueError(f"Unsupported exercise: {exercise}")

        return normalized

    def reset(self, exercise=None):
        if exercise is not None:
            self.exercise = self._normalize_exercise(exercise)

        self.repetition_count = 0
        self._stage = 0

    def update(self, exercise, analysis):
        exercise = self._normalize_exercise(exercise)

        if exercise != self.exercise:
            self.reset(exercise)

        if not isinstance(analysis, dict):
            return self.repetition_count

        start_phase, lowering_phase, bottom_phase, returning_phase, angle_key = (
            self._EXERCISES[exercise]
        )

        phase = analysis.get("movement_phase")
        if not isinstance(phase, str):
            return self.repetition_count

        phase = phase.strip().lower()
        if phase not in (start_phase, lowering_phase, bottom_phase, returning_phase):
            return self.repetition_count

        if angle_key in analysis:
            angle = analysis[angle_key]
            if (
                isinstance(angle, bool)
                or not isinstance(angle, numbers.Real)
                or not math.isfinite(angle)
            ):
                return self.repetition_count

        bottom_reached = analysis.get("bottom_reached") is True
        is_bottom = phase == bottom_phase or bottom_reached

        if self._stage == 0:
            if phase == start_phase:
                self._stage = 1

        elif self._stage == 1:
            if phase == lowering_phase:
                self._stage = 2
                if is_bottom:
                    self._stage = 3

        elif self._stage == 2:
            if is_bottom:
                self._stage = 3
            elif phase == start_phase:
                self._stage = 1

        elif self._stage == 3:
            if phase == returning_phase:
                self._stage = 4
            elif phase == start_phase:
                self._stage = 1

        elif self._stage == 4 and phase == start_phase:
            self.repetition_count += 1
            self._stage = 1

        return self.repetition_count
