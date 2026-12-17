"""KDE Plasma backend.

Slots are entries of KDE rc files, written with kwriteconfig, and generated
launcher .desktop files. Slot names: `<rcfile>:[<section>] <key>` and
`file:<path>`.

* Native actions: kglobalshortcutsrc, `Action=<keys>,<default>,<friendly>`;
  several keys for one action are tab-separated.
* Launch actions: a generated desktop-config-<key>.desktop plus a
  `[services][<id>.desktop] _launch=<keys>` entry.
"""

import logging
import os
from collections.abc import Mapping, Sequence
from functools import partial
from pathlib import Path
from typing import Any

from ..backend import BACKENDS, Binding, Plan
from ..keys import KeyCombination, is_plain
from ._common import (
	MARKER,
	first_tool,
	plan_pactl,
	read_file,
	run,
	write_file,
)

log = logging.getLogger(__name__)

SHORTCUTS_RC = "kglobalshortcutsrc"
INPUT_RC = "kcminputrc"

# semantic action -> (kglobalshortcutsrc section, action name)
NATIVE = {
	"window.maximize": ("kwin", "Window Maximize"),
	"window.minimize": ("kwin", "Window Minimize"),
	"window.close": ("kwin", "Window Close"),
	"window.fullscreen": ("kwin", "Window Fullscreen"),
	"window.keep_above": ("kwin", "Window Above Other Windows"),
	"window.tile_left": ("kwin", "Window Quick Tile Left"),
	"window.tile_right": ("kwin", "Window Quick Tile Right"),
	"window.tile_top": ("kwin", "Window Quick Tile Top"),
	"window.tile_bottom": ("kwin", "Window Quick Tile Bottom"),
	"window.move_next_screen": ("kwin", "Window to Next Screen"),
	"window.move_previous_screen": ("kwin", "Window to Previous Screen"),
	"window.move_next_workspace": ("kwin", "Window to Next Desktop"),
	"window.move_previous_workspace": ("kwin", "Window to Previous Desktop"),
	"desktop.show": ("kwin", "Show Desktop"),
	"overview.toggle": ("kwin", "Overview"),
	"workspace.next": ("kwin", "Switch One Desktop to the Right"),
	"workspace.previous": ("kwin", "Switch One Desktop to the Left"),
	"system.lock": ("ksmserver", "Lock Session"),
	"screenshot.region": (
		"org.kde.spectacle.desktop",
		"RectangularRegionScreenShot",
	),
}

SETTINGS = {
	"appearance.color_scheme",
	"display.resolution",
	"input.key_repeat_delay_ms",
	"input.key_repeat_rate_hz",
	"sound.output_volume_percent",
	"sound.output_muted",
}

_MODIFIERS = {"CTRL": "Ctrl", "ALT": "Alt", "SHIFT": "Shift", "SUPER": "Meta"}
# Logical key -> Qt name. Keys missing here (keypad, comma) are unsupported.
_KEYS = {
	"UP": "Up",
	"DOWN": "Down",
	"LEFT": "Left",
	"RIGHT": "Right",
	"HOME": "Home",
	"END": "End",
	"PAGE_UP": "PgUp",
	"PAGE_DOWN": "PgDown",
	"INSERT": "Ins",
	"DELETE": "Del",
	"BACKSPACE": "Backspace",
	"TAB": "Tab",
	"ENTER": "Return",
	"ESC": "Esc",
	"SPACE": "Space",
	"PRINT": "Print",
	"PAUSE": "Pause",
	"MENU": "Menu",
	"CAPS_LOCK": "CapsLock",
	"NUM_LOCK": "NumLock",
	"SCROLL_LOCK": "ScrollLock",
	"MINUS": "-",
	"EQUAL": "=",
	"PERIOD": ".",
	"SLASH": "/",
	"BACKSLASH": "\\",
	"SEMICOLON": ";",
	"APOSTROPHE": "'",
	"GRAVE": "`",
	"BRACKET_LEFT": "[",
	"BRACKET_RIGHT": "]",
	"VOLUME_UP": "Volume Up",
	"VOLUME_DOWN": "Volume Down",
	"MUTE": "Volume Mute",
	"PLAY_PAUSE": "Media Play",
	"NEXT_TRACK": "Media Next",
	"PREV_TRACK": "Media Previous",
	"BRIGHTNESS_UP": "Monitor Brightness Up",
	"BRIGHTNESS_DOWN": "Monitor Brightness Down",
}


