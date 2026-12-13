"""KDE Plasma backend (shortcuts only).

Native actions are bound by writing kglobalshortcutsrc with kwriteconfig; launch actions get a
generated .desktop file plus a [services] entry. Settings are not implemented yet.
"""

import json
import logging
import os
import shutil
import subprocess
from pathlib import Path

from ..backend import BACKENDS, ResolvedAction
from ..keys import KeyCombination
from ..model import DesktopConfiguration, Setting, Shortcut

log = logging.getLogger(__name__)

# semantic action -> (kglobalshortcutsrc group, action key)
NATIVE = {
    "window.maximize": ("kwin", "Window Maximize"),
    "window.minimize": ("kwin", "Window Minimize"),
    "window.close": ("kwin", "Window Close"),
    "window.tile_left": ("kwin", "Window Quick Tile Left"),
    "window.tile_right": ("kwin", "Window Quick Tile Right"),
    "window.tile_top": ("kwin", "Window Quick Tile Top"),
    "window.tile_bottom": ("kwin", "Window Quick Tile Bottom"),
    "window.move_next_screen": ("kwin", "Window to Next Screen"),
    "window.move_previous_screen": ("kwin", "Window to Previous Screen"),
    "desktop.show": ("kwin", "Show Desktop"),
    "overview.toggle": ("kwin", "Overview"),
    "workspace.next": ("kwin", "Switch One Desktop to the Right"),
    "workspace.previous": ("kwin", "Switch One Desktop to the Left"),
    "system.lock": ("ksmserver", "Lock Session"),
    "screenshot.capture": ("org.kde.spectacle.desktop", "RectangularRegionScreenShot"),
}

_MODIFIERS = {"CTRL": "Ctrl", "ALT": "Alt", "SHIFT": "Shift", "SUPER": "Meta"}
_KEYS = {  # logical key -> Qt name; anything else is capitalized ("HOME" -> "Home", "F5" -> "F5")
    "PAGE_UP": "PgUp", "PAGE_DOWN": "PgDown", "INSERT": "Ins", "DELETE": "Del", "ENTER": "Return",
    "CAPS_LOCK": "CapsLock", "NUM_LOCK": "NumLock", "SCROLL_LOCK": "ScrollLock",
    "MINUS": "-", "EQUAL": "=", "PERIOD": ".", "SLASH": "/", "SEMICOLON": ";", "APOSTROPHE": "'",
    "GRAVE": "`", "BRACKET_LEFT": "[", "BRACKET_RIGHT": "]",
    "VOLUME_UP": "Volume Up", "VOLUME_DOWN": "Volume Down", "MUTE": "Volume Mute",
    "PLAY_PAUSE": "Media Play", "NEXT_TRACK": "Media Next", "PREV_TRACK": "Media Previous",
    "BRIGHTNESS_UP": "Monitor Brightness Up", "BRIGHTNESS_DOWN": "Monitor Brightness Down",
}


def to_kde_keys(combo: KeyCombination) -> str:
    key = _KEYS.get(combo.key) or (None if "_" in combo.key else combo.key.capitalize())
    if key is None:
        raise ValueError(f"key {combo.key!r} has no KDE equivalent")
    return "+".join([*(_MODIFIERS[m] for m in combo.modifiers), key])


def _tool(*names: str) -> str:
    for name in names:
        if path := shutil.which(name):
            return path
    raise RuntimeError(f"none of {', '.join(names)} found in PATH")


def _run(*argv: str) -> None:
    try:
        subprocess.run(argv, check=True, capture_output=True, text=True)
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(f"{Path(argv[0]).name} failed: {exc.stderr.strip()}") from exc


def _exec_quote(arg: str) -> str:
    """Quote one argument for a .desktop Exec line."""
    arg = arg.replace("%", "%%")
    if not any(c in arg for c in ' \t\n"\'\\><~|&;$*?#()`'):
        return arg
    return '"' + "".join("\\" + c if c in '"`$\\' else c for c in arg) + '"'


