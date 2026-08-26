"""QRZ.com XML lookup for confirmed callsigns.

Credentials are read from the environment (QRZ_USER / QRZ_PASS) and are never
stored in this repository. Lookups run on a background worker thread so a slow
HTTP round-trip never stalls transcription.
"""

from __future__ import annotations

import os
import queue
import threading
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from typing import Any, Callable, Dict, Optional


def qrz_db_link(call: str) -> str:
    """Public QRZ database URL for a callsign."""
    return f"https://www.qrz.com/db/{call}"


def canonical_callsign(call: str) -> str:
    """Strip portable/secondary indicators so QRZ sees the base call.

    'W1AW/P' -> 'W1AW', 'VE3/W1AW' -> 'VE3' is wrong for prefix-style
    indicators, but QRZ resolves the base call in the common suffix form.
    """
    cs = (call or "").strip().upper()
    cs = cs.split("/")[0]
    cs = cs.split("-")[0]
    return cs


def _xml_text(node: Optional[ET.Element], tag: str) -> str:
    if node is None:
        return ""
    el = node.find(tag)
    return (el.text or "").strip() if el is not None and el.text else ""


class QrzClient:
    """Minimal QRZ.com XML API client with session-key reuse."""

    def __init__(self, username: str, password: str, agent: str, base_url: str):
        self.username = username
        self.password = password
        self.agent = agent
        self.base_url = base_url.rstrip("/") + "/"
        self._key: Optional[str] = None
        self._lock = threading.Lock()

    def _http_get(self, params: Dict[str, str], timeout: float = 10.0) -> str:
        url = f"{self.base_url}?{urllib.parse.urlencode(params)}"
        req = urllib.request.Request(
            url,
            headers={"User-Agent": self.agent, "Accept": "application/xml,text/xml,*/*"},
            method="GET",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8", errors="replace")

    def _parse(self, xml_text: str) -> Dict[str, Any]:
        root = ET.fromstring(xml_text)
        session = root.find("Session")
        callsign = root.find("Callsign")
        out: Dict[str, Any] = {
            "session": {
                "Key": _xml_text(session, "Key"),
                "Error": _xml_text(session, "Error"),
                "Message": _xml_text(session, "Message"),
            },
            "callsign": None,
        }
        if callsign is not None:
            out["callsign"] = {
                "call": _xml_text(callsign, "call"),
                "fname": _xml_text(callsign, "fname"),
                "name": _xml_text(callsign, "name"),
                "addr2": _xml_text(callsign, "addr2"),
                "state": _xml_text(callsign, "state"),
                "country": _xml_text(callsign, "country"),
                "grid": _xml_text(callsign, "grid"),
            }
        return out

    def login(self) -> None:
        xml_text = self._http_get(
            {"username": self.username, "password": self.password, "agent": self.agent}
        )
        parsed = self._parse(xml_text)
        err = (parsed["session"].get("Error") or "").strip()
        key = (parsed["session"].get("Key") or "").strip()
        if err:
            raise RuntimeError(f"QRZ login error: {err}")
        if not key:
            raise RuntimeError("QRZ login failed: no session key returned")
        self._key = key

    def lookup(self, call: str) -> Dict[str, Any]:
        with self._lock:
            if not self._key:
                self.login()

            parsed = self._parse(self._http_get({"s": self._key, "callsign": call}))

            # Session keys expire; re-login once and retry.
            if not (parsed["session"].get("Key") or "").strip():
                self._key = None
                self.login()
                parsed = self._parse(self._http_get({"s": self._key, "callsign": call}))

            return parsed


class QrzLookup:
    """Background QRZ lookups with an in-memory cache.

    Submit confirmed callsigns with submit(); results are cached (including
    misses, so a bogus decode is only queried once) and delivered to on_result.
    Disabled cleanly when credentials are absent.
    """

    def __init__(
        self,
        username: str = "",
        password: str = "",
        agent: str = "HAMSTT/1.0",
        base_url: str = "https://xmldata.qrz.com/xml/current/",
        on_result: Optional[Callable[[Dict[str, Any]], None]] = None,
        min_interval: float = 0.2,
        max_queue: int = 200,
    ):
        self.username = (username or os.environ.get("QRZ_USER", "")).strip()
        self.password = (password or os.environ.get("QRZ_PASS", "")).strip()
        self.agent = agent
        self.base_url = base_url
        self.on_result = on_result
        self.min_interval = max(0.0, float(min_interval))

        self._queue: "queue.Queue[str]" = queue.Queue(maxsize=max_queue)
        self._cache: Dict[str, Dict[str, Any]] = {}
        self._cache_lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._client: Optional[QrzClient] = None

    @property
    def available(self) -> bool:
        return bool(self.username and self.password)

    def start(self) -> None:
        if not self.available or self._thread is not None:
            return
        self._client = QrzClient(self.username, self.password, self.agent, self.base_url)
        self._thread = threading.Thread(target=self._worker, name="qrz", daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 2.0) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=timeout)
            self._thread = None

    def get(self, call: str) -> Optional[Dict[str, Any]]:
        with self._cache_lock:
            return self._cache.get(canonical_callsign(call))

    def submit(self, call: str) -> None:
        """Queue a callsign for lookup; no-op if disabled or already known."""
        if not self.available:
            return
        cs = canonical_callsign(call)
        if not cs:
            return
        with self._cache_lock:
            if cs in self._cache:
                return
        try:
            self._queue.put_nowait(cs)
        except queue.Full:
            pass

    def _worker(self) -> None:
        while not self._stop.is_set():
            try:
                call = self._queue.get(timeout=0.25)
            except queue.Empty:
                continue

            with self._cache_lock:
                if call in self._cache:
                    continue

            payload = self._lookup_one(call)
            with self._cache_lock:
                self._cache[call] = payload

            if self.on_result is not None:
                try:
                    self.on_result(payload)
                except Exception:
                    pass

            if self.min_interval:
                self._stop.wait(self.min_interval)

    def _lookup_one(self, call: str) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "call": call,
            "link": qrz_db_link(call),
            "found": False,
            "error": "",
            "message": "",
            "record": None,
            "ts": time.time(),
        }
        try:
            parsed = self._client.lookup(call)  # type: ignore[union-attr]
            session = parsed.get("session", {})
            payload["record"] = parsed.get("callsign")
            payload["found"] = bool(parsed.get("callsign"))
            payload["error"] = (session.get("Error") or "").strip()
            payload["message"] = (session.get("Message") or "").strip()
        except Exception as exc:
            payload["error"] = f"{type(exc).__name__}: {exc}"
        return payload


def format_result(payload: Dict[str, Any]) -> str:
    """One-line human-readable summary of a lookup result."""
    call = payload.get("call", "")
    link = payload.get("link", "")
    rec = payload.get("record")
    if not rec:
        err = (payload.get("error") or "").strip()
        detail = f" ({err})" if err else ""
        return f"{call} | not found in QRZ{detail} | {link}"

    name = " ".join(
        p for p in (rec.get("fname", "").strip(), rec.get("name", "").strip()) if p
    ) or "(no name)"
    qth = ", ".join(
        p
        for p in (
            rec.get("addr2", "").strip(),
            rec.get("state", "").strip(),
            rec.get("country", "").strip(),
        )
        if p
    ) or "(no QTH)"
    grid = (rec.get("grid", "") or "").strip()
    extra = f" | Grid={grid}" if grid else ""
    return f"{call} | {name} | {qth}{extra} | {link}"
