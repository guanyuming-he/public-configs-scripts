"""Windows 10/11 backend.

Global shortcuts are implemented by an AutoHotkey v2 script. Display mode and
keyboard repeat settings use Win32 APIs, and the color scheme uses per-user
Windows theme registry values. No Windows-only modules are imported on Linux.
"""

import ctypes
import os
import shutil
import subprocess
from pathlib import Path

from ..backend import BACKENDS, ResolvedAction
from ..model import DesktopConfiguration, Setting, Shortcut


# These actions have direct, predictable AutoHotkey v2 equivalents.
AHK_ACTIONS = {
    "window.maximize": 'WinMaximize("A")',
    "window.minimize": 'WinMinimize("A")',
    "window.restore": 'WinRestore("A")',
    "window.close": 'WinClose("A")',
    "window.tile_left": 'Send("#{Left}")',
    "window.tile_right": 'Send("#{Right}")',
    "window.tile_top": 'Send("#{Up}")',
    "window.tile_bottom": 'Send("#{Down}")',
    "system.lock": 'DllCall("LockWorkStation")',
    "desktop.show": 'Send("#d")',
    "workspace.next": 'Send("^#{Right}")',
    "workspace.previous": 'Send("^#{Left}")',
    "screenshot.capture": 'Run("ms-screenclip:")',
}

_AHK_KEYS = {
    "UP": "Up", "DOWN": "Down", "LEFT": "Left", "RIGHT": "Right",
    "PAGE_UP": "PgUp", "PAGE_DOWN": "PgDn", "INSERT": "Insert", "DELETE": "Delete",
    "BACKSPACE": "Backspace", "ENTER": "Enter", "ESC": "Esc", "SPACE": "Space",
    "PRINT": "PrintScreen", "CAPS_LOCK": "CapsLock", "NUM_LOCK": "NumLock",
    "SCROLL_LOCK": "ScrollLock", "MINUS": "-", "EQUAL": "=", "COMMA": ",",
    "PERIOD": ".", "SLASH": "/", "BACKSLASH": "\\", "SEMICOLON": ";",
    "APOSTROPHE": "'", "GRAVE": "`", "BRACKET_LEFT": "[", "BRACKET_RIGHT": "]",
    "KP_0": "Numpad0", "KP_1": "Numpad1", "KP_2": "Numpad2",
    "KP_3": "Numpad3", "KP_4": "Numpad4", "KP_5": "Numpad5",
    "KP_6": "Numpad6", "KP_7": "Numpad7", "KP_8": "Numpad8", "KP_9": "Numpad9",
    "KP_ADD": "NumpadAdd", "KP_SUBTRACT": "NumpadSub", "KP_MULTIPLY": "NumpadMult",
    "KP_DIVIDE": "NumpadDiv", "KP_ENTER": "NumpadEnter", "KP_DECIMAL": "NumpadDot",
    "VOLUME_UP": "Volume_Up", "VOLUME_DOWN": "Volume_Down", "MUTE": "Volume_Mute",
    "PLAY_PAUSE": "Media_Play_Pause", "NEXT_TRACK": "Media_Next", "PREV_TRACK": "Media_Prev",
    "BRIGHTNESS_UP": "", "BRIGHTNESS_DOWN": "",
}


def _ahk_hotkey(shortcut: Shortcut) -> str:
    modifiers = {"CTRL": "^", "ALT": "!", "SHIFT": "+", "SUPER": "#"}
    key = _AHK_KEYS.get(shortcut.key.key)
    if key is None:
        key = shortcut.key.key
    if not key:
        raise ValueError(f"key {shortcut.key.key!r} has no AutoHotkey equivalent")
    return "".join(modifiers[m] for m in shortcut.key.modifiers) + key


def _ahk_string(value: str) -> str:
    """Encode a Python string as an AutoHotkey v2 double-quoted literal."""
    return '"' + value.replace("`", "``").replace('"', '`"') + '"'


