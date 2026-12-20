"""
FormFit web app.

    python app.py                 # camera 0, http://127.0.0.1:5000
    python app.py --camera 1      # another camera (or set FORMFIT_CAMERA=1)

Only one program can use the webcam at a time: close main.py first.
"""

import argparse
import atexit
import os
import sys
import threading
import time

import cv2
from flask import Flask, Response, jsonify, render_template, request

from pipeline import EXERCISES, FormFitPipeline, normalize_exercise


BASE_DIR = os.path.dirname(os.path.abspath(__file__))


class CameraWorker(threading.Thread):
    """Owns the webcam, runs the pipeline and keeps the latest JPEG frame."""

    def __init__(self, pipeline, camera_index=0):
        super().__init__(name="FormFitCamera", daemon=True)
        self.pipeline = pipeline
        self.camera_index = camera_index
        self.error = None

        self._stop_event = threading.Event()
        self._retry_event = threading.Event()
        self._condition = threading.Condition()
        self._jpeg = None
        self._frame_id = 0
        self._capture = None

    # ---------------------------------------------------------------- camera
    def _open_camera(self):
        backends = []
        if sys.platform.startswith("win"):
            backends.append(("DirectShow", cv2.CAP_DSHOW))
        backends.append(("default", cv2.CAP_ANY))

        for name, backend in backends:
            capture = cv2.VideoCapture(self.camera_index, backend)
            if capture.isOpened():
                capture.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
                capture.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
                ok, _ = capture.read()
                if ok:
                    print(f"Camera {self.camera_index} opened ({name} backend).")
                    return capture
            capture.release()

        return None

    def run(self):
        """Run the camera until shutdown; after an error, wait for retry()."""
        while not self._stop_event.is_set():
            self._run_camera()
            self._retry_event.wait()
            self._retry_event.clear()

    def retry(self):
        """Reopen the camera after an error. Returns False if nothing was wrong."""
        if self.error is None or not self.is_alive():
            return False
        with self._condition:
            self._jpeg = None
        self.error = None
        self._retry_event.set()
        return True

    def _run_camera(self):
        consecutive_failures = 0
        try:
            self._capture = self._open_camera()
            if self._capture is None:
                self.error = (
                    f"Could not open camera {self.camera_index}. Close any other "
                    "program using the webcam (for example main.py), check camera "
                    "permissions, or restart with --camera 1."
                )
                print(self.error)
                return

            while not self._stop_event.is_set():
                ok, frame = self._capture.read()
                if not ok or frame is None:
                    consecutive_failures += 1
                    if consecutive_failures > 100:
                        self.error = (
                            "The camera stopped sending frames. Check that it is "
                            "connected, then retry."
                        )
                        print(self.error)
                        break
                    time.sleep(0.02)
                    continue
                consecutive_failures = 0

                frame = cv2.flip(frame, 1)  # mirror view, same as Webcam.read_frame

                try:
                    annotated, _ = self.pipeline.process_frame(frame)
                except Exception as error:
                    # Model missing or similar: report it instead of dying silently
                    self.error = f"Pose pipeline error: {error}"
                    print(self.error)
                    break

                ok, buffer = cv2.imencode(
                    ".jpg", annotated, [cv2.IMWRITE_JPEG_QUALITY, 80]
                )
                if ok:
                    with self._condition:
                        self._jpeg = buffer.tobytes()
                        self._frame_id += 1
                        self._condition.notify_all()
        finally:
            if self._capture is not None:
                self._capture.release()
                self._capture = None
                print("Camera released.")
            with self._condition:
                self._condition.notify_all()

    # ------------------------------------------------------------ consumers
    @property
    def running(self):
        return (
            self.is_alive() and not self._stop_event.is_set() and self.error is None
        )

    def wait_for_frame(self, last_id, timeout=1.0):
        with self._condition:
            self._condition.wait_for(
                lambda: self._frame_id != last_id or not self.running,
                timeout=timeout,
            )
            return self._frame_id, self._jpeg

    def shutdown(self, timeout=3.0):
        self._stop_event.set()
        self._retry_event.set()
        with self._condition:
            self._condition.notify_all()
        if self.is_alive():
            self.join(timeout)


