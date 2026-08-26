"""KiwiSDR audio source wrapper using kiwirecorder netcat mode."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import numpy as np


class KiwiAudioSource:
    """Read audio chunks from a KiwiSDR endpoint via kiwirecorder --nc."""

    def __init__(
        self,
        host: str,
        port: int,
        password: str,
        freq_khz: float,
        mode: str,
        low_cut_hz: int,
        high_cut_hz: int,
        sample_rate: int,
        chunk_seconds: float,
    ):
        self.host = host
        self.port = int(port)
        self.password = password or ""
        self.freq_khz = float(freq_khz)
        self.mode = (mode or "lsb").lower()
        self.low_cut_hz = int(low_cut_hz)
        self.high_cut_hz = int(high_cut_hz)
        self.sample_rate = int(sample_rate)
        self.chunk_seconds = float(chunk_seconds)

        self._frames = int(self.sample_rate * self.chunk_seconds)
        self._need_bytes = self._frames * 2  # int16 mono
        self._buf = bytearray()
        self._proc = None

        root = Path(__file__).resolve().parents[3]
        self._script = root / "third_party" / "kiwiclient" / "kiwirecorder.py"
        if not self._script.exists():
            raise RuntimeError(f"Kiwi script not found: {self._script}")

        self._start()

    def _start(self) -> None:
        cmd = [
            sys.executable,
            str(self._script),
            "-s",
            self.host,
            "-p",
            str(self.port),
            "-f",
            f"{self.freq_khz:.3f}",
            "-m",
            self.mode,
            "-L",
            str(self.low_cut_hz),
            "-H",
            str(self.high_cut_hz),
            "-r",
            str(self.sample_rate),
            "--nc",
            "--quiet",
            "--ncomp",
            "--connect-timeout=2",
            "--busy-timeout=2",
            "--socket-timeout=10",
        ]
        if self.password:
            cmd.extend(["--pw", self.password])

        self._proc = subprocess.Popen(
            cmd,
            cwd=str(self._script.parent),
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
            bufsize=0,
        )

    def record_chunk(self) -> np.ndarray:
        """Return one chunk of mono float32 audio at configured sample rate."""
        if self._proc is None or self._proc.stdout is None:
            raise RuntimeError("Kiwi process not started")

        while len(self._buf) < self._need_bytes:
            block = self._proc.stdout.read(4096)
            if not block:
                code = self._proc.poll()
                raise RuntimeError(f"Kiwi stream ended (exit={code})")
            self._buf.extend(block)

        raw = bytes(self._buf[: self._need_bytes])
        del self._buf[: self._need_bytes]
        audio_i16 = np.frombuffer(raw, dtype="<i2")
        audio = (audio_i16.astype(np.float32) / 32768.0).reshape(-1)
        return audio

    def close(self) -> None:
        if self._proc is None:
            return
        try:
            self._proc.terminate()
        except Exception:
            pass
        self._proc = None
