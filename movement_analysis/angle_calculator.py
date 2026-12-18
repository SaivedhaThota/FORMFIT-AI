import numpy as np


class AngleCalculator:

    @staticmethod
    def calculate_angle(a, b, c):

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

    @staticmethod
    def check_visibility(landmarks, required, threshold=0.5):

        for name in required:

            if name not in landmarks:
                return False

            if landmarks[name]["visibility"] < threshold:
                return False

        return True