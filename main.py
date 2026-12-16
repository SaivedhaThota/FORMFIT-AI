
import cv2
import time
import json
import os

from pose_detection.webcam import Webcam
from pose_detection.pose_detector import PoseDetector
from pose_detection.landmark_extractor import extract_landmarks


# Important body landmark connections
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
    points = {}

    for index, landmark in enumerate(landmarks):

        if landmark.visibility < 0.5:
            continue

        x = int(landmark.x * width)
        y = int(landmark.y * height)

        points[index] = (x, y)

        cv2.circle(
            frame,
            (x, y),
            5,
            (0, 255, 0),
            -1
        )

    for start, end in POSE_CONNECTIONS:

        if start in points and end in points:

            cv2.line(
                frame,
                points[start],
                points[end],
                (255, 0, 0),
                2
            )

    return frame


def main():

    webcam = None
    detector = None

    try:

        webcam = Webcam()
        detector = PoseDetector()

        os.makedirs("output", exist_ok=True)

        print("\nFormFit Pose Detection Started")
        print("Press S to save landmark coordinates")
        print("Press Q to quit\n")

        while True:

            frame = webcam.read_frame()

            if frame is None:
                print("Unable to read webcam frame")
                break

            rgb_frame = cv2.cvtColor(
                frame,
                cv2.COLOR_BGR2RGB
            )

            timestamp_ms = time.monotonic_ns() // 1_000_000

            results = detector.detect(
                rgb_frame,
                timestamp_ms
            )

            landmarks = extract_landmarks(results)

            if landmarks is not None:

                frame = draw_pose(
                    frame,
                    results.pose_landmarks[0]
                )

                cv2.putText(
                    frame,
                    "POSE DETECTED",
                    (20, 35),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.8,
                    (0, 255, 0),
                    2
                )

            else:

                cv2.putText(
                    frame,
                    "NO POSE DETECTED",
                    (20, 35),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.8,
                    (0, 0, 255),
                    2
                )

            cv2.imshow(
                "FormFit - Pose Detection",
                frame
            )

            key = cv2.waitKey(1) & 0xFF

            if key == ord("s") and landmarks is not None:

                with open(
                    "output/landmarks.json",
                    "w"
                ) as file:

                    json.dump(
                        landmarks,
                        file,
                        indent=4
                    )

                print("Landmark coordinates saved!")

            if key == ord("q"):
                break

    except Exception as error:
        print("Error:", error)

    finally:

        if webcam is not None:
            webcam.release()

        if detector is not None:
            detector.close()

        cv2.destroyAllWindows()

        print("Pose Detection Stopped")


if __name__ == "__main__":
    main()
