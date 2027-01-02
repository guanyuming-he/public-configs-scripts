"""KDE state that is reached through D-Bus or kscreen-doctor, not rc files."""

import json
import os
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from ..backend import Plan
from ._common import INPUT_KEYS, run

_KWIN = "org.kde.KWin"
_INPUT = "/org/kde/KWin/InputDevice"
_PINS = "plasma:taskbar-launchers"
_TASK_MANAGERS = (
	"panels().forEach(p => p.widgets().filter(w => "
	'["org.kde.plasma.icontasks", "org.kde.plasma.taskmanager"]'
	".includes(w.type)).forEach(w => {"
	'w.currentConfigGroup = ["General"]; %s }));'
)


def _busctl(*argv: str) -> Any:
	out = run("busctl", "--user", "--json=short", *argv)
	return json.loads(out)["data"] if out.strip() else None


# -- input devices ----------------------------------------------------------


def _devices() -> list[tuple[str, dict[str, Any]]]:
	"""(object path, properties) of every device KWin manages."""
	names = _busctl(
		"get-property",
		_KWIN,
		_INPUT,
		f"{_KWIN}.InputDeviceManager",
		"devicesSysNames",
	)
	devices = []
	for name in names:
		path = f"{_INPUT}/{name}"
		reply = _busctl(
			"call",
			_KWIN,
			path,
			"org.freedesktop.DBus.Properties",
			"GetAll",
			"s",
			f"{_KWIN}.InputDevice",
		)
		props = {k: v["data"] for k, v in reply[0].items()}
		devices.append((path, props))
	return devices


def _ident(props: Mapping[str, Any]) -> str:
	# Stable across reboots, unlike the eventN object path.
	return f"{props['vendor']}/{props['product']}/{props['name']}"


def plan_input(
	plan: Plan,
	settings: Mapping[str, Any],
	fallback: Callable[[Plan, Mapping[str, Any]], None],
) -> None:
	"""KWin applies these live and saves them to kcminputrc itself."""
	active = [k for k in INPUT_KEYS if k in settings]
	if not active:
		return
	plan.retain.update(
		f":{p}"
		for p in (
			"naturalScroll",
			"tapToClick",
			"pointerAcceleration",
			"pointerAccelerationProfileFlat",
		)
	)
	try:
		devices = _devices()
	except (RuntimeError, ValueError, KeyError, TypeError):
		fallback(plan, settings)  # Plasma on X11
		return
	for key in active:
		value = settings[key]
		if key == "mouse.acceleration_enabled":
			if value:
				plan.skip(key, "only disabling acceleration is implemented")
				continue
			kind, support = "pointer", "supportsPointerAccelerationProfileFlat"
			wanted = {
				"pointerAccelerationProfileFlat": True,
				"pointerAcceleration": 0.0,
			}
		elif key == "touchpad.natural_scrolling":
			kind, support = "touchpad", "supportsNaturalScroll"
			wanted = {"naturalScroll": value}
		else:
			kind, support = "touchpad", "tapFingerCount"
			wanted = {"tapToClick": value}
		matches = [
			props
			for _, props in devices
			if props.get(kind)
			and props.get(support)
			and not (kind == "pointer" and props.get("touchpad"))
		]
		for props in matches:
			for prop, target in wanted.items():
				plan.slots[f"kwin-input:{_ident(props)}:{prop}"] = target
		if not matches:
			plan.skip(key, f"no suitable {kind} was detected")


def _find(slot: str) -> tuple[str, dict[str, Any], str]:
	ident, _, prop = slot.removeprefix("kwin-input:").rpartition(":")
	for path, props in _devices():
		if _ident(props) == ident:
			return path, props, prop
	raise RuntimeError(f"input device not present: {ident}")


# -- taskbar ----------------------------------------------------------------


def _script(body: str) -> str:
	reply = _busctl(
		"call",
		"org.kde.plasmashell",
		"/PlasmaShell",
		"org.kde.PlasmaShell",
		"evaluateScript",
		"s",
		_TASK_MANAGERS % body,
	)
	return reply[0].strip()


def _installed(desktop_id: str) -> bool:
	data = os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
	home = os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share"
	return any(
		(Path(base) / "applications" / desktop_id).is_file()
		for base in [str(home), *data.split(":")]
	)


def plan_pins(plan: Plan, settings: Mapping[str, Any]) -> None:
	candidates = settings.get("taskbar.pinned")
	if candidates is None:
		return
	launchers = []
	for ids in candidates:
		found = next((i for i in ids if _installed(i)), None)
		if found:
			launchers.append(f"applications:{found}")
		else:
			plan.skip(f"taskbar.pinned:{ids[0]}", "not installed")
	if launchers:  # never unpin everything because nothing was found
		plan.slots[_PINS] = launchers


