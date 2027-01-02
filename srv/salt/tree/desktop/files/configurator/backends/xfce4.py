"""XFCE backend. Every slot is an xfconf property: `xfconf:<channel>:<prop>`.

Shortcuts live in the xfce4-keyboard-shortcuts channel under
`/<provider>/custom/<key>`, where provider is `xfwm4` (window-manager
actions) or `commands` (run a command). The `custom` layer shadows the
system `default` layer, so rebinding a default key needs no extra work. The
same key bound under the *other* provider (or spelled differently) would
fire as well, so those entries are overridden with an empty value.
"""

import os
import re
import shlex
from collections.abc import Mapping, Sequence
from typing import Any

from ..backend import BACKENDS, Binding, Plan
from ..keys import KeyCombination, is_plain
from ._common import (
	INPUT_KEYS,
	RADIO_SLOTS,
	flat_profile,
	plan_pactl,
	plan_radios,
	plan_x11_display_controls,
	read_radio,
	run,
	write_radio,
	x11_pointers,
)

CHANNEL = "xfce4-keyboard-shortcuts"

WM_ACTIONS = {
	"window.maximize": "maximize_window_key",
	"window.maximize_horizontal": "maximize_horiz_key",
	"window.maximize_vertical": "maximize_vert_key",
	"window.raise": "raise_window_key",
	"window.lower": "lower_window_key",
	"window.shade": "shade_window_key",
	"window.stick": "stick_window_key",
	"window.minimize": "hide_window_key",
	"window.close": "close_window_key",
	"window.fullscreen": "fullscreen_key",
	"window.keep_above": "above_key",
	"window.tile_left": "tile_left_key",
	"window.tile_right": "tile_right_key",
	"window.tile_top": "tile_up_key",
	"window.tile_bottom": "tile_down_key",
	"window.move_next_workspace": "move_window_next_workspace_key",
	"window.move_previous_workspace": "move_window_prev_workspace_key",
	"desktop.show": "show_desktop_key",
	"workspace.next": "next_workspace_key",
	"workspace.previous": "prev_workspace_key",
}
COMMAND_ACTIONS = {
	"system.lock": ("xflock4",),
	"screenshot.region": ("xfce4-screenshooter", "-r"),
}
SETTINGS = {
	"display.resolution",
	"display.scale_percent",
	"mouse.acceleration_enabled",
	"touchpad.natural_scrolling",
	"automount.removable_media",
	"input.key_repeat_delay_ms",
	"input.key_repeat_rate_hz",
	"mouse.double_click_interval_ms",
	"appearance.cursor_size",
	"appearance.cursor_theme",
	"appearance.font_antialiasing",
	"sound.output_volume_percent",
	"sound.output_muted",
	"notifications.do_not_disturb",
	"power.display_timeout_minutes",
	"display.brightness_percent",
	"display.orientation",
	"touchpad.tap_to_click",
	"file_manager.show_hidden",
	"file_manager.show_extensions",
	"input.numlock_on_login",
	"network.wifi_enabled",
	"network.bluetooth_enabled",
	"file_manager.single_click",
	"window_manager.focus_policy",
	"workspaces.count",
}

