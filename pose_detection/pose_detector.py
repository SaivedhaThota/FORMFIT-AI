
import mediapipe as mp


class PoseDetector:

    def __init__(self):

        base_options = mp.tasks.BaseOptions(
            model_asset_path="models/pose_landmarker_lite.task"
        )

        options = mp.tasks.vision.PoseLandmarkerOptions(
            base_options=base_options,
            running_mode=mp.tasks.vision.RunningMode.VIDEO,
            num_poses=1,
            min_pose_detection_confidence=0.5,
            min_pose_presence_confidence=0.5,
            min_tracking_confidence=0.5
        )

        self.detector = (
            mp.tasks.vision.PoseLandmarker
            .create_from_options(options)
        )

        print("MediaPipe Pose initialized successfully!")

    def detect(self, frame, timestamp_ms):

        image = mp.Image(
            image_format=mp.ImageFormat.SRGB,
            data=frame
        )

        results = self.detector.detect_for_video(
            image,
            timestamp_ms
        )

        return results

    def close(self):
        self.detector.close()