def create_app(pipeline, worker):
    app = Flask(__name__)

    @app.route("/")
    def index():
        return render_template("index.html", exercises=EXERCISES)

    @app.route("/video_feed")
    def video_feed():
        def generate():
            last_id = -1
            while worker is not None and worker.running:
                frame_id, jpeg = worker.wait_for_frame(last_id)
                if jpeg is None or frame_id == last_id:
                    continue
                last_id = frame_id
                yield (
                    b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                    + str(len(jpeg)).encode()
                    + b"\r\n\r\n" + jpeg + b"\r\n"
                )

        return Response(
            generate(),
            mimetype="multipart/x-mixed-replace; boundary=frame",
            headers={"Cache-Control": "no-store"},
        )

    @app.route("/api/state")
    def api_state():
        state = pipeline.get_state()
        state["camera_error"] = worker.error if worker is not None else "Camera not started"
        state["camera_running"] = bool(worker is not None and worker.running)
        return jsonify(state)

    @app.route("/api/exercise", methods=["POST"])
    def api_exercise():
        data = request.get_json(silent=True) or {}
        name = data.get("exercise")
        if normalize_exercise(name) is None or not pipeline.set_exercise(name):
            return jsonify({
                "ok": False,
                "error": f"Unknown exercise: {name!r}",
                "allowed": list(EXERCISES),
            }), 400
        if data.get("paused") is True:  # set up the exercise without counting yet
            pipeline.set_paused(True)
        return jsonify({"ok": True, "exercise": pipeline.exercise})

    @app.route("/api/reset", methods=["POST"])
    def api_reset():
        pipeline.reset()
        return jsonify({"ok": True})

    @app.route("/api/pause", methods=["POST"])
    def api_pause():
        paused = (request.get_json(silent=True) or {}).get("paused")
        if not isinstance(paused, bool):
            return jsonify({"ok": False, "error": "paused must be true or false"}), 400
        return jsonify({"ok": True, "paused": pipeline.set_paused(paused)})

    @app.route("/api/camera/retry", methods=["POST"])
    def api_camera_retry():
        if worker is None:
            return jsonify({"ok": False, "error": "Camera not started"}), 503
        return jsonify({"ok": True, "retrying": worker.retry()})

    @app.route("/api/summary")
    def api_summary():
        return jsonify(pipeline.get_summary())

    return app


def parse_args():
    parser = argparse.ArgumentParser(description="FormFit web dashboard")
    parser.add_argument(
        "--camera", type=int, default=int(os.environ.get("FORMFIT_CAMERA", 0)),
        help="camera index (default 0, or FORMFIT_CAMERA env var)",
    )
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=5000)
    return parser.parse_args()


def main():
    args = parse_args()

    # PoseDetector loads "models/pose_landmarker_lite.task" relative to the CWD
    os.chdir(BASE_DIR)

    pipeline = FormFitPipeline(exercise="squat")
    worker = CameraWorker(pipeline, camera_index=args.camera)

    stopped = threading.Event()

    def cleanup():
        if stopped.is_set():
            return
        stopped.set()
        print("\nShutting down FormFit...")
        worker.shutdown()
        pipeline.close()
        print("FormFit stopped.")

    atexit.register(cleanup)

    worker.start()
    app = create_app(pipeline, worker)

    print(f"\nFormFit dashboard: http://{args.host}:{args.port}  (Ctrl+C to stop)\n")
    try:
        app.run(host=args.host, port=args.port, threaded=True, use_reloader=False)
    except KeyboardInterrupt:
        pass
    finally:
        cleanup()


if __name__ == "__main__":
    main()
