"""Load and validate a desktop-config JSON document."""

import json
from functools import cache
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from .keys import parse_key
from .model import Action, DesktopConfiguration, Setting, Shortcut
from .registry import CORE_ACTIONS, CORE_SETTINGS

SCHEMA_PATH = Path(__file__).resolve().parent / "schemas" / "config.schema.json"


class ConfigurationError(ValueError):
    pass


@cache
def _validator() -> Draft202012Validator:
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def _schema_errors(data: Any) -> list[str]:
    errors = sorted(_validator().iter_errors(data), key=lambda e: list(map(str, e.absolute_path)))
    return [f"{'.'.join(map(str, e.absolute_path)) or '<root>'}: {e.message}" for e in errors]


def validate_data(data: Any) -> list[str]:
    errors = _schema_errors(data)
    if errors:
        return errors

    applications = data["applications"]
    actions = data["actions"]

    for action_id, action in actions.items():
        action_type = action["type"]
        if action_type == "semantic":
            name = action["name"]
            spec = CORE_ACTIONS.get(name)
            if spec is None:
                errors.append(f"actions.{action_id}: unknown core semantic action {name!r}; use a registered extension action for backend-specific operations")
                continue
            parameters = action.get("parameters", {})
            for problem in spec.validate(parameters):
                errors.append(f"actions.{action_id}: {problem}")
            app_ref = parameters.get("application")
            if app_ref is not None and app_ref not in applications:
                errors.append(f"actions.{action_id}: unknown application reference {app_ref!r}")
        elif action_type == "command":
            if action["application"] not in applications:
                errors.append(f"actions.{action_id}: unknown application reference {action['application']!r}")
        # Extension actions are intentionally validated by their owning backend.

    seen_ids: set[str] = set()
    seen_keys: set[str] = set()
    for i, binding in enumerate(data["shortcuts"]):
        path = f"shortcuts[{i}]"
        if binding["id"] in seen_ids:
            errors.append(f"{path}: duplicate shortcut id {binding['id']!r}")
        seen_ids.add(binding["id"])
        if binding["action"] not in actions:
            errors.append(f"{path}: unknown action reference {binding['action']!r}")
        try:
            normalized = str(parse_key(binding["key"]))
            if binding.get("enabled", True):  # disabled shortcuts may share a key
                if normalized in seen_keys:
                    errors.append(f"{path}: duplicate key combination {normalized!r}")
                seen_keys.add(normalized)
        except ValueError as exc:
            errors.append(f"{path}.key: {exc}")

    seen_setting_ids: set[str] = set()
    for i, setting in enumerate(data.get("settings", [])):
        if setting["id"] in seen_setting_ids:
            errors.append(f"settings[{i}]: duplicate setting id {setting['id']!r}")
        seen_setting_ids.add(setting["id"])
        spec = CORE_SETTINGS.get(setting["key"])
        if spec is None:
            errors.append(f"settings[{i}]: unknown setting key {setting['key']!r}")
        else:
            errors.extend(f"settings[{i}]: {problem}" for problem in spec.validate(setting["value"]))

    return errors


def from_data(data: dict[str, Any]) -> DesktopConfiguration:
    errors = validate_data(data)
    if errors:
        raise ConfigurationError("Invalid desktop configuration:\n- " + "\n- ".join(errors))

    actions: dict[str, Action] = {}
    for action_id, raw in data["actions"].items():
        actions[action_id] = Action(
            id=action_id,
            type=raw["type"],
            name=raw.get("name"),
            application=raw.get("application"),
            parameters=raw.get("parameters", {}),
            arguments=tuple(raw.get("arguments", [])),
        )

    shortcuts = tuple(
        Shortcut(
            id=item["id"],
            key=parse_key(item["key"]),
            action=item["action"],
            enabled=item.get("enabled", True),
            description=item.get("description"),
        )
        for item in data["shortcuts"]
    )
    settings = tuple(
        Setting(
            id=item["id"],
            key=item["key"],
            value=item["value"],
            enabled=item.get("enabled", True),
            description=item.get("description"),
        )
        for item in data.get("settings", [])
    )
    return DesktopConfiguration(
        schema_version=data["schema_version"],
        applications=data["applications"],
        actions=actions,
        shortcuts=shortcuts,
        settings=settings,
    )


def load(path: str | Path) -> DesktopConfiguration:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ConfigurationError(str(exc)) from exc
    if not isinstance(data, dict):
        raise ConfigurationError("Configuration root must be a JSON object")
    return from_data(data)