# -- storage ----------------------------------------------------------------


def handles(slot: str) -> bool:
	return slot == _PINS or slot.startswith("kwin-input:")


def read(slot: str) -> Any:
	if slot == _PINS:
		out = _script('print(JSON.stringify(w.readConfig("launchers", [])))')
		if not out:
			raise RuntimeError("no task manager widget was found")
		# One line per task manager would concatenate; take the first.
		return json.JSONDecoder().raw_decode(out)[0]
	_, props, prop = _find(slot)
	return props[prop]


def write(slot: str, value: Any) -> None:
	if slot == _PINS:
		_script(
			f'w.writeConfig("launchers", {json.dumps(value)}); '
			"w.reloadConfig()"
		)
		return
	path, _, prop = _find(slot)
	if isinstance(value, bool):
		signature, text = "b", str(value).lower()
	else:
		signature, text = "d", str(value)
	_busctl(
		"set-property",
		_KWIN,
		path,
		f"{_KWIN}.InputDevice",
		prop,
		signature,
		text,
	)


def reload(changed: set[str]) -> list[str]:
	"""Ask running daemons to re-read the rc files that were written."""
	calls = {
		"kwinrc": (_KWIN, "/KWin", _KWIN, "reconfigure"),
		"powerdevilrc": (
			"org.kde.Solid.PowerManagement",
			"/org/kde/Solid/PowerManagement",
			"org.kde.Solid.PowerManagement",
			"reparseConfiguration",
		),
	}
	warnings = []
	for rcfile in sorted(changed & calls.keys()):
		try:
			run("busctl", "--user", "call", *calls[rcfile])
		except RuntimeError as exc:
			warnings.append(f"kde: {rcfile} applies at next login ({exc})")
	return warnings


# -- display ----------------------------------------------------------------

_ROTATION = {
	"landscape": ("normal", 1),
	"portrait": ("left", 2),
	"inverted_landscape": ("inverted", 4),
	"inverted_portrait": ("right", 8),
}
_DISPLAY_KEYS = (
	"display.resolution",
	"display.scale_percent",
	"display.orientation",
	"display.hdr",
)


def plan_display(plan: Plan, settings: Mapping[str, Any]) -> None:
	active = [k for k in _DISPLAY_KEYS if k in settings]
	if not active:
		return
	try:
		info = json.loads(run("kscreen-doctor", "-j"))
		outputs = [
			o
			for o in info["outputs"]
			if o.get("connected") and o.get("enabled", True)
		]
		if not outputs:
			raise RuntimeError("no enabled display")
	except (RuntimeError, ValueError, KeyError) as exc:
		for key in active:
			plan.skip(key, f"cannot inspect displays: {exc}")
		return
	primary = min(outputs, key=lambda o: o.get("priority") or 99)

	def step(output: dict, operation: str) -> None:
		arg = f"output.{output['name']}.{operation}"
		plan.steps.append((arg, lambda: run("kscreen-doctor", arg)))

	if "display.resolution" in settings:
		want = settings["display.resolution"]
		name = want.get("device_name")
		rate = want.get("refresh_rate_hz")
		size = {"width": want["width"], "height": want["height"]}
		for output in outputs:
			if name and output["name"] != name:
				continue
			modes = [
				m
				for m in output["modes"]
				if m["size"] == size
				and (rate is None or round(m["refreshRate"]) == round(rate))
			]
			if not modes:
				plan.skip(
					f"display.resolution:{output['name']}", "unsupported mode"
				)
				continue
			best = max(modes, key=lambda m: m["refreshRate"])
			if best["id"] != output.get("currentModeId"):
				step(output, f"mode.{best['id']}")
		if name and all(o["name"] != name for o in outputs):
			plan.skip("display.resolution", f"{name} is not connected")
	if "display.scale_percent" in settings:
		scale = settings["display.scale_percent"] / 100
		for output in outputs:
			if output.get("scale") != scale:
				step(output, f"scale.{scale:g}")
	if "display.orientation" in settings:
		word, number = _ROTATION[settings["display.orientation"]]
		if primary.get("rotation") != number:
			step(primary, f"rotation.{word}")
	if "display.hdr" in settings:
		on = settings["display.hdr"]
		capable = [o for o in outputs if "hdr" in o]  # only if HDR-capable
		for output in capable:
			word = "enable" if on else "disable"
			step(output, f"hdr.{word}")
			if "wcg" in output:
				step(output, f"wcg.{word}")
		if not capable:
			plan.skip("display.hdr", "no HDR-capable display")
