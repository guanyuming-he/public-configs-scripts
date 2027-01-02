"""Windows 10/11 backend.

Shortcuts: one generated AutoHotkey v2 script (plus a Startup launcher), both
managed as file slots (`file:<path>`). Color scheme and notifications are
registry slots (`reg:HKCU\\<key>\\<value>`). Display mode, key repeat, power
and sound are applied as one-shot steps. Windows-only modules are imported
lazily so this file can be imported anywhere.
"""

import ctypes
import os
import shutil
import struct
import subprocess
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from ..backend import BACKENDS, Binding, Plan
from ..keys import KeyCombination, is_plain
from . import _win_extra as extra
from ._common import MARKER, read_file, write_file

# Actions with a direct AutoHotkey v2 equivalent. The Send() ones trigger
# Windows' own shortcut, so they also work on keys other than the native one.
AHK_ACTIONS = {
	"window.maximize": 'WinMaximize("A")',
	"window.minimize": 'WinMinimize("A")',
	"window.restore": 'WinRestore("A")',
	"window.close": 'WinClose("A")',
	"window.lower": 'WinMoveBottom("A")',
	"window.maximize_vertical": 'Send("#+{Up}")',
	"window.keep_above": 'WinSetAlwaysOnTop(-1, "A")',
	"window.tile_left": 'Send("#{Left}")',
	"window.tile_right": 'Send("#{Right}")',
	"window.move_next_screen": 'Send("#+{Right}")',
	"window.move_previous_screen": 'Send("#+{Left}")',
	"desktop.show": 'Send("#d")',
	"overview.toggle": 'Send("#{Tab}")',
	"workspace.next": 'Send("^#{Right}")',
	"workspace.previous": 'Send("^#{Left}")',
	"window.move_next_workspace": 'Send("^#+{Right}")',
	"window.move_previous_workspace": 'Send("^#+{Left}")',
	"system.lock": 'DllCall("LockWorkStation")',
	"screenshot.region": 'Run("ms-screenclip:")',
}
SETTINGS = {
	"appearance.color_scheme",
	"display.resolution",
	"input.key_repeat_delay_ms",
	"input.key_repeat_rate_hz",
	"mouse.double_click_interval_ms",
	"mouse.acceleration_enabled",
	"appearance.font_antialiasing",
	*extra.SETTINGS,
	"notifications.enabled",
	"power.display_timeout_minutes",
	"power.sleep_timeout_minutes",
	"sound.output_volume_percent",
	"sound.output_muted",
}

# Combinations Windows handles itself; a script cannot take them over.
RESERVED = {
	"SUPER+L": "Win+L is reserved by Windows (it already locks the session)",
	"CTRL+ALT+DELETE": "Ctrl+Alt+Del is reserved by Windows",
}

_AHK_KEYS = {
	"UP": "Up",
	"DOWN": "Down",
	"LEFT": "Left",
	"RIGHT": "Right",
	"HOME": "Home",
	"END": "End",
	"PAGE_UP": "PgUp",
	"PAGE_DOWN": "PgDn",
	"INSERT": "Insert",
	"DELETE": "Delete",
	"BACKSPACE": "Backspace",
	"TAB": "Tab",
	"ENTER": "Enter",
	"ESC": "Esc",
	"SPACE": "Space",
	"PRINT": "PrintScreen",
	"PAUSE": "Pause",
	"MENU": "AppsKey",
	"CAPS_LOCK": "CapsLock",
	"NUM_LOCK": "NumLock",
	"SCROLL_LOCK": "ScrollLock",
	"MINUS": "-",
	"EQUAL": "=",
	"COMMA": ",",
	"PERIOD": ".",
	"SLASH": "/",
	"BACKSLASH": "\\",
	"SEMICOLON": ";",
	"APOSTROPHE": "'",
	"GRAVE": "``",  # ` is AutoHotkey's escape character
	"BRACKET_LEFT": "[",
	"BRACKET_RIGHT": "]",
	**{f"KP_{n}": f"Numpad{n}" for n in range(10)},
	"KP_ADD": "NumpadAdd",
	"KP_SUBTRACT": "NumpadSub",
	"KP_MULTIPLY": "NumpadMult",
	"KP_DIVIDE": "NumpadDiv",
	"KP_ENTER": "NumpadEnter",
	"KP_DECIMAL": "NumpadDot",
	"VOLUME_UP": "Volume_Up",
	"VOLUME_DOWN": "Volume_Down",
	"MUTE": "Volume_Mute",
	"PLAY_PAUSE": "Media_Play_Pause",
	"NEXT_TRACK": "Media_Next",
	"PREV_TRACK": "Media_Prev",
}
_AHK_MODIFIERS = {"CTRL": "^", "ALT": "!", "SHIFT": "+", "SUPER": "#"}

