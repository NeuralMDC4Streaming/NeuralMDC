# Packet-level video streaming simulator

Replay a network trace and a video chunk-size trace to measure how path scheduling affects playback. The simulator models packet delivery, retransmission, adaptive bitrate selection, and the player buffer. It runs on CPU using the data included in this directory.

## Run the MDC example

From the NeuralMDC repository root, set up Python 3.11 and run one experiment. On machine 152, `~/NeuralMDC/streaming/.venv` is already set up, so you can start with the activation step from that directory.

```bash
cd streaming
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python runner.py --config examples/mdc.yaml
```

The example uses network trace 1000, one-second video chunks, and parallel path scheduling. When it finishes, open the new directory under `emulator_logs/`. Its `config.yaml` records the settings, `log.csv` records simulator events, and `chunk_level_analysis.csv` contains one row per video chunk. The bundled example produces 120 rows. The runtime randomizes event order, so individual timings can vary across runs.

## Change the experiment

Copy `examples/mdc.yaml`, edit it, and pass its path to `runner.py --config`. The `codec` field selects a video trace and player. Supported values are `mdc`, `h265`, `shvc`, and `swift`. The bundled experiment grid specifies the scheduling policies used for each codec.

To run a numbered configuration from that grid, use the following commands from `streaming/`.

```bash
python generate_configurations.py
python runner.py 0
```

The generator rebuilds `Configurations/` and writes `configurations.yaml` and `configurations.csv`. Keep custom configurations in a separate directory. To run the entire grid, use `python main.py` in a checkout with an empty or absent `emulator_logs/`. It runs up to four simulations at a time and adds the batch metrics to `configurations.csv`.

## Inputs and implementation

- `Data/network_trace.yaml` contains the network measurements indexed by trace ID. `Data/video_trace.yaml` contains video chunk sizes indexed by codec, chunk duration, and quality. The simulator reads both files directly.
- `Runtime/` contains the event scheduler, transport actors, path scheduling, and video players.
- `LogAnalysis/` and `log_analysis.py` turn the event logs into playback and per-chunk results.

The simulator and prepared traces come from the supplied [UMN source snapshot at f8b2307](https://github.umn.edu/wu000598/PacketLevelVideoStreamingSimulator/tree/f8b2307e663590a52d38162723ccee9dafb330fd).
