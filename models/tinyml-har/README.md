# TinyML-HAR model

- Upstream: `raadsr15/TinyML-HAR`
- Commit: `dd65c1478a038fbdde09c00d81aed5cdf1e300c5`
- File: `Models/tfLite/gesture_model.tflite` (Float32)
- SHA-256: `be4262bc103e7898d879c355b2d69ac8b0d7a9b702e853b915ab557c8cf02d92`
- License: MIT; see `LICENSE` in this directory.

The model accepts 128 samples of three-axis UCI-HAR body acceleration and returns six classes in this order: walking, walking upstairs, walking downstairs, sitting, standing, lying.

The upstream notebook concatenates the 128 X values, 128 Y values, and 128 Z values before reshaping to `(128, 3)`. `har_runtime.prepare_model_input()` preserves that exact axis-major layout. A conventional time-by-axis stack produces incorrect results for this weight.