def _windows_display_mode(value: dict) -> None:
    """Set a display mode using EnumDisplaySettings/ChangeDisplaySettingsEx."""
    if os.name != "nt":
        raise RuntimeError("display.resolution is only available on Windows")
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    # DEVMODEW is 220 bytes on Windows. The fields used here have stable offsets
    # in the documented Win32 structure (dmFields=72, width=172, height=176,
    # frequency=184). EnumDisplaySettings fills all other driver-specific data.
    mode = ctypes.create_string_buffer(220)
    device = value.get("device_name")
    device_arg = ctypes.c_wchar_p(device) if device else None
    user32.EnumDisplaySettingsW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_void_p]
    user32.EnumDisplaySettingsW.restype = ctypes.c_int
    if not user32.EnumDisplaySettingsW(device_arg, 0xFFFFFFFF, ctypes.byref(mode)):
        raise ctypes.WinError(ctypes.get_last_error())

    def put_u32(offset: int, number: int) -> None:
        ctypes.cast(ctypes.byref(mode, offset), ctypes.POINTER(ctypes.c_uint32))[0] = number

    fields = 0x00080000 | 0x00100000  # DM_PELSWIDTH | DM_PELSHEIGHT
    put_u32(72, fields | (0x00400000 if value.get("refresh_rate_hz") is not None else 0))
    put_u32(172, value["width"])
    put_u32(176, value["height"])
    if value.get("refresh_rate_hz") is not None:
        put_u32(184, round(value["refresh_rate_hz"]))
    user32.ChangeDisplaySettingsExW.argtypes = [ctypes.c_wchar_p, ctypes.c_void_p, ctypes.c_void_p,
                                                ctypes.c_uint32, ctypes.c_void_p]
    user32.ChangeDisplaySettingsExW.restype = ctypes.c_long
    result = user32.ChangeDisplaySettingsExW(device_arg, ctypes.byref(mode), None, 0x00000001, None)
    if result != 0:
        names = { -1: "DISP_CHANGE_FAILED", -2: "DISP_CHANGE_BADMODE", -3: "DISP_CHANGE_NOTUPDATED",
                  -4: "DISP_CHANGE_BADFLAGS", -5: "DISP_CHANGE_BADPARAM", -6: "DISP_CHANGE_BADDUALVIEW" }
        raise RuntimeError(f"Windows rejected display mode ({names.get(result, result)})")


