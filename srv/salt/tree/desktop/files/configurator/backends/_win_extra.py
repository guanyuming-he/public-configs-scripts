"""Windows settings beyond the shortcut script: display, input, privacy.

Importable on any system; Win32 is only touched when a value is read or
applied. Scaling uses the DisplayConfig device-info types -3/-4, which
Microsoft does not document but the Settings app uses.
"""

import ctypes
import os
import struct
import subprocess
from collections.abc import Mapping
from typing import Any

from ..backend import Plan

SETTINGS = (
	"display.scale_percent",
	"display.hdr",
	"display.orientation",
	"display.brightness_percent",
	"touchpad.natural_scrolling",
	"touchpad.tap_to_click",
	"input.numlock_on_login",
	"automount.removable_media",
	"file_manager.show_hidden",
	"file_manager.show_extensions",
	"network.wifi_enabled",
	"network.bluetooth_enabled",
	"privacy.location_enabled",
)

_CURRENT = r"HKCU\Software\Microsoft\Windows\CurrentVersion"
_TOUCHPAD = _CURRENT + r"\PrecisionTouchPad"
_EXPLORER = _CURRENT + r"\Explorer\Advanced"
_LOCATION = _CURRENT + r"\CapabilityAccessManager\ConsentStore\location\Value"
_MOUSE = "reg:HKCU\\Control Panel\\Mouse\\"
_SCALES = (100, 125, 150, 175, 200, 225, 250, 300, 350, 400, 450, 500)


def _user32():
	if os.name != "nt":
		raise RuntimeError("this setting is only available on Windows")
	return ctypes.WinDLL("user32", use_last_error=True)


