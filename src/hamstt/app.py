import os
import queue
import re
import sys
import threading
import time
from collections import Counter, deque
from uuid import uuid4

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
from hamstt.lookup import QrzLookup, format_result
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


def _cluster_embeddings(rows: list, min_similarity: float) -> list:
    """Greedy clustering by centroid cosine similarity."""
    clusters = []
    for row in rows:
        emb = row.get("embedding")
        if emb is None:
            continue
        best_idx = -1
        best_sim = -1.0
        for i, c in enumerate(clusters):
            sim = float(np.dot(emb, c["centroid"]))
            if sim > best_sim:
                best_sim = sim
                best_idx = i
        if best_idx >= 0 and best_sim >= min_similarity:
            c = clusters[best_idx]
            c["rows"].append(row)
            n = len(c["rows"])
            c["centroid"] = (c["centroid"] * (n - 1) + emb) / n
            norm = float(np.linalg.norm(c["centroid"]))
            if norm > 0:
                c["centroid"] = c["centroid"] / norm
        else:
            clusters.append({"centroid": emb.copy(), "rows": [row]})
    return clusters


def _reconcile_recent_speakers(history: deque, now_ts: float, window_seconds: int, min_similarity: float) -> list:
    """Return list of {line_id, speaker_id} corrections for recent window."""
    rows = [r for r in history if (now_ts - r["ts_unix"]) <= window_seconds and r.get("embedding") is not None]
    if len(rows) < 3:
        return []

    clusters = _cluster_embeddings(rows, min_similarity=min_similarity)
    corrections = []
    for c in clusters:
        ids = [r.get("speaker_id", "") for r in c["rows"] if r.get("speaker_id", "").startswith("Ham")]
        if not ids:
            continue
        target = Counter(ids).most_common(1)[0][0]
        for r in c["rows"]:
            if r.get("speaker_id") != target:
                corrections.append({"line_id": r["line_id"], "speaker_id": target})
                r["speaker_id"] = target
    return corrections


def _speaker_from_subwindows(audio: np.ndarray, voice_id: VoiceIdentifier) -> tuple[str, np.ndarray | None]:
    """Identify speaker from short sub-windows, favoring most recent active speech."""
    frames = max(1, int(config.SAMPLE_RATE * config.VOICE_ID_SUBWINDOW_SECONDS))
    candidates = []

    if audio.size <= frames:
        label = voice_id.identify(audio)
        return label, voice_id.embedding(audio)

    # Use contiguous windows and prioritize the latest non-silence window.
    for start in range(0, audio.size - frames + 1, frames):
        win = audio[start : start + frames]
        if not is_loud_enough(win):
            continue
        candidates.append(win)

    if not candidates:
        label = voice_id.identify(audio)
        return label, voice_id.embedding(audio)

    # Pick most recent active speech window, then update voice state once.
    chosen_win = candidates[-1]
    chosen_label = voice_id.identify(chosen_win)
    emb = voice_id.embedding(chosen_win)
    return chosen_label, emb


def _print_qrz_result(payload: dict) -> None:
    """Print a completed QRZ lookup as it arrives from the worker thread."""
    print(f"[{time.strftime('%H:%M:%S')}] [QRZ] {format_result(payload)}")


def _record_worker(chunk_reader, audio_q: queue.Queue, stop_event: threading.Event) -> None:
    dropped = 0
    while not stop_event.is_set():
        try:
            audio = chunk_reader()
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


def _build_chunk_reader():
    source = (config.AUDIO_SOURCE or "local").strip().lower()
    if source == "kiwi":
        try:
            from hamstt.audio.kiwi_source import KiwiAudioSource

            kiwi = KiwiAudioSource(
                host=config.KIWI_HOST,
                port=config.KIWI_PORT,
                password=config.KIWI_PASSWORD,
                freq_khz=config.KIWI_FREQ_KHZ,
                mode=config.KIWI_MODE,
                low_cut_hz=config.KIWI_LOW_CUT_HZ,
                high_cut_hz=config.KIWI_HIGH_CUT_HZ,
                sample_rate=config.SAMPLE_RATE,
                chunk_seconds=config.CHUNK_SECONDS,
            )
            print(
                f"Using KiwiSDR source: {config.KIWI_HOST}:{config.KIWI_PORT} "
                f"{config.KIWI_FREQ_KHZ:.3f} kHz {config.KIWI_MODE.upper()}"
            )
            return kiwi.record_chunk, kiwi.close
        except Exception as exc:
            print(f"[AUDIO] Kiwi source unavailable ({type(exc).__name__}: {exc}); falling back to local input.")

    dev = find_input_device(config.DEVICE_NAME)
    print(f"Using input device: {sd.query_devices(dev)['name']}")
    return (lambda: record_chunk(dev)), (lambda: None)


