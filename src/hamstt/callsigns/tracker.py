"""Local callsign extraction and confirmation tracking."""

import re
from collections import defaultdict
from typing import Dict, List

from hamstt.callsigns.phonetics import extract_phonetic_callsigns


CALLSIGN_PATTERN = re.compile(r"\b(?:[A-Z]{1,2}\d[A-Z]{1,4}|[A-Z]\d[A-Z]{1,4})\b", re.IGNORECASE)


class CallsignTracker:
    """Track decoded callsigns and promote frequently seen callsigns to confirmed."""

    def __init__(self, confirm_threshold: int = 2):
        self.confirm_threshold = max(1, int(confirm_threshold))
        self._counts: Dict[str, int] = defaultdict(int)
        self._decoded: List[str] = []
        self._confirmed: List[str] = []

    @staticmethod
    def extract_callsigns(text: str) -> List[str]:
        if not text:
            return []

        seen = set()
        ordered: List[str] = []

        for match in CALLSIGN_PATTERN.findall(text.upper()):
            if match not in seen:
                seen.add(match)
                ordered.append(match)

        for match in extract_phonetic_callsigns(text):
            if match not in seen:
                seen.add(match)
                ordered.append(match)

        return ordered

    def process_text(self, text: str) -> Dict[str, List[str]]:
        decoded_now = self.extract_callsigns(text)
        confirmed_now: List[str] = []

        for call in decoded_now:
            if call not in self._decoded:
                self._decoded.append(call)
            self._counts[call] += 1
            if self._counts[call] >= self.confirm_threshold and call not in self._confirmed:
                self._confirmed.insert(0, call)
                confirmed_now.append(call)

        return {
            "decoded_now": decoded_now,
            "confirmed_now": confirmed_now,
            "decoded_callsigns": list(self._decoded),
            "confirmed_callsigns": list(self._confirmed),
        }
