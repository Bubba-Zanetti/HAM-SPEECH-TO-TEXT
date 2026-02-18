import numpy as np
import sounddevice as sd
from hamstt import config


def find_input_device(name_substring: str) -> int:
    name_substring = name_substring.lower()
    devices = sd.query_devices()
    for i, d in enumerate(devices):
        if d.get("max_input_channels", 0) > 0 and name_substring in d["name"].lower():
            return i
    raise RuntimeError(f"Input device not found containing: {name_substring!r}")


def record_chunk(device_index: int) -> np.ndarray:
    frames = int(config.SAMPLE_RATE * config.CHUNK_SECONDS)
    audio = sd.rec(
        frames,
        samplerate=config.SAMPLE_RATE,
        channels=1,
        dtype="float32",
        device=device_index,
        blocking=True,
    )
    return audio.reshape(-1)