"""
Run the dashboard with a drawn athlete instead of a webcam (development only).

    python tools/simulated_athlete.py            # http://127.0.0.1:5001

Use it to work on the UI or take screenshots without a camera. Only the camera
image and the MediaPipe landmarks are simulated: the analyzers, rep counter, form
checkers, pipeline, routes and page are the real ones. app.py never imports this.

Extra routes for testing:
    POST /sim {"hidden": true}    athlete steps out of view
    POST /sim {"fail": true}      camera stops working until Retry succeeds
"""

import argparse
import math
import os
import sys
import time
from types import SimpleNamespace

import cv2
import numpy as np
from flask import jsonify, request

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

from app import CameraWorker, create_app  # noqa: E402
from pipeline import FormFitPipeline  # noqa: E402
from pose_detection.landmark_extractor import LANDMARK_NAMES  # noqa: E402

WIDTH, HEIGHT, FPS = 640, 480, 20
SCALE = 2            # drawn larger, then shrunk for smooth edges
FLOOR = 418
REP_SECONDS = 3.0
BODY = 0.88          # body size; leaves headroom in the frame
BAD_REPS = (3, 7)    # within every ten reps, these show a form fault


# ------------------------------------------------------------------- posing
def polar(origin, degrees, length):
    """Point at `length` from origin; 0 degrees is up, 90 is right."""
    r = math.radians(degrees)
    return np.array([origin[0] + math.sin(r) * length, origin[1] - math.cos(r) * length])


def bend(a, b, l1, l2, side):
    """Joint between a and b for two limbs of the given lengths."""
    delta = b - a
    d = min(np.hypot(*delta), l1 + l2 - 0.01)
    along = (l1 ** 2 - l2 ** 2 + d ** 2) / (2 * d)
    off = math.sqrt(max(0.0, l1 ** 2 - along ** 2)) * side
    u = delta / np.hypot(*delta)
    return a + u * along + np.array([-u[1], u[0]]) * off


def lerp(a, b, t):
    return np.asarray(a, float) + (np.asarray(b, float) - np.asarray(a, float)) * t


def pose(exercise, t, bad):
    """Joint positions (pixels) with the body facing right. t: 0 = start, 1 = deepest."""
    p = {}

    if exercise == "pushup":
        p["ankle"] = np.array([120.0, FLOOR - 12])
        p["wrist"] = np.array([456.0, FLOOR - 4])
        p["shoulder"] = lerp([448, FLOOR - 137], [462, FLOOR - 52], t)
        line = p["shoulder"] - p["ankle"]
        sag = np.array([0.0, 62.0 * t]) if bad else np.zeros(2)
        p["hip"] = p["ankle"] + line * 0.60 + sag
        p["knee"] = p["ankle"] + line * 0.30 + sag * 0.5
        p["elbow"] = bend(p["shoulder"], p["wrist"], 68, 66, 1)
        unit = line / np.hypot(*line)
        p["head"] = p["shoulder"] + unit * 50 + np.array([0, -6])
        p["toe"] = p["ankle"] + np.array([6, 14])
        offset = np.array([7.0, -5.0])
        return {side: {k: v + offset * i for k, v in p.items()}
                for i, side in enumerate(("right", "left"))}

    if exercise == "lunge":
        front, back = np.array([402.0, FLOOR - 14]), np.array([236.0, FLOOR - 26])
        hip = lerp([320, FLOOR - 205], [316, FLOOR - 122], t)
        lean = 6 + (38 * t if bad else 0)
        legs = {
            "right": {"ankle": front, "toe": front + [30, 12], "knee": bend(hip, front, 104, 104, -1)},
            "left": {"ankle": back, "toe": back + [22, 22], "knee": bend(hip, back, 104, 104, -1)},
        }
        shoulder = polar(hip, lean, 122)
        for side, leg in legs.items():
            elbow = polar(shoulder, 196, 58)
            leg.update(hip=hip, shoulder=shoulder, head=polar(shoulder, lean, 52),
                       elbow=elbow, wrist=polar(elbow, 60, 50))
        return legs

    p["ankle"] = np.array([318.0, FLOOR - 14])
    p["toe"] = p["ankle"] + np.array([34, 12])
    if exercise == "squat":
        hip = lerp([314, FLOOR - 218], [248, FLOOR - 112], t)
        lean = 4 + (52 if bad else 30) * t
        p["elbow_dir"], p["wrist_dir"] = 172 - 78 * t, 160 - 76 * t
    else:  # bicep curl
        hip = np.array([316.0, FLOOR - 219])
        lean = 2 - (22 * math.sin(t * math.pi / 2) if bad else 0)
        p["elbow_dir"], p["wrist_dir"] = 182, 176 - 146 * t
    p["hip"] = hip
    p["knee"] = bend(hip, p["ankle"], 104, 104, -1)
    p["shoulder"] = polar(hip, lean, 122)
    p["head"] = polar(p["shoulder"], lean * 0.6, 52)
    p["elbow"] = polar(p["shoulder"], p.pop("elbow_dir"), 62)
    p["wrist"] = polar(p["elbow"], p.pop("wrist_dir"), 56)
    # Slightly turned towards the camera, so both sides of the body can be seen
    half = np.array([17.0, 3.0])
    return {"right": {k: v - half for k, v in p.items()},
            "left": {k: v + half * [1, -1] for k, v in p.items()}}


