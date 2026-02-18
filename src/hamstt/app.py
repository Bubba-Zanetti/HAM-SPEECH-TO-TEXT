import sys
import os
import time
import sounddevice as sd

# Add the src directory to the path so imports work correctly
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from hamstt import config
from hamstt.audio.capture_sd import find_input_device, record_chunk
from hamstt.asr.fw_model import FasterWhisperASR
from hamstt.filtering.gate import is_loud_enough
from hamstt.post.poster import TranscriptionPoster


def main():
    dev = find_input_device(config.DEVICE_NAME)
    print(f"Using input device: {sd.query_devices(dev)['name']}")

    asr = FasterWhisperASR()
    poster = TranscriptionPoster()
    print("Listening... Ctrl+C to stop.")

    try:
        while True:
            audio = record_chunk(dev)

            if not is_loud_enough(audio):
                continue

            text = asr.transcribe(audio)
            if text:
                ts = time.strftime("%H:%M:%S")
                print(f"[{ts}] {text}")
                poster.post(text, ts)

    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()