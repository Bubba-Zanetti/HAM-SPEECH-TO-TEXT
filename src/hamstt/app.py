import sys
import os
import time
import sounddevice as sd

os.add_dll_directory(r"C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v12.6\bin")
# Add the src directory to the path so imports work correctly
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from hamstt import config
from hamstt.audio.capture_sd import find_input_device, record_chunk
from hamstt.asr.fw_model import FasterWhisperASR
from hamstt.callsigns import CallsignTracker
from hamstt.filtering.gate import is_loud_enough
from hamstt.post.poster import TranscriptionPoster
from hamstt.post import config as post_config


def main():
    dev = find_input_device(config.DEVICE_NAME)
    print(f"Using input device: {sd.query_devices(dev)['name']}")

    asr = FasterWhisperASR()
    callsigns = CallsignTracker(confirm_threshold=2)
    poster = TranscriptionPoster()
    print(f"Posting endpoint: {post_config.ENDPOINT_URL}")
    if post_config.API_KEY == "PUT_A_LONG_RANDOM_SECRET_HERE":
        print("Warning: posting API key is still placeholder. Set HAMSTT_API_KEY.")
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

                state = callsigns.process_text(text)
                posted = poster.post(
                    text,
                    ts,
                    decoded_callsigns=state["decoded_callsigns"],
                    confirmed_callsigns=state["confirmed_callsigns"],
                )
                if not posted:
                    print(f"[{ts}] post failed: {poster.last_error}")

    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