def athlete(exercise, t, bad):
    """pose() scaled to the body size, with the feet kept on the floor."""
    anchor = np.array([WIDTH / 2, FLOOR])
    return {side: {k: anchor + (v - anchor) * BODY for k, v in joints.items()}
            for side, joints in pose(exercise, t, bad).items()}


def rep_curve(seconds):
    """0..1 depth over one rep: stand, lower, hold, rise, stand."""
    t = (seconds % REP_SECONDS) / REP_SECONDS
    ease = lambda x: (1 - math.cos(math.pi * min(1.0, max(0.0, x)))) / 2  # noqa: E731
    return ease((t - 0.14) / 0.30) - ease((t - 0.56) / 0.28)


# ------------------------------------------------------------------ drawing
def make_background():
    """A dim studio: wall with a soft spotlight, wooden floor and a mat."""
    h, w = HEIGHT * SCALE, WIDTH * SCALE
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    horizon = 340 * SCALE
    light = np.exp(-(((x - w * 0.52) / (w * 0.42)) ** 2 + ((y - h * 0.35) / (h * 0.5)) ** 2))
    wall = np.array([58, 50, 44], np.float32) * (0.55 + 1.0 * light[..., None])
    floor_light = np.exp(-(((x - w * 0.5) / (w * 0.5)) ** 2 + ((y - h * 0.92) / (h * 0.28)) ** 2))
    floor = np.array([52, 68, 88], np.float32) * (0.45 + 0.75 * floor_light[..., None])
    image = np.where((y < horizon)[..., None], wall, floor)
    for k in range(-14, 15):  # floor boards converge to a vanishing point
        start = (int(w / 2 + k * 60 * SCALE), horizon)
        cv2.line(image, start, (int(w / 2 + k * 170 * SCALE), h), (30, 38, 50), SCALE, cv2.LINE_AA)
    for px in (96, 544):      # tall wall panels
        cv2.rectangle(image, ((px - 62) * SCALE, 40 * SCALE), ((px + 62) * SCALE, 300 * SCALE),
                      (66, 58, 50), SCALE, cv2.LINE_AA)
    cv2.rectangle(image, (0, horizon - 8 * SCALE), (w, horizon), (34, 30, 27), -1)
    mat = np.array([[96, 388], [544, 388], [596, 446], [44, 446]]) * SCALE
    cv2.fillPoly(image, [mat], (58, 60, 40), cv2.LINE_AA)
    noise = np.random.default_rng(4).normal(0, 2.0, (h, w, 1))
    return np.clip(image + noise, 0, 255).astype(np.uint8)


def draw_athlete(image, sides, exercise):
    skin, skin_far = (128, 160, 208), (88, 112, 150)
    shirt, shorts = (112, 92, 44), (52, 46, 42)
    shoe, hair = (232, 232, 236), (34, 38, 48)

    def point(v):
        return tuple(int(round(c * SCALE)) for c in v)

    def limb(a, b, w1, w2, color):
        a, b = np.asarray(a) * SCALE, np.asarray(b) * SCALE
        d = b - a
        n = np.array([-d[1], d[0]]) / max(1e-6, np.hypot(*d))
        r1, r2 = w1 * SCALE * BODY / 2, w2 * SCALE * BODY / 2
        quad = np.array([a + n * r1, b + n * r2, b - n * r2, a - n * r1]).round().astype(np.int32)
        cv2.fillPoly(image, [quad], color, cv2.LINE_AA)
        for c, r in ((a, r1), (b, r2)):
            cv2.circle(image, tuple(c.round().astype(int).tolist()), int(round(r)), color, -1, cv2.LINE_AA)

    def leg(s, far):
        tone = skin_far if far else skin
        limb(s["knee"], s["ankle"], 27, 16, tone)
        limb(s["hip"], s["knee"], 42, 29, tone)
        limb(s["hip"], lerp(s["hip"], s["knee"], 0.62), 46, 38,
             tuple(int(c * 0.75) for c in shorts) if far else shorts)
        limb(lerp(s["ankle"], s["toe"], -0.15), s["toe"], 17, 13, tuple(int(c * 0.7) for c in shoe) if far else shoe)

    def arm(s, far):
        tone = skin_far if far else skin
        limb(s["elbow"], s["wrist"], 18, 13, tone)
        limb(s["shoulder"], s["elbow"], 25, 18, tone)
        cv2.circle(image, point(s["wrist"]), 9 * SCALE, tone, -1, cv2.LINE_AA)
        limb(s["shoulder"], lerp(s["shoulder"], s["elbow"], 0.45), 30, 26,
             tuple(int(c * 0.7) for c in shirt) if far else shirt)
        if exercise == "bicep_curl":
            for dx in (-15, 15):
                cv2.circle(image, point(s["wrist"] + [dx, 0]), 12 * SCALE, (46, 46, 46), -1, cv2.LINE_AA)
            limb(s["wrist"] - [15, 0], s["wrist"] + [15, 0], 6, 6, (150, 150, 150))

    far, near = sides["left"], sides["right"]
    mid = {k: (far[k] + near[k]) / 2 for k in ("shoulder", "hip", "head")}

    shadow = image.copy()
    xs = [s[k][0] for s in sides.values() for k in ("ankle", "hip", "wrist" if exercise == "pushup" else "toe")]
    center, half = (min(xs) + max(xs)) / 2, (max(xs) - min(xs)) / 2 + 34
    cv2.ellipse(shadow, point((center, FLOOR + 2)), (int(half * SCALE), 11 * SCALE), 0, 0, 360, (12, 14, 14), -1, cv2.LINE_AA)
    cv2.addWeighted(shadow, 0.55, image, 0.45, 0, dst=image)

    arm(far, True)
    leg(far, True)
    leg(near, False)
    neck = lerp(mid["shoulder"], mid["head"], 0.6)
    limb(mid["shoulder"], neck, 22, 20, skin)
    limb(mid["shoulder"], mid["hip"], 52, 44, shirt)
    limb(lerp(mid["shoulder"], mid["hip"], 0.9), mid["hip"], 45, 46, shorts)
    cv2.circle(image, point(mid["head"] + [-3, -4]), int(24 * SCALE * BODY), hair, -1, cv2.LINE_AA)
    cv2.ellipse(image, point(mid["head"] + [3, 1]), (int(20 * SCALE * BODY), int(23 * SCALE * BODY)), 0, 0, 360, skin, -1, cv2.LINE_AA)
    arm(near, False)


