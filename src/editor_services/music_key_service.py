from __future__ import annotations

from dataclasses import dataclass


NOTE_ORDER_SHARP = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
NOTE_ORDER_FLAT = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]
NOTE_TO_INDEX = {
    "C": 0,
    "B#": 0,
    "C#": 1,
    "DB": 1,
    "D": 2,
    "D#": 3,
    "EB": 3,
    "E": 4,
    "FB": 4,
    "F": 5,
    "E#": 5,
    "F#": 6,
    "GB": 6,
    "G": 7,
    "G#": 8,
    "AB": 8,
    "A": 9,
    "A#": 10,
    "BB": 10,
    "B": 11,
    "CB": 11,
}

CAMELot_BY_INDEX_MODE = {
    (0, "major"): "8B",
    (7, "major"): "9B",
    (2, "major"): "10B",
    (9, "major"): "11B",
    (4, "major"): "12B",
    (11, "major"): "1B",
    (6, "major"): "2B",
    (1, "major"): "3B",
    (8, "major"): "4B",
    (3, "major"): "5B",
    (10, "major"): "6B",
    (5, "major"): "7B",
    (9, "minor"): "8A",
    (4, "minor"): "9A",
    (11, "minor"): "10A",
    (6, "minor"): "11A",
    (1, "minor"): "12A",
    (8, "minor"): "1A",
    (3, "minor"): "2A",
    (10, "minor"): "3A",
    (5, "minor"): "4A",
    (0, "minor"): "5A",
    (7, "minor"): "6A",
    (2, "minor"): "7A",
}


@dataclass(frozen=True)
class MusicalKey:
    note_index: int
    mode: str


def parse_key_name(key_name: str | None) -> MusicalKey | None:
    parts = str(key_name or "").strip().replace("♯", "#").replace("♭", "b").split()
    if len(parts) < 2:
        return None

    note = parts[0].upper()
    mode = parts[1].lower()
    if mode not in {"major", "minor"}:
        return None

    index = NOTE_TO_INDEX.get(note)
    if index is None:
        return None
    return MusicalKey(note_index=index, mode=mode)


def display_note(note_index: int) -> str:
    # El círculo de Camelot usa bemoles en varias tonalidades; queda más natural
    # para el usuario que ver D# major o A# minor.
    return NOTE_ORDER_FLAT[int(note_index) % 12]


def display_key_from_shift(base_key: MusicalKey | None, semitones: float) -> str:
    if not base_key:
        value = int(round(semitones))
        return "0" if value == 0 else f"{value:+d} st"
    shifted_index = (base_key.note_index + int(round(semitones))) % 12
    suffix = "m" if base_key.mode == "minor" else ""
    return f"{display_note(shifted_index)}{suffix}"


def camelot_from_shift(base_key: MusicalKey | None, semitones: float) -> str:
    if not base_key:
        return "--"
    shifted_index = (base_key.note_index + int(round(semitones))) % 12
    return CAMELot_BY_INDEX_MODE.get((shifted_index, base_key.mode), "--")
