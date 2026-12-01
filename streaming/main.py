"""Run the generated experiment grid and summarize its results."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import sys

from generate_configurations import generate_configuration, load_configurations
from log_analysis import output_summary


def run_configuration(index):
    subprocess.run([sys.executable, "runner.py", str(index)], check=True)


if __name__ == "__main__":
    logs = Path("emulator_logs")
    if logs.exists() and any(logs.iterdir()):
        raise SystemExit("Move the existing emulator_logs directory before starting a new batch.")
    logs.mkdir(exist_ok=True)
    generate_configuration()
    with ThreadPoolExecutor(max_workers=4) as pool:
        for _ in pool.map(run_configuration, load_configurations()):
            pass
    output_summary()
