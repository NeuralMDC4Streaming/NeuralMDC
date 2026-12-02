# NeuralMDC

[Project page](https://neuralmdc4streaming.github.io/NeuralMDC/) · [Recorded demo](https://neuralmdc4streaming.github.io/NeuralMDC/#demo) · [Animated explainers](https://neuralmdc4streaming.github.io/NeuralMDC/#how-title)

NeuralMDC includes an image codec trainer and a trace-driven, packet-level video streaming simulator. The simulator reads prepared network and video chunk traces and can run independently of a training checkpoint.

| Directory | What you can run |
| --- | --- |
| [training/](training/README.md) | Train and validate the M2T image codec on RGB images. |
| [streaming/](streaming/README.md) | Simulate video delivery with MDC, H.265, SHVC, or Swift, then inspect packet, playback, and per-chunk results. |
