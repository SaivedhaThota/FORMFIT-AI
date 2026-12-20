import cv2
import time
import json
import os

from pose_detection.webcam import Webcam
from pose_detection.pose_detector import PoseDetector
from pose_detection.landmark_extractor import extract_landmarks

from movement_analysis.bicep_curl_form_checker import BicepCurlFormChecker
from movement_analysis.exercise_selector import ExerciseSelector
from movement_analysis.lunge_form_checker import LungeFormChecker
from movement_analysis.pushup_form_checker import PushupFormChecker
from repetition_counter import RepetitionCounter
from squat_form_checker import SquatFormChecker


POSE_CONNECTIONS = [
    (11, 12),
    (11, 13), (13, 15),
    (12, 14), (14, 16),
    (11, 23), (12, 24),
    (23, 24),
    (23, 25), (25, 27),
    (24, 26), (26, 28),
    (27, 29), (29, 31),
    (28, 30), (30, 32)
]


def draw_pose(frame, landmarks):

    height, width, _ = frame.shape
    points = []

    for landmark in landmarks:

        x = int(landmark.x * width)
        y = int(landmark.y * height)

        points.append((x, y))

        if landmark.visibility > 0.5:
            cv2.circle(frame, (x, y), 5, (0, 255, 0), -1)

    for start, end in POSE_CONNECTIONS:

        if start < len(points) and end < len(points):
            cv2.line(
                frame,
                points[start],
                points[end],
                (255, 0, 0),
                2
            )


def display_analysis(frame, analysis, exercise, repetitions):

    cv2.putText(
        frame,
        f"Exercise: {exercise}",
        (20, 35),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.7,
        (255, 255, 0),
        2
    )

    if analysis is None:

        cv2.putText(
            frame,
            "Keep your body visible",
            (20, 75),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (0, 0, 255),
            2
        )

        cv2.putText(
            frame,
            f"Repetitions: {repetitions}",
            (20, 110),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (0, 255, 0),
            2
        )

        return

    # Select the appropriate angle labels
    if "average_knee_angle" in analysis:

        left_key = "left_knee_angle"
        right_key = "right_knee_angle"
        average_key = "average_knee_angle"
        joint_name = "Knee"

    else:

        left_key = "left_elbow_angle"
        right_key = "right_elbow_angle"
        average_key = "average_elbow_angle"
        joint_name = "Elbow"

    y_position = 75

    for label, key in [
        (f"Left {joint_name}", left_key),
        (f"Right {joint_name}", right_key),
        ("Average Angle", average_key)
    ]:

        value = analysis.get(key)

        text = f"{label}: {value if value is not None else 'N/A'}"

        cv2.putText(
            frame,
            text,
            (20, y_position),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.65,
            (0, 255, 0),
            2
        )

        y_position += 35

    cv2.putText(
        frame,
        f"Phase: {analysis.get('movement_phase', 'Unavailable')}",
        (20, y_position),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.7,
        (0, 255, 255),
        2
    )

    cv2.putText(
        frame,
        f"Repetitions: {repetitions}",
        (20, y_position + 35),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.7,
        (0, 255, 0),
        2
    )


def display_form_feedback(frame, form):

    status = form.get("status", "unavailable")

    colors = {
        "good": (0, 200, 0),
        "warning": (0, 165, 255),
        "unavailable": (160, 160, 160)
    }

    labels = {
        "good": "GOOD",
        "warning": "CHECK FORM",
        "unavailable": "NOT ASSESSED"
    }

    color = colors.get(status, colors["unavailable"])

    cv2.putText(
        frame,
        f"Form: {labels.get(status, 'N/A')}",
        (20, 290),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.7,
        color,
        2
    )

    y_position = 322

    for message in form.get("messages", [])[:3]:

        cv2.putText(
            frame,
            message,
            (20, y_position),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            color,
            2
        )

        y_position += 28


