"""Voiceprint-based speaker identification (Ham1, Ham2, ...)."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import numpy as np


@dataclass
class _SpeakerState:
    label: str
    centroid: np.ndarray
    count: int


class VoiceIdentifier:
    """Assign stable HamN labels by matching voice embeddings."""

    def __init__(
        self,
        sample_rate: int,
        min_similarity: float = 0.72,
        state_path: str = "",
        stickiness_margin: float = 0.10,
        new_speaker_min_chunks: int = 3,
        switch_margin: float = 0.05,
    ):
        self.sample_rate = int(sample_rate)
        self.min_similarity = float(min_similarity)
        self.state_path = state_path or ""
        self.stickiness_margin = max(0.0, float(stickiness_margin))
        self.new_speaker_min_chunks = max(1, int(new_speaker_min_chunks))
        self.switch_margin = max(0.0, float(switch_margin))
        self._speakers: Dict[str, _SpeakerState] = {}
        self._next_id = 1
        self._inference = None
        self._load_error = ""
        self._last_label = ""
        self._pending_new_count = 0
        self._pending_new_centroid: Optional[np.ndarray] = None

        self._load_backend()
        self._load_state()

    @property
    def available(self) -> bool:
        return self._inference is not None

    @property
    def load_error(self) -> str:
        return self._load_error

    def embedding(self, audio: np.ndarray) -> Optional[np.ndarray]:
        """Return normalized embedding for provided audio chunk."""
        return self._embed(audio)

    def _load_backend(self) -> None:
        try:
            # Lazy dependency: pyannote is optional.
            from pyannote.audio import Inference, Model

            token = os.getenv("PYANNOTE_AUTH_TOKEN", "").strip() or None
            model = Model.from_pretrained("pyannote/embedding", use_auth_token=token)
            self._inference = Inference(model, window="whole")
        except Exception as exc:
            self._inference = None
            self._load_error = f"{type(exc).__name__}: {exc}"

    @staticmethod
    def _normalize(vec: np.ndarray) -> np.ndarray:
        norm = float(np.linalg.norm(vec))
        if norm <= 0.0:
            return vec
        return vec / norm

    def _embed(self, audio: np.ndarray) -> Optional[np.ndarray]:
        if self._inference is None:
            return None
        if audio.size < int(0.4 * self.sample_rate):
            return None
        try:
            import torch

            waveform = torch.from_numpy(audio.astype(np.float32)).unsqueeze(0)
            emb = self._inference({"waveform": waveform, "sample_rate": self.sample_rate})
            if emb is None:
                return None
            if not isinstance(emb, np.ndarray):
                emb = np.array(emb, dtype=np.float32)
            emb = emb.reshape(-1).astype(np.float32)
            return self._normalize(emb)
        except Exception:
            return None

    @staticmethod
    def _cos_sim(a: np.ndarray, b: np.ndarray) -> float:
        return float(np.dot(a, b))

    def _best_match(self, emb: np.ndarray) -> Tuple[str, float]:
        best_label = ""
        best_sim = -1.0
        for label, state in self._speakers.items():
            sim = self._cos_sim(emb, state.centroid)
            if sim > best_sim:
                best_sim = sim
                best_label = label
        return best_label, best_sim

    def _create_speaker(self, emb: np.ndarray) -> str:
        label = f"Ham{self._next_id}"
        self._next_id += 1
        self._speakers[label] = _SpeakerState(label=label, centroid=emb, count=1)
        return label

    def _update_speaker(self, label: str, emb: np.ndarray) -> None:
        state = self._speakers[label]
        n = state.count + 1
        state.centroid = self._normalize((state.centroid * state.count + emb) / n)
        state.count = n

    def identify(self, audio: np.ndarray) -> str:
        """Return stable speaker label ('HamN') or 'Ham?' when unavailable."""
        emb = self._embed(audio)
        if emb is None:
            return "Ham?"

        if not self._speakers:
            label = self._create_speaker(emb)
            self._last_label = label
            self._save_state()
            return label

        label, sim = self._best_match(emb)
        last_sim = -1.0
        if self._last_label and self._last_label in self._speakers:
            last_sim = self._cos_sim(emb, self._speakers[self._last_label].centroid)

        # Fast handoff: if another known speaker is clearly stronger, switch immediately.
        if (
            self._last_label
            and label
            and label != self._last_label
            and sim >= self.min_similarity
            and (sim - last_sim) >= self.switch_margin
        ):
            self._update_speaker(label, emb)
            self._last_label = label
            self._pending_new_count = 0
            self._pending_new_centroid = None
            self._save_state()
            return label

        # Prefer continuity: keep prior speaker when close enough.
        sticky_threshold = max(0.0, self.min_similarity - self.stickiness_margin)
        if self._last_label and last_sim >= sticky_threshold:
            self._update_speaker(self._last_label, emb)
            self._pending_new_count = 0
            self._pending_new_centroid = None
            self._save_state()
            return self._last_label

        if sim >= self.min_similarity:
            self._update_speaker(label, emb)
            self._last_label = label
            self._pending_new_count = 0
            self._pending_new_centroid = None
            self._save_state()
            return label

        # Avoid rapid HamN churn from noisy chunks: require repeated misses.
        self._pending_new_count += 1
        if self._pending_new_centroid is None:
            self._pending_new_centroid = emb
        else:
            self._pending_new_centroid = self._normalize(
                (self._pending_new_centroid * (self._pending_new_count - 1) + emb)
                / self._pending_new_count
            )

        if self._pending_new_count < self.new_speaker_min_chunks:
            return self._last_label or "Ham?"

        label = self._create_speaker(self._pending_new_centroid)
        self._last_label = label
        self._pending_new_count = 0
        self._pending_new_centroid = None
        self._save_state()
        return label

    def _load_state(self) -> None:
        if not self.state_path or not os.path.exists(self.state_path):
            return
        try:
            with open(self.state_path, "r", encoding="utf-8") as f:
                raw = json.load(f)
            self._next_id = int(raw.get("next_id", 1))
            for row in raw.get("speakers", []):
                label = str(row["label"])
                centroid = np.array(row["centroid"], dtype=np.float32)
                centroid = self._normalize(centroid)
                count = int(row.get("count", 1))
                self._speakers[label] = _SpeakerState(label=label, centroid=centroid, count=count)
        except Exception:
            # Corrupt/invalid state should not block runtime.
            self._speakers = {}
            self._next_id = 1

    def _save_state(self) -> None:
        if not self.state_path:
            return
        try:
            os.makedirs(os.path.dirname(self.state_path), exist_ok=True)
            payload = {
                "next_id": self._next_id,
                "speakers": [
                    {
                        "label": s.label,
                        "count": s.count,
                        "centroid": s.centroid.astype(float).tolist(),
                    }
                    for s in self._speakers.values()
                ],
            }
            with open(self.state_path, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=True)
        except Exception:
            pass