_MODIFIERS = {
	"CTRL": "Primary",
	"ALT": "Alt",
	"SHIFT": "Shift",
	"SUPER": "Super",
}
_KEYS = {
	"UP": "Up",
	"DOWN": "Down",
	"LEFT": "Left",
	"RIGHT": "Right",
	"HOME": "Home",
	"END": "End",
	"PAGE_UP": "Page_Up",
	"PAGE_DOWN": "Page_Down",
	"INSERT": "Insert",
	"DELETE": "Delete",
	"BACKSPACE": "BackSpace",
	"TAB": "Tab",
	"ENTER": "Return",
	"ESC": "Escape",
	"SPACE": "space",
	"PRINT": "Print",
	"PAUSE": "Pause",
	"MENU": "Menu",
	"CAPS_LOCK": "Caps_Lock",
	"NUM_LOCK": "Num_Lock",
	"SCROLL_LOCK": "Scroll_Lock",
	"MINUS": "minus",
	"EQUAL": "equal",
	"COMMA": "comma",
	"PERIOD": "period",
	"SLASH": "slash",
	"BACKSLASH": "backslash",
	"SEMICOLON": "semicolon",
	"APOSTROPHE": "apostrophe",
	"GRAVE": "grave",
	"BRACKET_LEFT": "bracketleft",
	"BRACKET_RIGHT": "bracketright",
	"KP_ADD": "KP_Add",
	"KP_SUBTRACT": "KP_Subtract",
	"KP_MULTIPLY": "KP_Multiply",
	"KP_DIVIDE": "KP_Divide",
	"KP_ENTER": "KP_Enter",
	"KP_DECIMAL": "KP_Decimal",
	**{f"KP_{n}": f"KP_{n}" for n in range(10)},
	"VOLUME_UP": "XF86AudioRaiseVolume",
	"VOLUME_DOWN": "XF86AudioLowerVolume",
	"MUTE": "XF86AudioMute",
	"PLAY_PAUSE": "XF86AudioPlay",
	"NEXT_TRACK": "XF86AudioNext",
	"PREV_TRACK": "XF86AudioPrev",
	"BRIGHTNESS_UP": "XF86MonBrightnessUp",
	"BRIGHTNESS_DOWN": "XF86MonBrightnessDown",
}
_ALIASES = {
	"control": "primary",
	"ctrl": "primary",
	"mod1": "alt",
	"mod4": "super",
}


def to_xfce_key(combo: KeyCombination) -> str:
	if combo.key in _KEYS:
		key = _KEYS[combo.key]
	elif is_plain(combo.key):
		key = combo.key.lower() if len(combo.key) == 1 else combo.key
	else:
		raise ValueError(f"key {combo.key} has no XFCE equivalent")
	return "".join(f"<{_MODIFIERS[m]}>" for m in combo.modifiers) + key


def _normalize(key: str) -> tuple[frozenset[str], str]:
	"""Spelling-independent identity of an xfconf key string."""
	modifiers = re.findall(r"<([^>]+)>", key)
	return (
		frozenset(_ALIASES.get(m.lower(), m.lower()) for m in modifiers),
		re.sub(r"<[^>]+>", "", key).lower(),
	)


def _slot(channel: str, prop: str) -> str:
	return f"xfconf:{channel}:{prop}"


def _xfconf_type(value: str) -> str:
	if value in ("true", "false"):
		return "bool"
	return "int" if re.fullmatch(r"-?\d+", value) else "string"


def _device_name(name: str) -> str:
	"""The same mangling xfsettingsd applies to XInput device names."""
	return re.sub(r"[^A-Za-z0-9_ -]", "", name).replace(" ", "_")


def _plan_pointers(plan: Plan, settings: Mapping[str, Any]) -> None:
	"""Persistent input settings in the `pointers` channel."""
	active = [k for k in INPUT_KEYS if k in settings]
	if not active:
		return
	suffixes = {
		"mouse.acceleration_enabled": (
			"/libinput_Accel_Profile_Enabled",
			"/Acceleration",
		),
		"touchpad.natural_scrolling": ("/ReverseScrolling",),
		"touchpad.tap_to_click": ("/libinput_Tapping_Enabled",),
	}
	for key in active:
		plan.retain.update(suffixes[key])
	try:
		if os.environ.get("XDG_SESSION_TYPE", "x11").lower() != "x11":
			raise RuntimeError("only X11 sessions are supported")
		devices = x11_pointers()
	except RuntimeError as exc:
		for key in active:
			plan.skip(key, f"cannot enumerate input devices: {exc}")
		return
	for key in active:
		value = settings[key]
		mouse = key.startswith("mouse.")
		if mouse and value:
			plan.skip(key, "only disabling acceleration is implemented")
			continue
		found = False
		for name, _, props, touch in devices:
			if touch == mouse or (mouse and flat_profile(props) is None):
				continue
			found = True
			base = _slot("pointers", f"/{_device_name(name)}")
			if mouse:
				plan.slots[
					base + "/Properties/libinput_Accel_Profile_Enabled"
				] = [str(v) for v in flat_profile(props)]
				plan.slots[base + "/Acceleration"] = "5"  # libinput speed 0
			elif key == "touchpad.natural_scrolling":
				plan.slots[base + "/ReverseScrolling"] = str(value).lower()
			else:
				slot = base + "/Properties/libinput_Tapping_Enabled"
				plan.slots[slot] = str(int(value))
		if not found:
			plan.skip(key, "no matching device was detected")


