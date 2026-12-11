"""Canonical logical keyboard notation used by desktop-config."""

from dataclasses import dataclass
import re

MODIFIERS = {"CTRL", "ALT", "SHIFT", "SUPER"}
NAMED_KEYS = {
    "UP", "DOWN", "LEFT", "RIGHT", "HOME", "END", "PAGE_UP", "PAGE_DOWN",
    "INSERT", "DELETE", "BACKSPACE", "TAB", "ENTER", "ESC", "SPACE",
    "PRINT", "PAUSE", "MENU", "CAPS_LOCK", "NUM_LOCK", "SCROLL_LOCK",
    "KP_0", "KP_1", "KP_2", "KP_3", "KP_4", "KP_5", "KP_6", "KP_7",
    "KP_8", "KP_9", "KP_ADD", "KP_SUBTRACT", "KP_MULTIPLY", "KP_DIVIDE",
    "KP_ENTER", "KP_DECIMAL",
    "MINUS", "EQUAL", "COMMA", "PERIOD", "SLASH", "BACKSLASH", "SEMICOLON",
    "APOSTROPHE", "GRAVE", "BRACKET_LEFT", "BRACKET_RIGHT",
    "VOLUME_UP", "VOLUME_DOWN", "MUTE", "PLAY_PAUSE", "NEXT_TRACK", "PREV_TRACK",
    "BRIGHTNESS_UP", "BRIGHTNESS_DOWN",
}


@dataclass(frozen=True)
class KeyCombination:
    modifiers: tuple[str, ...]
    key: str

    def __str__(self) -> str:
        return "+".join((*self.modifiers, self.key))


def parse_key(value: str) -> KeyCombination:
    if not isinstance(value, str) or not value:
        raise ValueError("key combination must be a non-empty string")
    parts = value.upper().split("+")
    if any(not p for p in parts):
        raise ValueError(f"invalid key combination: {value!r}")
    if len(parts) != len(set(parts)):
        raise ValueError(f"duplicate component in key combination: {value!r}")

    modifiers = [p for p in parts if p in MODIFIERS]
    keys = [p for p in parts if p not in MODIFIERS]
    if len(keys) != 1:
        raise ValueError(f"expected exactly one non-modifier key: {value!r}")

    key = keys[0]
    valid = (
        key in NAMED_KEYS
        or re.fullmatch(r"[A-Z]", key)
        or re.fullmatch(r"[0-9]", key)
        or re.fullmatch(r"F([1-9]|1[0-9]|2[0-4])", key)
    )
    if not valid:
        raise ValueError(f"unknown logical key {key!r} in {value!r}")

    ordered_modifiers = tuple(m for m in ("CTRL", "ALT", "SHIFT", "SUPER") if m in modifiers)
    return KeyCombination(ordered_modifiers, key)