def to_kde_keys(combo: KeyCombination) -> str:
	key = _KEYS.get(combo.key) or (combo.key if is_plain(combo.key) else None)
	if key is None:
		raise ValueError(f"key {combo.key} has no KDE equivalent")
	return "+".join([*(_MODIFIERS[m] for m in combo.modifiers), key])


def _exec_quote(arg: str) -> str:
	"""Quote one argument for a .desktop Exec line."""
	arg = arg.replace("%", "%%")
	if not any(c in arg for c in " \t\n\"'\\><~|&;$*?#()`"):
		return arg
	return '"' + "".join("\\" + c if c in '"`$\\' else c for c in arg) + '"'


def _parse_rc(path: Path) -> dict[tuple[str, str], str]:
	entries: dict[tuple[str, str], str] = {}
	section = ""
	text = read_file(path) or ""
	for line in text.splitlines():
		line = line.strip()
		if not line or line[0] in "#;":
			continue
		if line.startswith("[") and line.endswith("]"):
			section = line[1:-1]
		elif "=" in line:
			name, value = line.split("=", 1)
			entries[(section, name.strip())] = value.strip()
	return entries


def _slot(rcfile: str, section: str, key: str) -> str:
	return f"{rcfile}:[{section}] {key}"


def _split_slot(slot: str) -> tuple[str, str, str]:
	rcfile, _, rest = slot.partition(":")
	section, _, key = rest[1:].partition("] ")
	return rcfile, section, key


def _xset_repeat(delay: int | None, rate: int | None) -> None:
	import re

	current = run("xset", "q")
	match = re.search(
		r"auto repeat delay:\s*(\d+)\s+repeat rate:\s*(\d+)", current
	)
	old_delay, old_rate = (
		(int(match.group(1)), int(match.group(2))) if match else (500, 30)
	)
	run(
		"xset",
		"r",
		"rate",
		str(old_delay if delay is None else delay),
		str(old_rate if rate is None else rate),
	)


