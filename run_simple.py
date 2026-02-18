import time
import numpy as np
import sounddevice as sd
from faster_whisper import WhisperModel

# ---------
# Settings
# ---------
DEVICE_NAME = "VoiceMeeter Aux Output"   # set to exact Windows device name
SAMPLE_RATE = 16000                      # faster-whisper works well at 16 kHz
CHUNK_SECONDS = 5.0                      # simple: larger chunks, less complexity
BEAM_SIZE = 5

def find_input_device(name_substring: str) -> int:
    name_substring = name_substring.lower()
    devices = sd.query_devices()
    for i, d in enumerate(devices):
        if d["max_input_channels"] > 0 and name_substring in d["name"].lower():
            return i
    raise RuntimeError(f"Input device not found containing: {name_substring!r}")

def record_chunk(device_index: int) -> np.ndarray:
    frames = int(SAMPLE_RATE * CHUNK_SECONDS)
    audio = sd.rec(
        frames,
        samplerate=SAMPLE_RATE,
        channels=1,
        dtype="float32",
        device=device_index,
        blocking=True,
    )
    return audio.reshape(-1)

def main():
    dev = find_input_device(DEVICE_NAME)
    print(f"Using input device index={dev}: {sd.query_devices(dev)['name']}")
    print("Loading model...")
    model = WhisperModel("large-v3", device="cuda", compute_type="float16")
    print("Listening... Ctrl+C to stop.")

    while True:
        audio = record_chunk(dev)

        # Skip near-silence chunks to avoid garbage output
        rms = float(np.sqrt(np.mean(audio * audio)))
        if rms < 0.003:
            continue

        segments, info = model.transcribe(
            audio,
            beam_size=BEAM_SIZE,
            language="en",
            condition_on_previous_text=False,
        )

        text = " ".join(seg.text.strip() for seg in segments).strip()
        if text:
            ts = time.strftime("%H:%M:%S")
            print(f"[{ts}] {text}")

if __name__ == "__main__":
    main()