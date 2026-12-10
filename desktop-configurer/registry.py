"""Central vocabulary and parameter validation for portable semantic actions."""

from dataclasses import dataclass
from typing import Any

from jsonschema import Draft202012Validator


@dataclass(frozen=True)
class ActionSpec:
    name: str
    required_parameters: frozenset[str] = frozenset()
    optional_parameters: frozenset[str] = frozenset()

    def validate(self, parameters: dict[str, Any]) -> list[str]:
        errors: list[str] = []
        missing = self.required_parameters - parameters.keys()
        unknown = parameters.keys() - self.required_parameters - self.optional_parameters
        if missing:
            errors.append(f"missing parameters: {', '.join(sorted(missing))}")
        if unknown:
            errors.append(f"unknown parameters: {', '.join(sorted(unknown))}")
        return errors


CORE_ACTIONS: dict[str, ActionSpec] = {
    "window.maximize": ActionSpec("window.maximize"),
    "window.minimize": ActionSpec("window.minimize"),
    "window.restore": ActionSpec("window.restore"),
    "window.close": ActionSpec("window.close"),
    "window.tile_left": ActionSpec("window.tile_left"),
    "window.tile_right": ActionSpec("window.tile_right"),
    "window.tile_top": ActionSpec("window.tile_top"),
    "window.tile_bottom": ActionSpec("window.tile_bottom"),
    "system.lock": ActionSpec("system.lock"),
    "screenshot.capture": ActionSpec("screenshot.capture"),
    "window.move_next_screen": ActionSpec("window.move_next_screen"),
    "window.move_previous_screen": ActionSpec("window.move_previous_screen"),
    "desktop.show": ActionSpec("desktop.show"),
    "overview.toggle": ActionSpec("overview.toggle"),
    "workspace.next": ActionSpec("workspace.next"),
    "workspace.previous": ActionSpec("workspace.previous"),
    "application.launch": ActionSpec("application.launch", frozenset({"application"})),
    "application.launch_or_focus": ActionSpec("application.launch_or_focus", frozenset({"application"})),
}


@dataclass(frozen=True)
class SettingSpec:
    name: str
    schema: dict[str, Any]  # JSON Schema fragment for the value

    def validate(self, value: Any) -> list[str]:
        return [e.message for e in Draft202012Validator(self.schema).iter_errors(value)]


CORE_SETTINGS: dict[str, SettingSpec] = {
    "appearance.color_scheme": SettingSpec("appearance.color_scheme", {"enum": ["light", "dark"]}),
    "input.key_repeat_delay_ms": SettingSpec("input.key_repeat_delay_ms", {"type": "integer", "minimum": 0}),
}
