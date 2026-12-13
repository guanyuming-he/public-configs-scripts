"""XFCE backend for global shortcuts (xfwm4 actions and custom commands)."""

import json
import logging
import os
import shlex
import shutil
import subprocess
from pathlib import Path

from ..backend import BACKENDS, ResolvedAction
from ..keys import KeyCombination
from ..model import DesktopConfiguration, Setting, Shortcut

log = logging.getLogger(__name__)

WM_ACTIONS = {
    "window.maximize": "maximize_window_key",
    "window.minimize": "hide_window_key",
    "window.close": "close_window_key",
    "window.tile_left": "tile_left_key",
    "window.tile_right": "tile_right_key",
    "window.tile_top": "tile_up_key",
    "window.tile_bottom": "tile_down_key",
    "desktop.show": "show_desktop_key",
    "workspace.next": "next_workspace_key",
    "workspace.previous": "prev_workspace_key",
}
COMMAND_ACTIONS = {
    "system.lock": ("xflock4",),
    "screenshot.capture": ("xfce4-screenshooter", "-r"),
}
_MODIFIERS = {"CTRL": "Primary", "ALT": "Alt", "SHIFT": "Shift", "SUPER": "Super"}
_KEYS = {
    "PAGE_UP": "Page_Up", "PAGE_DOWN": "Page_Down", "INSERT": "Insert",
    "DELETE": "Delete", "BACKSPACE": "BackSpace", "ENTER": "Return",
    "ESC": "Escape", "SPACE": "space", "CAPS_LOCK": "Caps_Lock",
    "NUM_LOCK": "Num_Lock", "SCROLL_LOCK": "Scroll_Lock",
    "MINUS": "minus", "EQUAL": "equal", "COMMA": "comma", "PERIOD": "period",
    "SLASH": "slash", "BACKSLASH": "backslash", "SEMICOLON": "semicolon",
    "APOSTROPHE": "apostrophe", "GRAVE": "grave",
    "BRACKET_LEFT": "bracketleft", "BRACKET_RIGHT": "bracketright",
    "KP_ADD": "KP_Add", "KP_SUBTRACT": "KP_Subtract", "KP_MULTIPLY": "KP_Multiply",
    "KP_DIVIDE": "KP_Divide", "KP_ENTER": "KP_Enter", "KP_DECIMAL": "KP_Decimal",
    "VOLUME_UP": "XF86AudioRaiseVolume", "VOLUME_DOWN": "XF86AudioLowerVolume",
    "MUTE": "XF86AudioMute", "PLAY_PAUSE": "XF86AudioPlay",
    "NEXT_TRACK": "XF86AudioNext", "PREV_TRACK": "XF86AudioPrev",
    "BRIGHTNESS_UP": "XF86MonBrightnessUp", "BRIGHTNESS_DOWN": "XF86MonBrightnessDown",
}


def to_xfce_key(combo: KeyCombination) -> str:
    key = _KEYS.get(combo.key)
    if key is None:
        if combo.key.startswith("KP_") and combo.key[-1:].isdigit():
            key = combo.key
        elif len(combo.key) == 1 and combo.key.isalnum():
            key = combo.key.lower()
        elif combo.key.startswith("F") and combo.key[1:].isdigit():
            key = combo.key
        else:
            key = {"UP": "Up", "DOWN": "Down", "LEFT": "Left", "RIGHT": "Right",
                   "HOME": "Home", "END": "End", "TAB": "Tab", "PRINT": "Print",
                   "PAUSE": "Pause", "MENU": "Menu"}.get(combo.key)
    if key is None:
        raise ValueError(f"key {combo.key!r} has no XFCE equivalent")
    return "".join(f"<{_MODIFIERS[m]}>" for m in combo.modifiers) + key


def _tool() -> str:
    path = shutil.which("xfconf-query")
    if not path:
        raise RuntimeError("xfconf-query not found in PATH")
    return path


def _run_external(*args: str) -> None:
    if not shutil.which(args[0]):
        raise RuntimeError(f"{args[0]} not found in PATH")
    result = subprocess.run(args, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip() or f"{args[0]} failed")