class Xfce4Backend:
	name = "xfce4"
	capabilities = frozenset(
		{*WM_ACTIONS, *COMMAND_ACTIONS, "application.launch", *SETTINGS}
	)

	def plan(
		self, shortcuts: Sequence[Binding], settings: Mapping[str, Any]
	) -> Plan:
		plan = Plan()
		wanted: dict[
			tuple, tuple[str, str]
		] = {}  # identity -> (provider, key)
		for binding in shortcuts:
			try:
				key = to_xfce_key(binding.key)
			except ValueError as exc:
				plan.skip(binding.id, str(exc))
				continue
			if binding.action in WM_ACTIONS:
				provider, value = "xfwm4", WM_ACTIONS[binding.action]
			else:
				command = COMMAND_ACTIONS.get(binding.action) or binding.argv
				provider, value = "commands", shlex.join(command)
			plan.slots[_slot(CHANNEL, f"/{provider}/custom/{key}")] = value
			wanted[_normalize(key)] = (provider, key)

		# Other entries on the same key would fire too: override them.
		holders = self._holders()
		if holders is None:
			plan.skip(
				"shortcut conflict scan",
				"could not enumerate existing XFCE shortcuts; "
				"conflicts may remain",
			)
			holders = []
		for path in holders:
			parts = path.split("/", 3)
			if len(parts) != 4:
				continue
			_, provider, _, key = parts
			ours = wanted.get(_normalize(key))
			if ours and ours != (provider, key):
				slot = _slot(CHANNEL, f"/{provider}/custom/{key}")
				plan.slots.setdefault(slot, "")

		self._plan_settings(plan, settings)
		return plan

	@staticmethod
	def _plan_settings(plan: Plan, settings: Mapping[str, Any]) -> None:
		def put(channel: str, prop: str, value: Any) -> None:
			if isinstance(value, bool):
				value = "true" if value else "false"
			plan.slots[_slot(channel, prop)] = str(value)

		_plan_pointers(plan, settings)
		plan_radios(plan, settings)
		if settings.get("file_manager.show_extensions") is False:
			plan.skip("file_manager.show_extensions", "cannot be hidden")
		automount = settings.get("automount.removable_media")
		if automount is not None:
			put("thunar-volman", "/automount-drives/enabled", automount)
			put("thunar-volman", "/automount-media/enabled", automount)
		scale = settings.get("display.scale_percent")
		if scale is not None:
			if scale not in (100, 200):
				plan.skip(
					"display.scale_percent", "XFCE scales by 100% or 200%"
				)
			else:
				put("xsettings", "/Gdk/WindowScalingFactor", scale // 100)
				# Plain DPI: xfsettingsd itself multiplies by 1024.
				put("xsettings", "/Xft/DPI", 96)
		for key, value in settings.items():
			if key == "notifications.do_not_disturb":
				put("xfce4-notifyd", "/do-not-disturb", value)
			elif key == "power.display_timeout_minutes":
				for supply in ("ac", "battery"):
					put(
						"xfce4-power-manager",
						f"/xfce4-power-manager/blank-on-{supply}",
						value,
					)
					put(
						"xfce4-power-manager",
						f"/xfce4-power-manager/dpms-on-{supply}-off",
						value,
					)
			elif key == "input.key_repeat_delay_ms":
				put("keyboards", "/Default/KeyRepeat/Delay", value)
			elif key == "input.key_repeat_rate_hz":
				put("keyboards", "/Default/KeyRepeat/Rate", value)
			elif key == "file_manager.show_hidden":
				put("thunar", "/last-show-hidden", value)
			elif key == "file_manager.single_click":
				put("thunar", "/misc-single-click", value)
			elif key == "window_manager.focus_policy":
				put("xfwm4", "/general/click_to_focus", value == "click")
			elif key == "input.numlock_on_login":
				put("keyboards", "/Default/Numlock", value)
				put("keyboards", "/Default/RestoreNumlock", True)
			elif key == "workspaces.count":
				put("xfwm4", "/general/workspace_count", value)
			elif key == "mouse.double_click_interval_ms":
				put("xsettings", "/Net/DoubleClickTime", value)
			elif key == "appearance.cursor_size":
				put("xsettings", "/Gtk/CursorThemeSize", value)
			elif key == "appearance.cursor_theme":
				put("xsettings", "/Gtk/CursorThemeName", value)
			elif key == "appearance.font_antialiasing":
				put("xsettings", "/Xft/Antialias", int(value))
			elif key == "display.resolution":
				if os.environ.get("XDG_SESSION_TYPE", "x11").lower() != "x11":
					plan.skip(
						key, "xrandr display changes are only supported on X11"
					)
					continue
				output = value.get("device_name")
				try:
					listing = run("xrandr", "--query")
				except RuntimeError as exc:
					plan.skip(key, f"cannot inspect display modes: {exc}")
					continue
				if not output:
					primary = re.search(
						r"(?m)^(\S+) connected primary", listing
					)
					output = primary.group(1) if primary else None
				if not output:
					plan.skip(
						key,
						"could not identify the requested or primary display",
					)
					continue
				spec = f"{value['width']}x{value['height']}"
				section = re.search(
					rf"(?ms)^{re.escape(output)}\s+.*?(?=^\S|\Z)", listing
				)
				if not section or not re.search(
					rf"(?m)^\s+{re.escape(spec)}(?:\s|$)", section.group(0)
				):
					plan.skip(key, f"{spec} is not supported by {output}")
					continue
				argv = ["xrandr", "--output", output, "--mode", spec]
				if value.get("refresh_rate_hz") is not None:
					argv += ["--rate", f"{value['refresh_rate_hz']:g}"]
				plan.steps.append(
					(f"set {output} to {spec}", lambda argv=argv: run(*argv))
				)
		plan_x11_display_controls(plan, settings)
		plan_pactl(plan, settings)

	# -- storage ----------------------------------------------------------

	@staticmethod
	def _holders() -> list[str] | None:
		"""Every property path, or None when enumeration was unavailable."""
		try:
			listing = run("xfconf-query", "-c", CHANNEL, "-lv")
		except RuntimeError:
			return None
		return [
			parts[0]
			for line in listing.splitlines()
			if (parts := line.split(None, 1)) and parts[0].startswith("/")
		]

	def read(self, slot: str) -> Any:
		if slot in RADIO_SLOTS:
			return read_radio(slot)
		_, channel, prop = slot.split(":", 2)
		try:
			text = run("xfconf-query", "-c", channel, "-p", prop).strip()
		except RuntimeError as exc:
			# A missing property is normal; a missing executable or broken
			# xfconfd connection must not masquerade as an absent value.
			if "does not exist" in str(exc).lower():
				return None
			raise
		if text.startswith("Value is an array"):
			return [line for line in text.splitlines()[1:] if line]
		if prop.endswith("/Acceleration"):
			return f"{float(text):g}"
		return text

	def write(self, slot: str, value: Any) -> None:
		if slot in RADIO_SLOTS:
			write_radio(slot, value)
			return
		_, channel, prop = slot.split(":", 2)
		base = ["xfconf-query", "-c", channel, "-p", prop]
		if value is None:
			run(*base, "-r")
		elif isinstance(value, list):
			args = [a for item in value for a in ("-t", "int", "-s", item)]
			run(*base, "--create", "--force-array", *args)
		else:
			kind = "double" if prop.endswith("/Acceleration") else None
			run(
				*base,
				"--create",
				"-t",
				kind or _xfconf_type(value),
				"-s",
				value,
			)

	def commit(self) -> list[str]:
		return []  # xfsettingsd and xfwm4 watch xfconf; nothing to reload


BACKENDS["xfce4"] = Xfce4Backend
