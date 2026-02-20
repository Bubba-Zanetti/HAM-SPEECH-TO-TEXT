"""Text-level filtering for obvious ASR hallucinations."""

import re
from typing import Tuple


BLACKLIST_SUBSTRINGS = (
    "thanks for watching",
    "thank you for watching",
    "thank you for watching this video",
    "we'll be right back",
    "we ll be right back",
    "captions by gettranscribed com",
    "captions by get transcribed com",
    "captions by get transcribed",
)


def _normalize(text: str) -> str:
    text = text.lower().strip()
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


class TextGate:
    """Suppress only known bad phrases; keep normal conversational content."""

    def __init__(self):
        self._last = ""
        self._streak = 0

    def should_drop(self, text: str) -> Tuple[bool, str]:
        normalized = _normalize(text)
        if not normalized:
            return True, "empty"

        for needle in BLACKLIST_SUBSTRINGS:
            if needle in normalized:
                return True, f"blacklist:{needle}"

        # Drop repeated low-information one-word loops like "you", "yeah", "uh".
        tokens = normalized.split()
        if normalized == self._last:
            self._streak += 1
        else:
            self._last = normalized
            self._streak = 1

        if len(tokens) == 1 and len(tokens[0]) <= 4 and self._streak >= 3:
            return True, f"repeat_low_value:{tokens[0]}"

        return False, ""
