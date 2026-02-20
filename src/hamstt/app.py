import os
import queue
import re
import sys
import threading
import time

import numpy as np
import sounddevice as sd

os.add_dll_directory(r"C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v12.6\bin")
# Add the src directory to the path so imports work correctly
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from hamstt import config
from hamstt.asr.fw_model import FasterWhisperASR
from hamstt.audio.capture_sd import find_input_device, record_chunk
from hamstt.callsigns import CallsignTracker
from hamstt.diarize import VoiceIdentifier
from hamstt.filtering.gate import is_loud_enough
from hamstt.filtering.text_gate import TextGate
from hamstt.post import config as post_config
from hamstt.post.poster import TranscriptionPoster

WORD_RE = re.compile(r"\S+")


def _trim_text_overlap(prev_text_tail: str, current_text: str) -> str:
    prev_words = WORD_RE.findall(prev_text_tail.lower())
    curr_words = WORD_RE.findall(current_text)
    curr_words_lc = [w.lower() for w in curr_words]

    max_overlap = min(8, len(prev_words), len(curr_words_lc))
    overlap = 0
    for k in range(max_overlap, 0, -1):
        if prev_words[-k:] == curr_words_lc[:k]:
            overlap = k
            break

    return " ".join(curr_words[overlap:]).strip()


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
    voice_id = None
    if config.ENABLE_VOICE_ID:
        voice_id = VoiceIdentifier(
            sample_rate=config.SAMPLE_RATE,
            min_similarity=config.VOICE_ID_MIN_SIMILARITY,
            state_path=config.VOICE_ID_STATE_PATH,
            stickiness_margin=config.VOICE_ID_STICKINESS_MARGIN,
            new_speaker_min_chunks=config.VOICE_ID_NEW_SPEAKER_MIN_CHUNKS,
        )
        if voice_id.available:
            print(f"Voice ID: enabled (state={config.VOICE_ID_STATE_PATH})")
        else:
            print(f"Voice ID: disabled ({voice_id.load_error})")
    rolling_prompt = ""
    posted_text_tail = ""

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
    overlap_seconds = 0.7
    overlap_frames = int(config.SAMPLE_RATE * overlap_seconds)
    prev_audio_tail = np.array([], dtype=np.float32)

    try:
        while True:
            try:
                audio = audio_q.get(timeout=1.0)
            except queue.Empty:
                continue

            if not is_loud_enough(audio):
                if overlap_frames > 0:
                    prev_audio_tail = audio[-overlap_frames:].copy()
                continue

            prompt = rolling_prompt if rolling_prompt else None
            if overlap_frames > 0 and prev_audio_tail.size > 0:
                decode_audio = np.concatenate((prev_audio_tail, audio))
            else:
                decode_audio = audio
            if overlap_frames > 0:
                prev_audio_tail = audio[-overlap_frames:].copy()

            text = asr.transcribe(decode_audio, initial_prompt=prompt)
            if not text:
                continue

            text = _trim_text_overlap(posted_text_tail, text)
            if not text:
                continue

            ts = time.strftime("%H:%M:%S")
            drop, reason = text_gate.should_drop(text)
            if drop:
                print(f"[{ts}] [FILTERED] {reason}: {text}")
                continue

            print(f"[{ts}] {text}")
            rolling_prompt = (rolling_prompt + " " + text).strip()[-240:]
            posted_text_tail = (posted_text_tail + " " + text).strip()[-220:]
            speaker_id = voice_id.identify(audio) if voice_id else "Ham?"
            if speaker_id != "Ham?":
                print(f"[{ts}] [SPEAKER] {speaker_id}")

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
                speaker_id=speaker_id,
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
