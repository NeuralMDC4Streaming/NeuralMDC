"""Read the simulator's prepared network and video traces."""
from functools import lru_cache
from pathlib import Path

import yaml

DATA_DIR = Path(__file__).resolve().parent


@lru_cache(maxsize=2)
def _read_trace(filename):
    loader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
    with (DATA_DIR / filename).open() as stream:
        return yaml.load(stream, Loader=loader)


def get_trace_with_type(trace_id, trace_type):
    paths = _read_trace("network_trace.yaml")[trace_id][trace_type]
    return [paths[i] for i in range(8)]


def get_quality_to_chunk_id_in_time_dimension_to_size_in_byte_list(codec="h265", chunk_second=1):
    return _read_trace("video_trace.yaml")[codec][chunk_second]
