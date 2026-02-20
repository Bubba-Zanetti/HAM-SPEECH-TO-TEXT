"""Handle posting transcriptions to remote endpoint."""

import json
from datetime import datetime
from typing import Iterable, List

import requests

from hamstt.post import config


class TranscriptionPoster:
    """Posts transcriptions to a remote server."""

    def __init__(self, url: str = None, api_key: str = None, timeout: int = None):
        """Initialize poster with optional custom configuration.

        Args:
            url: Override endpoint URL
            api_key: Override API key
            timeout: Override request timeout in seconds
        """
        self.url = url or config.ENDPOINT_URL
        self.api_key = api_key or config.API_KEY
        self.timeout = timeout or config.TIMEOUT
        self.last_error = ""
        self.headers = {
            # Some WAF rules block generic script clients.
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/122.0.0.0 Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        }

    @staticmethod
    def _normalize_callsigns(values: Iterable[str]) -> List[str]:
        out: List[str] = []
        seen = set()
        for value in values or []:
            call = str(value).strip().upper()
            if call and call not in seen:
                seen.add(call)
                out.append(call)
        return out

    def post(
        self,
        text: str,
        timestamp: str = None,
        decoded_callsigns: Iterable[str] = None,
        confirmed_callsigns: Iterable[str] = None,
        speaker_id: str = "",
        line_id: str = "",
    ) -> bool:
        """Post transcription and optional callsign state to server.

        Args:
            text: Transcribed text to post
            timestamp: Optional timestamp (uses current time if not provided)
            decoded_callsigns: Current decoded callsign list
            confirmed_callsigns: Current confirmed callsign list
            speaker_id: Optional speaker label (e.g. Ham1)
            line_id: Unique line ID for retrospective speaker corrections

        Returns:
            True if successful, False otherwise
        """
        if not text.strip():
            self.last_error = "empty text"
            return False

        if timestamp is None:
            timestamp = datetime.now().strftime("%H:%M:%S")

        decoded = self._normalize_callsigns(decoded_callsigns)
        confirmed = self._normalize_callsigns(confirmed_callsigns)

        base_payload = {
            "key": self.api_key,
            "timestamp": timestamp,
            "text": text,
            "speaker_id": speaker_id or "",
            "line_id": line_id or "",
        }

        # Form/query variants carry arrays as JSON strings for broad PHP compatibility.
        form_payload = dict(base_payload)
        form_payload["decoded_callsigns"] = json.dumps(decoded)
        form_payload["confirmed_callsigns"] = json.dumps(confirmed)

        # JSON variant can carry real arrays.
        json_payload = dict(base_payload)
        json_payload["decoded_callsigns"] = decoded
        json_payload["confirmed_callsigns"] = confirmed

        # Try a few wire formats for compatibility with PHP + WAF frontends.
        attempts = (
            ("POST", {"data": form_payload}),
            ("POST", {"params": form_payload}),
            ("GET", {"params": form_payload}),
            ("POST", {"json": json_payload}),
        )

        self.last_error = ""
        for method, body in attempts:
            try:
                if method == "POST":
                    response = requests.post(
                        self.url,
                        timeout=self.timeout,
                        headers=self.headers,
                        **body,
                    )
                else:
                    response = requests.get(
                        self.url,
                        timeout=self.timeout,
                        headers=self.headers,
                        **body,
                    )
                response.raise_for_status()
                return True
            except requests.RequestException as exc:
                status = ""
                body_preview = ""
                if getattr(exc, "response", None) is not None:
                    status = f" status={exc.response.status_code}"
                    body_preview = exc.response.text[:200].strip()
                self.last_error = (
                    f"{method} {self.url} {type(exc).__name__}{status} {body_preview}"
                ).strip()

        return False

    def post_speaker_corrections(self, corrections: Iterable[dict]) -> bool:
        """Post retrospective speaker corrections for existing live lines."""
        rows = []
        for row in corrections or []:
            line_id = str(row.get("line_id", "")).strip()
            speaker_id = str(row.get("speaker_id", "")).strip()
            if not line_id or not speaker_id:
                continue
            rows.append({"line_id": line_id, "speaker_id": speaker_id})

        if not rows:
            self.last_error = "no corrections"
            return False

        payload = {
            "key": self.api_key,
            "mode": "speaker_corrections",
            "speaker_corrections": json.dumps(rows),
        }

        attempts = (
            ("POST", {"data": payload}),
            ("POST", {"json": {"key": self.api_key, "mode": "speaker_corrections", "speaker_corrections": rows}}),
        )

        self.last_error = ""
        for method, body in attempts:
            try:
                if method == "POST":
                    response = requests.post(
                        self.url,
                        timeout=self.timeout,
                        headers=self.headers,
                        **body,
                    )
                else:
                    response = requests.get(
                        self.url,
                        timeout=self.timeout,
                        headers=self.headers,
                        **body,
                    )
                response.raise_for_status()
                return True
            except requests.RequestException as exc:
                status = ""
                body_preview = ""
                if getattr(exc, "response", None) is not None:
                    status = f" status={exc.response.status_code}"
                    body_preview = exc.response.text[:200].strip()
                self.last_error = (
                    f"{method} {self.url} {type(exc).__name__}{status} {body_preview}"
                ).strip()

        return False
