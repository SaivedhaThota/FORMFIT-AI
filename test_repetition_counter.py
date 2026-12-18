import unittest

from repetition_counter import RepetitionCounter


EXERCISE_CYCLES = {
    "squat": (
        "Standing",
        [
            ("Lowering", False),
            ("Lowering", True),
            ("Returning", True),
            ("Standing", False)
        ],
        "average_knee_angle"
    ),
    "pushup": (
        "Up",
        [
            ("Lowering", False),
            ("Bottom", True),
            ("Returning", True),
            ("Up", False)
        ],
        "average_elbow_angle"
    ),
    "bicep_curl": (
        "Extended",
        [
            ("Curling", False),
            ("Contracted", True),
            ("Returning", True),
            ("Extended", False)
        ],
        "average_elbow_angle"
    ),
    "lunge": (
        "Standing",
        [
            ("Lowering", False),
            ("Bottom", True),
            ("Returning", True),
            ("Standing", False)
        ],
        "average_knee_angle"
    )
}


def analysis(phase, bottom_reached=False, angle=90):
    return {
        "movement_phase": phase,
        "bottom_reached": bottom_reached,
        "average_knee_angle": angle,
        "average_elbow_angle": angle
    }


class RepetitionCounterTests(unittest.TestCase):

    def feed_cycle(self, counter, exercise):
        _, phases, _ = EXERCISE_CYCLES[exercise]
        for phase, bottom_reached in phases:
            counter.update(exercise, analysis(phase, bottom_reached))

    def test_one_and_three_complete_cycles_for_each_exercise(self):
        for exercise, (start_phase, _, _) in EXERCISE_CYCLES.items():
            with self.subTest(exercise=exercise):
                counter = RepetitionCounter()
                counter.update(exercise, analysis(start_phase))

                for expected_count in range(1, 4):
                    self.feed_cycle(counter, exercise)
                    self.assertEqual(counter.repetition_count, expected_count)

    def test_holding_bottom_does_not_count(self):
        for exercise, (start_phase, phases, _) in EXERCISE_CYCLES.items():
            with self.subTest(exercise=exercise):
                counter = RepetitionCounter()
                counter.update(exercise, analysis(start_phase))
                counter.update(exercise, analysis(*phases[0]))
                bottom_phase, bottom_reached = phases[1]

                for _ in range(10):
                    counter.update(
                        exercise,
                        analysis(bottom_phase, bottom_reached)
                    )

                self.assertEqual(counter.repetition_count, 0)

    def test_incomplete_lowering_does_not_count(self):
        for exercise, (start_phase, phases, _) in EXERCISE_CYCLES.items():
            with self.subTest(exercise=exercise):
                counter = RepetitionCounter()
                counter.update(exercise, analysis(start_phase))
                lowering_phase, _ = phases[0]

                for _ in range(5):
                    counter.update(exercise, analysis(lowering_phase))

                counter.update(exercise, analysis(start_phase))
                self.assertEqual(counter.repetition_count, 0)

    def test_repeated_frames_do_not_duplicate_a_completed_rep(self):
        for exercise, (start_phase, phases, _) in EXERCISE_CYCLES.items():
            with self.subTest(exercise=exercise):
                counter = RepetitionCounter()
                for _ in range(5):
                    counter.update(exercise, analysis(start_phase))

                for phase, bottom_reached in phases:
                    for _ in range(5):
                        counter.update(
                            exercise,
                            analysis(phase, bottom_reached)
                        )

                self.assertEqual(counter.repetition_count, 1)

    def test_missing_and_invalid_analysis_do_not_advance_the_cycle(self):
        counter = RepetitionCounter()
        counter.update("pushup", analysis("Up"))
        counter.update("pushup", analysis("Lowering"))
        counter.update("pushup", None)
        counter.update("pushup", {"movement_phase": "Bottom", "average_elbow_angle": None})
        counter.update("pushup", {})
        self.assertEqual(counter.repetition_count, 0)

        counter.update("pushup", analysis("Bottom", True))
        counter.update("pushup", analysis("Returning", True))
        counter.update("pushup", analysis("Up"))
        self.assertEqual(counter.repetition_count, 1)

    def test_switching_exercises_resets_count(self):
        counter = RepetitionCounter()
        counter.update("squat", analysis("Standing"))
        self.feed_cycle(counter, "squat")
        self.assertEqual(counter.repetition_count, 1)

        counter.update("pushup", analysis("Up"))
        self.assertEqual(counter.repetition_count, 0)
        self.feed_cycle(counter, "pushup")
        self.assertEqual(counter.repetition_count, 1)

    def test_explicit_reset_clears_count_and_requires_start_phase(self):
        counter = RepetitionCounter()
        counter.update("lunge", analysis("Standing"))
        self.feed_cycle(counter, "lunge")
        counter.reset("lunge")

        self.assertEqual(counter.repetition_count, 0)
        counter.update("lunge", analysis("Lowering"))
        self.assertEqual(counter.repetition_count, 0)


if __name__ == "__main__":
    unittest.main()
