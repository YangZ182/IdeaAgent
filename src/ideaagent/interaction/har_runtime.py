"""TinyML-HAR inference and walking-to-still detection."""

from collections import deque
from hashlib import sha256
from pathlib import Path
from threading import Lock

import numpy as np
from scipy.signal import butter, sosfiltfilt


MODEL_SHA256 = "be4262bc103e7898d879c355b2d69ac8b0d7a9b702e853b915ab557c8cf02d92"
SAMPLE_PERIOD_MS = 20
WINDOW_SAMPLES = 128
GRAVITY = 9.80665


def prepare_model_input(body_acceleration):
    """Reproduce the axis-major reshape used when the upstream model was trained."""
    values = np.asarray(body_acceleration, dtype=np.float32)
    if values.shape != (WINDOW_SAMPLES, 3):
        raise ValueError("TinyML-HAR requires 128 three-axis samples.")
    axis_major = np.concatenate([values[:, 0], values[:, 1], values[:, 2]])
    return axis_major.reshape(1, WINDOW_SAMPLES, 3)


class TinyMLHarModel:
    def __init__(self, path):
        self.path = Path(path)
        self.interpreter = None
        self.input_index = None
        self.output_index = None
        self.lock = Lock()

    def ensure_loaded(self):
        with self.lock:
            if self.interpreter is not None:
                return
            if not self.path.is_file():
                raise RuntimeError("找不到 TinyML-HAR 模型文件。")
            if sha256(self.path.read_bytes()).hexdigest() != MODEL_SHA256:
                raise RuntimeError("TinyML-HAR 模型校验失败。")
            try:
                from ai_edge_litert.interpreter import Interpreter
            except ImportError:
                raise RuntimeError("请先安装 ai-edge-litert==2.3.0。") from None
            interpreter = Interpreter(model_path=str(self.path), num_threads=2)
            interpreter.allocate_tensors()
            input_detail = interpreter.get_input_details()[0]
            output_detail = interpreter.get_output_details()[0]
            if tuple(input_detail["shape"]) != (1, WINDOW_SAMPLES, 3) or tuple(output_detail["shape"]) != (1, 6):
                raise RuntimeError("TinyML-HAR 模型输入输出尺寸不符合预期。")
            self.interpreter = interpreter
            self.input_index = input_detail["index"]
            self.output_index = output_detail["index"]

    def predict(self, body_acceleration):
        model_input = prepare_model_input(body_acceleration)
        self.ensure_loaded()
        with self.lock:
            self.interpreter.set_tensor(self.input_index, model_input)
            self.interpreter.invoke()
            return self.interpreter.get_tensor(self.output_index)[0].astype(float)


class WalkingStillDetector:
    def __init__(self, model, confidence=0.8, walking_windows=3, still_windows=5):
        self.model = model
        self.confidence = confidence
        self.walking_windows = walking_windows
        self.still_windows = still_windows
        self.samples = deque(maxlen=512)
        self.last_timestamp = None
        self.last_inference_at = None
        self.walking_streak = 0
        self.still_streak = 0
        self.walking_seen = False
        self.last_result = None

    def reset(self):
        self.samples.clear()
        self.last_timestamp = None
        self.last_inference_at = None
        self.walking_streak = 0
        self.still_streak = 0
        self.walking_seen = False
        self.last_result = None

    def add(self, timestamp, acceleration):
        timestamp = int(timestamp)
        if self.last_timestamp is not None:
            if timestamp <= self.last_timestamp:
                return None
            if timestamp - self.last_timestamp > 100:
                self.reset()
        self.samples.append((timestamp, *acceleration))
        self.last_timestamp = timestamp
        if self.last_inference_at is not None and timestamp - self.last_inference_at < 400:
            return None
        window = self._window(timestamp)
        if window is None:
            return None
        self.last_inference_at = timestamp
        probabilities = self.model.predict(self._body_acceleration(window))
        walking = float(probabilities[:3].sum())
        still = float(probabilities[3:].sum())
        activity = "uncertain"
        triggered = False
        if walking >= self.confidence:
            activity = "walking"
            self.still_streak = 0
            if not self.walking_seen:
                self.walking_streak += 1
                if self.walking_streak >= self.walking_windows:
                    self.walking_seen = True
        elif still >= self.confidence:
            activity = "still"
            self.walking_streak = 0
            if self.walking_seen:
                self.still_streak += 1
                triggered = self.still_streak >= self.still_windows
        else:
            self.walking_streak = 0
            self.still_streak = 0
        self.last_result = {
            "activity": activity,
            "walking_probability": round(walking, 4),
            "still_probability": round(still, 4),
            "walking_windows": self.walking_streak,
            "still_windows": self.still_streak,
            "walking_seen": self.walking_seen,
            "triggered": triggered,
        }
        return self.last_result

    def _window(self, end_timestamp):
        start_timestamp = end_timestamp - (WINDOW_SAMPLES - 1) * SAMPLE_PERIOD_MS
        if not self.samples or self.samples[0][0] > start_timestamp:
            return None
        values = np.asarray(self.samples, dtype=np.float64)
        target = np.arange(start_timestamp, end_timestamp + 1, SAMPLE_PERIOD_MS)
        return np.column_stack([
            np.interp(target, values[:, 0], values[:, axis]) for axis in (1, 2, 3)
        ])

    @staticmethod
    def _body_acceleration(window):
        acceleration_g = np.asarray(window, dtype=np.float64) / GRAVITY
        gravity_filter = butter(3, 0.3, btype="lowpass", fs=50, output="sos")
        gravity = sosfiltfilt(gravity_filter, acceleration_g, axis=0)
        return (acceleration_g - gravity).astype(np.float32)