class KdeBackend:
    name = "kde"

    def __init__(self) -> None:
        data_home = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
        config_home = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
        self._apps_dir = data_home / "applications"
        self._shortcuts_file = config_home / "kglobalshortcutsrc"
        self._state_file = config_home / "desktop-config" / "kde-shortcuts.json"
        self._managed_native = json.loads(self._state_file.read_text(encoding="utf-8")) if self._state_file.exists() else {}
        self._launchers_written = False

    def supported_actions(self) -> set[str]:
        return {*NATIVE, "application.launch", "command.execute"}

    def supported_settings(self) -> set[str]:
        return {"display.resolution", "input.key_repeat_delay_ms", "input.key_repeat_rate_hz",
                "sound.output_volume_percent", "sound.output_muted"}

    @staticmethod
    def _target(shortcut: Shortcut, action: ResolvedAction) -> tuple[str, str]:
        if action.action.type == "semantic" and action.action.name in NATIVE:
            group, key = NATIVE[action.action.name]
            return group, key
        desktop_id = f"desktop-config-{shortcut.id}.desktop"
        return f"services][{desktop_id}", "_launch"

    def _read_value(self, group: str, key: str) -> str | None:
        if not self._shortcuts_file.exists():
            return None
        section = ""
        for line in self._shortcuts_file.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if line.startswith("[") and line.endswith("]"):
                section = line[1:-1]
            elif section == group and "=" in line:
                name, value = (part.strip() for part in line.split("=", 1))
                if name == key:
                    return value
        return None

    def _delete_value(self, group: str, key: str) -> None:
        _run(
            _tool("kwriteconfig6", "kwriteconfig5"),
            "--file", "kglobalshortcutsrc", "--group", group, "--key", key, "--delete",
        )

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
            target = self._target(shortcut, ResolvedAction(
                action,
                config.applications.get(action.application or action.parameters.get("application")),
            ))
            desired[shortcut.id] = (target, to_kde_keys(shortcut.key))

        conflicts: dict[str, list[str]] = {}
        owners: dict[tuple[str, str], tuple[str, str]] = {}
        for shortcut_id, (target, keys) in desired.items():
            previous = owners.get(target)
            if previous and previous[1] != keys:
                conflicts.setdefault(shortcut_id, []).append(f"another configured shortcut ({previous[0]!r})")
                conflicts.setdefault(previous[0], []).append(f"another configured shortcut ({shortcut_id!r})")
            else:
                owners[target] = (shortcut_id, keys)

        desired_targets = {target for target, _ in desired.values()}
        stale_native = {
            (state["group"], state["key"])
            for state in self._managed_native.values()
            if (state["group"], state["key"]) not in desired_targets
            and self._read_value(state["group"], state["key"]) == state["applied"]
        }
        desired_launchers = {
            f"desktop-config-{sid}.desktop"
            for sid, (target, _) in desired.items()
            if target[0].startswith("services][")
        }
        if not self._shortcuts_file.exists():
            return conflicts

        section = ""
        for line in self._shortcuts_file.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if not line or line.startswith(("#", ";")):
                continue
            if line.startswith("[") and line.endswith("]"):
                section = line[1:-1]
                continue
            if "=" not in line:
                continue
            name, value = (part.strip() for part in line.split("=", 1))
            assigned = value.split(",", 1)[0].strip()
            if not assigned or assigned.casefold() == "none":
                continue
            for shortcut_id, (target, keys) in desired.items():
                if (section, name) == target or (section, name) in stale_native or assigned.casefold() != keys.casefold():
                    continue
                # Obsolete launchers are ours and will be removed by cleanup().
                if section.startswith("services][desktop-config-"):
                    if section.split("][", 1)[1] not in desired_launchers:
                        continue
                conflicts.setdefault(shortcut_id, []).append(f"[{section}] {name}")
        return conflicts

    def cleanup(self, config: DesktopConfiguration) -> None:
        desired = set()
        desired_native = set()
        for shortcut in config.shortcuts:
            if not shortcut.enabled:
                continue
            action = config.actions[shortcut.action]
            if action.type == "semantic" and action.name in NATIVE:
                desired_native.add(NATIVE[action.name])
            elif action.type == "semantic" and action.name == "application.launch" or action.type == "command":
                desired.add(f"desktop-config-{shortcut.id}.desktop")

        for token, state in list(self._managed_native.items()):
            target = (state["group"], state["key"])
            if target in desired_native:
                continue
            if self._read_value(*target) == state["applied"]:
                if state["original"] is None:
                    self._delete_value(*target)
                else:
                    self._write((target[0],), target[1], state["original"])
            else:
                log.warning("KDE: leaving modified shortcut [%s] %s untouched during cleanup",
                            target[0], target[1])
            del self._managed_native[token]

        # The desktop-config-*.desktop namespace is reserved for launchers owned by this tool.
        stale = {
            path.name for path in self._apps_dir.glob("desktop-config-*.desktop")
            if path.name not in desired
        }
        if self._shortcuts_file.exists():
            for line in self._shortcuts_file.read_text(encoding="utf-8", errors="replace").splitlines():
                line = line.strip()
                if line.startswith("[services][desktop-config-") and line.endswith("]"):
                    desktop_id = line[len("[services]["):-1]
                    if desktop_id not in desired:
                        stale.add(desktop_id)

        for desktop_id in stale:
            _run(
                _tool("kwriteconfig6", "kwriteconfig5"),
                "--file", "kglobalshortcutsrc",
                "--group", "services", "--group", desktop_id,
                "--key", "_launch", "--delete",
            )
            (self._apps_dir / desktop_id).unlink(missing_ok=True)
            self._launchers_written = True

    def apply_shortcut(self, shortcut: Shortcut, action: ResolvedAction) -> None:
        keys = to_kde_keys(shortcut.key)
        if action.action.type == "semantic" and action.action.name in NATIVE:
            group, key = NATIVE[action.action.name]
            token = f"{group}/{key}"
            state = self._managed_native.get(token)
            original = state["original"] if state else self._read_value(group, key)
            applied = f"{keys},none,{key}"
            self._write((group,), key, applied)
            self._managed_native[token] = {
                "group": group, "key": key, "original": original, "applied": applied,
            }
        else:
            desktop_id = self._write_launcher(shortcut, action)
            self._write(("services", desktop_id), "_launch", keys)

    def apply_setting(self, setting: Setting) -> None:
        if setting.key == "sound.output_volume_percent":
            _run(_tool("pactl"), "set-sink-volume", "@DEFAULT_SINK@", f"{setting.value}%")
            return
        if setting.key == "sound.output_muted":
            _run(_tool("pactl"), "set-sink-mute", "@DEFAULT_SINK@", "1" if setting.value else "0")
            return
        if os.environ.get("XDG_SESSION_TYPE", "x11").lower() == "wayland":
            raise RuntimeError("KDE display and repeat settings currently require an X11 session")
        if setting.key == "display.resolution":
            value = setting.value
            output = value.get("device_name")
            if not output:
                raise ValueError("display.resolution requires device_name on KDE/X11 (e.g. DP-1)")
            if not shutil.which("xrandr"):
                raise RuntimeError("xrandr not found; display.resolution currently requires an X11 session")
            argv = ["xrandr", "--output", output, "--mode", f"{value['width']}x{value['height']}"]
            if value.get("refresh_rate_hz") is not None:
                argv += ["--rate", str(value["refresh_rate_hz"])]
            _run(*argv)
        elif setting.key in {"input.key_repeat_delay_ms", "input.key_repeat_rate_hz"}:
            if not shutil.which("xset"):
                raise RuntimeError("xset not found; keyboard repeat settings require X11")
            current = subprocess.run(["xset", "q"], capture_output=True, text=True, check=True).stdout
            import re
            match = re.search(r"auto repeat delay: (\d+)    repeat rate: (\d+)", current)
            old_delay, old_rate = (int(match.group(1)), int(match.group(2))) if match else (500, 30)
            delay = setting.value if setting.key == "input.key_repeat_delay_ms" else old_delay
            rate = setting.value if setting.key == "input.key_repeat_rate_hz" else old_rate
            _run(_tool("xset"), "r", "rate", str(delay), str(rate))
        else:
            raise LookupError(f"unsupported KDE setting {setting.key!r}")

    def finalize(self) -> None:
        """Persist ownership state and reload KDE's shortcut services."""
        self._state_file.parent.mkdir(parents=True, exist_ok=True)
        temporary = self._state_file.with_suffix(".tmp")
        temporary.write_text(json.dumps(self._managed_native, indent=2) + "\\n", encoding="utf-8")
        temporary.replace(self._state_file)
        steps = [(("qdbus6", "qdbus-qt6", "qdbus"), ("org.kde.KWin", "/KWin", "reconfigure"))]
        if self._launchers_written:
            steps.append((("kbuildsycoca6", "kbuildsycoca5"), ()))
        for names, args in steps:
            try:
                _run(_tool(*names), *args)
            except (RuntimeError, OSError) as exc:
                log.warning("KDE reload step failed; log out and in to pick up changes: %s", exc)
        if self._launchers_written:
            log.warning("KDE: new launch shortcuts may only activate after logging out and in")

    @staticmethod
    def _write(groups: tuple[str, ...], key: str, value: str) -> None:
        args = [arg for group in groups for arg in ("--group", group)]
        _run(_tool("kwriteconfig6", "kwriteconfig5"), "--file", "kglobalshortcutsrc", *args, "--key", key, value)

    def _write_launcher(self, shortcut: Shortcut, action: ResolvedAction) -> str:
        argv = [*action.launch_command(self.name), *action.action.arguments]
        desktop_id = f"desktop-config-{shortcut.id}.desktop"
        self._apps_dir.mkdir(parents=True, exist_ok=True)
        (self._apps_dir / desktop_id).write_text(
            "[Desktop Entry]\nType=Application\nNoDisplay=true\n"
            f"Name={shortcut.description or shortcut.id}\n"
            f"Exec={' '.join(map(_exec_quote, argv))}\n",
            encoding="utf-8",
        )
        self._launchers_written = True
        return desktop_id


BACKENDS["kde"] = KdeBackend