class KdeBackend:
	name = "kde"
	capabilities = frozenset({*NATIVE, "application.launch", *SETTINGS})

	def __init__(self) -> None:
		data_home = Path(
			os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share"
		)
		self._config_home = Path(
			os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"
		)
		self._apps_dir = data_home / "applications"
		self._shortcuts_changed = False
		self._launchers_changed = False

	# -- planning ---------------------------------------------------------

	def plan(
		self, shortcuts: Sequence[Binding], settings: Mapping[str, Any]
	) -> Plan:
		plan = Plan()
		rc = _parse_rc(self._config_home / SHORTCUTS_RC)

		# 1. What each action entry should hold: all of its keys.
		targets: dict[tuple[str, str], list[str]] = {}
		for binding in shortcuts:
			try:
				keys = to_kde_keys(binding.key)
			except ValueError as exc:
				plan.skip(binding.id, str(exc))
				continue
			if binding.action in NATIVE:
				targets.setdefault(NATIVE[binding.action], []).append(keys)
			else:
				desktop_id = f"desktop-config-{binding.key.slug}.desktop"
				targets[(f"services][{desktop_id}", "_launch")] = [keys]
				plan.slots[f"file:{self._apps_dir / desktop_id}"] = (
					self._launcher(binding)
				)
		for (section, name), keys in targets.items():
			value = "\t".join(keys)
			if not section.startswith("services]["):
				# Keep the entry's own default and display name.
				rest = rc.get((section, name), "").partition(",")[2]
				value += "," + (rest or f"none,{name}")
			plan.slots[_slot(SHORTCUTS_RC, section, name)] = value

		# 2. The configuration wins: take our keys away from other actions.
		taken = {k.casefold() for keys in targets.values() for k in keys}
		for (section, name), old in rc.items():
			if (section, name) in targets or section.startswith(
				"services][desktop-config-"
			):
				continue
			active, comma, rest = old.partition(",")
			held = active.split("\t")
			kept = [k for k in held if k.casefold() not in taken]
			if len(kept) != len(held):
				plan.slots[_slot(SHORTCUTS_RC, section, name)] = (
					("\t".join(kept) or "none") + comma + rest
				)

		self._plan_settings(plan, settings)
		return plan

	def _plan_settings(self, plan: Plan, settings: Mapping[str, Any]) -> None:
		color_scheme = settings.get("appearance.color_scheme")
		if color_scheme is not None:
			name = "BreezeLight" if color_scheme == "light" else "BreezeDark"
			plan.slots[_slot("kdeglobals", "General", "ColorScheme")] = name

		delay = settings.get("input.key_repeat_delay_ms")
		rate = settings.get("input.key_repeat_rate_hz")
		if delay is not None:
			plan.slots[_slot(INPUT_RC, "Keyboard", "RepeatDelay")] = str(delay)
		if rate is not None:
			plan.slots[_slot(INPUT_RC, "Keyboard", "RepeatRate")] = str(rate)
		if (delay is not None or rate is not None) and (
			os.environ.get("XDG_SESSION_TYPE", "x11").lower() == "x11"
		):
			# kcminputrc is the persistent source; this makes it live now.
			plan.steps.append(
				(
					"apply key repeat to the running X11 session",
					partial(_xset_repeat, delay, rate),
				)
			)

		mode = settings.get("display.resolution")
		if mode is not None:
			output = mode.get("device_name")
			if not output:
				plan.skip(
					"display.resolution", "KDE needs device_name (e.g. DP-1)"
				)
			else:
				spec = f"{mode['width']}x{mode['height']}"
				if mode.get("refresh_rate_hz") is not None:
					spec += f"@{mode['refresh_rate_hz']:g}"
				plan.steps.append(
					(
						f"set {output} to {spec}",
						lambda: run(
							"kscreen-doctor", f"output.{output}.mode.{spec}"
						),
					)
				)
		plan_pactl(plan, settings)

	@staticmethod
	def _launcher(binding: Binding) -> str:
		return (
			f"[Desktop Entry]\n# {MARKER}\nType=Application\nNoDisplay=true\n"
			f"Name={binding.description or binding.id}\n"
			f"Exec={' '.join(map(_exec_quote, binding.argv))}\n"
		)

	# -- storage ----------------------------------------------------------

	def read(self, slot: str) -> str | None:
		if slot.startswith("file:"):
			return read_file(slot[5:])
		rcfile, section, key = _split_slot(slot)
		return _parse_rc(self._config_home / rcfile).get((section, key))

	def write(self, slot: str, value: str | None) -> None:
		if slot.startswith("file:"):
			write_file(slot[5:], value)
			self._launchers_changed = True
			return
		rcfile, section, key = _split_slot(slot)
		groups = [a for g in section.split("][") for a in ("--group", g)]
		command = [
			first_tool("kwriteconfig6", "kwriteconfig5"),
			"--file",
			rcfile,
			*groups,
			"--key",
			key,
		]
		run(*command, *(["--delete"] if value is None else [value]))
		self._shortcuts_changed |= rcfile == SHORTCUTS_RC

	def commit(self) -> list[str]:
		warnings = []
		if self._launchers_changed:
			try:
				run(first_tool("kbuildsycoca6", "kbuildsycoca5"))
			except RuntimeError as exc:
				warnings.append(f"kde: could not refresh the app cache: {exc}")
		if self._shortcuts_changed:
			try:
				run(
					"systemctl",
					"--user",
					"restart",
					"plasma-kglobalaccel.service",
				)
			except RuntimeError as exc:
				warnings.append(
					"kde: could not restart the shortcut daemon; log out and "
					f"in for shortcut changes to take effect ({exc})"
				)
		return warnings


BACKENDS["kde"] = KdeBackend