_HEADER = (
	f"; {MARKER}. Do not edit.\n"
	"#Requires AutoHotkey v2.0\n#SingleInstance Force\n\n"
)
_PERSONALIZE = (
	r"HKCU\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
)
_PUSH = r"HKCU\Software\Microsoft\Windows\CurrentVersion\PushNotifications"


def _hotkey(combo: KeyCombination) -> str:
	if str(combo) in RESERVED:
		raise ValueError(RESERVED[str(combo)])
	key = _AHK_KEYS.get(combo.key) or (
		combo.key if is_plain(combo.key) else None
	)
	if key is None:
		raise ValueError(f"key {combo.key} has no AutoHotkey equivalent")
	return "".join(_AHK_MODIFIERS[m] for m in combo.modifiers) + key


def _ahk_string(value: str) -> str:
	"""Encode a Python string as an AutoHotkey v2 double-quoted literal."""
	value = value.replace("`", "``").replace('"', '`"')
	value = value.replace("\r", "`r").replace("\n", "`n")
	return '"' + value + '"'


def _win32():
	if os.name != "nt":
		raise RuntimeError("this setting is only available on Windows")
	return ctypes.WinDLL("user32", use_last_error=True)


def _set_display_mode(mode: dict) -> None:
	"""EnumDisplaySettings + ChangeDisplaySettingsEx (persisted)."""
	user32 = _win32()
	device = mode.get("device_name")
	device_arg = ctypes.c_wchar_p(device) if device else None
	# DEVMODEW is 220 bytes; offsets from the Win32 header: dmSize=68,
	# dmFields=72, dmPelsWidth=172, dmPelsHeight=176, dmDisplayFrequency=184.
	devmode = ctypes.create_string_buffer(220)
	struct.pack_into("<H", devmode, 68, 220)
	user32.EnumDisplaySettingsW.argtypes = [
		ctypes.c_wchar_p,
		ctypes.c_uint32,
		ctypes.c_void_p,
	]
	if not user32.EnumDisplaySettingsW(
		device_arg,
		0xFFFFFFFF,
		ctypes.byref(devmode),  # ENUM_CURRENT_SETTINGS
	):
		raise ctypes.WinError(ctypes.get_last_error())
	fields = 0x00080000 | 0x00100000  # DM_PELSWIDTH | DM_PELSHEIGHT
	rate = mode.get("refresh_rate_hz")
	if rate is not None:
		fields |= 0x00400000  # DM_DISPLAYFREQUENCY
		struct.pack_into("<I", devmode, 184, int(rate + 0.5))
	struct.pack_into("<I", devmode, 72, fields)
	struct.pack_into("<II", devmode, 172, mode["width"], mode["height"])
	user32.ChangeDisplaySettingsExW.argtypes = [
		ctypes.c_wchar_p,
		ctypes.c_void_p,
		ctypes.c_void_p,
		ctypes.c_uint32,
		ctypes.c_void_p,
	]
	# CDS_TEST validates the requested mode without changing the display.
	test_result = user32.ChangeDisplaySettingsExW(
		device_arg, ctypes.byref(devmode), None, 0x2, None
	)
	if test_result != 0:
		raise RuntimeError(
			f"display does not support requested mode ({test_result})"
		)
	result = user32.ChangeDisplaySettingsExW(
		device_arg,
		ctypes.byref(devmode),
		None,
		0x1,
		None,  # CDS_UPDATEREGISTRY
	)
	if result != 0:
		raise RuntimeError(f"Windows rejected the display mode ({result})")


def _set_key_repeat(parameter: int, value: int) -> None:
	# 0x3 = SPIF_UPDATEINIFILE | SPIF_SENDCHANGE: persist and broadcast.
	if not _win32().SystemParametersInfoW(parameter, value, None, 0x3):
		raise ctypes.WinError(ctypes.get_last_error())


def _set_double_click_time(value: int) -> None:
	if not _win32().SystemParametersInfoW(0x0020, value, None, 0x3):
		raise ctypes.WinError(ctypes.get_last_error())


def _set_font_smoothing(enabled: bool) -> None:
	if not _win32().SystemParametersInfoW(0x004B, int(enabled), None, 0x3):
		raise ctypes.WinError(ctypes.get_last_error())