def _run(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    result = subprocess.run((_tool(), *args), capture_output=True, text=True)
    if check and result.returncode:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip() or "xfconf-query failed")
    return result


class Xfce4Backend:
    name = "xfce4"
    CHANNEL = "xfce4-keyboard-shortcuts"

    def __init__(self) -> None:
        config_home = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
        self._state_file = config_home / "desktop-config" / "xfce4-shortcuts.json"
        self._managed = json.loads(self._state_file.read_text(encoding="utf-8")) if self._state_file.exists() else {}

    def supported_actions(self) -> set[str]:
        return {*WM_ACTIONS, *COMMAND_ACTIONS, "application.launch", "command.execute"}

    def supported_settings(self) -> set[str]:
        return {"display.resolution", "input.key_repeat_delay_ms", "input.key_repeat_rate_hz",
                "sound.output_volume_percent", "sound.output_muted", "notifications.enabled",
                "notifications.do_not_disturb", "power.display_timeout_minutes"}

    @classmethod
    def _binding(cls, shortcut: Shortcut, action: ResolvedAction) -> tuple[str, str, str]:
        key = to_xfce_key(shortcut.key)
        if action.action.type == "semantic" and action.action.name in WM_ACTIONS:
            return cls.CHANNEL, f"/xfwm4/default/{key}", WM_ACTIONS[action.action.name]
        if action.action.type == "semantic" and action.action.name in COMMAND_ACTIONS:
            command = COMMAND_ACTIONS[action.action.name]
        elif action.action.type == "semantic" and action.action.name == "application.launch":
            command = (*action.launch_command(cls.name), *action.action.arguments)
        elif action.action.type == "command":
            command = (*action.launch_command(cls.name), *action.action.arguments)
        else:
            raise LookupError(f"unsupported XFCE action {action.action.name!r}")
        return cls.CHANNEL, f"/commands/custom/{key}", shlex.join(command)

    def _read(self, channel: str, path: str) -> str | None:
        result = _run("-c", channel, "-p", path, check=False)
        return result.stdout.strip() if result.returncode == 0 else None

    def _list(self) -> dict[str, str]:
        result = _run("-c", self.CHANNEL, "-lv", check=False)
        if result.returncode:
            return {}
        values = {}
        for line in result.stdout.splitlines():
            if ": " in line:
                path, value = line.split(": ", 1)
                values[path.strip()] = value.strip()
            elif line.startswith("/"):
                values[line.strip()] = ""
        return values

    def check_conflicts(self, config: DesktopConfiguration) -> dict[str, list[str]]:
        desired = {}
        for shortcut in config.shortcuts:
            if not shortcut.enabled:
                continue
            action = config.actions[shortcut.action]
            capability = action.name if action.type == "semantic" else (
                "command.execute" if action.type == "command" else f"extension:{action.name}"
            )
            if capability not in self.supported_actions():
                continue
            resolved = ResolvedAction(
                action, config.applications.get(action.application or action.parameters.get("application"))
            )
            try:
                desired[shortcut.id] = self._binding(shortcut, resolved)
            except LookupError:
                continue

        existing = self._list()
        managed = {
            (state["channel"], state["path"]): state["applied"]
            for state in self._managed.values()
        }
        conflicts = {}
        for shortcut_id, (channel, path, value) in desired.items():
            key = path.rsplit("/", 1)[-1]
            for other_path, other_value in existing.items():
                if other_path.rsplit("/", 1)[-1] != key or (channel, other_path) in managed:
                    continue
                if other_path == path and other_value == value:
                    continue
                conflicts.setdefault(shortcut_id, []).append(f"{other_path} ({other_value or 'empty'})")
        return conflicts

    def cleanup(self, config: DesktopConfiguration) -> None:
        desired = set()
        for shortcut in config.shortcuts:
            if not shortcut.enabled:
                continue
            action = config.actions[shortcut.action]
            resolved = ResolvedAction(
                action, config.applications.get(action.application or action.parameters.get("application"))
            )
            try:
                channel, path, _ = self._binding(shortcut, resolved)
                desired.add((channel, path))
            except (LookupError, ValueError):
                continue

        for shortcut_id, state in list(self._managed.items()):
            target = (state["channel"], state["path"])
            if target in desired:
                continue
            if self._read(*target) == state["applied"]:
                if state["original"] is None:
                    _run("-c", target[0], "-p", target[1], "-r")
                else:
                    _run("-c", target[0], "-p", target[1], "--create", "-t", "string", "-s", state["original"])
            else:
                log.warning("XFCE: leaving modified shortcut %s untouched during cleanup", target[1])
            del self._managed[shortcut_id]

    def apply_shortcut(self, shortcut: Shortcut, action: ResolvedAction) -> None:
        channel, path, value = self._binding(shortcut, action)
        state = self._managed.get(shortcut.id)
        original = state["original"] if state and (state["channel"], state["path"]) == (channel, path) else self._read(channel, path)
        _run("-c", channel, "-p", path, "--create", "-t", "string", "-s", value)
        self._managed[shortcut.id] = {
            "channel": channel, "path": path, "original": original, "applied": value,
        }

    def apply_setting(self, setting: Setting) -> None:
        if setting.key in {"sound.output_volume_percent", "sound.output_muted"}:
            if setting.key == "sound.output_volume_percent":
                _run_external("pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{setting.value}%")
            else:
                _run_external("pactl", "set-sink-mute", "@DEFAULT_SINK@", "1" if setting.value else "0")
        elif setting.key in {"notifications.enabled", "notifications.do_not_disturb"}:
            prop = "/do-not-disturb" if setting.key.endswith("do_not_disturb") else "/show-notifications"
            _run_external("xfconf-query", "-c", "xfce4-notifyd", "-p", prop, "--create", "-t", "bool", "-s", "true" if setting.value else "false")
        elif setting.key == "power.display_timeout_minutes":
            if os.environ.get("XDG_SESSION_TYPE", "x11").lower() == "wayland":
                raise RuntimeError("XFCE power settings currently require xfconf and an X11 session")
            _run_external("xfconf-query", "-c", "xfce4-power-manager", "-p", "/xfce4-power-manager/blank-on-ac", "--create", "-t", "int", "-s", str(setting.value))
        elif os.environ.get("XDG_SESSION_TYPE", "x11").lower() == "wayland":
            raise RuntimeError("XFCE display and repeat settings currently require an X11 session")
        elif setting.key == "display.resolution":
            value = setting.value
            output = value.get("device_name")
            if not output:
                raise ValueError("display.resolution requires device_name on XFCE/X11 (e.g. HDMI-1)")
            argv = ["xrandr", "--output", output, "--mode", f"{value['width']}x{value['height']}"]
            if value.get("refresh_rate_hz") is not None:
                argv += ["--rate", str(value["refresh_rate_hz"])]
            _run_external(*argv)
        elif setting.key in {"input.key_repeat_delay_ms", "input.key_repeat_rate_hz"}:
            delay = setting.value if setting.key == "input.key_repeat_delay_ms" else None
            rate = setting.value if setting.key == "input.key_repeat_rate_hz" else None
            # Preserve the unspecified half of the current X11 repeat configuration.
            current = subprocess.run(["xset", "q"], capture_output=True, text=True, check=True).stdout
            import re
            match = re.search(r"auto repeat delay: (\d+)    repeat rate: (\d+)", current)
            old_delay, old_rate = (int(match.group(1)), int(match.group(2))) if match else (500, 30)
            subprocess.run(["xset", "r", "rate", str(delay or old_delay), str(rate or old_rate)], check=True)
        else:
            raise LookupError(f"unsupported XFCE setting {setting.key!r}")

    def finalize(self) -> None:
        self._state_file.parent.mkdir(parents=True, exist_ok=True)
        temporary = self._state_file.with_suffix(".tmp")
        temporary.write_text(json.dumps(self._managed, indent=2) + "\n", encoding="utf-8")
        temporary.replace(self._state_file)


BACKENDS["xfce4"] = Xfce4Backend
