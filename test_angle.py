from movement_analysis.squat_analyzer import SquatAnalyzer


analyzer = SquatAnalyzer()

# Example coordinates for a straight leg

hip = {
    "x": 0.5,
    "y": 0.2
}

knee = {
    "x": 0.5,
    "y": 0.5
}

ankle = {
    "x": 0.5,
    "y": 0.8
}

angle = analyzer.calculate_angle(
    hip,
    knee,
    ankle
)

print("Calculated Knee Angle:", round(angle, 2))