def main():
    chunk_reader, chunk_close = _build_chunk_reader()

    asr = FasterWhisperASR()
    callsigns = CallsignTracker(confirm_threshold=2)
    text_gate = TextGate()
    poster = TranscriptionPoster()

    qrz = None
    if getattr(config, "ENABLE_QRZ_LOOKUP", False):
        qrz = QrzLookup(
            agent=config.QRZ_AGENT,
            base_url=config.QRZ_XML_BASE,
            min_interval=config.QRZ_MIN_INTERVAL,
            on_result=_print_qrz_result,
        )
        if qrz.available:
            qrz.start()
            print("QRZ lookup: enabled")
        else:
            print("QRZ lookup: disabled (set QRZ_USER and QRZ_PASS to enable)")
            qrz = None
    voice_id = None
    if config.ENABLE_VOICE_ID:
        voice_id = VoiceIdentifier(
            sample_rate=config.SAMPLE_RATE,
            min_similarity=config.VOICE_ID_MIN_SIMILARITY,
            state_path=config.VOICE_ID_STATE_PATH,
            stickiness_margin=config.VOICE_ID_STICKINESS_MARGIN,
            new_speaker_min_chunks=config.VOICE_ID_NEW_SPEAKER_MIN_CHUNKS,
            switch_margin=config.VOICE_ID_SWITCH_MARGIN,
        )
        if voice_id.available:
            print(f"Voice ID: enabled (state={config.VOICE_ID_STATE_PATH})")
        else:
            print(f"Voice ID: disabled ({voice_id.load_error})")
    rolling_prompt = ""
    posted_text_tail = ""
    history = deque(maxlen=90)  # ~15 minutes at 10s chunks.
    reconcile_window_seconds = 300
    reconcile_interval_seconds = 8
    last_reconcile_ts = 0.0

    print(f"Posting endpoint: {post_config.ENDPOINT_URL}")
    if post_config.API_KEY == "PUT_A_LONG_RANDOM_SECRET_HERE":
        print("Warning: posting API key is still placeholder. Set HAMSTT_API_KEY.")
    print("Listening... Ctrl+C to stop.")

    audio_q: queue.Queue = queue.Queue(maxsize=6)
    stop_event = threading.Event()
    recorder = threading.Thread(
        target=_record_worker,
        args=(chunk_reader, audio_q, stop_event),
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

            if voice_id:
                speaker_id, emb = _speaker_from_subwindows(audio, voice_id)
            else:
                speaker_id, emb = "Ham?", None
            print(f"[{ts}] [{speaker_id}] {text} [{speaker_id}]")
            rolling_prompt = (rolling_prompt + " " + text).strip()[-240:]
            posted_text_tail = (posted_text_tail + " " + text).strip()[-220:]
            line_id = f"line_{int(time.time() * 1000)}_{uuid4().hex[:8]}"

            state = callsigns.process_text(text)
            decoded_now = state["decoded_now"]
            confirmed_now = state["confirmed_now"]

            if decoded_now:
                print(f"[{ts}] [CALLSIGNS] {', '.join(decoded_now)}")
            if confirmed_now:
                print(f"[{ts}] [CONFIRMED] {', '.join(confirmed_now)}")
                if qrz:
                    for confirmed_call in confirmed_now:
                        qrz.submit(confirmed_call)

            posted = poster.post(
                text,
                ts,
                decoded_callsigns=state["decoded_callsigns"],
                confirmed_callsigns=state["confirmed_callsigns"],
                speaker_id=speaker_id,
                line_id=line_id,
            )
            if not posted:
                print(f"[{ts}] post failed: {poster.last_error}")
                continue

            history.append(
                {
                    "line_id": line_id,
                    "ts_unix": time.time(),
                    "speaker_id": speaker_id,
                    "embedding": emb,
                }
            )

            now_ts = time.time()
            if voice_id and (now_ts - last_reconcile_ts) >= reconcile_interval_seconds:
                last_reconcile_ts = now_ts
                corrections = _reconcile_recent_speakers(
                    history=history,
                    now_ts=now_ts,
                    window_seconds=reconcile_window_seconds,
                    min_similarity=max(0.65, config.VOICE_ID_MIN_SIMILARITY - 0.06),
                )
                if corrections:
                    ok = poster.post_speaker_corrections(corrections)
                    if ok:
                        print(f"[{ts}] [SPEAKER-RECONCILE] applied={len(corrections)}")
                    else:
                        print(f"[{ts}] [SPEAKER-RECONCILE] failed: {poster.last_error}")

    except KeyboardInterrupt:
        print("\nStopping...")
    finally:
        stop_event.set()
        if qrz:
            qrz.stop()
        recorder.join(timeout=2.0)
        try:
            chunk_close()
        except Exception:
            pass
        print("Stopped.")


if __name__ == "__main__":
    main()