class WindowsBackend:
    name = "windows"

    def __init__(self) -> None:
        if os.name != "nt":
            raise RuntimeError("the Windows backend can only run on Windows")
        local = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
        self._root = local / "DesktopConfig"
        self._script = self._root / "shortcuts.ahk"
        startup = Path(os.environ.get("APPDATA", Path.home())) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
        self._startup = startup / "DesktopConfig.cmd"
        candidates = [
            os.environ.get("AUTOHOTKEY_EXE"),
            shutil.which("AutoHotkey.exe"),
            shutil.which("AutoHotkey64.exe"),
            shutil.which("AutoHotkey"),
            str(Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "AutoHotkey" / "v2" / "AutoHotkey.exe"),
            str(Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "AutoHotkey" / "AutoHotkey.exe"),
        ]
        self._ahk = next((candidate for candidate in candidates if candidate and Path(candidate).is_file()), None)
        self._script_content: str | None = None

    def supported_actions(self) -> set[str]:
        return {*AHK_ACTIONS, "application.launch", "command.execute"}

    def supported_settings(self) -> set[str]:
        return {"display.resolution", "appearance.color_scheme", "input.key_repeat_delay_ms",
                "input.key_repeat_rate_hz", "notifications.enabled",
                "power.display_timeout_minutes", "power.sleep_timeout_minutes",
                "sound.output_volume_percent", "sound.output_muted"}

    def check_conflicts(self, config: DesktopConfiguration) -> dict[str, list[str]]:
        # Windows does not expose a supported API for enumerating all registered
        # global hotkeys. Duplicate configured keys are already rejected by loader.py.
        return {}

    def cleanup(self, config: DesktopConfiguration) -> None:
        # Rebuild the complete generated script on every apply, so removed
        # shortcuts do not remain registered in the previous script instance.
        supported = self.supported_actions()
        has_supported_shortcut = any(
            s.enabled and (
                (config.actions[s.action].name if config.actions[s.action].type == "semantic"
                 else "command.execute" if config.actions[s.action].type == "command"
                 else f"extension:{config.actions[s.action].name}") in supported
            )
            for s in config.shortcuts
        )
        if self._script.exists() or has_supported_shortcut:
            self._script_content = "; Generated by desktop-config. Do not edit.\n#Requires AutoHotkey v2.0\n#SingleInstance Force\n\n"

    def apply_shortcut(self, shortcut: Shortcut, action: ResolvedAction) -> None:
        if not self._ahk:
            raise RuntimeError("AutoHotkey v2 is required for global shortcuts (install AutoHotkey v2 and retry)")
        hotkey = _ahk_hotkey(shortcut)
        if action.action.type == "semantic" and action.action.name in AHK_ACTIONS:
            body = AHK_ACTIONS[action.action.name]
        else:
            if action.action.type == "command":
                argv = (*action.launch_command(self.name), *action.action.arguments)
            elif action.action.name == "application.launch":
                argv = (*action.launch_command(self.name), *action.action.arguments)
            else:
                raise LookupError(f"unsupported Windows action {action.action.name!r}")
            body = f"Run({_ahk_string(subprocess.list2cmdline(argv))})"
        if self._script_content is None:
            self._script_content = "; Generated by desktop-config. Do not edit.\n#Requires AutoHotkey v2.0\n#SingleInstance Force\n\n"
        self._script_content += f"{hotkey}:: {{\n    {body}\n}}\n\n"

    def apply_setting(self, setting: Setting) -> None:
        if setting.key == "display.resolution":
            _windows_display_mode(setting.value)
        elif setting.key == "appearance.color_scheme":
            import winreg
            light = 1 if setting.value == "light" else 0
            key_path = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
            with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_SET_VALUE) as key:
                winreg.SetValueEx(key, "AppsUseLightTheme", 0, winreg.REG_DWORD, light)
                winreg.SetValueEx(key, "SystemUsesLightTheme", 0, winreg.REG_DWORD, light)
            # Ask Windows to refresh user settings.
            user32 = ctypes.WinDLL("user32", use_last_error=True)
            result = ctypes.c_ulong()
            user32.SendMessageTimeoutW(0xFFFF, 0x001A, 0, "ImmersiveColorSet", 0x0002, 5000, ctypes.byref(result))
        elif setting.key == "notifications.enabled":
            import winreg
            path = r"Software\Microsoft\Windows\CurrentVersion\PushNotifications"
            with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_SET_VALUE) as key:
                winreg.SetValueEx(key, "ToastEnabled", 0, winreg.REG_DWORD, int(setting.value))
        elif setting.key in {"power.display_timeout_minutes", "power.sleep_timeout_minutes"}:
            # Configure both AC and DC plans; zero means never. powercfg is built into Windows.
            setting_name = "monitor-timeout" if setting.key.endswith("display_timeout_minutes") else "standby-timeout"
            seconds = str(setting.value)
            minutes = str(int(seconds))
            subprocess.run(["powercfg", "/change", f"{setting_name}-ac", minutes], check=True, capture_output=True, text=True)
            subprocess.run(["powercfg", "/change", f"{setting_name}-dc", minutes], check=True, capture_output=True, text=True)
        elif setting.key in {"sound.output_volume_percent", "sound.output_muted"}:
            # Optional pycaw dependency wraps the documented Windows Core Audio endpoint API.
            try:
                from pycaw.pycaw import AudioUtilities
            except ImportError as exc:
                raise RuntimeError("sound settings require the optional 'pycaw' package (pip install pycaw)") from exc
            speakers = AudioUtilities.GetSpeakers()
            endpoint = speakers.EndpointVolume
            if setting.key == "sound.output_volume_percent":
                endpoint.SetMasterVolumeLevelScalar(setting.value / 100.0, None)
            else:
                endpoint.SetMute(int(setting.value), None)
        elif setting.key in {"input.key_repeat_delay_ms", "input.key_repeat_rate_hz"}:
            user32 = ctypes.WinDLL("user32", use_last_error=True)
            if setting.key == "input.key_repeat_delay_ms":
                # SPI_SETKEYBOARDDELAY accepts 0..3, representing 250..1000 ms.
                value = max(0, min(3, round((setting.value - 250) / 250)))
                action = 0x0017
            else:
                # SPI_SETKEYBOARDSPEED accepts 0..31 (~2..30 repeats/second).
                value = max(0, min(31, round((setting.value - 2) / 28 * 31)))
                action = 0x000B
            if not user32.SystemParametersInfoW(action, value, None, 0x0002):
                raise ctypes.WinError(ctypes.get_last_error())
        else:
            raise LookupError(f"unsupported Windows setting {setting.key!r}")

    def finalize(self) -> None:
        if self._script_content is None:
            return
        if not self._ahk:
            raise RuntimeError("AutoHotkey v2 is required for Windows shortcuts; install it and add AutoHotkey.exe to PATH")
        self._root.mkdir(parents=True, exist_ok=True)
        # Refuse to overwrite a same-named file unless it is ours.
        marker = "; Generated by desktop-config. Do not edit."
        if self._script.exists() and not self._script.read_text(encoding="utf-8", errors="replace").startswith(marker):
            raise RuntimeError(f"refusing to overwrite unrelated file: {self._script}")
        self._script.write_text(self._script_content, encoding="utf-8")
        self._startup.parent.mkdir(parents=True, exist_ok=True)
        command = subprocess.list2cmdline([self._ahk, str(self._script)])
        launcher = f'@echo off\r\nstart "" {command}\r\n'
        if self._startup.exists() and "desktop-config" not in self._startup.read_text(encoding="utf-8", errors="replace").lower():
            raise RuntimeError(f"refusing to overwrite unrelated startup entry: {self._startup}")
        self._startup.write_text(launcher, encoding="utf-8")
        subprocess.Popen([self._ahk, str(self._script)], close_fds=True)


BACKENDS["windows"] = WindowsBackend