# ------------------------------------------------------- camera and detector
class Simulator:
    """Stands in for both cv2.VideoCapture and PoseDetector."""

    def __init__(self):
        self.pipeline = FormFitPipeline(exercise="squat", detector=self)
        self.hidden = False
        self.fail = False
        self.background = make_background()
        self.landmarks = None
        self._key = None
        self._started = time.time()
        self._next_frame = time.perf_counter()

    # cv2.VideoCapture interface
    def read(self):
        self._next_frame = max(self._next_frame + 1 / FPS, time.perf_counter())
        time.sleep(max(0.0, self._next_frame - time.perf_counter()))
        if self.fail:
            return False, None

        state = self.pipeline.get_state()
        key = (state["exercise"], state["paused"])
        if key != self._key:  # stand still first after a switch or a pause
            self._key, self._started = key, time.time()
        depth = 0.0 if state["paused"] else rep_curve(time.time() - self._started)
        bad = (state["rep_count"] + 1) % 10 in BAD_REPS
        sides = athlete(state["exercise"], depth, bad)

        image = self.background.copy()
        self.landmarks = None
        if not self.hidden:
            draw_athlete(image, sides, state["exercise"])
            self.landmarks = self._to_landmarks(sides)
        frame = cv2.resize(image, (WIDTH, HEIGHT), interpolation=cv2.INTER_AREA)
        return True, cv2.flip(frame, 1)  # CameraWorker mirrors it back

    def release(self):
        pass

    # PoseDetector interface
    def detect(self, _frame, _timestamp_ms):
        return SimpleNamespace(pose_landmarks=[self.landmarks] if self.landmarks else [])

    @staticmethod
    def _to_landmarks(sides):
        points = []
        for name in LANDMARK_NAMES:
            side, _, part = name.partition("_")
            joints = sides.get(side, sides["right"])
            key = {"foot_index": "toe", "heel": "ankle"}.get(part, part)
            if key in ("pinky", "index", "thumb"):
                key = "wrist"
            x, y = joints.get(key, joints["head"])
            points.append(SimpleNamespace(x=x / WIDTH, y=y / HEIGHT, z=0.0, visibility=0.98))
        return points


def main():
    parser = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    parser.add_argument("--port", type=int, default=5001)
    args = parser.parse_args()

    sim = Simulator()
    worker = CameraWorker(sim.pipeline)
    worker._open_camera = lambda: None if sim.fail else sim
    app = create_app(sim.pipeline, worker)

    @app.route("/sim", methods=["POST"])
    def control():
        data = request.get_json()
        sim.hidden = bool(data.get("hidden", sim.hidden))
        sim.fail = bool(data.get("fail", sim.fail))
        return jsonify({"hidden": sim.hidden, "fail": sim.fail})

    worker.start()
    print(f"Simulated athlete: http://127.0.0.1:{args.port}")
    try:
        app.run(host="127.0.0.1", port=args.port, threaded=True, use_reloader=False)
    finally:
        worker.shutdown()


if __name__ == "__main__":
    main()
