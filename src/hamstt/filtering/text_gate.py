"""Text-level filtering for obvious ASR hallucinations."""

import re
from typing import Tuple


BLACKLIST_SUBSTRINGS = (
    "thanks for watching",
    "thank you for watching",
    "thank you for watching this video",
    "we'll be right back",
    "we ll be right back",
)


def _normalize(text: str) -> str:
    text = text.lower().strip()
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


class TextGate:
    """Suppress only known bad phrases; keep normal conversational content."""

    def should_drop(self, text: str) -> Tuple[bool, str]:
        normalized = _normalize(text)
        if not normalized:
            return True, "empty"

        for needle in BLACKLIST_SUBSTRINGS:
            if needle in normalized:
                return True, f"blacklist:{needle}"

        return False, ""