def _powershell(script: str) -> str:
	# Windows PowerShell 5.1: PowerShell 7 lacks the WinRT projection.
	result = subprocess.run(
		["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
		capture_output=True,
		text=True,
	)
	if result.returncode:
		raise RuntimeError(result.stderr.strip() or "PowerShell failed")
	return result.stdout.strip()


# -- radios -----------------------------------------------------------------

_RADIO = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() |
  Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
    $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Await($op, $type) {
  $task = $asTask.MakeGenericMethod($type).Invoke($null, @($op))
  $task.Wait() | Out-Null
  $task.Result
}
$null = [Windows.Devices.Radios.Radio,Windows.System.Devices,
  ContentType=WindowsRuntime]
$null = [Windows.Devices.Radios.RadioAccessStatus,Windows.System.Devices,
  ContentType=WindowsRuntime]
$status = [Windows.Devices.Radios.RadioAccessStatus]
$null = Await ([Windows.Devices.Radios.Radio]::RequestAccessAsync()) $status
$list = [System.Collections.Generic.IReadOnlyList[@RADIO@]]
$radios = @(Await ([Windows.Devices.Radios.Radio]::GetRadiosAsync()) $list |
  Where-Object { "$($_.Kind)" -eq '@KIND@' })
if (-not $radios) { throw 'no @KIND@ radio' }
"""
_KINDS = {"wifi": "WiFi", "bluetooth": "Bluetooth"}


def _radio_script(name: str) -> str:
	script = _RADIO.replace("@RADIO@", "Windows.Devices.Radios.Radio")
	return script.replace("@KIND@", _KINDS[name])


def read_radio(name: str) -> str:
	script = _radio_script(name)
	out = _powershell(script + '"$($radios[0].State)"')
	return "on" if out == "On" else "off"


def write_radio(name: str, value: str) -> None:
	script = _radio_script(name)
	_powershell(
		script
		+ "foreach ($r in $radios) { $result = Await "
		+ f"($r.SetStateAsync('{value.title()}')) $status; "
		+ 'if ("$result" -ne \'Allowed\') { throw "radio: $result" } }'
	)


# -- display ----------------------------------------------------------------


def _paths() -> list[tuple[bytes, int, bytes, int]]:
	"""(source adapter, source id, target adapter, target id) if active."""
	user32 = _user32()
	n_paths, n_modes = ctypes.c_uint32(), ctypes.c_uint32()
	if user32.GetDisplayConfigBufferSizes(
		2, ctypes.byref(n_paths), ctypes.byref(n_modes)
	):
		raise RuntimeError("cannot size the display configuration")
	paths = ctypes.create_string_buffer(72 * n_paths.value)
	modes = ctypes.create_string_buffer(64 * n_modes.value)
	if user32.QueryDisplayConfig(
		2,  # QDC_ONLY_ACTIVE_PATHS
		ctypes.byref(n_paths),
		paths,
		ctypes.byref(n_modes),
		modes,
		None,
	):
		raise RuntimeError("cannot query the display configuration")
	found = []
	for i in range(n_paths.value):
		raw = paths.raw[72 * i : 72 * (i + 1)]
		source = struct.unpack_from("<8sI", raw, 0)
		target = struct.unpack_from("<8sI", raw, 20)
		found.append((*source, *target))
	return found


def _device_info(
	kind: int, size: int, adapter: bytes, ident: int, body=b"", set_=False
) -> bytes:
	header = struct.pack("<iI8sI", kind, size, adapter, ident)
	buffer = ctypes.create_string_buffer(
		header + body + bytes(size - len(header) - len(body)), size
	)
	user32 = _user32()
	call = (
		user32.DisplayConfigSetDeviceInfo
		if set_
		else user32.DisplayConfigGetDeviceInfo
	)
	error = call(buffer)
	if error:
		raise RuntimeError(f"display configuration error {error}")
	return buffer.raw


def relative_scale(minimum: int, maximum: int, percent: int) -> int | None:
	"""Steps from the recommended scale, or None if the display lacks it."""
	if percent not in _SCALES:
		return None
	# 100% is `minimum` steps away from the recommended value.
	step = _SCALES.index(percent) + minimum
	return step if minimum <= step <= maximum else None


def _set_scale(percent: int) -> None:
	for adapter, source, _, _ in _paths():
		raw = _device_info(-3, 32, adapter, source)
		minimum, current, maximum = struct.unpack_from("<iii", raw, 20)
		step = relative_scale(minimum, maximum, percent)
		if step is None:
			raise RuntimeError(f"a display does not support {percent}%")
		if step != current:
			body = struct.pack("<i", step)
			_device_info(-4, 24, adapter, source, body, set_=True)


def _set_hdr(enabled: bool) -> None:
	capable = 0
	for _, _, adapter, target in _paths():
		raw = _device_info(9, 32, adapter, target)
		flags = struct.unpack_from("<I", raw, 20)[0]
		if not flags & 1:  # advancedColorSupported
			continue
		capable += 1
		if bool(flags & 2) != enabled:
			body = struct.pack("<I", int(enabled))
			_device_info(10, 24, adapter, target, body, set_=True)
	if not capable:
		raise RuntimeError("no HDR-capable display")


def _set_orientation(orientation: str) -> None:
	"""Rotate the primary display (DEVMODEW offsets from wingdi.h)."""
	user32 = _user32()
	devmode = ctypes.create_string_buffer(220)
	struct.pack_into("<H", devmode, 68, 220)
	if not user32.EnumDisplaySettingsW(None, -1, devmode):
		raise RuntimeError("cannot read the display mode")
	old = struct.unpack_from("<I", devmode, 84)[0]
	new = {
		"landscape": 0,
		"portrait": 1,
		"inverted_landscape": 2,
		"inverted_portrait": 3,
	}[orientation]
	if old == new:
		return
	width, height = struct.unpack_from("<II", devmode, 172)
	if old % 2 != new % 2:
		width, height = height, width
	struct.pack_into("<I", devmode, 84, new)
	struct.pack_into("<II", devmode, 172, width, height)
	struct.pack_into("<I", devmode, 72, 0x80 | 0x80000 | 0x100000)
	for flags in (0x2, 0x1):  # test, then persist
		result = user32.ChangeDisplaySettingsExW(
			None, devmode, None, flags, None
		)
		if result:
			raise RuntimeError(f"orientation rejected ({result})")


def _set_brightness(percent: int) -> None:
	# Internal panels only; external monitors would need DDC/CI.
	_powershell(
		"$ErrorActionPreference = 'Stop'; "
		"Get-CimInstance -Namespace root/WMI "
		"-ClassName WmiMonitorBrightnessMethods | Invoke-CimMethod "
		"-MethodName WmiSetBrightness "
		f"-Arguments @{{Timeout=0; Brightness={percent}}} | Out-Null"
	)


def _set_automount(enabled: bool) -> None:
	if os.name != "nt" or not ctypes.windll.shell32.IsUserAnAdmin():
		raise RuntimeError("changing automount needs administrator rights")
	subprocess.run(
		["mountvol", "/E" if enabled else "/N"],
		check=True,
		capture_output=True,
	)


# -- planning ---------------------------------------------------------------


def plan(plan: Plan, settings: Mapping[str, Any]) -> None:
	def reg(path: str, name: str, value: Any) -> None:
		plan.slots[f"reg:{path}\\{name}"] = value

	steps = {
		"display.scale_percent": ("set display scaling to {}%", _set_scale),
		"display.hdr": ("set HDR to {}", _set_hdr),
		"display.orientation": ("set orientation to {}", _set_orientation),
		"display.brightness_percent": (
			"set brightness to {}%",
			_set_brightness,
		),
		"automount.removable_media": ("set automount to {}", _set_automount),
	}
	for key, value in settings.items():
		if key in steps:
			label, operation = steps[key]
			plan.steps.append(
				(
					label.format(value),
					lambda op=operation, v=value: op(v),
				)
			)
		elif key == "touchpad.natural_scrolling":
			reg(_TOUCHPAD, "ScrollDirection", 0 if value else 0xFFFFFFFF)
		elif key == "touchpad.tap_to_click":
			reg(_TOUCHPAD, "TapsEnabled", int(value))
		elif key == "input.numlock_on_login":
			reg(
				r"HKCU\Control Panel\Keyboard",
				"InitialKeyboardIndicators",
				"2" if value else "0",
			)
		elif key == "file_manager.show_hidden":
			reg(_EXPLORER, "Hidden", 1 if value else 2)
		elif key == "file_manager.show_extensions":
			reg(_EXPLORER, "HideFileExt", int(not value))
		elif key == "privacy.location_enabled":
			plan.slots[f"reg:{_LOCATION}"] = "Allow" if value else "Deny"
		elif key in ("network.wifi_enabled", "network.bluetooth_enabled"):
			name = key.removeprefix("network.").removesuffix("_enabled")
			plan.slots[f"radio:{name}"] = "on" if value else "off"


def refresh(written: set[str]) -> list[str]:
	"""Make registry changes live where Windows offers a call for it."""
	warnings = []
	if any(s.startswith(_MOUSE) for s in written):
		import winreg

		with winreg.OpenKey(
			winreg.HKEY_CURRENT_USER, r"Control Panel\Mouse"
		) as key:
			values = [
				int(winreg.QueryValueEx(key, name)[0])
				for name in (
					"MouseThreshold1",
					"MouseThreshold2",
					"MouseSpeed",
				)
			]
		array = (ctypes.c_int * 3)(*values)
		if not _user32().SystemParametersInfoW(0x0004, 0, array, 0x3):
			warnings.append("windows: mouse setting applies at next login")
	if any(_EXPLORER in s for s in written):
		ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)
	if any(_TOUCHPAD in s or "Keyboard" in s for s in written):
		warnings.append("windows: touchpad/Num Lock apply at next sign-in")
	return warnings
