"""Apply a configuration through a backend.

Policy, in one place:

* Unsupported items are skipped with a warning, never an error.
* The configuration wins: a slot is overwritten even if something else
  (including a foreign shortcut on the same key) holds it.
* Before overwriting, the original value is recorded in a ledger. A slot the
  configuration no longer asks for is restored, but only if it still holds
  exactly what we wrote; otherwise it is left alone.
"""

import json
import os
from pathlib import Path
from typing import Any

from .backend import ApplyReport, Binding, DesktopBackend
from .model import Configuration


def state_dir() -> Path:
	if os.name == "nt":
		base = Path(
			os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local"
		)
	else:
		base = Path(
			os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"
		)
	return base / "desktop-config"


def _short(value: Any, limit: int = 60) -> str:
	text = repr(value)
	return text if len(text) <= limit else text[: limit - 3] + "..."


def _save(path: Path, ledger: dict) -> None:
	path.parent.mkdir(parents=True, exist_ok=True)
	temporary = path.with_suffix(".tmp")
	temporary.write_bytes(
		(json.dumps(ledger, indent=2) + "\n").encode("utf-8")
	)
	temporary.replace(path)


def apply_configuration(
	config: Configuration,
	backend: DesktopBackend,
	dry_run: bool = False,
	ledger_path: Path | None = None,
) -> ApplyReport:
	report = ApplyReport()
	ledger_path = ledger_path or state_dir() / f"{backend.name}.ledger.json"

	def skip(item: str, reason: str) -> None:
		report.skipped.append(item)
		report.warnings.append(f"{backend.name}: {item!r} skipped: {reason}")

	bindings: list[Binding] = []
	for shortcut in config.shortcuts:
		name = str(shortcut.key)
		if shortcut.action not in backend.capabilities:
			skip(name, f"{shortcut.action} is not supported")
			continue
		argv: tuple[str, ...] = ()
		if shortcut.action == "application.launch":
			app = shortcut.parameters["application"]
			command = config.launchers[app].get(backend.name)
			if not command:
				skip(name, f"application {app!r} has no launch command")
				continue
			argv = (*command, *shortcut.parameters.get("arguments", ()))
		bindings.append(
			Binding(shortcut.key, shortcut.action, argv, shortcut.description)
		)

	settings = {}
	for key, value in config.settings.items():
		if key in backend.capabilities and key == "taskbar.pinned":
			pins = []
			for app in value:
				ids = config.pins.get(app, {}).get(backend.name)
				if ids:
					pins.append(list(ids))
				else:
					skip(f"{key}:{app}", "application has no pin identifier")
			settings[key] = pins
		elif key in backend.capabilities:
			settings[key] = value
		else:
			skip(key, "setting is not supported")

	try:
		plan = backend.plan(bindings, settings)
		ledger: dict[str, dict] = (
			json.loads(ledger_path.read_text(encoding="utf-8"))
			if ledger_path.exists()
			else {}
		)
	except Exception as exc:
		report.errors.append(f"{backend.name}: planning failed: {exc}")
		return report
	for item, reason in plan.skipped.items():
		skip(item, reason)

	# Restore slots we own that the configuration no longer mentions.
	stale = [
		s
		for s in ledger
		if s not in plan.slots and not s.endswith(tuple(plan.retain))
	]
	for slot in stale:
		entry = ledger[slot]
		try:
			if backend.read(slot) != entry["applied"]:
				report.warnings.append(
					f"{slot}: modified since it was applied; left untouched"
				)
				if not dry_run:
					del ledger[slot]
					_save(ledger_path, ledger)
			elif dry_run:
				report.planned.append(f"restore {slot}")
				continue
			else:
				backend.write(slot, entry["original"])
				report.applied.append(f"restore {slot}")
			if not dry_run:
				del ledger[slot]
				_save(ledger_path, ledger)
		except Exception as exc:
			report.warnings.append(
				f"{backend.name}: could not restore {slot}: {exc}"
			)

	for slot, value in plan.slots.items():
		try:
			current = backend.read(slot)
			if current == value:
				continue
			if dry_run:
				report.planned.append(
					f"{slot}: {_short(current)} -> {_short(value)}"
				)
				continue
			entry = ledger.get(slot)
			original = entry["original"] if entry else current
			backend.write(slot, value)
			ledger[slot] = {"original": original, "applied": value}
			_save(ledger_path, ledger)
			report.applied.append(slot)
		except Exception as exc:
			report.skipped.append(slot)
			report.warnings.append(
				f"{backend.name}: {slot} could not be applied: {exc}"
			)

	for label, run in plan.steps:
		if dry_run:
			report.planned.append(label)
			continue
		try:
			run()
			report.applied.append(label)
		except Exception as exc:
			report.skipped.append(label)
			report.warnings.append(
				f"{backend.name}: {label} could not be applied: {exc}"
			)

	if not dry_run:
		try:
			report.warnings.extend(backend.commit())
		except Exception as exc:
			report.warnings.append(f"{backend.name}: commit failed: {exc}")
	return report