def _set_power(setting: str, minutes: int) -> None:
	for supply in ("ac", "dc"):
		subprocess.run(
			["powercfg", "/change", f"{setting}-{supply}", str(minutes)],
			check=True,
			capture_output=True,
			text=True,
		)


def _set_sound(volume: int | None, muted: bool | None) -> None:
	try:  # optional dependency, wraps the Core Audio endpoint API
		from pycaw.pycaw import AudioUtilities
	except ImportError as exc:
		raise RuntimeError("sound settings need: pip install pycaw") from exc
	endpoint = AudioUtilities.GetSpeakers().EndpointVolume
	if volume is not None:
		endpoint.SetMasterVolumeLevelScalar(volume / 100.0, None)
	if muted is not None:
		endpoint.SetMute(int(muted), None)


def _elevated() -> bool:
	return os.name == "nt" and bool(ctypes.windll.shell32.IsUserAnAdmin())


class WindowsBackend:
	name = "windows"
	capabilities = frozenset({*AHK_ACTIONS, "application.launch", *SETTINGS})

	def __init__(self) -> None:
		if os.name != "nt":
			raise RuntimeError("the Windows backend can only run on Windows")
		local = Path(
			os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local"
		)
		self._script = local / "DesktopConfig" / "shortcuts.ahk"
		self._startup = (
			Path(
				os.environ.get("APPDATA")
				or Path.home() / "AppData" / "Roaming"
			)
			/ "Microsoft/Windows/Start Menu/Programs/Startup"
			/ "DesktopConfig.cmd"
		)
		program_files = Path(
			os.environ.get("ProgramFiles") or r"C:\Program Files"
		)
		candidates = [
			os.environ.get("AUTOHOTKEY_EXE"),
			shutil.which("AutoHotkey64.exe"),
			shutil.which("AutoHotkey.exe"),
			str(program_files / "AutoHotkey" / "v2" / "AutoHotkey64.exe"),
			str(program_files / "AutoHotkey" / "v2" / "AutoHotkey.exe"),
		]
		self._ahk = next(
			(c for c in candidates if c and Path(c).is_file()), None
		)
		self._script_changed = False
		self._theme_changed = False
		self._written: set[str] = set()

	# -- planning ---------------------------------------------------------

	def plan(
		self, shortcuts: Sequence[Binding], settings: Mapping[str, Any]
	) -> Plan:
		self._script_changed = False
		self._theme_changed = False
		self._written = set()
		plan = Plan()
		script = ""
		for binding in shortcuts:
			try:
				hotkey = _hotkey(binding.key)
			except ValueError as exc:
				plan.skip(binding.id, str(exc))
				continue
			if not self._ahk:
				plan.skip(binding.id, "AutoHotkey v2 is not installed")
				continue
			body = AHK_ACTIONS.get(binding.action) or (
				f"Run({_ahk_string(subprocess.list2cmdline(binding.argv))})"
			)
			script += f"{hotkey}:: {{\n    {body}\n}}\n\n"
		# An existing script is rewritten (possibly empty) so that shortcuts
		# removed from the configuration stop working.
		if self._ahk and (script or read_file(self._script) is not None):
			plan.slots[f"file:{self._script}"] = _HEADER + script
			command = subprocess.list2cmdline([self._ahk, str(self._script)])
			plan.slots[f"file:{self._startup}"] = (
				f'@echo off\nREM {MARKER}\nstart "" {command}\n'
			)
		self._plan_settings(plan, settings)
		return plan

	@staticmethod
	def _plan_settings(plan: Plan, settings: Mapping[str, Any]) -> None:
		for key, value in settings.items():
			if key == "appearance.color_scheme":
				light = 1 if value == "light" else 0
				for name in ("AppsUseLightTheme", "SystemUsesLightTheme"):
					plan.slots[f"reg:{_PERSONALIZE}\\{name}"] = light
			elif key == "notifications.enabled":
				plan.slots[f"reg:{_PUSH}\\ToastEnabled"] = int(value)
			elif key == "display.resolution":
				plan.steps.append(
					(
						f"set display mode {value['width']}x{value['height']}",
						lambda value=value: _set_display_mode(value),
					)
				)
			elif key == "input.key_repeat_delay_ms":
				# 0..3 = 250..1000 ms in 250 ms steps
				step = max(0, min(3, int((value - 250) / 250 + 0.5)))
				plan.steps.append(
					(
						f"set key repeat delay (step {step})",
						lambda step=step: _set_key_repeat(0x0017, step),
					)
				)
			elif key == "appearance.font_antialiasing":
				plan.steps.append(
					(
						f"set font smoothing to {value}",
						lambda v=value: _set_font_smoothing(v),
					)
				)
			elif key == "mouse.acceleration_enabled":
				# Windows pointer acceleration is the Enhance Pointer Precision
				# setting. Preserve the native thresholds when enabling it.
				values = {
					"MouseSpeed": "1" if value else "0",
					"MouseThreshold1": "6" if value else "0",
					"MouseThreshold2": "10" if value else "0",
				}
				for name, setting in values.items():
					plan.slots[f"reg:HKCU\\Control Panel\\Mouse\\{name}"] = (
						setting
					)
			elif key == "mouse.double_click_interval_ms":
				plan.steps.append(
					(
						f"set double-click interval to {value} ms",
						lambda v=value: _set_double_click_time(v),
					)
				)
			elif key == "input.key_repeat_rate_hz":
				# 0..31 = ~2.5..30 repeats per second
				step = max(0, min(31, int((value - 2) / 28 * 31 + 0.5)))
				plan.steps.append(
					(
						f"set key repeat rate (step {step})",
						lambda step=step: _set_key_repeat(0x000B, step),
					)
				)
			elif key in (
				"power.display_timeout_minutes",
				"power.sleep_timeout_minutes",
			):
				setting = (
					"monitor-timeout"
					if key.startswith("power.display")
					else "standby-timeout"
				)
				plan.steps.append(
					(
						f"set {setting} to {value} min",
						lambda s=setting, v=value: _set_power(s, v),
					)
				)
		# After the resolution: available scales depend on it.
		extra.plan(plan, settings)
		volume = settings.get("sound.output_volume_percent")
		muted = settings.get("sound.output_muted")
		if volume is not None or muted is not None:
			plan.steps.append(
				(
					"set output volume/mute",
					lambda: _set_sound(volume, muted),
				)
			)

	# -- storage ----------------------------------------------------------

	def read(self, slot: str) -> Any:
		if slot.startswith("radio:"):
			return extra.read_radio(slot[6:])
		if slot.startswith("file:"):
			return read_file(slot[5:])
		import winreg

		path, _, name = slot[4:].removeprefix("HKCU\\").rpartition("\\")
		try:
			with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
				return winreg.QueryValueEx(key, name)[0]
		except FileNotFoundError:
			return None

	def write(self, slot: str, value: Any) -> None:
		if slot.startswith("radio:"):
			extra.write_radio(slot[6:], value)
			return
		if slot.startswith("file:"):
			write_file(slot[5:], value)
			self._script_changed |= slot.endswith(".ahk")
			return
		import winreg

		path, _, name = slot[4:].removeprefix("HKCU\\").rpartition("\\")
		with winreg.CreateKeyEx(
			winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_SET_VALUE
		) as key:
			if value is None:
				try:
					winreg.DeleteValue(key, name)
				except FileNotFoundError:
					pass
			else:
				if isinstance(value, str):
					winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)
				else:
					winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, value)
		self._theme_changed |= "Personalize" in slot
		self._written.add(slot)

	def commit(self) -> list[str]:
		warnings = extra.refresh(getattr(self, "_written", set()))
		if self._theme_changed:
			user32 = _win32()
			send = user32.SendMessageTimeoutW
			send.argtypes = [
				ctypes.c_void_p,
				ctypes.c_uint,
				ctypes.c_size_t,
				ctypes.c_void_p,
				ctypes.c_uint,
				ctypes.c_uint,
				ctypes.POINTER(ctypes.c_size_t),
			]
			send.restype = ctypes.c_ssize_t
			result = ctypes.c_size_t()
			# WM_SETTINGCHANGE to all windows so apps pick up the theme.
			if not send(
				ctypes.c_void_p(0xFFFF),
				0x001A,
				0,
				ctypes.cast(
					ctypes.c_wchar_p("ImmersiveColorSet"), ctypes.c_void_p
				),
				0x2,
				5000,
				ctypes.byref(result),
			):
				warnings.append("windows: WM_SETTINGCHANGE broadcast failed")
		if self._script_changed and self._ahk and _elevated():
			# AutoHotkey would pass admin rights to everything it launches.
			warnings.append(
				"windows: shortcuts take effect at next login "
				"(AutoHotkey is not started elevated)"
			)
		elif self._script_changed and self._ahk:
			# #SingleInstance Force makes the new instance replace the old.
			subprocess.Popen([self._ahk, str(self._script)], close_fds=True)
		return warnings


BACKENDS["windows"] = WindowsBackend