def main():

    webcam = None
    detector = None

    os.makedirs("output", exist_ok=True)

    try:

        webcam = Webcam()
        detector = PoseDetector()

        # Initialize exercise selector
        selector = ExerciseSelector()
        repetition_counter = RepetitionCounter()
        form_checkers = {
            "squat": SquatFormChecker(),
            "pushup": PushupFormChecker(),
            "bicep_curl": BicepCurlFormChecker(),
            "lunge": LungeFormChecker()
        }

        exercise_keys = {
            ord("1"): ("squat", "Squat"),
            ord("2"): ("pushup", "Push-up"),
            ord("3"): ("bicep_curl", "Bicep Curl"),
            ord("4"): ("lunge", "Lunge")
        }

        exercise_names = {
            "squat": "Squat",
            "pushup": "Push-up",
            "bicep_curl": "Bicep Curl",
            "lunge": "Lunge"
        }

        current_exercise = "squat"

        print("\n================================")
        print("       FORMFIT AI STARTED")
        print("================================")

        print("Pose Detection: Active")
        print("Joint Angle Calculation: Active")
        print("Multiple Exercise Analysis: Active")

        print("\nExercise Selection:")
        print("1 - Squats")
        print("2 - Push-ups")
        print("3 - Bicep Curls")
        print("4 - Lunges")

        print("\nPress S to save landmarks")
        print("Press Q to quit")

        while True:

            frame = webcam.read_frame()

            if frame is None:
                print("Unable to read webcam frame.")
                break

            rgb_frame = cv2.cvtColor(
                frame,
                cv2.COLOR_BGR2RGB
            )

            timestamp_ms = int(time.time() * 1000)

            results = detector.detect(
                rgb_frame,
                timestamp_ms
            )

            landmarks = extract_landmarks(results)

            if landmarks is not None:

                draw_pose(
                    frame,
                    results.pose_landmarks[0]
                )

                cv2.putText(
                    frame,
                    "POSE DETECTED",
                    (20, 250),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.7,
                    (0, 255, 0),
                    2
                )

                # Analyze selected exercise
                analysis = selector.analyze(landmarks)

                if analysis is not None:

                    average = analysis.get(
                        "average_knee_angle",
                        analysis.get("average_elbow_angle")
                    )

                    print(
                        f"Exercise: {current_exercise} | "
                        f"Average Angle: {average} | "
                        f"Phase: {analysis.get('movement_phase', 'Unavailable')}"
                    )

            else:

                analysis = None

                cv2.putText(
                    frame,
                    "NO POSE DETECTED",
                    (20, 250),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.8,
                    (0, 0, 255),
                    2
                )

            repetitions = repetition_counter.update(current_exercise, analysis)

            display_analysis(
                frame,
                analysis,
                exercise_names[current_exercise],
                repetitions
            )

            # Form feedback for the selected exercise (only when analysis exists)
            if analysis is not None:

                form = form_checkers[current_exercise].analyze(landmarks, analysis)
                display_form_feedback(frame, form)

            cv2.imshow(
                "FormFit AI - Multiple Exercise Analysis",
                frame
            )

            key = cv2.waitKey(1) & 0xFF

            # Select exercise
            if key in exercise_keys:

                exercise, display_name = exercise_keys[key]

                if selector.select_exercise(exercise):
                    current_exercise = exercise
                    repetition_counter.reset(current_exercise)
                    form_checkers[current_exercise].reset()
                    print(f"\nSwitched to {display_name} Analysis")

            # Save landmarks
            elif key == ord("s"):

                if landmarks is not None:

                    file_path = "output/landmarks.json"

                    with open(file_path, "w") as file:
                        json.dump(landmarks, file, indent=4)

                    print("Landmarks saved successfully!")

                else:
                    print("No landmarks available to save.")

            # Quit
            elif key == ord("q"):

                print("Closing FormFit AI...")
                break

    except KeyboardInterrupt:

        print("\nApplication interrupted by user.")

    except Exception as error:

        print("\nAn error occurred:", error)

    finally:

        if webcam is not None:
            webcam.release()

        if detector is not None:
            detector.close()

        cv2.destroyAllWindows()

        print("\nFormFit Application Stopped")


if __name__ == "__main__":
    main()
