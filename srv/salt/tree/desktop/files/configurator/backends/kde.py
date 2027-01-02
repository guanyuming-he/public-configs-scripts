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
import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from ..backend import BACKENDS, Binding, Plan
from ..keys import KeyCombination, is_plain
from ._common import (
	MARKER,
	first_tool,
	plan_pactl,
	plan_xinput,
	plan_x11_display_controls,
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
	"window.maximize_horizontal": ("kwin", "Window Maximize Horizontal"),
	"window.maximize_vertical": ("kwin", "Window Maximize Vertical"),
	"window.raise": ("kwin", "Window Raise"),
	"window.lower": ("kwin", "Window Lower"),
	"window.shade": ("kwin", "Window Shade"),
	"window.stick": ("kwin", "Window On All Desktops"),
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
	"display.scale_percent",
	"mouse.acceleration_enabled",
	"touchpad.natural_scrolling",
	"automount.removable_media",
	"input.key_repeat_delay_ms",
	"input.key_repeat_rate_hz",
	"input.numlock_on_login",
	"mouse.double_click_interval_ms",
	"appearance.cursor_size",
	"appearance.cursor_theme",
	"appearance.font_antialiasing",
	"kde.cursor_shake_enlargement",
	"sound.output_volume_percent",
	"sound.output_muted",
	"display.brightness_percent",
	"display.orientation",
	"touchpad.tap_to_click",
	"notifications.do_not_disturb",
	"file_manager.show_hidden",
	"file_manager.confirm_delete",
	"file_manager.single_click",
	"window_manager.focus_policy",
	"workspaces.count",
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


_ESCAPES = {"s": " ", "t": "\t", "n": "\n", "r": "\r", "\\": "\\"}


def _unescape(value: str) -> str:
	"""Undo KConfig's on-disk escapes; kwriteconfig applies them again."""
	return re.sub(
		r"\\([stnr\\])", lambda match: _ESCAPES[match.group(1)], value
	)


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
			entries[(section, name.strip())] = _unescape(value.strip())
	return entries


def _slot(rcfile: str, section: str, key: str) -> str:
	return f"{rcfile}:[{section}] {key}"


def _split_slot(slot: str) -> tuple[str, str, str]:
	rcfile, _, rest = slot.partition(":")
	section, _, key = rest[1:].partition("] ")
	return rcfile, section, key


def _read_xset_repeat() -> tuple[int, int]:
	current = run("xset", "q")
	match = re.search(
		r"auto repeat delay:\s*(\d+)\s+repeat rate:\s*(\d+)",
		current,
	)
	if not match:
		raise RuntimeError("could not read keyboard repeat settings from xset")
	return int(match.group(1)), int(match.group(2))


def _write_xset_repeat(delay: int, rate: int) -> None:
	run("xset", "r", "rate", str(delay), str(rate))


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
		self._color_scheme_error = ""

	# -- planning ---------------------------------------------------------

	def plan(
		self, shortcuts: Sequence[Binding], settings: Mapping[str, Any]
	) -> Plan:
		self._shortcuts_changed = False
		self._launchers_changed = False
		self._color_scheme_error = ""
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
		numlock = settings.get("input.numlock_on_login")
		if numlock is not None:
			plan.slots[_slot(INPUT_RC, "Keyboard", "NumLock")] = (
				"1" if numlock else "0"
			)
		double_click = settings.get("mouse.double_click_interval_ms")
		if double_click is not None:
			plan.slots[_slot(INPUT_RC, "Mouse", "DoubleClickInterval")] = str(
				double_click
			)
		cursor_size = settings.get("appearance.cursor_size")
		if cursor_size is not None:
			plan.slots[_slot(INPUT_RC, "Mouse", "cursorSize")] = str(cursor_size)
		cursor_theme = settings.get("appearance.cursor_theme")
		if cursor_theme is not None:
			plan.slots[_slot(INPUT_RC, "Mouse", "cursorTheme")] = cursor_theme
		dnd = settings.get("notifications.do_not_disturb")
		if dnd is not None:
			plan.slots[_slot("plasmanotifyrc", "DoNotDisturb", "When" )] = (
				"Always" if dnd else "Never"
			)
		show_hidden = settings.get("file_manager.show_hidden")
		if show_hidden is not None:
			plan.slots[_slot("dolphinrc", "General", "ShowHiddenFiles")] = str(show_hidden).lower()
		confirm_delete = settings.get("file_manager.confirm_delete")
		if confirm_delete is not None:
			plan.slots[_slot("dolphinrc", "General", "ConfirmDelete")] = str(confirm_delete).lower()
		single_click = settings.get("file_manager.single_click")
		if single_click is not None:
			plan.slots[_slot("kdeglobals", "KDE", "SingleClick")] = str(single_click).lower()
		focus = settings.get("window_manager.focus_policy")
		if focus is not None:
			plan.slots[_slot("kwinrc", "Windows", "FocusPolicy")] = (
				"FocusFollowsMouse" if focus == "focus_follows_mouse" else "ClickToFocus"
			)
		workspace_count = settings.get("workspaces.count")
		if workspace_count is not None:
			plan.slots[_slot("kwinrc", "Desktops", "Number")] = str(workspace_count)
		shake_cursor = settings.get("kde.cursor_shake_enlargement")
		if shake_cursor is not None:
			plan.slots[_slot("kwinrc", "Plugins][shakecursor", "enabled")] = (
				"true" if shake_cursor else "false"
			)
		font_antialiasing = settings.get("appearance.font_antialiasing")
		if font_antialiasing is not None:
			plan.slots[_slot("kdeglobals", "General", "XftAntialias")] = (
				"1" if font_antialiasing else "0"
			)
		if delay is not None or rate is not None:
			if os.environ.get("XDG_SESSION_TYPE", "x11").lower() != "x11":
				plan.skip(
					"input.key_repeat.live",
					"live key repeat changes are only implemented for X11 sessions",
				)
			else:
				if delay is not None:
					plan.slots["xset:repeat-delay"] = str(delay)
				if rate is not None:
					plan.slots["xset:repeat-rate"] = str(rate)

		# Plasma Device Automounter (removable media only).
		automount = settings.get("automount.removable_media")
		if automount is not None:
			plan.slots[_slot("plasma-udisks2rc", "Automounter", "Enabled")] = (
				"true" if automount else "false"
			)
			plan.slots[_slot("plasma-udisks2rc", "Automounter", "AutomountOnLogin")] = (
				"true" if automount else "false"
			)
		plan_xinput(plan, settings)
		plan_x11_display_controls(plan, settings)

		scale = settings.get("display.scale_percent")
		if scale is not None:
			if scale != 100:
				plan.skip("display.scale_percent", "only 100% scaling is currently supported")
			else:
				try:
					outputs = run("kscreen-doctor", "-o")
				except RuntimeError as exc:
					plan.skip("display.scale_percent", f"cannot inspect outputs: {exc}")
				else:
					for ident, _name in re.findall(r"(?m)^Output: (\d+) (\S+)", outputs):
						plan.steps.append((f"set display output {_name} scaling to 100%", lambda ident=ident: run("kscreen-doctor", f"output.{ident}.scale.1")))

		mode = settings.get("display.resolution")
		if mode is not None:
			try:
				display_info = run("kscreen-doctor", "-o")
			except RuntimeError as exc:
				plan.skip("display.resolution", f"cannot inspect display modes: {exc}")
			else:
				output = mode.get("device_name")
				if not output:
					primary = re.search(r"(?m)^Output: \d+ (\S+).*?priority 1", display_info)
					output = primary.group(1) if primary else None
				if not output or output not in display_info:
					plan.skip("display.resolution", "could not identify the requested or primary display")
				else:
					output_match = re.search(rf"(?ms)^Output: \d+ {re.escape(output)}.*?(?=^Output:|\Z)", display_info)
					output_info = output_match.group(0) if output_match else ""
					pattern = rf"{mode['width']}x{mode['height']}@([0-9.]+)"
					matches = re.findall(pattern, output_info)
					requested_rate = mode.get("refresh_rate_hz")
					if requested_rate is not None:
						matches = [r for r in matches if round(float(r)) == round(requested_rate)]
					if not matches:
						plan.skip("display.resolution", f"{mode['width']}x{mode['height']} is not listed as supported by {output}")
					else:
						rate = int(float(matches[0]) + 0.5)
						spec = f"{mode['width']}x{mode['height']}@{rate}"
						plan.steps.append((
							f"set {output} to {spec}",
							lambda: run("kscreen-doctor", f"output.{output}.mode.{spec}"),
						))
		plan_pactl(plan, settings)

	@staticmethod
	def _launcher(binding: Binding) -> str:
		name = (binding.description or binding.id).replace("\\", "\\\\")
		name = name.replace("\r", " ").replace("\n", " ")
		return (
			f"[Desktop Entry]\n# {MARKER}\nType=Application\nNoDisplay=true\n"
			f"Name={name}\n"
			f"Exec={' '.join(map(_exec_quote, binding.argv))}\n"
		)

	# -- storage ----------------------------------------------------------

	def read(self, slot: str) -> str | None:
		if slot in ("xset:repeat-delay", "xset:repeat-rate"):
			delay, rate = _read_xset_repeat()
			return str(delay if slot.endswith("delay") else rate)
		if slot.startswith("file:"):
			return read_file(slot[5:])
		rcfile, section, key = _split_slot(slot)
		return _parse_rc(self._config_home / rcfile).get((section, key))

	def write(self, slot: str, value: str | None) -> None:
		if slot in ("xset:repeat-delay", "xset:repeat-rate"):
			if value is None:
				raise RuntimeError("cannot delete a running X11 repeat setting")
			try:
				target = int(value)
			except ValueError as exc:
				raise RuntimeError("invalid saved X11 repeat setting") from exc
			delay, rate = _read_xset_repeat()
			if slot.endswith("delay"):
				delay = target
			else:
				rate = target
			_write_xset_repeat(delay, rate)
			return
		if slot.startswith("file:"):
			write_file(slot[5:], value)
			self._launchers_changed = True
			return
		rcfile, section, key = _split_slot(slot)
		if rcfile == "kdeglobals" and section == "General" and key == "ColorScheme":
			# The tool writes the key itself, and does nothing if it is
			# already set, so it must run before anything else writes it.
			if value is not None:
				try:
					run("plasma-apply-colorscheme", value)
					return
				except RuntimeError as exc:
					self._color_scheme_error = str(exc)
			else:
				self._color_scheme_error = "restored to unset"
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
		if self._color_scheme_error:
			warnings.append(
				"kde: color scheme not applied live, log in again "
				f"({self._color_scheme_error})"
			)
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
					# Not "restart": that would start it in another desktop.
					"try-restart",
					"plasma-kglobalaccel.service",
				)
			except RuntimeError as exc:
				warnings.append(
					"kde: could not restart the shortcut daemon; log out and "
					f"in for shortcut changes to take effect ({exc})"
				)
		return warnings


BACKENDS["kde"] = KdeBackend
