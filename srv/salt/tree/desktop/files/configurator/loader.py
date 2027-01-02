"""Load, merge and validate desktop-config JSON documents.

A configuration is one unified document plus, optionally, a per-backend
overlay. Documents are folded in order; later ones override earlier ones by
shortcut key, setting key and application id, and `null` removes an entry.
"""

import json
from functools import cache
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from .keys import parse_key
from .model import Configuration, Shortcut
from .registry import ACTIONS, BACKEND_NAMES, SETTINGS

SCHEMA_PATH = (
	Path(__file__).resolve().parent / "schemas" / "config.schema.json"
)


class ConfigurationError(ValueError):
	pass


@cache
def _validator() -> Draft202012Validator:
	schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
	Draft202012Validator.check_schema(schema)
	return Draft202012Validator(schema)


def _problems(schema: Any, value: Any) -> list[str]:
	return [e.message for e in Draft202012Validator(schema).iter_errors(value)]


def _schema_errors(label: str, data: Any) -> list[str]:
	errors = sorted(
		_validator().iter_errors(data),
		key=lambda e: list(map(str, e.absolute_path)),
	)
	return [
		f"{label}: {'.'.join(map(str, e.absolute_path)) or '<root>'}: "
		f"{e.message}"
		for e in errors
	]


def from_documents(documents: list[tuple[str, Any]]) -> Configuration:
	"""Merge (label, parsed JSON) documents, validate, build the model."""
	errors: list[str] = []
	launchers: dict[str, dict[str, tuple[str, ...]]] = {}
	shortcuts: dict[str, dict] = {}
	hotkeys: dict[str, dict | None] = {}
	pins: dict[str, dict[str, tuple[str, ...]]] = {}
	settings: dict[str, Any] = {}

	for label, data in documents:
		found = _schema_errors(label, data)
		errors += found
		if found:
			continue
		for app, spec in data.get("applications", {}).items():
			commands = launchers.setdefault(app, {})
			for backend, argv in spec.get("launch", {}).items():
				if backend not in BACKEND_NAMES:
					errors.append(
						f"{label}: applications.{app}.launch: unknown "
						f"backend {backend!r} (known: "
						f"{', '.join(BACKEND_NAMES)})"
					)
				commands[backend] = tuple(argv)
			for backend, ids in spec.get("pin", {}).items():
				if backend not in BACKEND_NAMES:
					errors.append(
						f"{label}: applications.{app}.pin: unknown "
						f"backend {backend!r}"
					)
				pins.setdefault(app, {})[backend] = tuple(ids)
		for name, item in data.get("hotkeys", {}).items():
			hotkeys[name] = item
		seen: set[str] = set()
		for i, item in enumerate(data.get("shortcuts", [])):
			try:
				key = str(parse_key(item["key"]))
			except ValueError as exc:
				errors.append(f"{label}: shortcuts[{i}].key: {exc}")
				continue
			if key in seen:
				errors.append(f"{label}: duplicate shortcut key {key}")
			seen.add(key)
			shortcuts[key] = item
			for name, named in list(hotkeys.items()):
				if named and named["key"].upper() == item["key"].upper():
					if name not in data.get("hotkeys", {}):
						del hotkeys[name]
		settings.update(data.get("settings", {}))

	# Resolve the named hotkey map after all overlays have been merged.
	seen_hotkey_keys: set[str] = set()
	for name, item in hotkeys.items():
		if item is None:
			continue
		try:
			key = str(parse_key(item["key"]))
		except ValueError as exc:
			errors.append(f"hotkey {name!r}.key: {exc}")
			continue
		if key in seen_hotkey_keys:
			errors.append(f"duplicate physical hotkey {key} in named hotkeys")
		seen_hotkey_keys.add(key)
		shortcuts[key] = {**item, "_hotkey_id": name}

	# Entries that an overlay set to null are removed.
	shortcuts = {k: v for k, v in shortcuts.items() if v["action"] is not None}
	settings = {k: v for k, v in settings.items() if v is not None}

	for key, item in shortcuts.items():
		action = item["action"]
		parameters = item.get("parameters", {})
		if action not in ACTIONS:
			errors.append(f"shortcut {key}: unknown action {action!r}")
			continue
		errors += [
			f"shortcut {key}: {p}"
			for p in _problems(ACTIONS[action], parameters)
		]
		app = parameters.get("application")
		if app is not None and app not in launchers:
			errors.append(f"shortcut {key}: unknown application {app!r}")
	for key, value in settings.items():
		if key not in SETTINGS:
			errors.append(f"setting {key!r}: unknown setting")
		else:
			errors += [
				f"setting {key}: {p}" for p in _problems(SETTINGS[key], value)
			]

	for app in settings.get("taskbar.pinned", []) if not errors else []:
		if app not in launchers:
			errors.append(f"taskbar.pinned: unknown application {app!r}")

	if errors:
		raise ConfigurationError(
			"Invalid desktop configuration:\n- " + "\n- ".join(errors)
		)

	return Configuration(
		launchers=launchers,
		shortcuts=tuple(
			Shortcut(
				key=parse_key(key),
				action=item["action"],
				parameters=item.get("parameters", {}),
				description=item.get("description"),
				name=item.get("_hotkey_id"),
			)
			for key, item in shortcuts.items()
		),
		settings=settings,
		pins=pins,
	)


def load(*paths: str | Path) -> Configuration:
	"""Load documents in order (unified file first, overlay after)."""
	documents = []
	for path in paths:
		try:
			data = json.loads(Path(path).read_text(encoding="utf-8"))
		except (OSError, json.JSONDecodeError) as exc:
			raise ConfigurationError(f"{path}: {exc}") from exc
		documents.append((Path(path).name, data))
	return from_documents(documents)
