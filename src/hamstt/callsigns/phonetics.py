"""Phonetic token mapping and callsign extraction helpers."""

import re
from typing import List


CALLSIGN_PATTERN = re.compile(r"(?:[A-Z]{1,2}\d[A-Z]{1,4}|[A-Z]\d[A-Z]{1,4})")
TOKEN_PATTERN = re.compile(r"[A-Z0-9-]+")
ORDINAL_SUFFIX_RE = re.compile(r"^(\d+)(ST|ND|RD|TH)$")

PHONETIC_TO_SYMBOL = {
    # Letters A-Z (ITU/NATO + ham/common DX + older military + requested aliases)
    "A": "A", "ALFA": "A", "ALPHA": "A", "AMERICA": "A", "ABLE": "A", "AMSTERDAM": "A",
    "B": "B", "BRAVO": "B", "BOSTON": "B", "BAKER": "B", "BALTIMORE": "B", "BRAZIL": "B",
    "C": "C", "CHARLIE": "C", "CANADA": "C", "COLUMBIA": "C", "CHILE": "C",
    "D": "D", "DELTA": "D", "DENMARK": "D", "DAVID": "D",
    "E": "E", "ECHO": "E", "ENGLAND": "E", "EASY": "E", "EGYPT": "E",
    "F": "F", "FOXTROT": "F", "FOX": "F", "FLORIDA": "F", "FRANCE": "F", "FINLAND": "F",
    "G": "G", "GOLF": "G", "GERMANY": "G", "GEORGE": "G", "GUATEMALA": "G", "GENEVA": "G", "GREECE": "G",
    "H": "H", "HOTEL": "H", "HONOLULU": "H", "HENRY": "H", "HAWAII": "H",
    "I": "I", "INDIA": "I", "ITALY": "I", "ITEM": "I",
    "J": "J", "JULIET": "J", "JULIETT": "J", "JAPAN": "J",
    "K": "K", "KILO": "K", "KILOWATT": "K", "KING": "K", "HELO": "K", "KENTUCKY": "K",
    "L": "L", "LIMA": "L", "LONDON": "L", "LOVE": "L", "LUXEMBOURG": "L",
    "M": "M", "MIKE": "M", "MEXICO": "M", "MOTHER": "M", "MONTREAL": "M",
    "N": "N", "NOVEMBER": "N", "NORWAY": "N", "NANCY": "N", "NICARAGUA": "N",
    "O": "O", "OSCAR": "O", "OCEAN": "O", "OBOE": "O", "ONTARIO": "O",
    "P": "P", "PAPA": "P", "PANAMA": "P", "PETER": "P", "PORTUGAL": "P", "PACIFIC": "P",
    "Q": "Q", "QUEBEC": "Q", "QUEEN": "Q",
    "R": "R", "ROMEO": "R", "RADIO": "R", "ROGER": "R", "ROMANIA": "R", "RUSSIA": "R",
    "S": "S", "SIERRA": "S", "SANTIAGO": "S", "SUGAR": "S", "SPAIN": "S", "SWEDEN": "S",
    "T": "T", "TANGO": "T", "TOKYO": "T", "TARE": "T", "TEXAS": "T",
    "U": "U", "UNIFORM": "U", "UNITED": "U", "UNCLE": "U", "URUGUAY": "U",
    "V": "V", "VICTOR": "V", "VICTORIA": "V", "VENEZUELA": "V",
    "W": "W", "WHISKEY": "W", "WASHINGTON": "W", "WILLIAM": "W",
    "X": "X", "XRAY": "X",
    "Y": "Y", "YANKEE": "Y", "YOKOHAMA": "Y", "YELLOW": "Y",
    "Z": "Z", "ZULU": "Z", "ZEBRA": "Z", "ZANZIBAR": "Z",

    # Digits 0-9 (radio variants)
    "0": "0", "ZERO": "0", "OH": "0",
    "1": "1", "ONE": "1", "WUN": "1", "FIRST": "1",
    "2": "2", "TWO": "2", "TOO": "2", "SECOND": "2",
    "3": "3", "THREE": "3", "TREE": "3", "THIRD": "3",
    "4": "4", "FOUR": "4", "FOWER": "4", "FOURTH": "4", "FOR": "4", "FO": "4", "FORE": "4",
    "5": "5", "FIVE": "5", "FIFE": "5", "FIFTH": "5",
    "6": "6", "SIX": "6", "SIXTH": "6",
    "7": "7", "SEVEN": "7", "SEVENTH": "7",
    "8": "8", "EIGHT": "8", "AIT": "8", "EIGHTH": "8",
    "9": "9", "NINE": "9", "NINER": "9", "NINTH": "9",
}


def _normalize_token(token: str) -> str:
    token = token.replace("-", "")
    m = ORDINAL_SUFFIX_RE.match(token)
    if m:
        return m.group(1)

    # ASR sometimes emits 06/07 for callsign districts; collapse leading zeros.
    if token.isdigit() and len(token) > 1:
        token = token.lstrip("0") or "0"

    return token


def _expand_collapsed_callsign_token(token: str) -> List[str]:
    # Normalize district style like K06 or WA04ABC -> K6 / WA4ABC.
    m = re.fullmatch(r"([A-Z]{1,2})0([1-9])([A-Z]{0,4})", token)
    if m:
        token = f"{m.group(1)}{m.group(2)}{m.group(3)}"

    # Handle things like "W-A-4-Z-S-Q" -> "WA4ZSQ" (already de-hyphenated)
    # by expanding to individual symbols when token itself looks callsign-like.
    if (
        2 <= len(token) <= 7
        and token.isalnum()
        and any(c.isdigit() for c in token)
        and any(c.isalpha() for c in token)
    ):
        return list(token)
    return [token]


def _tokenize(text: str) -> List[str]:
    normalized = re.sub(r"\bX[\s-]?RAY\b", "XRAY", text.upper())
    normalized = normalized.replace("'", "").replace("’", "")
    raw = [_normalize_token(tok) for tok in TOKEN_PATTERN.findall(normalized)]
    out: List[str] = []
    for tok in raw:
        out.extend(_expand_collapsed_callsign_token(tok))
    return out


def _symbol_for_token(token: str) -> str:
    if token.isdigit() and len(token) == 1:
        return token
    if len(token) == 1 and token.isalpha():
        return token
    return PHONETIC_TO_SYMBOL.get(token, "")


def extract_phonetic_callsigns(text: str) -> List[str]:
    if not text:
        return []

    symbols = [_symbol_for_token(tok) for tok in _tokenize(text)]
    out: List[str] = []
    seen = set()

    i = 0
    while i < len(symbols):
        if not symbols[i]:
            i += 1
            continue

        j = i
        while j < len(symbols) and symbols[j]:
            j += 1

        run = symbols[i:j]
        k = 0
        while k < len(run):
            best = ""
            max_len = min(7, len(run) - k)
            for size in range(max_len, 2, -1):
                candidate = "".join(run[k : k + size])
                if CALLSIGN_PATTERN.fullmatch(candidate):
                    best = candidate
                    break
            if best:
                if best not in seen:
                    seen.add(best)
                    out.append(best)
                k += len(best)
            else:
                k += 1

        i = j

    return out
