import os
import queue
import sys
import threading
import time

import sounddevice as sd

os.add_dll_directory(r"C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v12.6\bin")
# Add the src directory to the path so imports work correctly
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from hamstt import config
from hamstt.asr.fw_model import FasterWhisperASR
from hamstt.audio.capture_sd import find_input_device, record_chunk
from hamstt.callsigns import CallsignTracker
from hamstt.filtering.gate import is_loud_enough
from hamstt.filtering.text_gate import TextGate
from hamstt.post import config as post_config
from hamstt.post.poster import TranscriptionPoster


def _record_worker(device_index: int, audio_q: queue.Queue, stop_event: threading.Event) -> None:
    dropped = 0
    while not stop_event.is_set():
        try:
            audio = record_chunk(device_index)
        except Exception as exc:
            print(f"[RECORDER] error: {exc}")
            time.sleep(0.25)
            continue

        if stop_event.is_set():
            break

        try:
            audio_q.put_nowait(audio)
        except queue.Full:
            try:
                audio_q.get_nowait()  # Drop oldest chunk to keep capture real-time.
                dropped += 1
            except queue.Empty:
                pass
            try:
                audio_q.put_nowait(audio)
            except queue.Full:
                pass

            if dropped % 10 == 1:
                print(f"[RECORDER] queue full, dropped chunks={dropped}")


def main():
    dev = find_input_device(config.DEVICE_NAME)
    print(f"Using input device: {sd.query_devices(dev)['name']}")

    asr = FasterWhisperASR()
    callsigns = CallsignTracker(confirm_threshold=2)
    text_gate = TextGate()
    poster = TranscriptionPoster()
    rolling_prompt = ""

    print(f"Posting endpoint: {post_config.ENDPOINT_URL}")
    if post_config.API_KEY == "PUT_A_LONG_RANDOM_SECRET_HERE":
        print("Warning: posting API key is still placeholder. Set HAMSTT_API_KEY.")
    print("Listening... Ctrl+C to stop.")

    audio_q: queue.Queue = queue.Queue(maxsize=6)
    stop_event = threading.Event()
    recorder = threading.Thread(
        target=_record_worker,
        args=(dev, audio_q, stop_event),
        daemon=True,
    )
    recorder.start()

    try:
        while True:
            try:
                audio = audio_q.get(timeout=1.0)
            except queue.Empty:
                continue

            if not is_loud_enough(audio):
                continue

            prompt = rolling_prompt if rolling_prompt else None
            text = asr.transcribe(audio, initial_prompt=prompt)
            if not text:
                continue

            ts = time.strftime("%H:%M:%S")
            drop, reason = text_gate.should_drop(text)
            if drop:
                print(f"[{ts}] [FILTERED] {reason}: {text}")
                continue

            print(f"[{ts}] {text}")
            rolling_prompt = (rolling_prompt + " " + text).strip()[-240:]

            state = callsigns.process_text(text)
            decoded_now = state["decoded_now"]
            confirmed_now = state["confirmed_now"]

            if decoded_now:
                print(f"[{ts}] [CALLSIGNS] {', '.join(decoded_now)}")
            if confirmed_now:
                print(f"[{ts}] [CONFIRMED] {', '.join(confirmed_now)}")

            posted = poster.post(
                text,
                ts,
                decoded_callsigns=state["decoded_callsigns"],
                confirmed_callsigns=state["confirmed_callsigns"],
            )
            if not posted:
                print(f"[{ts}] post failed: {poster.last_error}")

    except KeyboardInterrupt:
        print("\nStopping...")
    finally:
        stop_event.set()
        recorder.join(timeout=2.0)
        print("Stopped.")


if __name__ == "__main__":
    main()
