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

    def _upgrade_partial_calls(self, call: str) -> str:
        # If an existing longer callsign starts with this call, keep the longer form.
        for existing in self._decoded:
            if existing.startswith(call) and len(existing) > len(call):
                return existing

        # If this call extends an existing shorter one, replace the short one and move state.
        for i, existing in enumerate(self._decoded):
            if call.startswith(existing) and len(call) > len(existing):
                old_count = int(self._counts.pop(existing, 0))
                self._decoded[i] = call
                if old_count:
                    self._counts[call] += old_count

                if existing in self._confirmed:
                    idx = self._confirmed.index(existing)
                    self._confirmed[idx] = call
                return call

        return call

    def process_text(self, text: str) -> Dict[str, List[str]]:
        raw_decoded_now = self.extract_callsigns(text)
        decoded_now: List[str] = []
        seen_now = set()
        confirmed_now: List[str] = []

        for raw_call in raw_decoded_now:
            call = self._upgrade_partial_calls(raw_call)

            if call not in seen_now:
                decoded_now.append(call)
                seen_now.add(call)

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
