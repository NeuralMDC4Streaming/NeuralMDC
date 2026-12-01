# NeuralMDC

NeuralMDC includes an image codec trainer and a trace-driven, packet-level video streaming simulator. The simulator reads prepared network and video chunk traces and can run independently of a training checkpoint.

![Path B of two 5G paths is cut. H.265 runs out of buffer and stalls, while NeuralMDC keeps playing the descriptions that arrived on Path A.](docs/demo-path-cut.gif)

The animation comes from the live demo at ICNP 2026. Two players stream the same video over two 5G paths, replayed from a recorded throughput trace, and one path is cut for 21 seconds. H.265 splits every chunk across both paths and needs all of it, so it stalls for 9.9 seconds once its buffer runs dry. NeuralMDC sends independently decodable descriptions, mostly one path each, and plays whatever arrived by the deadline, so it stalls for 0.2 seconds. Both players are driven by our multipath streaming prototype client in its trace simulation mode, shown here at twice real time. The pictures are the source clip rather than decoded output, and chunk sizes come from the prototype's size tables.

| Directory | What you can run |
| --- | --- |
| [training/](training/README.md) | Train and validate the M2T image codec on RGB images. |
| [streaming/](streaming/README.md) | Simulate video delivery with MDC, H.265, SHVC, or Swift, then inspect packet, playback, and per-chunk results. |
